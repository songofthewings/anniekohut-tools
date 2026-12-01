#!/usr/bin/env python3
"""Run state for the SDLC flow. Stdlib only. All output is JSON on stdout.

A run lives in `<plans_dir>/<TICKET>-<slug>/` and keeps its state in `state.json`.

Commands (all take --run DIR except new/list):
  new   --plans-dir D (--ticket KEY | none) --title T [--source S] [--from STEP] [--to STEP] [--skip STEP,STEP] [--branch B]
  show  --run DIR
  next  --run DIR                      what to do now: a step, a pending gate, or done/stopped
  step  --run DIR --step STEP --status pending|running|done|skipped|failed [--note T]
  gate  --run DIR --gate G1 --decision approve|adjust|stop|skip|... [--note T]
  set   --run DIR key=value ...        top-level fields: size, branch, pr_url, deploy_run_id, title
  add   --run DIR --field commits --value SHA
  revise-plan --run DIR                bump plan revision; steps plan..review and gates G1/G2 run again (review loop)
  resume --run DIR                     clear the stopped flag; the gate that stopped the run asks again
  attempt --run DIR [--reset]          count a verify attempt (step verify); prints the new count. --reset sets it to 0
  list  --plans-dir D [--all]          runs in a plans dir, newest first
STEP is an alias (see Step below), or a number: the position in the current flow (1 = first). Aliases are the stable
names: state.json, config and docs use them; a number shifts when a step is added or split.
Exit codes: 0 ok, 1 invalid state or usage, 2 not found.
"""
import argparse
import datetime
import enum
import json
import os
import re
import sys
import tempfile

STATE_VERSION = 2


class Step(enum.Enum):
    """Step aliases. The value is the alias used in state.json, config, hooks and on the command line.
    Never reuse an alias for a different step; add a new member instead. Order is NOT defined here (see FLOW)."""
    ANALYZE = "analyze"
    CHALLENGE = "challenge"
    RESEARCH = "research"
    ASSESS = "assess"
    PLAN = "plan"
    BRANCH = "branch"
    IMPLEMENT = "implement"
    VERIFY = "verify"
    REVIEW = "review"
    COMMIT = "commit"
    DEPLOY_DECISION = "deploy-decision"
    DEPLOY = "deploy"
    PR = "pr"
    AUTOTEST_GUIDE = "autotest-guide"
    REPORT = "report"


# The order the steps run in. Insert or split a step here; nothing else depends on positions.
FLOW = [Step.ANALYZE, Step.CHALLENGE, Step.RESEARCH, Step.ASSESS, Step.PLAN, Step.BRANCH, Step.IMPLEMENT, Step.VERIFY,
        Step.REVIEW, Step.COMMIT, Step.DEPLOY_DECISION, Step.DEPLOY, Step.PR, Step.AUTOTEST_GUIDE, Step.REPORT]

# alias: (skill that runs it, skippable, gate that follows the step or None)
STEPS = {
    Step.ANALYZE.value: ("analyze", False, None),
    Step.CHALLENGE.value: ("challenge", True, None),
    Step.RESEARCH.value: ("research", True, None),
    Step.ASSESS.value: ("assess", False, None),
    Step.PLAN.value: ("plan", False, "G1"),
    Step.BRANCH.value: ("branch", False, None),
    Step.IMPLEMENT.value: ("implement", False, None),
    Step.VERIFY.value: ("verify", False, None),
    Step.REVIEW.value: ("review", True, "G2"),
    Step.COMMIT.value: ("commit", False, "G3"),
    Step.DEPLOY_DECISION.value: ("deploy", True, "G4"),
    Step.DEPLOY.value: ("deploy", True, None),
    Step.PR.value: ("pr", True, "G5"),
    Step.AUTOTEST_GUIDE.value: ("autotest-guide", True, "G6"),
    Step.REPORT.value: ("report", False, None),
}
ORDER = [st.value for st in FLOW]
assert set(ORDER) == set(STEPS) and len(ORDER) == len(STEPS)
REPLAN_STEPS = [Step.PLAN.value, Step.IMPLEMENT.value, Step.VERIFY.value, Step.REVIEW.value]  # run again after a plan revision

# state_version 1 keyed steps by number. Frozen: never edit, it only describes old state files.
LEGACY_NUMBERS = {1: "analyze", 2: "research", 3: "assess", 4: "plan", 5: "implement", 6: "verify", 7: "review",
                  8: "commit", 9: "deploy-decision", 10: "deploy", 11: "pr", 12: "autotest-guide", 13: "report",
                  14: "challenge"}


def position(alias):
    """1-based position of a step in the current flow."""
    return ORDER.index(alias) + 1


