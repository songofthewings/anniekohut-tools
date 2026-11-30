#!/usr/bin/env python3
"""PreToolUse guards for the SDLC flow. Stdlib only. Reads the hook JSON on stdin.

  guard.py gate   Bash: blocks `git commit`, `git push`, `gh pr create` and `gh workflow run` unless the matching gate
                  is recorded in the active run's state.json.
  guard.py docs   Write, Edit, NotebookEdit and Confluence write tools: blocks documentation files outside `docs.write`
                  and Confluence writes outside `docs.confluence.parent_page_id` and the pages recorded for the run.

Both are off unless the config enables them (`gates.guard`, `gates.docs_guard`) and only act while a run is active: a run
folder under `docs.local.plans` that is not finished or stopped and was updated within the last 24 hours. Set the
environment variable SDLC_GUARD=off before starting Claude to switch them off for a session.

This is a guard against accidents, not a security boundary: it reads the command text it is given and does not follow
scripts, aliases or shell expansion. Exit code 2 blocks the call and the reason on stderr goes back to the model; 0 allows.
An internal error never blocks (exit 1, message on stderr).
"""
import datetime
import json
import os
import re
import shlex
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cfg as cfgmod  # noqa: E402
import roster  # noqa: E402
import sdlclib  # noqa: E402
import state  # noqa: E402

ACTIVE_HOURS = 24
DOC_EXTS = (".md", ".mdx", ".rst", ".adoc")
ALWAYS_OK_PREFIXES = (".sdlc/", ".claude/", ".github/")
ALWAYS_OK_FILES = ("CLAUDE.md", "AGENTS.md")
WRAPPERS = {"sudo", "env", "command", "time", "nohup", "exec", "nice", "builtin"}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
GIT_OPTS_WITH_ARG = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env"}
GH_OPTS_WITH_ARG = {"-R", "--repo"}
CONFLUENCE_WRITE = re.compile(r"(create|update|edit|delete|add|move|publish|archive|restore|label).*(confluence|page|content)|"
                              r"(confluence|page|content).*(create|update|edit|delete|add|move|publish|archive|restore|label)", re.I)
ID_KEYS = {"spacekey", "space_key", "pageid", "page_id", "contentid", "content_id", "id", "parentid", "parent_id", "parentpageid", "ancestorid"}


class Block(Exception):
    pass


# ------------------------------------------------------------------ project and run lookup

def find_project(start):
    d = os.path.abspath(start or ".")
    while True:
        if os.path.isfile(os.path.join(d, ".sdlc", "config.yaml")):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            return None
        d = parent


def active_run(project, cfg, now=None):
    """The most recently updated open run, or None. A run counts as open until it is done, stopped or abandoned."""
    plans = ((cfg.get("docs") or {}).get("local") or {}).get("plans") or "docs/plans"
    plans_dir = os.path.join(project, plans)
    now = now or datetime.datetime.now().astimezone()
    for s in state.list_runs(plans_dir):  # newest first, only runs that are not done or stopped
        try:
            updated = datetime.datetime.fromisoformat(s["updated"])
        except (ValueError, TypeError):
            continue
        if (now - updated) <= datetime.timedelta(hours=ACTIVE_HOURS):
            return s["run"]
    return None


def under(project, path):
    try:
        rel = os.path.relpath(os.path.realpath(path), os.path.realpath(project))
    except ValueError:
        return None
    return None if rel == ".." or rel.startswith(".." + os.sep) else rel.replace(os.sep, "/")


# ------------------------------------------------------------------ gate guard

def segments(command):
    """Split a shell command line into simple commands (token lists). Looks inside `bash -c '...'` and $( ... )."""
    out = []
    flat = re.sub(r"\$\(|`", ";", command)
    for part in re.split(r"\n|;|&&|\|\||\||&", flat):
        try:
            toks = shlex.split(part, posix=True)
        except ValueError:
            toks = part.split()
        while toks and (re.match(r"^[A-Za-z_]\w*=", toks[0]) or toks[0] in WRAPPERS):
            toks = toks[1:]
        if not toks:
            continue
        if os.path.basename(toks[0]) in SHELLS and "-c" in toks[1:]:
            i = toks.index("-c")
            if i + 1 < len(toks):
                out += segments(toks[i + 1])
            continue
        if toks[0] == "eval" and len(toks) > 1:
            out += segments(" ".join(toks[1:]))
            continue
        out.append(toks)
    return out


