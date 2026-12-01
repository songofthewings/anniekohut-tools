#!/usr/bin/env python3
"""Step 8 helpers (commit). Stdlib only. Prints JSON. Add --dry-run to any action to only print what would run.

  plan    --project DIR [--run RUN] [--exclude-run-docs]   files this work changed, and what was left out and why.
          With docs.local.plans_in_git (the default) the run folder's .md files are included; state and machine files never are.
  check   --message-file F [--key KEY] [--style ticket-prefix|conventional|plain] [--format short|full]   validate a commit message
  commit  --project DIR --run RUN --files A B ... --message-file F [--dry-run]
          stage exactly those files and commit; needs gate G3 = commit-for-me; records the SHA in state.json
  record  --project DIR --run RUN                          user committed themselves (G3 = user-commits):
                                                           record the commits made since the baseline
"""
import argparse
import fnmatch
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import review_scope  # noqa: E402
import shiplib  # noqa: E402
import state  # noqa: E402

SENSITIVE = [".env", ".env.*", "*.pem", "*.key", "*.p12", "*.pfx", "id_rsa*", "id_ed25519*", "credentials*",
             "*secret*", "*.keystore", "config.local.yaml"]


def sensitive(path):
    base = os.path.basename(path)
    return any(fnmatch.fnmatch(base.lower(), pat) for pat in SENSITIVE)


def plans_in_git(project):
    try:
        import cfg
        return ((cfg.load_config(project).get("docs") or {}).get("local") or {}).get("plans_in_git", True) is not False
    except Exception:
        return True


def plan(project, run=None, exclude_run_docs=False):
    scope = review_scope.scope(project, run)
    files, left_out = [], {"preexisting": scope["excluded_preexisting"], "run_docs": [], "sensitive": []}
    include_docs = plans_in_git(project) and not exclude_run_docs
    run_docs = []
    run_rel = None
    if run:
        run_rel = os.path.relpath(os.path.abspath(run), os.path.abspath(project)).rstrip("/") + "/"
    for f in scope["files"]:
        if run_rel and not run_rel.startswith("..") and f.startswith(run_rel):
            if include_docs and f.endswith(".md"):
                files.append(f)
                run_docs.append(f)
            else:
                left_out["run_docs"].append(f)
        elif sensitive(f):
            left_out["sensitive"].append(f)
        else:
            files.append(f)
    info = {}
    try:
        info = {"branch": review_scope.git(project, "rev-parse", "--abbrev-ref", "HEAD").strip()}
    except RuntimeError:
        pass
    base = None
    try:
        import cfg
        base = (cfg.load_config(project).get("vcs") or {}).get("base_branch")
    except Exception:
        pass
    return {"files": files, "run_docs_included": run_docs, "left_out": left_out, "branch": info.get("branch"), "base_branch": base,
            "on_base_branch": bool(base) and info.get("branch") == base, "empty": not files}


def check_message(text, key=None, style="plain", fmt="short"):
    problems = []
    lines = text.splitlines()
    subject = lines[0] if lines else ""
    if not subject.strip():
        problems.append("subject is empty")
    if len(subject) > 72:
        problems.append("subject is %d characters (max 72)" % len(subject))
    if subject.endswith("."):
        problems.append("subject ends with a period")
    if len(lines) > 1 and lines[1].strip():
        problems.append("line 2 must be blank (subject, blank line, body)")
    if fmt == "short":
        body = [l.strip() for l in lines[2:] if l.strip() and not re.match(r"^[A-Za-z][A-Za-z-]*: \S", l.strip())]
        if len(body) > 1:
            problems.append("short format: body must be one sentence on one line (%d lines)" % len(body))
        elif body and len(body[0]) > 100:
            problems.append("short format: body is %d characters (max 100)" % len(body[0]))
    if style == "ticket-prefix" and key and not subject.startswith(key):
        problems.append("subject must start with %s" % key)
    if style == "conventional" and not re.match(r"^(feat|fix|chore|docs|refactor|test|perf|build|ci|style)(\([^)]+\))?!?: \S", subject):
        problems.append("subject must look like type(scope): summary")
    if style != "ticket-prefix" and key and key not in text:
        problems.append("ticket %s is not mentioned (add a 'Refs: %s' footer)" % (key, key))
    if re.search(r"<[^>\n]*(summary|type|scope|key)[^>\n]*>|\{key\}|\{\{", text, re.I):
        problems.append("template placeholder left in the message")
    return problems


def do_commit(project, run, files, message_file, dry_run):
    shiplib.gate_ok(run, "G3", {"commit-for-me"})
    if not files:
        raise shiplib.ShipError("no files to commit")
    bad = [f for f in files if sensitive(f)]
    if bad:
        raise shiplib.ShipError("refusing to commit likely secrets: %s" % ", ".join(bad))
    steps = [shiplib.run_cmd(["git", "-C", project, "add", "--"] + files, dry_run),
             shiplib.run_cmd(["git", "-C", project, "commit", "-F", message_file], dry_run)]
    for s in steps:
        if s["rc"] != 0:
            return {"ok": False, "steps": steps, "error": (s["err"] or s["out"]).strip()}
    sha = None
    if not dry_run:
        sha = review_scope.git(project, "rev-parse", "HEAD").strip()
        st = state.load(run)
        st["commits"].append(sha)
        state.save(run, st)
    return {"ok": True, "dry_run": dry_run, "sha": sha, "steps": steps}


def record(project, run):
    shiplib.gate_ok(run, "G3", {"user-commits"})
    baseline = review_scope.load_json(os.path.join(run, "baseline.json")) or {}
    base = baseline.get("head")
    rng = "%s..HEAD" % base if base else "HEAD~1..HEAD"
    shas = review_scope.git(project, "rev-list", "--reverse", rng).split()
    st = state.load(run)
    new = [s for s in shas if s not in st["commits"]]
    st["commits"].extend(new)
    state.save(run, st)
    return {"recorded": new, "total": len(st["commits"])}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["plan", "check", "commit", "record"])
    ap.add_argument("--project", default=".")
    ap.add_argument("--run")
    ap.add_argument("--files", nargs="*", default=[])
    ap.add_argument("--message-file")
    ap.add_argument("--key")
    ap.add_argument("--style", default="plain", choices=["ticket-prefix", "conventional", "plain"])
    ap.add_argument("--format", default="short", choices=["short", "full"])
    ap.add_argument("--exclude-run-docs", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.command == "plan":
            out = plan(a.project, a.run, a.exclude_run_docs)
        elif a.command == "check":
            with open(a.message_file, encoding="utf-8") as fh:
                problems = check_message(fh.read(), a.key, a.style, a.format)
            out = {"ok": not problems, "problems": problems}
        elif a.command == "commit":
            if not a.message_file:
                raise shiplib.ShipError("--message-file is required")
            out = do_commit(a.project, a.run, a.files, a.message_file, a.dry_run)
        else:
            out = record(a.project, a.run)
    except (shiplib.ShipError, RuntimeError, OSError, state.StateError) as exc:
        shiplib.emit({"error": str(exc)})
        return 1
    shiplib.emit(out)
    return 0 if out.get("ok", True) else 1


if __name__ == "__main__":
    sys.exit(main())
