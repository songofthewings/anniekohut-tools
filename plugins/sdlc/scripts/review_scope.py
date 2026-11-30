#!/usr/bin/env python3
"""Scope helpers for step 7 (review). Stdlib only. Prints JSON.

  scope      --project DIR [--run RUN] [--base REF]   files changed by this work, languages, diff stat.
                                                      Writes <run>/review.diff when --run is given.
  styleguide --project DIR --languages java,python    resolve the style guide source per language.

The base is, in order: --base, the run's baseline.json head, the merge-base with vcs.base_branch,
HEAD. Files that were already uncommitted before the run (baseline.json) are left out.
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cfg as cfgmod  # noqa: E402

LANG_BY_EXT = {".java": "java", ".py": "python", ".php": "php"}
PLUGIN_ROOT = os.path.dirname(HERE)


def git(project, *args, ok=(0,)):
    r = subprocess.run(["git", "-C", project] + list(args), capture_output=True, text=True)
    if r.returncode not in ok:
        raise RuntimeError(r.stderr.strip() or "git %s failed" % " ".join(args))
    return r.stdout


def load_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def base_branch(project):
    try:
        conf = cfgmod.load_config(project)
        return (conf.get("vcs") or {}).get("base_branch")
    except Exception:  # config is optional for a standalone review
        return None


def resolve_base(project, run, explicit):
    if explicit:
        return explicit, "argument"
    baseline = load_json(os.path.join(run, "baseline.json")) if run else None
    if baseline and baseline.get("head"):
        return baseline["head"], "baseline"
    bb = base_branch(project)
    if bb:
        r = subprocess.run(["git", "-C", project, "merge-base", "HEAD", bb], capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip(), "merge-base with " + bb
    return "HEAD", "HEAD (working tree only)"


def porcelain_path(line):
    p = line[3:]
    return p.split(" -> ")[-1].strip('"')


def changed_files(project, base, skip):
    names = set(git(project, "diff", "--name-only", base).split("\n"))
    for line in git(project, "status", "--porcelain", "--untracked-files=all").splitlines():
        if line.strip():
            names.add(porcelain_path(line))
    return sorted(n for n in names if n and n not in skip)


def scope(project, run=None, base=None):
    base_ref, base_from = resolve_base(project, run, base)
    baseline = load_json(os.path.join(run, "baseline.json")) if run else None
    skip = {porcelain_path(l) for l in (baseline or {}).get("preexisting_changes", [])}
    files = changed_files(project, base_ref, skip)
    langs = {}
    for f in files:
        lang = LANG_BY_EXT.get(os.path.splitext(f)[1].lower())
        if lang:
            langs.setdefault(lang, []).append(f)
    tracked = set(git(project, "ls-files").splitlines())
    patch = []
    if files:
        patch.append(git(project, "diff", base_ref, "--", *[f for f in files if f in tracked]) if any(f in tracked for f in files) else "")
        for f in files:
            if f not in tracked and os.path.isfile(os.path.join(project, f)):
                patch.append(git(project, "diff", "--no-index", "--", "/dev/null", f, ok=(0, 1)))
    diff_path = None
    if run:
        diff_path = os.path.join(run, "review.diff")
        with open(diff_path, "w", encoding="utf-8") as fh:
            fh.write("".join(patch))
    return {"base": base_ref, "base_from": base_from, "files": files, "languages": langs,
            "other_files": [f for f in files if os.path.splitext(f)[1].lower() not in LANG_BY_EXT],
            "excluded_preexisting": sorted(skip), "diff_file": diff_path,
            "empty": not files}


def styleguide(project, languages):
    try:
        conf = cfgmod.load_config(project)
    except Exception:
        conf = {}
    chosen = ((conf.get("review") or {}).get("styleguides")) or {}
    out = {}
    for lang in languages:
        spec = chosen.get(lang, "bundled")
        if spec == "bundled":
            path = os.path.join(PLUGIN_ROOT, "styleguides", lang + ".md")
            out[lang] = {"source": "bundled", "path": path, "exists": os.path.isfile(path)}
        elif spec.startswith("project:"):
            path = os.path.join(project, spec[len("project:"):])
            out[lang] = {"source": "project", "path": path, "exists": os.path.isfile(path)}
        else:
            out[lang] = {"source": "external", "name": spec[len("external:"):], "path": None, "exists": False}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["scope", "styleguide"])
    ap.add_argument("--project", default=".")
    ap.add_argument("--run")
    ap.add_argument("--base")
    ap.add_argument("--languages", default="")
    a = ap.parse_args(argv)
    try:
        if a.command == "scope":
            out = scope(a.project, a.run, a.base)
        else:
            out = styleguide(a.project, [l for l in a.languages.split(",") if l])
    except (RuntimeError, OSError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 1
    json.dump(out, sys.stdout, indent=2)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