def git_sub(toks):
    """(subcommand, args, dir) of a git command line, skipping global options. dir comes from -C."""
    i, cdir = 1, None
    while i < len(toks):
        t = toks[i]
        if t in GIT_OPTS_WITH_ARG:
            if t == "-C" and i + 1 < len(toks):
                cdir = toks[i + 1]
            i += 2
        elif t.startswith("-"):
            i += 1
        else:
            return t, toks[i + 1:], cdir
    return None, [], cdir


def gh_sub(toks):
    i, words = 1, []
    while i < len(toks) and len(words) < 2:
        t = toks[i]
        if t in GH_OPTS_WITH_ARG:
            i += 2
        elif t.startswith("-"):
            i += 1
        else:
            words.append(t)
            i += 1
    return words, toks[i:]


def classify(toks):
    """Return (action, args, dir) for the commands the guard cares about, else None."""
    prog = os.path.basename(toks[0])
    if prog == "git":
        sub, args, cdir = git_sub(toks)
        if sub in ("commit", "push"):
            return sub, args, cdir
    if prog == "gh":
        words, args = gh_sub(toks)
        if words[:2] == ["pr", "create"]:
            return "pr-create", args, None
        if words[:2] == ["workflow", "run"]:
            return "workflow-run", args, None
    return None


def gate_rules(action, st):
    """Return None when the recorded gates allow `action`, else the reason."""
    g = lambda name: (st.get("gates", {}).get(name) or {}).get("decision")  # noqa: E731
    if action == "commit":
        return None if g("G3") == "commit-for-me" else "G3 (commit) is %s; `git commit` needs commit-for-me" % (g("G3") or "not recorded")
    if action == "push":
        if g("G5") in ("create-pr", "update-pr", "new-branch-pr") or g("G4") == "deploy":
            return None
        return "no gate allows a push yet (G4 is %s, G5 is %s)" % (g("G4") or "not recorded", g("G5") or "not recorded")
    if action == "pr-create":
        return None if g("G5") in ("create-pr", "new-branch-pr") else "G5 (pull request) is %s; `gh pr create` needs create-pr or new-branch-pr" % (g("G5") or "not recorded")
    if action == "workflow-run":
        return None if g("G4") == "deploy" else "G4 (deploy) is %s; `gh workflow run` needs deploy" % (g("G4") or "not recorded")
    return None


def check_gate(event, now=None):
    if os.environ.get("SDLC_GUARD", "").lower() == "off" or event.get("tool_name") != "Bash":
        return
    command = (event.get("tool_input") or {}).get("command") or ""
    project = find_project(event.get("cwd"))
    if not project or not command:
        return
    hits = []
    for toks in segments(command):
        c = classify(toks)
        if c and "--dry-run" not in c[1] and not (c[0] == "push" and "-n" in c[1]):
            hits.append(c)
    if not hits:
        return
    cfg = cfgmod.load_config(project)
    if not (cfg.get("gates") or {}).get("guard"):
        return
    run = active_run(project, cfg, now)
    if not run:
        return
    st = state.load(run)
    for action, _args, cdir in hits:
        if cdir:
            target = cdir if os.path.isabs(cdir) else os.path.join(event.get("cwd") or project, cdir)
            if under(project, target) is None:
                continue  # another repository: not this run's business
        why = gate_rules(action, st)
        if why:
            raise Block("gate guard: `%s` blocked in run %s: %s. Ask the gate through /sdlc:run (or the step's skill), "
                        "or end the run. The scripts commit.py, pr.py and deploy.py do the action once the gate is recorded."
                        % (action.replace("-", " ") if action not in ("commit", "push") else "git " + action,
                           os.path.basename(run), why))


# ------------------------------------------------------------------ docs guard

def tool_paths(tool_input):
    return [tool_input[k] for k in ("file_path", "notebook_path", "path") if isinstance(tool_input.get(k), str)]


def collect_ids(obj, out, key=None):
    if isinstance(obj, dict):
        for k, v in obj.items():
            collect_ids(v, out, k)
    elif isinstance(obj, list):
        for v in obj:
            collect_ids(v, out, key)
    elif key and key.lower() in ID_KEYS and obj is not None and not isinstance(obj, bool):
        out.setdefault(key.lower(), set()).add(str(obj))


