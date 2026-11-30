#!/usr/bin/env python3
"""Backend for `/sdlc:doctor`: preflight tools plus config validation.

Usage: python3 -I doctor.py [--project DIR] [--json] [--skip-tools]
Exit code: 0 = ok or warnings only, 1 = at least one error.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sdlclib  # noqa: E402


def run(cmd):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        return r.returncode, (r.stdout + r.stderr).strip()
    except (OSError, subprocess.SubprocessError) as exc:
        return 127, str(exc)


def preflight():
    """Check required and optional tools. Each result: {level, where, message, fix?}."""
    out = []

    def add(level, where, msg, fix=None):
        item = {"level": level, "where": where, "message": msg}
        if fix:
            item["fix"] = fix
        out.append(item)

    if sys.version_info < (3, 8):
        add("error", "python3", "Python 3.8+ required, found %d.%d" % sys.version_info[:2])
    else:
        add("ok", "python3", "Python %d.%d.%d" % sys.version_info[:3])
    if shutil.which("git"):
        add("ok", "git", run(["git", "--version"])[1])
    else:
        add("error", "git", "git not found", "brew install git")
    if shutil.which("gh"):
        code, text = run(["gh", "auth", "status"])
        if code == 0:
            add("ok", "gh", "installed and authenticated")
        else:
            add("warn", "gh", "installed but not authenticated (needed for deploy and PR steps)", "gh auth login")
    else:
        add("warn", "gh", "gh not found (needed for deploy and PR steps)", "brew install gh")
    if shutil.which("jq"):
        add("ok", "jq", "installed")
    else:
        add("warn", "jq", "jq not found (used by hook scripts in later phases)", "brew install jq")
    return out


def check_project(project):
    path = os.path.join(project, ".sdlc", "config.yaml")
    if not os.path.isfile(path):
        return [{"level": "error", "where": ".sdlc/config.yaml", "message": "not found: run /sdlc:init"}]
    try:
        config = sdlclib.load_file(path)
    except (sdlclib.YamlError, OSError) as exc:
        return [{"level": "error", "where": ".sdlc/config.yaml", "message": "cannot parse: %s" % exc}]
    findings = sdlclib.check_config(config, project)
    local = os.path.join(project, ".sdlc", "config.local.yaml")
    if os.path.isfile(local):
        try:
            sdlclib.load_file(local)
        except (sdlclib.YamlError, OSError) as exc:
            findings.append({"level": "error", "where": ".sdlc/config.local.yaml", "message": "cannot parse: %s" % exc})
        gi = os.path.join(project, ".gitignore")
        text = open(gi, encoding="utf-8").read() if os.path.isfile(gi) else ""
        if ".sdlc/config.local.yaml" not in text and ".sdlc/" not in text:
            findings.append({"level": "warn", "where": ".gitignore",
                             "message": "config.local.yaml is not git-ignored"})
    if not any(f["level"] == "error" for f in findings):
        findings.append({"level": "ok", "where": ".sdlc/config.yaml", "message": "valid"})
    return findings


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--project", default=".")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--skip-tools", action="store_true")
    args = ap.parse_args(argv)
    project = os.path.abspath(args.project)
    results = ([] if args.skip_tools else preflight())
    host = "claude"
    try:
        host = sdlclib.load_file(os.path.join(project, ".sdlc", "config.yaml")).get("host", "claude")
    except (sdlclib.YamlError, OSError, AttributeError):
        pass
    if host in ("codex", "both") and not args.skip_tools:
        if shutil.which("codex"):
            results.append({"level": "ok", "where": "codex", "message": run(["codex", "--version"])[1]
                            + " (Codex support is experimental)"})
        else:
            results.append({"level": "warn", "where": "codex", "message": "host is %s but codex is not installed" % host,
                            "fix": "npm install -g @openai/codex"})
    results += check_project(project)
    errors = sum(1 for r in results if r["level"] == "error")
    if args.json:
        json.dump({"ok": errors == 0, "results": results}, sys.stdout, indent=2)
        print()
    else:
        mark = {"ok": "ok   ", "warn": "WARN ", "error": "ERROR"}
        for r in results:
            line = "%s %-28s %s" % (mark[r["level"]], r["where"], r["message"])
            if r.get("fix"):
                line += "  (fix: %s)" % r["fix"]
            print(line)
        print("\n%d error(s), %d warning(s)" % (errors, sum(1 for r in results if r["level"] == "warn")))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
