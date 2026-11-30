#!/usr/bin/env python3
"""Step 11 helpers (pull request). Stdlib only. Prints JSON. --dry-run prints the commands without running them.

  existing --project DIR --branch B                                 is there an open PR from B? Prints the PR, how many local
                                                                    commits are not on origin/B, and the G5 options that make sense
  push    --project DIR --run RUN --branch B [--dry-run]            git push -u origin B; needs G5 = create-pr, update-pr or
                                                                    new-branch-pr, or G4 = deploy
  create  --project DIR --run RUN --title T --body-file F --base B --head H [--draft] [--dry-run]
                                                                    gh pr create; needs G5 = create-pr or new-branch-pr; saves pr_url
  update  --project DIR --run RUN --pr N --title T --body-file F --previous-file P [--dry-run]
                                                                    saves the current title and body to P, then gh pr edit;
                                                                    needs G5 = update-pr
  comment --project DIR --run RUN --file review-pr-comment.md [--pr URL|N] [--dry-run]
                                                                    post the AI review comment; refuses if the file does
                                                                    not carry the AI label; needs G5 = create-pr, update-pr
                                                                    or new-branch-pr
  check   --title T [--key KEY]                                     validate a PR title against the ticket key
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import shiplib  # noqa: E402
import state  # noqa: E402

AI_MARK = "AI review comment"
G5_ANY = {"create-pr", "update-pr", "new-branch-pr"}


def existing(project, branch):
    res = shiplib.run_cmd(["gh", "pr", "list", "--head", branch, "--state", "open", "--json",
                           "number,url,title,body,baseRefName,headRefName,isDraft"], cwd=project)
    if res["rc"] != 0:
        raise shiplib.ShipError("gh pr list failed: %s" % (res["err"] or res["out"]).strip())
    prs = json.loads(res["out"] or "[]")
    count = shiplib.run_cmd(["git", "-C", project, "rev-list", "--count", "origin/%s..HEAD" % branch])
    unpushed = int(count["out"].strip()) if count["rc"] == 0 and count["out"].strip().isdigit() else None
    if not prs:
        return {"found": False, "pr": None, "unpushed": unpushed, "options": ["create-pr", "no", "stop"]}
    options = ["update-pr"]
    if unpushed:  # a new branch can only carry commits that are not on the PR branch yet
        options.append("new-branch-pr")
    options.append("stop")
    return {"found": True, "pr": prs[0], "unpushed": unpushed, "options": options,
            "new_branch_possible": bool(unpushed),
            "note": None if unpushed else "all local commits are already on origin/%s, so a stacked PR on a new branch would be empty" % branch}


def check_title(title, key=None):
    problems = []
    if not title.strip():
        problems.append("title is empty")
    if len(title) > 100:
        problems.append("title is %d characters (max 100)" % len(title))
    if key and key not in title:
        problems.append("title should contain %s" % key)
    return problems


def push(project, run, branch, dry_run):
    try:
        shiplib.gate_ok(run, "G5", G5_ANY)
    except shiplib.ShipError:
        shiplib.gate_ok(run, "G4", {"deploy"})  # a deploy needs the branch on the remote first
    return shiplib.run_cmd(["git", "-C", project, "push", "-u", "origin", branch], dry_run)


def create(project, run, title, body_file, base, head, draft, dry_run):
    shiplib.gate_ok(run, "G5", {"create-pr", "new-branch-pr"})
    argv = ["gh", "pr", "create", "--title", title, "--body-file", body_file, "--base", base, "--head", head]
    if draft:
        argv.append("--draft")
    res = shiplib.run_cmd(argv, dry_run, cwd=project)
    url = None
    if res["rc"] == 0 and not dry_run:
        m = re.search(r"https?://\S+/pull/\d+", res["out"])
        url = m.group(0) if m else None
        if url:
            st = state.load(run)
            st["pr_url"] = url
            state.save(run, st)
    return {"ok": res["rc"] == 0, "url": url, "result": res}


def update(project, run, pr, title, body_file, previous_file, dry_run):
    shiplib.gate_ok(run, "G5", {"update-pr"})
    if dry_run:
        return {"ok": True, "dry_run": True, "pr": pr, "result": shiplib.run_cmd(
            ["gh", "pr", "edit", str(pr), "--title", title, "--body-file", body_file], True, cwd=project)}
    view = shiplib.run_cmd(["gh", "pr", "view", str(pr), "--json", "title,body"], cwd=project)
    if view["rc"] != 0:
        raise shiplib.ShipError("cannot read PR %s first: %s" % (pr, (view["err"] or view["out"]).strip()))
    old = json.loads(view["out"])
    with open(previous_file, "w", encoding="utf-8") as fh:
        fh.write("%s\n\n%s\n" % (old.get("title", ""), old.get("body", "")))
    res = shiplib.run_cmd(["gh", "pr", "edit", str(pr), "--title", title, "--body-file", body_file], cwd=project)
    return {"ok": res["rc"] == 0, "pr": pr, "previous_saved": previous_file, "result": res}


def comment(project, run, path, pr, dry_run):
    shiplib.gate_ok(run, "G5", G5_ANY)
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    if AI_MARK not in text.split("\n", 1)[0]:
        raise shiplib.ShipError("%s does not start with the '%s' label; regenerate it with review_report.py pr-comment" % (path, AI_MARK))
    if not pr:
        pr = state.load(run).get("pr_url")
    if not pr:
        raise shiplib.ShipError("no PR given and none recorded in state.json")
    res = shiplib.run_cmd(["gh", "pr", "comment", str(pr), "--body-file", path], dry_run, cwd=project)
    return {"ok": res["rc"] == 0, "pr": pr, "result": res}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["existing", "push", "create", "update", "comment", "check"])
    ap.add_argument("--project", default=".")
    ap.add_argument("--run")
    ap.add_argument("--branch")
    ap.add_argument("--title", default="")
    ap.add_argument("--body-file")
    ap.add_argument("--base")
    ap.add_argument("--head")
    ap.add_argument("--file")
    ap.add_argument("--previous-file")
    ap.add_argument("--pr")
    ap.add_argument("--key")
    ap.add_argument("--draft", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.command == "check":
            problems = check_title(a.title, a.key)
            out = {"ok": not problems, "problems": problems}
        elif a.command == "existing":
            if not a.branch:
                raise shiplib.ShipError("--branch is required")
            out = existing(a.project, a.branch)
        elif a.command == "update":
            for need in ("pr", "title", "body_file", "previous_file"):
                if not getattr(a, need):
                    raise shiplib.ShipError("--%s is required" % need.replace("_", "-"))
            out = update(a.project, a.run, a.pr, a.title, a.body_file, a.previous_file, a.dry_run)
        elif a.command == "push":
            res = push(a.project, a.run, a.branch, a.dry_run)
            out = {"ok": res["rc"] == 0, "result": res}
        elif a.command == "create":
            for need in ("title", "body_file", "base", "head"):
                if not getattr(a, need):
                    raise shiplib.ShipError("--%s is required" % need.replace("_", "-"))
            out = create(a.project, a.run, a.title, a.body_file, a.base, a.head, a.draft, a.dry_run)
        else:
            if not a.file:
                raise shiplib.ShipError("--file is required")
            out = comment(a.project, a.run, a.file, a.pr, a.dry_run)
    except (shiplib.ShipError, OSError, state.StateError) as exc:
        shiplib.emit({"error": str(exc)})
        return 1
    shiplib.emit(out)
    return 0 if out.get("ok", True) else 1


if __name__ == "__main__":
    sys.exit(main())
