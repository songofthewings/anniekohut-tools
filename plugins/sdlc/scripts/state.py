#!/usr/bin/env python3
"""Run state for the SDLC flow. Stdlib only. All output is JSON on stdout.

A run lives in `<plans_dir>/<TICKET>-<slug>/` and keeps its state in `state.json`.

Commands (all take --run DIR except new/list):
  new   --plans-dir D (--ticket KEY | none) --title T [--source S] [--from N] [--to N] [--skip 2,9] [--branch B]
  show  --run DIR
  next  --run DIR                      what to do now: a step, a pending gate, or done/stopped
  step  --run DIR --step N --status pending|running|done|skipped|failed [--note T]
  gate  --run DIR --gate G1 --decision approve|adjust|stop|skip|... [--note T]
  set   --run DIR key=value ...        top-level fields: size, branch, pr_url, deploy_run_id, title
  add   --run DIR --field commits --value SHA
  revise-plan --run DIR                bump plan revision; steps 4-7 and gates G1/G2 run again (review loop 7 -> 4)
  resume --run DIR                     clear the stopped flag; the gate that stopped the run asks again
  attempt --run DIR [--reset]          count a verify attempt (step 6); prints the new count. --reset sets it to 0
  list  --plans-dir D [--all]          runs in a plans dir, newest first
Exit codes: 0 ok, 1 invalid state or usage, 2 not found.
"""
import argparse
import datetime
import json
import os
import re
import sys
import tempfile

STATE_VERSION = 1

# n: (name, skill, skippable, gate that follows the step or None)
STEPS = {
    1: ("requirements", "analyze", False, None),
    2: ("research", "research", True, None),
    3: ("assess", "assess", False, None),
    4: ("plan", "plan", False, "G1"),
    5: ("implement", "implement", False, None),
    6: ("verify", "verify", False, None),
    7: ("review", "review", True, "G2"),
    8: ("commit", "commit", False, "G3"),
    9: ("deploy-decision", "deploy", True, "G4"),
    10: ("deploy-watch", "deploy", True, None),
    11: ("pull-request", "pr", True, "G5"),
    12: ("autotest-guide", "autotest-guide", True, "G6"),
    13: ("report", "report", False, None),
}
GATE_DECISIONS = {
    "G1": {"approve", "adjust", "stop"},
    "G2": {"done", "loop-to-plan", "stop"},
    "G3": {"commit-for-me", "user-commits", "stop"},
    "G4": {"deploy", "no", "stop"},
    "G5": {"create-pr", "update-pr", "new-branch-pr", "no", "stop"},
    "G6": {"proceed", "no", "stop"},
}
# a decision that lets the flow continue past the gate
PASSING = {"G1": {"approve"}, "G2": {"done"}, "G3": {"commit-for-me", "user-commits"},
           "G4": {"deploy", "no"}, "G5": {"create-pr", "update-pr", "new-branch-pr", "no"}, "G6": {"proceed", "no"}}
STATUSES = {"pending", "running", "done", "skipped", "failed"}
SETTABLE = {"size", "branch", "pr_url", "deploy_run_id", "title", "base_sha"}
SIZES = {"S", "M", "L", "XL"}
LIST_FIELDS = {"commits", "confluence_pages"}


class StateError(Exception):
    pass


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="microseconds")


def slugify(text, limit=40):
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return (s[:limit].rstrip("-")) or "run"


def parse_steps(spec):
    out = set()
    for part in filter(None, (spec or "").split(",")):
        n = int(part)
        if n not in STEPS:
            raise StateError("unknown step %d" % n)
        out.add(n)
    return out


def path_of(run):
    return os.path.join(run, "state.json")


def load(run):
    try:
        with open(path_of(run), encoding="utf-8") as fh:
            st = json.load(fh)
    except FileNotFoundError:
        raise FileNotFoundError("no state.json in %s" % run)
    except ValueError as exc:
        raise StateError("state.json is not valid JSON: %s" % exc)
    if st.get("state_version") != STATE_VERSION:
        raise StateError("unsupported state_version %r" % st.get("state_version"))
    return st