def resolve_step(token):
    """An alias or a number (position in the current flow) to an alias. Raises StateError."""
    if isinstance(token, Step):
        return token.value
    text = str(token).strip().lower()
    if text in STEPS:
        return text
    if text.isdigit() and 1 <= int(text) <= len(ORDER):
        return ORDER[int(text) - 1]
    raise StateError("unknown step %r (use an alias: %s; or a position 1-%d)" % (token, ", ".join(ORDER), len(ORDER)))


def in_range(st, alias):
    first, last = st["range"]
    return ORDER.index(first) <= ORDER.index(alias) <= ORDER.index(last)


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
        out.add(resolve_step(part))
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
    if st.get("state_version") == 1:
        migrate_v1(st)
    if st.get("state_version") != STATE_VERSION:
        raise StateError("unsupported state_version %r" % st.get("state_version"))
    return st


def migrate_v1(st):
    """Version 1 keyed steps and the range by number. Convert in memory; the next save writes version 2."""
    steps = {}
    for key, val in st.get("steps", {}).items():
        alias = LEGACY_NUMBERS.get(int(key)) if str(key).isdigit() else key
        if alias in STEPS:
            steps[alias] = val
    for alias in ORDER:  # a run created before a step existed does not run it
        steps.setdefault(alias, {"status": "skipped", "note": "run created before this step existed"})
    st["steps"] = steps
    first, last = st.get("range", [1, 13])
    st["range"] = [LEGACY_NUMBERS.get(first, ORDER[0]), LEGACY_NUMBERS.get(last, ORDER[-1])]
    st["state_version"] = STATE_VERSION


def save(run, st):
    st["updated"] = now()
    fd, tmp = tempfile.mkstemp(dir=run, prefix=".state-", suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(st, fh, indent=2)
        fh.write("\n")
    os.replace(tmp, path_of(run))  # atomic: a crash never leaves a half-written state


def new_run(plans_dir, ticket, title, source=None, first=None, last=None, skip=(), branch=None):
    first = resolve_step(first or ORDER[0])
    last = resolve_step(last or ORDER[-1])
    if ORDER.index(first) > ORDER.index(last):
        raise StateError("--from must not come after --to")
    key = ticket or "RUN-" + datetime.datetime.now().strftime("%Y%m%d-%H%M")
    folder = "%s-%s" % (re.sub(r"[^A-Za-z0-9#_-]", "", key).lstrip("#") or "RUN", slugify(title))
    run = os.path.join(plans_dir, folder)
    if os.path.exists(path_of(run)):
        raise StateError("a run already exists at %s: resume it instead" % run)
    os.makedirs(run, exist_ok=True)
    steps = {}
    for n in ORDER:
        skippable = STEPS[n][1]
        if ORDER.index(n) < ORDER.index(first) or ORDER.index(n) > ORDER.index(last) or n in skip:
            if n in skip and not skippable:
                raise StateError("step %s cannot be skipped" % n)
            steps[n] = {"status": "skipped", "note": "not in range" if n not in skip else "skipped by request"}
        else:
            steps[n] = {"status": "pending"}
    st = {"state_version": STATE_VERSION, "ticket": ticket, "title": title, "slug": slugify(title),
          "source": source or title, "created": now(), "updated": now(), "range": [first, last],
          "branch": branch, "size": None, "plan_revision": 1, "steps": steps, "gates": {},
          "commits": [], "verify_attempts": 0, "deploy_run_id": None, "pr_url": None, "stopped": False}
    save(run, st)
    return run, st


def set_step(st, n, status, note=None):
    n = resolve_step(n)
    if status not in STATUSES:
        raise StateError("bad status %r" % status)
    if status == "skipped" and not STEPS[n][1]:
        raise StateError("step %s cannot be skipped" % n)
    cur = st["steps"].setdefault(n, {"status": "skipped", "note": "run created before this step existed"})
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
    step = next(n for n, v in STEPS.items() if v[2] == gate)
    if st["steps"][step]["status"] not in ("done", "skipped"):
        raise StateError("gate %s comes after step %s, which is not finished" % (gate, step))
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
    for n in ORDER:
        step = st["steps"].get(n)
        if step is None:
            continue
        status = step["status"]
        if status == "failed":
            return {"action": "failed", "step": n, "position": position(n), "note": step.get("note")}
        if status in ("pending", "running"):
            return {"action": "step", "step": n, "position": position(n), "skill": STEPS[n][0],
                    "resumed": status == "running"}
        gate = STEPS[n][2]
        if gate and status == "done" and in_range(st, n):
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
            "steps": {n: st["steps"][n]["status"] for n in ORDER if n in st["steps"]},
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
    ap.add_argument("--from", dest="first", default=None)
    ap.add_argument("--to", dest="last", default=None)
    ap.add_argument("--skip", default="")
    ap.add_argument("--step")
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
                    for n in REPLAN_STEPS:  # plan, implement, verify, review run again
                        if st["steps"][n]["status"] != "skipped":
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