def is_confluence_write(event):
    name = event.get("tool_name") or ""
    ti = event.get("tool_input") or {}
    if not name.startswith("mcp__"):
        return False
    if "confluence" in name.lower():
        return bool(CONFLUENCE_WRITE.search(name.split("__")[-1])) and not re.search(r"(get|search|list|read)", name.split("__")[-1], re.I)
    # generic execute-family tools carry the operation name in the input
    op = ti.get("name") if isinstance(ti.get("name"), str) else ""
    return name.split("__")[-1] in ("executeWrite", "executeDestructive") and "confluence" in op.lower()


def check_confluence(event, cfg, run):
    conf = (cfg.get("docs") or {}).get("confluence") or {}
    ti = event.get("tool_input") or {}
    if not conf.get("enabled") or conf.get("write_scope", "subtree") == "none":
        raise Block("docs guard: Confluence writes are off for this project (docs.confluence.enabled / write_scope)")
    parent = str(conf.get("parent_page_id") or "")
    st = state.load(run)
    allowed = {parent} | {str(p) for p in st.get("confluence_pages") or []}
    ids = {}
    collect_ids(ti, ids)
    for k in ("spacekey", "space_key"):
        for v in ids.get(k, ()):
            if conf.get("space") and v != conf["space"]:
                raise Block("docs guard: Confluence space %s is not the configured space %s" % (v, conf["space"]))
    name = (event.get("tool_name") or "").lower() + " " + str(ti.get("name", "")).lower()
    creating = "create" in name
    target = ids.get("parentid", set()) | ids.get("parent_id", set()) | ids.get("parentpageid", set()) if creating else \
        ids.get("pageid", set()) | ids.get("page_id", set()) | ids.get("contentid", set()) | ids.get("content_id", set()) | ids.get("id", set())
    if not target or not target <= allowed:
        what = "a parent page" if creating else "a page"
        raise Block("docs guard: this Confluence write does not name %s inside the allowed subtree (parent_page_id %s%s). "
                    "Check the page's ancestors first; if it is inside the subtree, record it with "
                    "`state.py add --run %s --field confluence_pages --value <page id>` and retry."
                    % (what, parent or "not set", "" if len(allowed) == 1 else " plus recorded pages", run))


def check_docs(event, now=None):
    if os.environ.get("SDLC_GUARD", "").lower() == "off":
        return
    project = find_project(event.get("cwd"))
    if not project:
        return
    ti = event.get("tool_input") or {}
    paths = tool_paths(ti) if event.get("tool_name") in ("Write", "Edit", "MultiEdit", "NotebookEdit") else []
    confluence = is_confluence_write(event)
    if not paths and not confluence:
        return
    cfg = cfgmod.load_config(project)
    if not (cfg.get("gates") or {}).get("docs_guard"):
        return
    run = active_run(project, cfg, now)
    if not run:
        return
    if confluence:
        check_confluence(event, cfg, run)
        return
    allow = (cfg.get("docs") or {}).get("write")
    if allow is None:
        return  # no allowlist configured: nothing to enforce
    local = (cfg.get("docs") or {}).get("local") or {}
    plans = (local.get("plans") or "docs/plans").strip("/")
    for p in paths:
        full = p if os.path.isabs(p) else os.path.join(event.get("cwd") or project, p)
        rel = under(project, full)
        if rel is None:
            continue  # outside the project
        is_doc = rel.lower().endswith(DOC_EXTS) or (local.get("root") and rel.startswith(local["root"].strip("/") + "/"))
        if not is_doc or rel in ALWAYS_OK_FILES or rel.startswith(ALWAYS_OK_PREFIXES) or rel.startswith(plans + "/"):
            continue
        if not any(roster.glob_match(pat, rel) for pat in allow):
            raise Block("docs guard: writing %s is outside docs.write (%s). Write documentation only where the config allows, "
                        "or ask the user to extend docs.write with /sdlc:init --section docs." % (rel, ", ".join(allow) or "nothing"))


# ------------------------------------------------------------------ cli

def main(argv=None, stdin=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1 or argv[0] not in ("gate", "docs"):
        print("usage: guard.py gate|docs  (hook JSON on stdin)", file=sys.stderr)
        return 1
    try:
        event = json.load(stdin or sys.stdin)
        (check_gate if argv[0] == "gate" else check_docs)(event)
    except Block as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError, state.StateError, sdlclib.YamlError, FileNotFoundError) as exc:
        print("sdlc guard (%s) did not run: %s" % (argv[0], exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