def save(run, st):
    st["updated"] = now()
    fd, tmp = tempfile.mkstemp(dir=run, prefix=".state-", suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(st, fh, indent=2)
        fh.write("\n")
    os.replace(tmp, path_of(run))  # atomic: a crash never leaves a half-written state


def new_run(plans_dir, ticket, title, source=None, first=1, last=13, skip=(), branch=None):
    if first > last:
        raise StateError("--from must not exceed --to")
    key = ticket or "RUN-" + datetime.datetime.now().strftime("%Y%m%d-%H%M")
    folder = "%s-%s" % (re.sub(r"[^A-Za-z0-9#_-]", "", key).lstrip("#") or "RUN", slugify(title))
    run = os.path.join(plans_dir, folder)
    if os.path.exists(path_of(run)):
        raise StateError("a run already exists at %s: resume it instead" % run)
    os.makedirs(run, exist_ok=True)
    steps = {}
    for n, (name, _skill, skippable, _gate) in STEPS.items():
        if n < first or n > last or n in skip:
            if n in skip and not skippable:
                raise StateError("step %d (%s) cannot be skipped" % (n, name))
            steps[str(n)] = {"status": "skipped", "note": "not in range" if n not in skip else "skipped by request"}
        else:
            steps[str(n)] = {"status": "pending"}
    st = {"state_version": STATE_VERSION, "ticket": ticket, "title": title, "slug": slugify(title),
          "source": source or title, "created": now(), "updated": now(), "range": [first, last],
          "branch": branch, "size": None, "plan_revision": 1, "steps": steps, "gates": {},
          "commits": [], "verify_attempts": 0, "deploy_run_id": None, "pr_url": None, "stopped": False}
    save(run, st)
    return run, st


def set_step(st, n, status, note=None):
    if n not in STEPS:
        raise StateError("unknown step %d" % n)
    if status not in STATUSES:
        raise StateError("bad status %r" % status)
    if status == "skipped" and not STEPS[n][2]:
        raise StateError("step %d (%s) cannot be skipped" % (n, STEPS[n][0]))
    cur = st["steps"][str(n)]
    if status == "running" and "started" not in cur:
        cur["started"] = now()
    if status in ("done", "skipped", "failed"):
        cur["finished"] = now()
    if status == "pending":
        cur.pop("finished", None)
    cur["status"] = status
    if note:
        cur["note"] = note


def record_gate(st, gate, decision, note=None):
    if gate not in GATE_DECISIONS:
        raise StateError("unknown gate %r" % gate)
    if decision not in GATE_DECISIONS[gate]:
        raise StateError("gate %s accepts: %s" % (gate, ", ".join(sorted(GATE_DECISIONS[gate]))))
    step = next(n for n, v in STEPS.items() if v[3] == gate)
    if st["steps"][str(step)]["status"] not in ("done", "skipped"):
        raise StateError("gate %s comes after step %d, which is not finished" % (gate, step))
    entry = {"decision": decision, "at": now()}
    if note:
        entry["note"] = note
    st["gates"].setdefault(gate, {}).setdefault("history", []).append(entry)
    st["gates"][gate].update(entry)
    if decision == "stop":
        st["stopped"] = True
    if decision == "adjust":
        # adjusting means the gated step must be redone before the gate can pass
        set_step(st, step, "pending", "adjust requested: %s" % (note or "no note"))
        st["gates"][gate]["decision"] = "adjust"


def next_action(st):
    if st.get("stopped"):
        return {"action": "stopped", "reason": "a gate decision was 'stop'"}
    for n in sorted(STEPS):
        step = st["steps"][str(n)]
        status = step["status"]
        if status == "failed":
            return {"action": "failed", "step": n, "name": STEPS[n][0], "note": step.get("note")}
        if status in ("pending", "running"):
            return {"action": "step", "step": n, "name": STEPS[n][0], "skill": STEPS[n][1],
                    "resumed": status == "running"}
        gate = STEPS[n][3]
        if gate and status == "done" and st["range"][0] <= n <= st["range"][1]:
            decision = st["gates"].get(gate, {}).get("decision")
            if decision not in PASSING[gate]:
                return {"action": "gate", "gate": gate, "after_step": n,
                        "options": sorted(GATE_DECISIONS[gate]), "last_decision": decision}
    return {"action": "done"}


def summary(run, st):
    nxt = next_action(st)
    return {"run": run, "ticket": st["ticket"], "title": st["title"], "size": st["size"],
            "plan_revision": st["plan_revision"], "next": nxt, "branch": st.get("branch"),
            "verify_attempts": st.get("verify_attempts", 0),
            "steps": {n: st["steps"][str(n)]["status"] for n in sorted(STEPS)},
            "gates": {g: v.get("decision") for g, v in st["gates"].items()},
            "updated": st["updated"]}


def list_runs(plans_dir, include_all=False):
    out = []
    if not os.path.isdir(plans_dir):
        return out
    for name in os.listdir(plans_dir):
        run = os.path.join(plans_dir, name)
        if os.path.isfile(path_of(run)):
            try:
                s = summary(run, load(run))
            except (StateError, KeyError):
                continue
            if include_all or s["next"]["action"] not in ("done", "stopped"):
                out.append(s)
    return sorted(out, key=lambda s: s["updated"], reverse=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["new", "show", "next", "step", "gate", "set", "add", "revise-plan", "resume", "attempt", "list"])
    ap.add_argument("pairs", nargs="*", help="key=value for 'set'")
    ap.add_argument("--run")
    ap.add_argument("--plans-dir")
    ap.add_argument("--ticket")
    ap.add_argument("--title")
    ap.add_argument("--source")
    ap.add_argument("--branch")
    ap.add_argument("--from", dest="first", type=int, default=1)
    ap.add_argument("--to", dest="last", type=int, default=13)
    ap.add_argument("--skip", default="")
    ap.add_argument("--step", type=int)
    ap.add_argument("--status")
    ap.add_argument("--gate")
    ap.add_argument("--decision")
    ap.add_argument("--note")
    ap.add_argument("--field")
    ap.add_argument("--value")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--reset", action="store_true")
    a = ap.parse_args(argv)

    def need(*names):
        for n in names:
            if getattr(a, n) in (None, ""):
                raise StateError("--%s is required for '%s'" % (n.replace("_", "-"), a.command))

    try:
        if a.command == "list":
            need("plans_dir")
            result = list_runs(a.plans_dir, a.all)
        elif a.command == "new":
            need("plans_dir", "title")
            run, st = new_run(a.plans_dir, a.ticket, a.title, a.source, a.first, a.last, parse_steps(a.skip), a.branch)
            result = summary(run, st)
        else:
            need("run")
            st = load(a.run)
            if a.command == "show":
                result = st
            elif a.command == "next":
                result = dict(next_action(st), run=a.run)
            else:
                if a.command == "step":
                    need("step", "status")
                    set_step(st, a.step, a.status, a.note)
                elif a.command == "gate":
                    need("gate", "decision")
                    record_gate(st, a.gate, a.decision, a.note)
                elif a.command == "set":
                    for pair in a.pairs:
                        k, _, v = pair.partition("=")
                        if k not in SETTABLE:
                            raise StateError("cannot set %r (allowed: %s)" % (k, ", ".join(sorted(SETTABLE))))
                        if k == "size" and v not in SIZES:
                            raise StateError("size must be one of %s" % ", ".join(sorted(SIZES)))
                        st[k] = v or None
                elif a.command == "add":
                    need("field", "value")
                    if a.field not in LIST_FIELDS:
                        raise StateError("cannot append to %r" % a.field)
                    st.setdefault(a.field, []).append(a.value)
                elif a.command == "attempt":
                    st["verify_attempts"] = 0 if a.reset else st.get("verify_attempts", 0) + 1
                elif a.command == "resume":
                    st["stopped"] = False
                elif a.command == "revise-plan":
                    st["plan_revision"] += 1
                    for n in range(4, 8):  # plan, implement, verify, review run again
                        if st["steps"][str(n)]["status"] != "skipped":
                            set_step(st, n, "pending", "plan revision %d" % st["plan_revision"])
                    for g in ("G1", "G2"):
                        st["gates"].pop(g, None)
                save(a.run, st)
                result = summary(a.run, st)
    except FileNotFoundError as exc:
        print(json.dumps({"error": str(exc)}))
        return 2
    except (StateError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 1
    json.dump(result, sys.stdout, indent=2)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
