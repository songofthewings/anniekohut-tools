#!/usr/bin/env python3
"""Claude-usage audit for `/sdlc:doctor`: CLAUDE.md, agents, skills, project complexity. Stdlib only. Read-only.

Always on (cheap): CLAUDE.md exists and is not oversized, agents/skills with the same name or identical files.
With `doctor.py --deep`: project complexity, CLAUDE.md drift against the code, agent drift, duplicate and overlap analysis,
coverage of the project's areas by agents, proposals, and the facts the skill needs for a Confluence freshness check
(the script cannot call the Atlassian connector; the doctor skill does that part).

Every finding is {level, where, message, fix?}; level is ok, info, warn or error. This module never returns "error".

Usage: python3 -I audit.py [--project DIR] [--home DIR] [--deep] [--json]
"""
import argparse
import collections
import hashlib
import json
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import roster  # noqa: E402
import sdlclib  # noqa: E402

IGNORED_DIRS = {".git", "node_modules", "target", "build", "dist", ".venv", "venv", "__pycache__", ".idea", ".gradle", ".tox",
                ".mypy_cache", ".pytest_cache", "vendor", ".next", "out", "coverage", ".sdlc"}
GENERATED_PREFIXES = ("target/", "build/", "dist/", "node_modules/", ".venv/", "out/", "coverage/", ".sdlc/", "__pycache__/")
LANG_EXT = {".py": "python", ".java": "java", ".kt": "kotlin", ".php": "php", ".js": "javascript", ".jsx": "javascript",
            ".ts": "typescript", ".tsx": "typescript", ".go": "go", ".rb": "ruby", ".rs": "rust", ".cs": "csharp",
            ".swift": "swift", ".scala": "scala", ".vue": "vue", ".c": "c", ".cpp": "cpp", ".h": "c", ".sh": "shell"}
PATH_EXT = set(LANG_EXT) | {".md", ".json", ".yaml", ".yml", ".toml", ".xml", ".sql", ".gradle", ".properties", ".txt", ".cfg", ".ini"}
MODULE_FILES = {"pom.xml", "package.json", "pyproject.toml", "build.gradle", "build.gradle.kts", "composer.json", "go.mod", "Cargo.toml"}
CLAUDE_MD_MAX_LINES = 200
TIERS = [(5000, "small"), (50000, "medium"), (250000, "large")]
TIER_ADVICE = {
    "small": "Keep CLAUDE.md short (build and test commands, conventions). The core agents are enough; custom agents rarely pay off.",
    "medium": "CLAUDE.md should name the main areas and the commands. Add a specialist agent only for an area with its own rules (database, frontend, infra), attached by a trigger.",
    "large": "Split guidance: a root CLAUDE.md plus CLAUDE.md files in the big modules, skills for recurring procedures, specialist agents attached by triggers on the paths they own.",
    "very large": "As for large, and keep each CLAUDE.md under 200 lines (move detail into skills or @imports). Use extensions.roster: manual so a run sees only the agents it needs.",
}
# Areas where a specialist agent helps. signals: path regexes over tracked files; words: what an agent's name or description must
# contain to count as covering the area.
AREAS = [
    ("frontend", r"\.(tsx|jsx|vue|svelte)$|(^|/)(angular\.json|vite\.config\.\w+|next\.config\.\w+)$", ["frontend", "ui", "react", "vue", "angular", "css", "component", "accessibility"],
     "frontend-reviewer", "components, styling and accessibility rules"),
    ("database", r"(^|/)(migrations?|db/migrate|flyway|liquibase|alembic)/|\.sql$", ["database", "migration", "sql", "schema", "db"],
     "db-migration-reviewer", "migration safety (locks, rollbacks, data loss) and schema conventions"),
    ("infrastructure", r"(^|/)Dockerfile|\.tf$|(^|/)(helm|k8s|kubernetes|terraform|charts)/|docker-compose", ["infra", "infrastructure", "docker", "kubernetes", "terraform", "devops", "helm"],
     "infra-reviewer", "container, deploy and cloud configuration"),
    ("security", r"(^|/)(auth|security|crypto|oauth|permissions?)[\w-]*(/|\.\w+$)", ["security", "auth", "vulnerab", "owasp", "secret"],
     "security-reviewer", "authentication, authorization and secret handling"),
    ("api contract", r"(^|/)(openapi|swagger)[\w.-]*\.(ya?ml|json)$|\.proto$", ["api", "openapi", "contract", "swagger", "endpoint"],
     "api-contract-reviewer", "backward compatibility of the public API"),
    ("mobile", r"(^|/)(android|ios)/|\.(swift|kt)$|AndroidManifest\.xml$", ["mobile", "android", "ios", "swift", "kotlin"],
     "mobile-reviewer", "platform conventions and release constraints"),
    ("data/ml", r"\.ipynb$|(^|/)(notebooks|pipelines|dags)/", ["data", "ml", "notebook", "pipeline", "model"],
     "data-pipeline-reviewer", "pipeline reproducibility and data quality"),
]
# Recurring procedures worth a skill, found as files in the repo.
PROC_SIGNALS = [
    ("release", r"(^|/)(release|publish)[\w.-]*\.(sh|ya?ml)$|(^|/)CHANGELOG\.md$", "a release skill (version bump, changelog, tag)"),
    ("on-call/runbook", r"(^|/)(runbooks?|playbooks?)/", "a runbook skill"),
]


