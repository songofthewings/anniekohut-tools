#!/usr/bin/env python3
"""Detect project facts for `/sdlc:init`. Prints JSON. Read-only.

Usage: python3 -I detect.py [--project DIR]
       python3 -I detect.py --check-tool PATH    validate a Maven executable or home directory
"""
import argparse
import collections
import json
import os
import glob
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

KEY_RE = re.compile(r"\b([A-Z][A-Z0-9]{1,9})-\d+\b")
CONVENTIONAL_RE = re.compile(r"^(feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)(\([^)]*\))?!?: ")
IGNORED_PREFIXES = {"UTF", "ISO", "SHA", "HTTP", "CVE", "RFC", "PEP", "JDK"}


def git(project, *args):
    try:
        out = subprocess.run(["git", "-C", project] + list(args), capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def detect_build(project):
    exists = lambda n: os.path.exists(os.path.join(project, n))
    found = []
    if exists("pom.xml"):
        wrapper = exists("mvnw")
        wrapper_ok = wrapper and os.access(os.path.join(project, "mvnw"), os.X_OK)
        on_path = bool(shutil.which("mvn"))
        entry = {"tool": "maven", "language": "java", "marker": "pom.xml",
                 "runner": "./mvnw" if wrapper else "mvn", "wrapper": wrapper,
                 "executable": "mvn", "available": bool(wrapper_ok or on_path), "on_path": on_path}
        if not entry["available"]:
            entry["candidates"] = maven_candidates()
        found.append(entry)
    for marker in ("pyproject.toml", "setup.py", "setup.cfg", "requirements.txt"):
        if exists(marker):
            text = read(os.path.join(project, marker))
            found.append({"tool": "python", "language": "python", "marker": marker,
                          "has_pytest": "pytest" in text or exists("pytest.ini") or exists("tests"),
                          "has_ruff": "ruff" in text or exists("ruff.toml")})
            break
    if exists("composer.json"):
        found.append({"tool": "custom", "language": "php", "marker": "composer.json"})
    if exists("build.gradle") or exists("build.gradle.kts"):
        found.append({"tool": "custom", "language": "java", "marker": "build.gradle"})
    return found


def maven_candidates():
    """Likely locations of a Maven executable that is not on PATH. Existing, executable files only."""
    home = os.path.expanduser("~")
    patterns = []
    for var in ("MAVEN_HOME", "M2_HOME"):
        if os.environ.get(var):
            patterns.append(os.path.join(os.environ[var], "bin", "mvn"))
    patterns += [
        "/opt/homebrew/bin/mvn", "/usr/local/bin/mvn", "/usr/share/maven/bin/mvn", "/opt/maven*/bin/mvn",
        "/usr/local/apache-maven*/bin/mvn", "/opt/apache-maven*/bin/mvn",
        os.path.join(home, ".sdkman/candidates/maven/current/bin/mvn"),
        os.path.join(home, ".m2/wrapper/dists/*/*/*/bin/mvn"),
        os.path.join(home, "apache-maven*/bin/mvn"), os.path.join(home, "tools/*maven*/bin/mvn"),
        # IntelliJ IDEA bundled Maven
        "/Applications/IntelliJ IDEA*.app/Contents/plugins/maven/lib/maven3/bin/mvn",
        os.path.join(home, "Applications/*/IntelliJ IDEA*.app/Contents/plugins/maven/lib/maven3/bin/mvn"),
        os.path.join(home, "Applications/IntelliJ IDEA*.app/Contents/plugins/maven/lib/maven3/bin/mvn"),
    ]
    found = []
    for pat in patterns:
        for path in sorted(glob.glob(pat)):
            if os.path.isfile(path) and os.access(path, os.X_OK) and path not in found:
                found.append(path)
    return found[:6]


def check_tool(path, timeout=30):
    """Run `<path> --version`. Returns {ok, path, version|error}. A bad JAVA_HOME shows up here."""
    path = os.path.expanduser(path.strip())
    if os.path.isdir(path):  # user gave the Maven home or its bin directory
        for cand in (os.path.join(path, "bin", "mvn"), os.path.join(path, "mvn")):
            if os.path.isfile(cand):
                path = cand
                break
    if not os.path.isfile(path):
        return {"ok": False, "path": path, "error": "no such file"}
    if not os.access(path, os.X_OK):
        return {"ok": False, "path": path, "error": "not executable"}
    try:
        r = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return {"ok": False, "path": path, "error": str(exc)}
    text = (r.stdout + r.stderr).strip()
    if r.returncode != 0:
        return {"ok": False, "path": path, "error": text.splitlines()[-1] if text else "exit %d" % r.returncode,
                "hint": "check JAVA_HOME" if "JAVA_HOME" in text else None}
    return {"ok": True, "path": path, "version": text.splitlines()[0] if text else ""}


def detect_project_name(project, builds):
    for b in builds:
        text = read(os.path.join(project, b["marker"]))
        if b["marker"] == "pom.xml":
            # first artifactId that is not inside <parent>
            text = re.sub(r"<parent>.*?</parent>", "", text, flags=re.S)
            m = re.search(r"<artifactId>([^<]+)</artifactId>", text)
            if m:
                return m.group(1).strip()
        if b["marker"] == "pyproject.toml":
            m = re.search(r'^name\s*=\s*"([^"]+)"', text, flags=re.M)
            if m:
                return m.group(1)
        if b["marker"] == "composer.json":
            try:
                return json.loads(text).get("name", "").split("/")[-1] or None
            except ValueError:
                pass
    return os.path.basename(os.path.abspath(project))


def detect_git(project):
    info = {"is_repo": git(project, "rev-parse", "--is-inside-work-tree") == "true"}
    if not info["is_repo"]:
        return info
    head = git(project, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    current = git(project, "rev-parse", "--abbrev-ref", "HEAD")
    info["base_branch"] = head.split("/", 1)[1] if head and "/" in head else None
    if not info["base_branch"]:
        branches = (git(project, "branch", "--format=%(refname:short)") or "").split()
        info["base_branch"] = next((b for b in ("main", "master", "develop") if b in branches), current)
    info["current_branch"] = current
    remote = git(project, "remote", "get-url", "origin") or ""
    m = re.search(r"github\.com[:/]([^/\s]+/[^/\s]+?)(?:\.git)?$", remote)
    info["github_repo"] = m.group(1) if m else None

    subjects = (git(project, "log", "-n", "200", "--format=%s") or "").splitlines()
    branches = (git(project, "branch", "--all", "--format=%(refname:short)") or "").splitlines()
    counts = collections.Counter()
    for text in subjects + branches:
        for key in set(KEY_RE.findall(text)):
            if key not in IGNORED_PREFIXES:
                counts[key] += 1
    info["ticket_prefixes"] = [k for k, _ in counts.most_common(5)]
    n = len(subjects)
    keyed = sum(1 for s in subjects if re.match(r"^\[?[A-Z][A-Z0-9]+-\d+", s))
    conventional = sum(1 for s in subjects if CONVENTIONAL_RE.match(s))
    info["commit_samples"] = subjects[:5]
    if n and keyed / n >= 0.4:
        info["commit_style"] = "ticket-prefix"
    elif n and conventional / n >= 0.4:
        info["commit_style"] = "conventional"
    else:
        info["commit_style"] = "plain"
    info["branch_samples"] = [b for b in branches if "/" in b and not b.startswith("origin/")][:5]
    return info


def detect(project):
    project = os.path.abspath(project)
    builds = detect_build(project)
    langs = []
    for b in builds:
        if b["language"] not in langs:
            langs.append(b["language"])
    gh_template = next((p for p in (".github/pull_request_template.md", ".github/PULL_REQUEST_TEMPLATE.md")
                        if os.path.exists(os.path.join(project, p))), None)
    return {
        "project_dir": project,
        "name": detect_project_name(project, builds),
        "languages": langs,
        "builds": builds,
        "git": detect_git(project),
        "pr_template": gh_template,
        "claude_md": os.path.exists(os.path.join(project, "CLAUDE.md")),
        "docs_dir": os.path.isdir(os.path.join(project, "docs")),
        "github_workflows": sorted(os.listdir(os.path.join(project, ".github", "workflows")))
        if os.path.isdir(os.path.join(project, ".github", "workflows")) else [],
        "workflow_details": [w for w in (workflow_info(os.path.join(project, ".github", "workflows", f)) for f in
                                         (sorted(os.listdir(os.path.join(project, ".github", "workflows")))
                                          if os.path.isdir(os.path.join(project, ".github", "workflows")) else []))
                             if w],
        "existing_config": os.path.exists(os.path.join(project, ".sdlc", "config.yaml")),
    }


def workflow_info(path):
    """Light, regex-based facts about a GitHub Actions workflow file (no YAML parser): dispatch inputs, jobs, triggers."""
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return None
    info = {"file": os.path.basename(path), "name": None, "dispatch": False, "push": False, "inputs": [], "jobs": []}
    section = sub_section = None
    for line in lines:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip())
        text = line.strip()
        if indent == 0:
            m = re.match(r"^name:\s*['\"]?(.+?)['\"]?\s*$", text)
            if m:
                info["name"] = m.group(1)
            section = re.match(r"^(['\"]?on['\"]?|jobs):", text)
            section = section.group(1).strip("'\"") if section else None
            sub_section = None
            if section == "on":
                rest = text.split(":", 1)[1]
                info["dispatch"] |= "workflow_dispatch" in rest
                info["push"] |= bool(re.search(r"\bpush\b", rest))
            continue
        if section == "on":
            if indent <= 2:
                key = text.split(":")[0].lstrip("- ").strip()
                sub_section = key
                info["dispatch"] |= key == "workflow_dispatch"
                info["push"] |= key == "push"
            if sub_section == "workflow_dispatch" and text == "inputs:":
                inputs_indent = indent
                info["_inputs_indent"] = inputs_indent
            elif sub_section == "workflow_dispatch" and "_inputs_indent" in info and indent == info["_inputs_indent"] + 2 and text.endswith(":"):
                info["inputs"].append(text[:-1])
        elif section == "jobs" and indent == 2 and re.match(r"^[\w-]+:\s*$", text):
            info["jobs"].append(text[:-1])
    info.pop("_inputs_indent", None)
    return info


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--project", default=".")
    ap.add_argument("--check-tool", metavar="PATH", help="validate a Maven executable (or Maven home) and print its version")
    args = ap.parse_args(argv)
    if args.check_tool:
        res = check_tool(args.check_tool)
        json.dump(res, sys.stdout, indent=2)
        sys.stdout.write("\n")
        return 0 if res["ok"] else 1
    json.dump(detect(args.project), sys.stdout, indent=2)
    sys.stdout.write("\n")


if __name__ == "__main__":
    sys.exit(main())
