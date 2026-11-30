#!/usr/bin/env python3
"""Steps 9-10 helpers (deploy). Stdlib only. Prints JSON. --dry-run prints the commands without running them.

  plan    --project DIR [--env E]                 provider, workflow, environment, inputs, and the command that would run
  trigger --project DIR --run RUN --env E --ref BRANCH [--dry-run]   needs gate G4 = deploy
  locate  --project DIR --ref BRANCH --sha SHA [--workflow W] [--run RUN]
                                                                     find the workflow run for this branch and commit;
                                                                     with --run it saves the id as deploy_run_id in state.json
  watch   --run-id ID [--timeout-min N] [--interval SEC] [--repo R]  poll until the run finishes or times out
  report  --run-id ID [--job-pattern REGEX] [--repo R]               per-job result; auto-test jobs listed separately

Providers: github-actions (uses the gh CLI), custom (start_command and status_command from the config), none.
A failure or a timeout is reported as it is. Nothing here retries a deployment.
"""
import argparse
import json
import os
import re
import shlex
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cfg  # noqa: E402
import shiplib  # noqa: E402
import state  # noqa: E402


def deploy_cfg(project):
    return cfg.load_config(project).get("deploy") or {}


def render(value, env, ref):
    return str(value).replace("{env}", env).replace("{branch}", ref or "")


def plan(project, env=None, ref=None):
    d = deploy_cfg(project)
    provider = d.get("provider", "none")
    out = {"provider": provider, "available": provider != "none"}
    if provider == "none":
        return out
    env = env or d.get("default_env")
    if d.get("envs") and env not in d["envs"]:
        raise shiplib.ShipError("environment %r is not one of %s" % (env, ", ".join(d["envs"])))
    out.update({"env": env, "envs": d.get("envs", []), "watch_timeout_min": (d.get("watch") or {}).get("timeout_min", 30),
                "auto_tests": d.get("auto_tests") or {}})
    if provider == "github-actions":
        inputs = {k: render(v, env, ref) for k, v in (d.get("inputs") or {}).items()}
        out.update({"workflow": d.get("workflow"), "inputs": inputs,
                    "command": trigger_argv(d.get("workflow"), ref or "<branch>", inputs)})
    else:
        out["command"] = render(d.get("start_command") or "", env, ref)
    return out


def trigger_argv(workflow, ref, inputs):
    argv = ["gh", "workflow", "run", workflow, "--ref", ref]
    for k, v in inputs.items():
        argv += ["-f", "%s=%s" % (k, v)]
    return argv


def trigger(project, run, env, ref, dry_run):
    shiplib.gate_ok(run, "G4", {"deploy"})
    p = plan(project, env, ref)
    if not p["available"]:
        raise shiplib.ShipError("no deploy provider configured")
    if p["provider"] == "github-actions":
        res = shiplib.run_cmd(p["command"], dry_run, cwd=project)
    else:
        if not p["command"]:
            raise shiplib.ShipError("deploy.start_command is not set")
        res = shiplib.run_cmd(p["command"], dry_run, cwd=project, shell=True)
    return {"ok": res["rc"] == 0, "provider": p["provider"], "env": p["env"], "result": res}


def gh_json(args, repo=None):
    argv = ["gh"] + args + (["--repo", repo] if repo else [])
    res = shiplib.run_cmd(argv)
    if res["rc"] != 0:
        raise shiplib.ShipError("%s failed: %s" % (res["cmd"], (res["err"] or res["out"]).strip()))
    try:
        return json.loads(res["out"] or "null")
    except ValueError:
        raise shiplib.ShipError("unreadable output from %s" % res["cmd"])


def locate(project, ref, sha, workflow=None, repo=None):
    workflow = workflow or deploy_cfg(project).get("workflow")
    args = ["run", "list", "--branch", ref, "--limit", "20", "--json", "databaseId,headSha,status,conclusion,createdAt,event,url"]
    if workflow:
        args += ["--workflow", workflow]
    runs = gh_json(args, repo) or []
    exact = [r for r in runs if sha and r.get("headSha", "").startswith(sha[:7])]
    pick = sorted(exact or [], key=lambda r: r.get("createdAt", ""), reverse=True)
    return {"found": bool(pick), "run": pick[0] if pick else None, "candidates": len(runs),
            "note": None if pick else "no run for %s at %s yet (the workflow may not have started)" % (ref, (sha or "")[:7])}


def watch(run_id, timeout_min=30, interval=15, repo=None, sleep=time.sleep, clock=time.monotonic):
    deadline = clock() + timeout_min * 60
    while True:
        data = gh_json(["run", "view", str(run_id), "--json", "status,conclusion,jobs,url"], repo)
        if data.get("status") == "completed":
            return {"finished": True, "timed_out": False, "conclusion": data.get("conclusion"), "url": data.get("url")}
        if clock() >= deadline:
            return {"finished": False, "timed_out": True, "conclusion": None, "status": data.get("status"), "url": data.get("url")}
        sleep(interval)


def report(run_id, job_pattern=None, repo=None):
    data = gh_json(["run", "view", str(run_id), "--json", "status,conclusion,jobs,url"], repo)
    pat = re.compile(job_pattern) if job_pattern else None
    jobs = [{"name": j.get("name"), "status": j.get("status"), "conclusion": j.get("conclusion")} for j in data.get("jobs", [])]
    auto = [j for j in jobs if pat and pat.search(j["name"] or "")]
    deploy = [j for j in jobs if j not in auto]
    failed = [j["name"] for j in jobs if j["conclusion"] not in ("success", "skipped", None)]
    return {"status": data.get("status"), "conclusion": data.get("conclusion"), "url": data.get("url"),
            "jobs": deploy, "auto_test_jobs": auto, "failed_jobs": failed}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["plan", "trigger", "locate", "watch", "report"])
    ap.add_argument("--project", default=".")
    ap.add_argument("--run")
    ap.add_argument("--env")
    ap.add_argument("--ref")
    ap.add_argument("--sha")
    ap.add_argument("--workflow")
    ap.add_argument("--run-id")
    ap.add_argument("--repo")
    ap.add_argument("--job-pattern")
    ap.add_argument("--timeout-min", type=int, default=30)
    ap.add_argument("--interval", type=int, default=15)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.command == "plan":
            out = plan(a.project, a.env, a.ref)
        elif a.command == "trigger":
            out = trigger(a.project, a.run, a.env or deploy_cfg(a.project).get("default_env"), a.ref, a.dry_run)
        elif a.command == "locate":
            out = locate(a.project, a.ref, a.sha, a.workflow, a.repo)
            if a.run and out["found"]:
                st = state.load(a.run)
                st["deploy_run_id"] = str(out["run"]["databaseId"])
                state.save(a.run, st)
                out["saved_to_state"] = True
        elif a.command == "watch":
            out = watch(a.run_id, a.timeout_min, a.interval, a.repo)
        else:
            out = report(a.run_id, a.job_pattern, a.repo)
    except (shiplib.ShipError, OSError, FileNotFoundError, state.StateError) as exc:
        shiplib.emit({"error": str(exc)})
        return 1
    shiplib.emit(out)
    return 0 if out.get("ok", True) else 1


if __name__ == "__main__":
    sys.exit(main())