# ------------------------------------------------------------------ helpers

def finding(level, where, message, fix=None):
    item = {"level": level, "where": where, "message": message}
    if fix:
        item["fix"] = fix
    return item


def git(project, *args):
    try:
        out = subprocess.run(["git", "-C", project] + list(args), capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def read_text(path, limit=1000000):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read(limit)
    except OSError:
        return None


def tracked_files(project):
    """Relative paths of tracked and untracked-not-ignored files; falls back to a walk when not a git repo."""
    out = git(project, "ls-files", "--cached", "--others", "--exclude-standard")
    if out is not None:
        files = [f for f in out.split("\n") if f]
    else:
        files = []
        for root, dirs, names in os.walk(project):
            dirs[:] = [d for d in dirs if d not in IGNORED_DIRS]
            files += [os.path.relpath(os.path.join(root, n), project) for n in names]
    return [f for f in files if not f.startswith(GENERATED_PREFIXES) and os.path.isfile(os.path.join(project, f))]


def ago(ts):
    days = int((time.time() - ts) / 86400)
    return "%d day(s) ago" % days


# ------------------------------------------------------------------ complexity

def measure(project, files):
    """Size and shape of the project. Counts non-blank lines in source files (up to 4000 files, 1 MB each)."""
    langs = collections.Counter()
    loc = 0
    tests = src = 0
    for f in files[:20000]:
        ext = os.path.splitext(f)[1].lower()
        lang = LANG_EXT.get(ext)
        if not lang or re.search(r"(^|/)(fixtures?|testdata|samples?)/", f):
            continue
        text = read_text(os.path.join(project, f))
        if text is None:
            continue
        n = sum(1 for l in text.split("\n") if l.strip())
        langs[lang] += n
        loc += n
        if re.search(r"(^|/)(tests?|__tests__|spec)/|test_[^/]*$|[^/]*_test\.\w+$|[^/]*(Test|Tests|Spec)\.\w+$|\.(test|spec)\.\w+$", f):
            tests += n
        else:
            src += n
    modules = [f for f in files if os.path.basename(f) in MODULE_FILES and f.count("/") <= 3]
    top = collections.Counter(f.split("/")[0] for f in files if "/" in f)
    tier = next((name for limit, name in TIERS if loc < limit), "very large")
    drivers = ["%d lines of code" % loc]
    order = ["small", "medium", "large", "very large"]
    bump = 0
    if len(modules) >= 8:
        bump += 1
        drivers.append("%d modules/build files" % len(modules))
    main_langs = [l for l, n in langs.items() if loc and n / float(loc) >= 0.05]
    if len(main_langs) >= 3:
        bump += 1
        drivers.append("%d languages with 5%%+ of the code" % len(main_langs))
    tier = order[min(order.index(tier) + min(bump, 1), 3)]
    facts = {"tier": tier, "loc": loc, "files": len(files), "languages": dict(langs.most_common()),
             "modules": sorted(os.path.dirname(m) or "." for m in modules), "test_to_source": round(tests / src, 2) if src else None,
             "top_dirs": dict(top.most_common(12)), "drivers": drivers}
    since = git(project, "log", "--since=90 days ago", "--format=%an")
    if since is not None:
        names = [n for n in since.split("\n") if n]
        facts["commits_90d"] = len(names)
        facts["authors_90d"] = len(set(names))
    facts["ci"] = any(f.startswith((".github/workflows/", ".gitlab-ci", "Jenkinsfile", ".circleci/")) for f in files)
    return facts


def complexity_findings(facts):
    langs = ", ".join("%s %d" % kv for kv in list(facts["languages"].items())[:4]) or "no source files"
    msg = "%s project: %s; %d tracked files; %s" % (facts["tier"], "; ".join(facts["drivers"]), facts["files"], langs)
    if facts.get("commits_90d") is not None:
        msg += "; %d commits by %d author(s) in 90 days" % (facts["commits_90d"], facts["authors_90d"])
    out = [finding("info", "complexity", msg), finding("info", "complexity", TIER_ADVICE[facts["tier"]])]
    if facts["test_to_source"] is not None and facts["loc"] > 2000 and facts["test_to_source"] < 0.1:
        out.append(finding("warn", "complexity", "test code is %d%% of source code: verify has little to catch regressions with"
                           % int(facts["test_to_source"] * 100), "consider the sdlc:test-writer agent for new code"))
    return out


# ------------------------------------------------------------------ CLAUDE.md

def find_ai_md(project, files, hosts=("claude",)):
    """The project's instruction files for the hosts: CLAUDE.md for Claude Code, AGENTS.md for Codex and opencode."""
    names = ()
    if "claude" in hosts:
        names += ("CLAUDE.md", ".claude/CLAUDE.md")
    if "codex" in hosts or "opencode" in hosts:
        names += ("AGENTS.md", ".opencode/AGENTS.md")
    paths = [rel for rel in names if os.path.isfile(os.path.join(project, rel))]
    base = {os.path.basename(n) for n in names}
    nested = sorted(f for f in files if os.path.basename(f) in base and f not in paths)
    return paths, nested


def code_tokens(text):
    """Backticked spans, fenced-block lines and markdown link targets, split into words."""
    spans, in_code = [], False
    for line in text.split("\n"):
        if line.lstrip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            spans.append(line.strip())
        else:
            spans += re.findall(r"`([^`\n]+)`", line)
            spans += [m for m in re.findall(r"\]\(([^)\s]+)\)", line) if "://" not in m and not m.startswith("#")]
    for line in text.split("\n"):
        m = re.match(r"^\s*@(\S+)\s*$", line)
        if m:
            spans.append(m.group(1))
    return spans


def path_candidates(text):
    out = []
    for span in code_tokens(text):
        for w in span.split():
            w = w.strip(",;:()\"'")
            if not w or w.startswith(("-", "$", "~", "#", "http", "<", "{")) or "://" in w or any(c in w for c in "*<>{}$|=@"):
                continue
            ext = os.path.splitext(w)[1].lower()
            if ("/" in w and not w.startswith("/")) or (ext in PATH_EXT and "." in w and not w.startswith(".")):
                if w.endswith("/") or ext or re.match(r"^[\w.-]+(/[\w.-]+)+$", w):
                    out.append(w[2:] if w.startswith("./") else w)
    seen, uniq = set(), []
    for w in out:
        if w not in seen:
            seen.add(w)
            uniq.append(w)
    return uniq


def missing_paths(project, base_dir, text):
    gone = []
    for w in path_candidates(text):
        if w.startswith(GENERATED_PREFIXES):
            continue
        # a bare file name such as `config.yaml` or `README.md` is only a hint, so only check it when it exists nowhere
        cands = [os.path.join(project, w), os.path.join(base_dir, w)]
        if not any(os.path.exists(c) for c in cands):
            if "/" not in w:
                continue
            gone.append(w)
    return gone


def missing_commands(project, text):
    """npm scripts, make targets and ./scripts named in CLAUDE.md that the project does not define."""
    gone = []
    pkg = {}
    try:
        with open(os.path.join(project, "package.json"), encoding="utf-8") as fh:
            pkg = (json.load(fh) or {}).get("scripts") or {}
    except (OSError, ValueError):
        pkg = None
    make = read_text(os.path.join(project, "Makefile"))
    targets = set(re.findall(r"^([A-Za-z0-9_.-]+):", make or "", re.M))
    for span in code_tokens(text):
        s = span.lstrip("$ ").strip()
        m = re.match(r"^npm\s+(?:run\s+)?([\w:-]+)", s)
        if m and m.group(1) not in ("install", "i", "ci", "test", "start", "init", "publish", "pack"):
            if pkg is None or m.group(1) not in pkg:
                gone.append("npm run %s (no such script in package.json)" % m.group(1) if pkg is not None else "npm run %s (no package.json)" % m.group(1))
        m = re.match(r"^make\s+([\w.-]+)", s)
        if m:
            if make is None:
                gone.append("make %s (no Makefile)" % m.group(1))
            elif m.group(1) not in targets:
                gone.append("make %s (no such target)" % m.group(1))
        m = re.match(r"^(\./[\w./-]+)", s)
        if m and not os.path.exists(os.path.join(project, m.group(1))):
            gone.append("%s (not found)" % m.group(1))
    return sorted(set(gone))


VAGUE = re.compile(r"\b(write clean code|be careful|follow best practices|use common sense|high[- ]quality code|be thorough|do your best)\b", re.I)
SECRET = re.compile(r"(AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{30,}|xox[bp]-[A-Za-z0-9-]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|(?i:password|api[_-]?key|secret|token)\s*[:=]\s*['\"]?[A-Za-z0-9/+_-]{12,})")


def quality_findings(rel, text):
    out = []
    lines = text.split("\n")
    n = len([l for l in lines if l.strip()])
    if n > CLAUDE_MD_MAX_LINES:
        out.append(finding("warn", "claude.md", "%s has %d non-blank lines (over %d): long files are followed less reliably and cost context in every session"
                           % (rel, n, CLAUDE_MD_MAX_LINES),
                           "move procedures into skills, split per module (CLAUDE.md in a subfolder) or use @imports; /sdlc:adopt proposes a slim version"))
    elif n < 5:
        out.append(finding("warn", "claude.md", "%s is almost empty (%d lines): Claude learns nothing about the project from it" % (rel, n),
                           "run /init, or /sdlc:adopt to build it from the code"))
    heads = [l.lstrip("# ").strip().lower() for l in lines if l.startswith("#")]
    if n >= 5 and not any(re.search(r"command|build|test|run|develop|setup|getting started", h) for h in heads) \
            and not re.search(r"`(mvn|pytest|npm|make|gradle|composer|python3?)\b", text):
        out.append(finding("info", "claude.md", "%s has no build/test/run commands: Claude has to guess how to verify its changes" % rel))
    if not any(re.search(r"architect|structure|layout|overview|module|directory", h) for h in heads) and n >= 40:
        out.append(finding("info", "claude.md", "%s has no section on structure or architecture" % rel))
    vague = sorted(set(m.group(0).lower() for m in VAGUE.finditer(text)))
    if vague:
        out.append(finding("info", "claude.md", "%s has vague rules that change nothing (%s): replace with a concrete, checkable rule or drop them"
                           % (rel, ", ".join("'%s'" % v for v in vague[:3]))))
    seen, dup = set(), 0
    for l in lines:
        k = l.strip().lower()
        if len(k) > 30 and not k.startswith(("```", "|", "#")):
            dup += 1 if k in seen else 0
            seen.add(k)
    if dup:
        out.append(finding("info", "claude.md", "%s repeats %d line(s) verbatim" % (rel, dup)))
    if re.search(r"/(?:Users|home)/\w+", text):
        out.append(finding("warn", "claude.md", "%s contains absolute local paths: they break on other machines" % rel,
                           "use paths relative to the repository"))
    if SECRET.search(text):
        out.append(finding("warn", "claude.md", "%s looks like it contains a secret or credential" % rel,
                           "remove it and rotate it; reference an environment variable instead"))
    return out


def last_commit_ts(project, rel):
    out = git(project, "log", "-1", "--format=%ct", "--", rel)
    return int(out) if out and out.isdigit() else None


def churn_since(project, ts, exclude):
    """(commits, distinct code files changed) since ts, ignoring `exclude` paths and documentation."""
    out = git(project, "log", "--since=@%d" % ts, "--name-only", "--format=@@%h")
    if out is None:
        return None
    commits, changed = 0, set()
    for line in out.split("\n"):
        if line.startswith("@@"):
            commits += 1
        elif line and line not in exclude and os.path.splitext(line)[1].lower() in LANG_EXT:
            changed.add(line)
    return commits, len(changed), changed


def ai_md_findings(project, files, deep, hosts=("claude",)):
    out = []
    paths, nested = find_ai_md(project, files, hosts)
    if not paths:
        out.append(finding("warn", "claude.md", "no %s in the project: every session starts without knowing the build commands, structure or conventions" % " and ".join(n for n, h in (("CLAUDE.md", "claude"), ("AGENTS.md", "codex")) if h in hosts or (h == "codex" and "opencode" in hosts)),
                           "run /init (writes a first one), or /sdlc:adopt if you keep the rules elsewhere"))
        return out, {"exists": False}
    facts = {"exists": True, "files": paths, "nested": nested}
    for rel in paths:
        text = read_text(os.path.join(project, rel)) or ""
        out.append(finding("ok", "claude.md", "%s found (%d lines)" % (rel, len(text.split("\n")))))
        out += quality_findings(rel, text)
        if "claude" in hosts and os.path.isfile(os.path.join(project, "CLAUDE.local.md")):
            gi = read_text(os.path.join(project, ".gitignore")) or ""
            if "CLAUDE.local.md" not in gi:
                out.append(finding("warn", "claude.md", "CLAUDE.local.md exists but is not git-ignored", "add CLAUDE.local.md to .gitignore"))
        if not deep:
            continue
        base = os.path.dirname(os.path.join(project, rel))
        gone = missing_paths(project, base, text)
        if gone:
            out.append(finding("warn", "claude.md drift", "%s mentions %d path(s) that no longer exist: %s%s"
                               % (rel, len(gone), ", ".join(gone[:8]), " ..." if len(gone) > 8 else ""),
                               "update or remove them (an outdated path sends Claude searching in the wrong place)"))
        cmds = missing_commands(project, text)
        if cmds:
            out.append(finding("warn", "claude.md drift", "%s names commands the project does not define: %s" % (rel, "; ".join(cmds[:6])),
                               "fix the command or remove the line"))
        tops = collections.Counter(f.split("/")[0] for f in files if "/" in f and os.path.splitext(f)[1].lower() in LANG_EXT)
        low = text.lower()
        unmentioned = [d for d, c in tops.items() if c >= 5 and d.lower() not in low and d not in IGNORED_DIRS and not d.startswith(".")]
        if unmentioned and rel == paths[0]:
            out.append(finding("info", "claude.md drift", "code folders with 5+ source files that %s never mentions: %s"
                               % (rel, ", ".join(sorted(unmentioned)[:6])), "add one line on what each holds, if it is not obvious"))
        ts = last_commit_ts(project, rel)
        if ts:
            ch = churn_since(project, ts, set(paths))
            if ch:
                commits, nfiles, _changed = ch
                facts["churn_since_update"] = {"commits": commits, "code_files": nfiles, "last_update": ago(ts)}
                age_days = (time.time() - ts) / 86400
                if commits >= 25 and nfiles >= 15 and age_days >= 30:
                    out.append(finding("warn", "claude.md drift", "%s was last changed %s; since then %d commits touched %d source files"
                                       % (rel, ago(ts), commits, nfiles), "re-read it against the code; /sdlc:adopt can list what is outdated"))
                else:
                    out.append(finding("ok", "claude.md drift", "%s last changed %s, %d commits since" % (rel, ago(ts), commits)))
        else:
            out.append(finding("info", "claude.md drift", "%s is not committed: its age cannot be compared with the code" % rel))
    if nested:
        out.append(finding("ok", "claude.md", "%d module instruction file(s): %s" % (len(nested), ", ".join(nested[:4]))))
    return out, facts


# ------------------------------------------------------------------ agents and skills

def jaccard(a, b):
    return len(a & b) / float(len(a | b)) if a and b else 0.0


def body_of(path):
    text = read_text(path) or ""
    if text.startswith("---"):
        parts = text.split("\n---", 1)
        if len(parts) == 2:
            return parts[1]
    return text


def entry_findings(entries):
    """Findings that need no git or project knowledge: missing frontmatter, same name in several places, identical files."""
    out = []
    for e in entries:
        if e["scope"] == "core":
            continue
        if not e["description"]:
            out.append(finding("warn", "%ss" % e["kind"], "%s has no description: Claude cannot decide when to use it (%s)" % (e["ref"], e["path"]),
                               "add a one-sentence description starting with what it does and when to use it"))
        elif len(e["description"]) < 30:
            out.append(finding("info", "%ss" % e["kind"], "%s has a very short description ('%s'): it will rarely be picked" % (e["ref"], e["description"])))
    by_name = collections.defaultdict(list)
    for e in entries:
        by_name[(e["kind"], e["name"])].append(e)
    for (kind, name), group in sorted(by_name.items()):
        if len(group) > 1:
            where = ", ".join("%s (%s)" % (g["scope"] if not g["plugin"] else "plugin " + g["plugin"], g["path"]) for g in group)
            out.append(finding("warn", "duplicates", "%s '%s' is defined %d times: %s" % (kind, name, len(group), where),
                               "keep one: the project copy if it holds project rules, else the user or plugin copy; delete or rename the rest"))
    by_hash = collections.defaultdict(list)
    for e in entries:
        body = body_of(e["path"]).strip()
        if body:
            by_hash[(e["kind"], hashlib.sha1(body.encode("utf-8", "replace")).hexdigest())].append(e)
    reported = {(k, n) for (k, n), g in by_name.items() if len(g) > 1}
    for (kind, _h), group in by_hash.items():
        if len(group) > 1 and (kind, group[0]["name"]) not in reported:
            out.append(finding("warn", "duplicates", "identical %s text under different names: %s" % (kind, ", ".join(g["ref"] for g in group)),
                               "delete all but one"))
    return out


def overlap_findings(entries, core):
    """Near-duplicates by description, and custom agents that do what a core agent already does."""
    import adopt
    out = []
    custom = [e for e in entries if e["scope"] != "core"]
    for i, a in enumerate(custom):
        ta = roster.tokens(a["name"].replace("-", " ") + " " + a["description"])
        for b in custom[i + 1:]:
            if a["kind"] != b["kind"] or a["name"] == b["name"]:
                continue
            tb = roster.tokens(b["name"].replace("-", " ") + " " + b["description"])
            shared = ta & tb
            if len(shared) >= 4 and jaccard(ta, tb) >= 0.5:
                out.append(finding("warn", "duplicates", "%s and %s look like the same %s (shared: %s)"
                                   % (a["ref"], b["ref"], a["kind"], ", ".join(sorted(shared)[:6])),
                                   "merge into one (keep the more specific one, move the other's rules into it), or sharpen both descriptions so they split the work"))
    for e in custom:
        if e["kind"] != "agent":
            continue
        name = adopt.normalize_name(e["name"])
        hit = adopt.CORE_ALIASES.get(name)
        if not hit:
            dt = roster.tokens(e["description"])
            best = max(((len(dt & roster.tokens(c["description"])), c["name"]) for c in core), default=(0, None))
            hit = best[1] if best[0] >= 5 else None
        if hit:
            out.append(finding("info", "duplicates", "%s overlaps the core agent sdlc:%s" % (e["ref"], hit),
                               "keep it only if it holds project rules the core agent lacks; put those rules in CLAUDE.md or a styleguide and retire the agent"))
    return out


def agent_drift_findings(project, entries):
    out = []
    for e in entries:
        if e["scope"] not in ("project",) or e["kind"] != "agent":
            continue
        text = read_text(e["path"]) or ""
        gone = missing_paths(project, project, text)
        if gone:
            out.append(finding("warn", "agents drift", "%s refers to %d path(s) that no longer exist: %s" % (e["ref"], len(gone), ", ".join(gone[:6])),
                               "update the agent (outdated paths make it look in the wrong place)"))
        rel = os.path.relpath(e["path"], project)
        ts = last_commit_ts(project, rel)
        refs = [p for p in path_candidates(text) if os.path.exists(os.path.join(project, p))]
        if ts and refs:
            args = ["log", "--since=@%d" % ts, "--format=%h", "--"] + refs[:20]
            res = git(project, *args)
            commits = len([l for l in (res or "").split("\n") if l])
            age = (time.time() - ts) / 86400
            if commits >= 10 and age >= 30:
                out.append(finding("warn", "agents drift", "%s was last changed %s; the %d file(s) it names changed in %d commits since"
                                   % (e["ref"], ago(ts), len(refs), commits), "re-read the agent against those files"))
        elif not ts:
            out.append(finding("info", "agents drift", "%s is not committed: its age cannot be compared with the code" % e["ref"]))
    return out


def coverage(project, files, entries, config):
    """Which areas of the project have an agent whose name or description fits, and which would benefit from one."""
    custom = [e for e in entries if e["scope"] != "core" and e["kind"] == "agent"]
    triggers = ((config or {}).get("extensions") or {}).get("triggers") or []
    rows, out = [], []
    for area, signal, words, suggested, why in AREAS:
        hits = [f for f in files if re.search(signal, f)]
        if len(hits) < 2:
            continue
        covering = [e["ref"] for e in custom
                    if any(w in (e["name"] + " " + e["description"]).lower() for w in words)]
        rows.append({"area": area, "files": len(hits), "covered_by": covering})
        sample = ", ".join(hits[:3])
        if covering:
            attached = any(t.get("agent") in covering for t in triggers) if config is not None else None
            msg = "%s (%d files, e.g. %s): covered by %s" % (area, len(hits), sample, ", ".join(covering))
            if attached is False and triggers is not None and config is not None:
                out.append(finding("info", "coverage", msg + "; no trigger attaches it to those paths",
                                   "add an extensions.triggers entry so it runs when those files change"))
            else:
                out.append(finding("ok", "coverage", msg))
        else:
            out.append(finding("info", "propose.agent", "%s has %d files (e.g. %s) and no agent for it: consider '%s' (%s)"
                               % (area, len(hits), sample, suggested, why)))
    skills = [e for e in entries if e["scope"] != "core" and e["kind"] == "skill"]
    for name, signal, what in PROC_SIGNALS:
        if any(re.search(signal, f) for f in files) and not any(name.split("/")[0] in (s["name"] + " " + s["description"]).lower() for s in skills):
            out.append(finding("info", "propose.skill", "the repository has a %s procedure but no skill for it: consider %s" % (name, what)))
    return rows, out


def agents_findings(project, files, home, config, deep):
    entries = roster.discover(project, home)
    custom = [e for e in entries if e["scope"] != "core"]
    out = entry_findings(entries)
    facts = {"agents": [e["ref"] for e in entries if e["kind"] == "agent"], "skills": [e["ref"] for e in entries if e["kind"] == "skill"]}
    if not deep:
        if custom and not any(f["where"] == "duplicates" for f in out):
            out.append(finding("ok", "agents", "%d custom agent(s)/skill(s), no duplicate names" % len(custom)))
        return out, facts
    core = [e for e in entries if e["scope"] == "core"]
    out += overlap_findings(entries, core)
    out += agent_drift_findings(project, entries)
    rows, cov = coverage(project, files, entries, config)
    out += cov
    facts["coverage"] = rows
    n_custom = len([e for e in custom if e["kind"] == "agent"])
    out.insert(0, finding("info", "agents", "%d core, %d custom agent(s), %d custom skill(s); coverage by the core agents: implement, test, review, research, requirements, docs, autotests"
                          % (len(core), n_custom, len([e for e in custom if e["kind"] == "skill"]))))
    return out, facts


# ------------------------------------------------------------------ confluence

def confluence_facts(project, files, config, claude_text):
    """Everything the skill needs for the live comparison; the script itself never calls Confluence."""
    cf = ((config or {}).get("docs") or {}).get("confluence") or {}
    urls = sorted(set(re.findall(r"https?://[\w.-]+/wiki/[^\s)>\]`\"']+", claude_text or "")))
    docs_dirs = sorted({f.split("/")[0] for f in files if f.lower().endswith(".md") and f.split("/")[0] in ("docs", "doc", "documentation")})
    facts = {"enabled": bool(cf.get("enabled")), "site": cf.get("site"), "space": cf.get("space"),
             "parent_page_id": cf.get("parent_page_id"), "urls_in_claude_md": urls[:10]}
    out = []
    if cf.get("enabled"):
        recent = git(project, "log", "--since=90 days ago", "--format=%h")
        facts["code_commits_90d"] = len([l for l in (recent or "").split("\n") if l])
        out.append(finding("info", "confluence", "Confluence is enabled (space %s, parent page %s): the doctor skill compares those pages with the code (modified dates vs %d commits in 90 days, and the commands, paths and module names they state)"
                           % (cf.get("space") or "?", cf.get("parent_page_id") or "not set", facts["code_commits_90d"])))
    elif urls:
        out.append(finding("info", "confluence", "CLAUDE.md links to Confluence (%s) but docs.confluence is not enabled in the config" % urls[0],
                           "run /sdlc:init --section docs if the framework should read and write those pages"))
    return out, facts


# ------------------------------------------------------------------ entry points

def audit(project, home=None, config=None, deep=False):
    """Returns (findings, facts). Not deep: CLAUDE.md exists/size plus duplicate names. Deep: everything."""
    files = tracked_files(project)
    out, facts = [], {}
    cm_findings, cm_facts = ai_md_findings(project, files, deep, sdlclib.hosts_of(config))
    out += cm_findings
    facts["claude_md"] = cm_facts
    ag_findings, ag_facts = agents_findings(project, files, home, config, deep)
    out += ag_findings
    facts["roster"] = ag_facts
    if deep:
        cx = measure(project, files)
        out = complexity_findings(cx) + out
        facts["complexity"] = cx
        text = ""
        for rel in cm_facts.get("files", []):
            text += read_text(os.path.join(project, rel)) or ""
        cf_findings, cf_facts = confluence_facts(project, files, config, text)
        out += cf_findings
        facts["confluence"] = cf_facts
    return out, facts


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--project", default=".")
    ap.add_argument("--home")
    ap.add_argument("--deep", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    project = os.path.abspath(a.project)
    config = None
    try:
        import sdlclib
        config = sdlclib.load_file(os.path.join(project, ".sdlc", "config.yaml"))
    except Exception:  # noqa: BLE001 - no config is fine here
        pass
    results, facts = audit(project, a.home, config if isinstance(config, dict) else None, a.deep)
    if a.json:
        json.dump({"results": results, "facts": facts}, sys.stdout, indent=2)
        print()
    else:
        mark = {"ok": "ok   ", "info": "info ", "warn": "WARN ", "error": "ERROR"}
        for r in results:
            line = "%s %-22s %s" % (mark[r["level"]], r["where"], r["message"])
            if r.get("fix"):
                line += "  (fix: %s)" % r["fix"]
            print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
