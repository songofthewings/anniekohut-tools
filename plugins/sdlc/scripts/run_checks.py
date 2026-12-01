#!/usr/bin/env python3
"""Run the configured build, test and lint commands for the verify step. Stdlib only.

Usage: python3 -I run_checks.py --project DIR [--run RUN_DIR --attempt N] [--only build,test,lint] [--timeout SEC]

Prints JSON: {ok, attempt, checks: [{name, command, status, kind, exit_code, seconds, failures, tail}]}.
  status: pass | fail | skipped
  kind (when status is fail): failure | timeout | environment
        'environment' means the command could not run (not found, not executable): fixing code will not help.
Order: build, then test (skipped if build failed), then lint. Lint is advisory: its failure is reported
but does not make `ok` false. With --run, the attempt is appended to <run>/verify.md.
Exit codes: 0 all required checks pass, 1 a required check failed, 2 usage or config error.
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cfg as cfgmod  # noqa: E402

REQUIRED = ("build", "test")
ORDER = ("build", "test", "lint")
MAVEN_NOISE = ("-> [Help", "For more information", "To see the full stack trace", "Re-run Maven",
               "[ERROR] Failed to execute goal", "[ERROR] After correcting", "[ERROR] Please refer")


def apply_local_tools(command, tools):
    """Replace the leading executable with a machine-specific path from config.local.yaml `tools`."""
    if not tools or not command.strip():
        return command
    first, _, rest = command.strip().partition(" ")
    base = os.path.basename(first)
    path = tools.get(base) or tools.get(first)
    return ("%s %s" % (path, rest)).strip() if path else command


def extract_failures(tool, text, limit=25):
    lines = [l.rstrip() for l in text.splitlines()]
    out = []
    if tool == "maven":
        for l in lines:
            if re.search(r"Tests run:.*(Failures|Errors): [1-9]", l) or (
                    l.startswith("[ERROR]") and not any(n in l for n in MAVEN_NOISE) and l.strip() != "[ERROR]"):
                out.append(l)
    elif tool == "python":
        out = [l for l in lines if re.match(r"^(FAILED|ERROR) ", l) or re.match(r"^E {2,}", l)
               or re.match(r"^\S+\.py:\d+: ", l)]
    if not out:
        out = [l for l in lines if l.strip()][-15:]
    return out[:limit]


def run_one(name, command, cwd, timeout, tool):
    started = time.time()
    try:
        r = subprocess.run(command, shell=True, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        text = (r.stdout or "") + (r.stderr or "")
        code, kind = r.returncode, None
        if code != 0:
            kind = "environment" if code in (126, 127) else "failure"
    except subprocess.TimeoutExpired as exc:
        raw = (exc.stdout or b"") + (exc.stderr or b"")
        text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw
        code, kind = None, "timeout"
    res = {"name": name, "command": command, "status": "pass" if kind is None else "fail", "kind": kind,
           "exit_code": code, "seconds": round(time.time() - started, 1)}
    if kind:
        res["failures"] = extract_failures(tool, text)
        res["tail"] = [l for l in text.splitlines() if l.strip()][-40:]
    return res


def render_markdown(attempt, result):
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = ["## Attempt %d (%s): %s" % (attempt, stamp, "PASS" if result["ok"] else "FAIL"), "",
             "| Check | Result | Time | Command |", "|---|---|---|---|"]
    for c in result["checks"]:
        label = c["status"] if c["status"] != "fail" else "fail (%s)" % c["kind"]
        lines.append("| %s | %s | %ss | `%s` |" % (c["name"], label, c.get("seconds", "-"), c.get("command") or "-"))
    for c in result["checks"]:
        if c["status"] == "fail":
            lines += ["", "### %s: %s" % (c["name"], "advisory" if c["name"] not in REQUIRED else "failure"), "", "```text"]
            lines += c["failures"] + ["```"]
    return "\n".join(lines) + "\n\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", default=".")
    ap.add_argument("--run")
    ap.add_argument("--attempt", type=int, default=1)
    ap.add_argument("--only")
    ap.add_argument("--timeout", type=int, default=600)
    a = ap.parse_args(argv)
    project = os.path.abspath(a.project)
    try:
        config = cfgmod.load_config(project)
    except (OSError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 2
    build = config.get("build") or {}
    cmds = build.get("commands") or {}
    tools = config.get("tools") or {}
    wanted = [n for n in ORDER if not a.only or n in a.only.split(",")]
    for n in REQUIRED:
        if n in wanted and not cmds.get(n):
            print(json.dumps({"error": "no '%s' command configured in build.commands" % n}))
            return 2

    checks, build_failed = [], False
    for name in wanted:
        command = cmds.get(name)
        if not command:
            checks.append({"name": name, "status": "skipped", "command": None, "reason": "no command configured"})
        elif name == "test" and build_failed:
            checks.append({"name": name, "status": "skipped", "command": command, "reason": "build failed"})
        else:
            res = run_one(name, apply_local_tools(command, tools), project, a.timeout, build.get("tool"))
            checks.append(res)
            build_failed = build_failed or (name == "build" and res["status"] == "fail")
    ok = all(c["status"] != "fail" for c in checks if c["name"] in REQUIRED)
    result = {"ok": ok, "attempt": a.attempt, "checks": checks}
    if a.run:
        with open(os.path.join(a.run, "verify.md"), "a", encoding="utf-8") as fh:
            if fh.tell() == 0:
                fh.write("# Verification\n\n")
            fh.write(render_markdown(a.attempt, result))
    json.dump(result, sys.stdout, indent=2)
    print()
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
