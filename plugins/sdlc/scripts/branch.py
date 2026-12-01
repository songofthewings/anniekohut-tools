#!/usr/bin/env python3
"""Branch helpers for the branch step (before any code change). Stdlib only. Prints JSON.

  info   --project DIR                       current branch, HEAD sha, dirty files
  name   --pattern P --type T --key K --title TITLE   render a branch name from the pattern
  snapshot --project DIR --run RUN           save HEAD and the pre-existing uncommitted files to <run>/baseline.json,
                                             so the commit step can leave unrelated changes out
Placeholders in the pattern: {type} {key} {slug}. Keys like '#12' become '12'.
"""
import argparse
import json
import os
import re
import subprocess
import sys

TYPES = ("feat", "fix", "chore", "docs", "refactor", "test")


def git(project, *args):
    r = subprocess.run(["git", "-C", project] + list(args), capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "git %s failed" % " ".join(args))
    return r.stdout


def info(project):
    porcelain = [l for l in git(project, "status", "--porcelain").splitlines() if l.strip()]
    try:
        sha = git(project, "rev-parse", "HEAD").strip()
    except RuntimeError:
        sha = None  # repository without commits
    return {"branch": git(project, "rev-parse", "--abbrev-ref", "HEAD").strip() if sha else None,
            "head": sha, "dirty": porcelain, "clean": not porcelain}


def slug(text, limit=40):
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:limit].rstrip("-") or "change"


def render(pattern, type_, key, title):
    if type_ not in TYPES:
        raise ValueError("type must be one of %s" % ", ".join(TYPES))
    if "{key}" not in pattern:
        raise ValueError("branch pattern must contain {key}")
    k = re.sub(r"[^A-Za-z0-9_-]", "", key.lstrip("#"))
    name = pattern.replace("{type}", type_).replace("{key}", k).replace("{slug}", slug(title))
    name = re.sub(r"-{2,}", "-", name).strip("-/")
    name = re.sub(r"-/", "/", name).replace("/-", "/").rstrip("-")
    if re.search(r"[\s~^:?*\[\\]|\.\.|//|\.lock$", name):
        raise ValueError("rendered branch name is not valid: %s" % name)
    return name


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["info", "name", "snapshot"])
    ap.add_argument("--project", default=".")
    ap.add_argument("--run")
    ap.add_argument("--pattern", default="{type}/{key}-{slug}")
    ap.add_argument("--type", dest="type_", default="feat")
    ap.add_argument("--key")
    ap.add_argument("--title", default="")
    a = ap.parse_args(argv)
    try:
        if a.command == "info":
            out = info(a.project)
        elif a.command == "name":
            if not a.key:
                raise ValueError("--key is required")
            out = {"name": render(a.pattern, a.type_, a.key, a.title)}
        else:
            if not a.run:
                raise ValueError("--run is required")
            out = info(a.project)
            with open(os.path.join(a.run, "baseline.json"), "w", encoding="utf-8") as fh:
                json.dump({"head": out["head"], "branch": out["branch"], "preexisting_changes": out["dirty"]}, fh, indent=2)
                fh.write("\n")
    except (RuntimeError, ValueError, OSError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 1
    json.dump(out, sys.stdout, indent=2)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
