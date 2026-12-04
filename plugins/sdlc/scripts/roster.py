#!/usr/bin/env python3
"""Roster of agents and skills: discovery, triggers, step hooks. Stdlib only. Output is JSON on stdout.

The roster is the core agents of this plugin plus the custom agents and skills found in the project
(`.claude/agents`, `.claude/skills`), the user's home (`~/.claude/...`), the opencode equivalents
(`.opencode/agent(s)`, `.opencode/skill(s)`, `~/.config/opencode/...`) and installed plugins of both hosts.

Commands (all take --project DIR; --home DIR replaces ~ and is used by tests):
  discover                          every agent and skill found, with scope, description and path
  build   --run DIR                 write <run>/roster.json (roster + resolved triggers + step hooks); run start
  select  --step STEP [--files A,B | --files-from FILE] [--text T]
                                    agents for a step: `triggered` (config triggers whose paths match; these are always
                                    preferred) and `suggested` (description matches for --text; a hint, never automatic)
  hooks   --step STEP --when before|after
                                    step hooks configured for that point, each resolved to an agent, a skill or a command
  resolve --ref R [--ref R ...]     how to call each reference: the Agent subagent_type or the Skill name (exit 2 if one is missing)
  check                             problems with roster references in the config (for /sdlc:doctor)

STEP is a step alias (plan, implement, deploy, pr, ...; see state.py) or a number, the position in the current flow.
Config uses aliases: `step_hooks` keys are `before_<alias>` / `after_<alias>`, trigger `steps` are aliases. Numbers still work
but shift when steps change, so the doctor warns about them.

References (in triggers, step hooks and review.extra_reviewers) are `<scope>:<name>`: `project:` (.claude/ of the project),
`user:` (~/.claude/), or a plugin name such as `sdlc:implementer`. A step hook may also be `run:<shell command>`.
`extensions.roster: manual` limits the roster to the core agents plus what the config references explicitly.
Exit codes: 0 ok, 1 config problem or usage, 2 reference not found.
"""
import argparse
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sdlclib  # noqa: E402
import state  # noqa: E402

MAX_BYTES = 65536
REF_RE = re.compile(r"^[A-Za-z0-9._-]+:[A-Za-z0-9._-]+$")
HOOK_KEY_RE = re.compile(r"^(before|after)_([A-Za-z0-9-]+)$")  # before_<alias>; a number is a position in the flow (shifts when steps change)
STOPWORDS = set("a an and are as at be by for from has have in into is it its of on or that the this to use used when with "
                "agent agents skill skills code project add change changes new".split())


class RosterError(Exception):
    pass


# ------------------------------------------------------------------ file reading

def read_head(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read(MAX_BYTES)
    except OSError:
        return None


def parse_frontmatter(text):
    """Return the flat `key: value` pairs of a leading `---` block. Folded or literal blocks are read as one line."""
    if not text or not text.startswith("---"):
        return {}
    lines = text.split("\n")
    out, key = {}, None
    for line in lines[1:]:
        if line.strip() == "---":
            break
        m = re.match(r"^([A-Za-z][\w-]*):\s*(.*)$", line)
        if m:
            key = m.group(1)
            val = m.group(2).strip()
            if val[:1] in ("|", ">"):
                val = ""
            if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
                val = val[1:-1]
            out[key] = val
        elif key and line.startswith((" ", "\t")) and line.strip():
            out[key] = (out[key] + " " + line.strip()).strip()
    return out


# ------------------------------------------------------------------ discovery

GEN_MARKER = "sdlc-sync"  # `generated-by: sdlc-sync` in the frontmatter (or a leading # comment in TOML) marks a generated copy

# Which hosts read a project folder: (agents, skills). opencode also reads the Claude and shared skill folders.
AGENT_READERS = {".claude/agents": ("claude",), ".opencode/agents": ("opencode",), ".opencode/agent": ("opencode",),
                 ".codex/agents": ("codex",)}
SKILL_READERS = {".claude/skills": ("claude", "opencode"), ".opencode/skills": ("opencode",), ".opencode/skill": ("opencode",),
                 ".agents/skills": ("codex", "opencode")}


def generated_marker(text):
    """{'generated': bool, 'source_hash': str|None} from the head of an agent or skill file (markdown or TOML)."""
    fm = parse_frontmatter(text)
    if not fm:
        fm = dict(re.findall(r"^#\s*([A-Za-z][\w-]*):\s*(.*?)\s*$", text or "", re.M))
    return {"generated": fm.get("generated-by") == GEN_MARKER, "source_hash": fm.get("source-hash") or None}


def entry(kind, scope, name, desc, path, plugin=None, readers=None, text=None):
    ref = "%s:%s" % (plugin if plugin else scope, name)
    mark = generated_marker(text)
    return {"ref": ref, "kind": kind, "scope": scope, "plugin": plugin, "name": name,
            "description": (desc or "").strip(), "path": path,
            "readers": list(readers) if readers else [], "generated": mark["generated"], "source_hash": mark["source_hash"]}


def scan_dir(base, scope, plugin=None, readers=("claude",), skill_readers=None):
    """Agents are `<base>/agents/*.md`; skills are `<base>/skills/<name>/SKILL.md`."""
    found = []
    for path in sorted(glob.glob(os.path.join(base, "agents", "*.md"))):
        text = read_head(path)
        fm = parse_frontmatter(text)
        name = fm.get("name") or os.path.splitext(os.path.basename(path))[0]
        found.append(entry("agent", scope, name, fm.get("description"), path, plugin, readers, text))
    for path in sorted(glob.glob(os.path.join(base, "skills", "*", "SKILL.md"))):
        text = read_head(path)
        fm = parse_frontmatter(text)
        name = fm.get("name") or os.path.basename(os.path.dirname(path))
        found.append(entry("skill", scope, name, fm.get("description"), path, plugin, skill_readers or readers, text))
    return found


def scan_opencode(base, scope, plugin=None):
    """opencode layout: agents are `<base>/agent(s)/*.md`; skills are `<base>/skill(s)/<name>/SKILL.md`."""
    found = []
    for sub in ("agent", "agents"):
        for path in sorted(glob.glob(os.path.join(base, sub, "*.md"))):
            text = read_head(path)
            fm = parse_frontmatter(text)
            name = fm.get("name") or os.path.splitext(os.path.basename(path))[0]
            found.append(entry("agent", scope, name, fm.get("description"), path, plugin, ("opencode",), text))
    for sub in ("skill", "skills"):
        for path in sorted(glob.glob(os.path.join(base, sub, "*", "SKILL.md"))):
            text = read_head(path)
            fm = parse_frontmatter(text)
            name = fm.get("name") or os.path.basename(os.path.dirname(path))
            found.append(entry("skill", scope, name, fm.get("description"), path, plugin, ("opencode",), text))
    return found


def scan_codex(base, scope):
    """Codex layout under a project or home: agents `<base>/.codex/agents/*.toml`, skills `<base>/.agents/skills/<n>/SKILL.md`."""
    found = []
    for path in sorted(glob.glob(os.path.join(base, ".codex", "agents", "*.toml"))):
        text = read_head(path)
        m = lambda key: (re.search(r"^%s\s*=\s*[\"']([^\n]*?)[\"']\s*$" % key, text or "", re.M) or [None, None])[1]
        name = m("name") or os.path.splitext(os.path.basename(path))[0]
        found.append(entry("agent", scope, name, m("description"), path, None, ("codex",), text))
    for path in sorted(glob.glob(os.path.join(base, ".agents", "skills", "*", "SKILL.md"))):
        text = read_head(path)
        fm = parse_frontmatter(text)
        name = fm.get("name") or os.path.basename(os.path.dirname(path))
        found.append(entry("skill", scope, name, fm.get("description"), path, None, ("codex", "opencode"), text))
    return found


def annotate_visibility(roster):
    """Set `hosts_visible` on every entry: the hosts that read at least one copy of the same kind, scope and name.
    Core entries are visible to every host (the plugin is installed in each)."""
    seen = {}
    for e in roster:
        seen.setdefault((e["kind"], e["scope"], e["plugin"], e["name"]), set()).update(e["readers"])
    for e in roster:
        e["hosts_visible"] = list(sdlclib.HOSTS) if e["scope"] == "core" else \
            [h for h in sdlclib.HOSTS if h in seen[(e["kind"], e["scope"], e["plugin"], e["name"])]]
    return roster


def invisible_hosts(roster, hosts):
    """[(entry, [hosts it is not visible to])] for project and user entries; `hosts` are the configured hosts."""
    out = []
    for e in roster:
        if e["scope"] in ("project", "user") and e.get("hosts_visible") is not None:
            missing = [h for h in hosts if h not in e["hosts_visible"]]
            if missing:
                out.append((e, missing))
    return out


def installed_plugin_dirs(home):
    """Directories of installed plugins. Uses installed_plugins.json when present, else looks in the plugin cache."""
    base = os.path.join(home, ".claude", "plugins")
    dirs = set()

    def collect(obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k in ("installPath", "install_path", "path") and isinstance(v, str):
                    dirs.add(v)
                else:
                    collect(v)
        elif isinstance(obj, list):
            for v in obj:
                collect(v)

    reg = os.path.join(base, "installed_plugins.json")
    if os.path.isfile(reg):
        try:
            with open(reg, encoding="utf-8") as fh:
                collect(json.load(fh))
        except (OSError, ValueError):
            pass
    if not dirs:
        for depth in ("*/*/*", "*/*", "*"):
            for p in glob.glob(os.path.join(base, "cache", depth, ".claude-plugin", "plugin.json")):
                dirs.add(os.path.dirname(os.path.dirname(p)))
    return sorted(d for d in dirs if os.path.isdir(d))


def plugin_name(plugin_dir):
    try:
        with open(os.path.join(plugin_dir, ".claude-plugin", "plugin.json"), encoding="utf-8") as fh:
            return json.load(fh).get("name") or os.path.basename(plugin_dir.rstrip("/"))
    except (OSError, ValueError):
        return os.path.basename(plugin_dir.rstrip("/"))


def discover(project, home=None, include_core=True):
    home = home or os.path.expanduser("~")
    out = []
    if include_core:
        core = os.path.join(sdlclib.plugin_root(), "agents")
        for path in sorted(glob.glob(os.path.join(core, "*.md"))):
            fm = parse_frontmatter(read_head(path))
            name = fm.get("name") or os.path.splitext(os.path.basename(path))[0]
            out.append(entry("agent", "core", name, fm.get("description"), path, plugin="sdlc", readers=sdlclib.HOSTS))
    out += scan_dir(os.path.join(project, ".claude"), "project", skill_readers=("claude", "opencode"))
    out += scan_dir(os.path.join(home, ".claude"), "user", skill_readers=("claude", "opencode"))
    out += scan_opencode(os.path.join(project, ".opencode"), "project")
    out += scan_opencode(os.path.join(home, ".config", "opencode"), "user")
    out += scan_codex(project, "project")
    out += scan_codex(home, "user")
    for pdir in installed_plugin_dirs(home):
        pname = plugin_name(pdir)
        if pname == "sdlc":
            continue  # the framework itself is not an extension of itself
        out += scan_dir(pdir, "plugin", plugin=pname)
    for base in (os.path.join(project, ".opencode", "plugins"), os.path.join(home, ".config", "opencode", "plugins")):
        for pdir in sorted(glob.glob(os.path.join(base, "*"))):
            if not os.path.isdir(pdir):
                continue
            pname = os.path.basename(pdir)
            if pname in ("sdlc", "opencode-sdlc"):
                continue
            out += scan_opencode(os.path.join(pdir, ".opencode"), "plugin", plugin=pname)
            out += scan_dir(pdir, "plugin", plugin=pname)
    # drop exact duplicates by path (a project that is also the home directory)
    seen, uniq = set(), []
    for e in out:
        key = (e["kind"], os.path.realpath(e["path"]))
        if key not in seen:
            seen.add(key)
            uniq.append(e)
    return annotate_visibility(uniq)


# ------------------------------------------------------------------ references

def resolve(ref, roster, host=None):
    """Return the roster entry for `ref`, preferring an agent over a skill of the same ref, or None.
    With `host`, a copy that host reads wins (a hand-written one before a generated one), else any copy (the fallback source)."""
    if not isinstance(ref, str):
        return None
    if ":" not in ref:
        ref = "sdlc:" + ref  # a bare name means a core agent
    hits = [e for e in roster if e["ref"] == ref]

    def rank(e):
        native = host is None or host in e.get("readers", [])
        return (0 if e["kind"] == "agent" else 1, 0 if native else 1, 1 if e.get("generated") else 0)
    hits.sort(key=rank)
    return hits[0] if hits else None


def host_of(cfg):
    """The host this session runs under (SDLC_HOST, else the first configured host)."""
    return sdlclib.active_host(cfg)


def invocation(e, host="claude"):
    """How the main session addresses the entry: the Agent/subagent_type or Skill name, for the host's tools.
    opencode registers the core agents and skills with an sdlc- prefix (sdlc-implementer, sdlc-analyze)."""
    oc = host == "opencode"
    if e["scope"] in ("project", "user") and host not in (e.get("hosts_visible") or [host]):
        return fallback_invocation(e, host)
    if e["kind"] == "agent":
        if e["scope"] == "core":
            return {"tool": "task" if oc else "Agent", "subagent_type": ("sdlc-" + e["name"]) if oc else "sdlc:%s" % e["name"]}
        if e["scope"] in ("project", "user"):
            return {"tool": "task" if oc else "Agent", "subagent_type": e["name"]}
        return {"tool": "task" if oc else "Agent", "subagent_type": "%s:%s" % (e["plugin"], e["name"])}
    if e["scope"] == "core":
        return {"tool": "skill" if oc else "Skill", "skill": ("sdlc-" + e["name"]) if oc else "sdlc:%s" % e["name"]}
    if e["scope"] in ("project", "user"):
        return {"tool": "skill" if oc else "Skill", "skill": e["name"]}
    return {"tool": "skill" if oc else "Skill", "skill": "%s:%s" % (e["plugin"], e["name"])}


GENERIC_AGENT = {"claude": "general-purpose", "opencode": "general", "codex": "general-purpose"}


def fallback_invocation(e, host):
    """The entry has no copy the host can read (run `/sdlc:adopt --sync-hosts` to create one). Plan 003, step 5:
    an agent runs as a generic subagent whose prompt is the body of the source file; a skill is followed from its file."""
    oc = host == "opencode"
    log = "fallback: %s %s has no %s copy; running it from %s" % (e["kind"], e["ref"], host, e["path"])
    if e["kind"] == "agent":
        return {"tool": "task" if oc else "Agent", "subagent_type": GENERIC_AGENT.get(host, "general-purpose"), "fallback": True,
                "prompt_file": e["path"], "log": log,
                "note": "Read the file, drop its frontmatter, and pass the rest as the subagent's instructions before the brief. "
                        "Record the log line in the run log."}
    return {"tool": "read", "fallback": True, "follow_file": e["path"], "log": log,
            "note": "Read the file and follow its instructions in the main session. Record the log line in the run log."}


def config_refs(cfg):
    """Every roster reference the config makes: [(where, ref)]."""
    ext = (cfg or {}).get("extensions") or {}
    refs = []
    for i, t in enumerate(ext.get("triggers") or []):
        refs.append(("extensions.triggers[%d].agent" % i, t.get("agent")))
    for key, items in (ext.get("step_hooks") or {}).items():
        for i, item in enumerate(items or []):
            if isinstance(item, str) and not item.startswith("run:"):
                refs.append(("extensions.step_hooks.%s[%d]" % (key, i), item))
    for i, r in enumerate(((cfg or {}).get("review") or {}).get("extra_reviewers") or []):
        refs.append(("review.extra_reviewers[%d]" % i, r))
    return refs


def build_roster(project, cfg, home=None):
    """The roster for a run: everything found (roster auto) or core plus what the config names (manual)."""
    everything = discover(project, home)
    mode = ((cfg or {}).get("extensions") or {}).get("roster", "auto")
    if mode != "manual":
        return everything
    wanted = {r for _where, r in config_refs(cfg) if r}
    return [e for e in everything if e["scope"] == "core" or e["ref"] in wanted]


# ------------------------------------------------------------------ triggers

def glob_to_regex(pattern):
    """`*` matches within one path segment, `**` across segments, `**/` also matches nothing, `?` one character."""
    i, out, n = 0, "", len(pattern)
    while i < n:
        c = pattern[i]
        if c == "*":
            if pattern[i:i + 3] == "**/":
                out += "(?:.*/)?"
                i += 3
                continue
            if pattern[i:i + 2] == "**":
                out += ".*"
                i += 2
                continue
            out += "[^/]*"
        elif c == "?":
            out += "[^/]"
        else:
            out += re.escape(c)
        i += 1
    return re.compile("^" + out + "$")


def glob_match(pattern, path):
    p = pattern.lstrip("./") if pattern.startswith("./") else pattern
    return bool(glob_to_regex(p).match(path.replace(os.sep, "/").lstrip("/")))


def match_triggers(cfg, files, step=None):
    out = []
    for t in ((cfg or {}).get("extensions") or {}).get("triggers") or []:
        steps = t.get("steps") or []
        if step is not None and steps and step not in [state.resolve_step(s) for s in steps]:
            continue
        hit = sorted({f for f in files for p in t.get("paths", []) if glob_match(p, f)})
        if hit:
            out.append({"agent": t["agent"], "steps": steps, "paths": t["paths"], "files": hit})
    return out


def tokens(text):
    return {w for w in re.findall(r"[a-z][a-z0-9]{2,}", (text or "").lower()) if w not in STOPWORDS}


def suggest(text, roster, limit=3):
    """Rank custom entries by shared words between `text` and their name and description. A hint for the planner only."""
    want = tokens(text)
    scored = []
    for e in roster:
        if e["scope"] == "core":
            continue
        have = tokens(e["name"].replace("-", " ") + " " + e["description"])
        shared = sorted(want & have)
        if len(shared) >= 2:
            scored.append((len(shared), e, shared))
    scored.sort(key=lambda s: (-s[0], s[1]["ref"]))
    return [{"ref": e["ref"], "kind": e["kind"], "score": n, "matched": shared, "description": e["description"]}
            for n, e, shared in scored[:limit]]


def select(cfg, roster, step, files, text=None):
    host = host_of(cfg)
    trig = []
    for m in match_triggers(cfg, files, step):
        e = resolve(m["agent"], roster, host)
        trig.append(dict(m, found=e is not None, invoke=invocation(e, host) if e else None))
    return {"step": state.resolve_step(step), "triggered": trig, "suggested": suggest(text, roster) if text else []}


# ------------------------------------------------------------------ step hooks

def step_hooks(cfg, step, when, roster):
    step = state.resolve_step(step)
    host = host_of(cfg)
    hooks = ((cfg or {}).get("extensions") or {}).get("step_hooks") or {}
    items = list(hooks.get("%s_%s" % (when, step)) or [])
    if "%s_%d" % (when, state.position(step)) in hooks:  # a numeric key is a position in the current flow
        items += hooks["%s_%d" % (when, state.position(step))]
    out = []
    for raw in items:
        if isinstance(raw, str) and raw.startswith("run:"):
            out.append({"raw": raw, "type": "run", "command": raw[4:].strip()})
            continue
        e = resolve(raw, roster, host)
        if e is None:
            out.append({"raw": raw, "type": "missing", "error": "not found in the roster"})
        else:
            out.append({"raw": raw, "type": e["kind"], "invoke": invocation(e, host), "path": e["path"]})
    return out


# ------------------------------------------------------------------ checks

def check_refs(cfg, roster):
    """Problems with extension settings that need the file system. [{level, where, message}]"""
    problems = []
    places = (".opencode/, ~/.config/opencode/ and installed plugins" if host_of(cfg) == "opencode"
              else ".claude/, ~/.claude/ and installed plugins")
    for where, ref in config_refs(cfg):
        if not isinstance(ref, str) or not REF_RE.match(ref):
            problems.append({"level": "error", "where": where, "message": "'%s' is not a <scope>:<name> reference" % ref})
        elif resolve(ref, roster) is None:
            problems.append({"level": "warn", "where": where,
                             "message": "'%s' not found (looked in %s)" % (ref, places)})
    return problems


def check_hook_keys(cfg):
    """Config-only checks of extensions.step_hooks and triggers. Used by sdlclib.check_config too."""
    problems = []
    ext = (cfg or {}).get("extensions") or {}
    for key, items in (ext.get("step_hooks") or {}).items():
        m = HOOK_KEY_RE.match(key)
        alias = None
        if m:
            try:
                alias = state.resolve_step(m.group(2))
            except state.StateError:
                pass
        if not alias:
            problems.append(("error", "extensions.step_hooks.%s" % key, "key must be before_<step> or after_<step>, step being an alias (%s)" % ", ".join(state.ORDER)))
        elif m.group(2).isdigit():
            problems.append(("warn", "extensions.step_hooks.%s" % key, "numbers are positions and shift when steps change; use %s_%s" % (m.group(1), alias)))
        for i, item in enumerate(items or []):
            if item.strip() in ("run:", ""):
                problems.append(("error", "extensions.step_hooks.%s[%d]" % (key, i), "empty hook"))
            elif not item.startswith("run:") and not REF_RE.match(item):
                problems.append(("error", "extensions.step_hooks.%s[%d]" % (key, i),
                                 "'%s' must be <scope>:<name> or run:<command>" % item))
    for i, t in enumerate(ext.get("triggers") or []):
        for s in t.get("steps") or []:
            try:
                alias = state.resolve_step(s)
            except state.StateError:
                problems.append(("error", "extensions.triggers[%d].steps" % i, "'%s' is not a step alias (%s)" % (s, ", ".join(state.ORDER))))
                continue
            if isinstance(s, int):
                problems.append(("warn", "extensions.triggers[%d].steps" % i, "numbers are positions and shift when steps change; use '%s'" % alias))
    return problems


# ------------------------------------------------------------------ cli

def load_cfg(project):
    import cfg as cfgmod
    return cfgmod.load_config(project)


def files_arg(a):
    files = [f for f in (a.files or "").split(",") if f]
    if a.files_from:
        with open(a.files_from, encoding="utf-8") as fh:
            files += [l.strip() for l in fh if l.strip()]
    return files


def emit(obj):
    json.dump(obj, sys.stdout, indent=2)
    print()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["discover", "build", "select", "hooks", "resolve", "check"])
    ap.add_argument("--project", default=".")
    ap.add_argument("--home")
    ap.add_argument("--run")
    ap.add_argument("--step")
    ap.add_argument("--when", choices=["before", "after"])
    ap.add_argument("--files")
    ap.add_argument("--files-from")
    ap.add_argument("--text")
    ap.add_argument("--ref", action="append", default=[])
    a = ap.parse_args(argv)
    project = os.path.abspath(a.project)
    try:
        if a.command == "discover":
            emit({"roster": discover(project, a.home)})
            return 0
        cfg = load_cfg(project)
        roster = build_roster(project, cfg, a.home)
        if a.command == "build":
            if not a.run:
                print("--run is required", file=sys.stderr)
                return 1
            problems = check_refs(cfg, roster)
            doc = {"roster": roster, "triggers": [dict(t, found=resolve(t["agent"], roster) is not None)
                                                   for t in ((cfg.get("extensions") or {}).get("triggers") or [])],
                   "problems": problems}
            with open(os.path.join(a.run, "roster.json"), "w", encoding="utf-8") as fh:
                json.dump(doc, fh, indent=2)
                fh.write("\n")
            custom = [e["ref"] for e in roster if e["scope"] != "core"]
            emit({"saved": os.path.join(a.run, "roster.json"), "core": sum(1 for e in roster if e["scope"] == "core"),
                  "custom": custom, "triggers": len(doc["triggers"]), "problems": problems})
            return 0
        if a.command == "select":
            if a.step is None:
                print("--step is required", file=sys.stderr)
                return 1
            res = select(cfg, roster, a.step, files_arg(a), a.text)
            emit(res)
            return 2 if any(not t["found"] for t in res["triggered"]) else 0
        if a.command == "hooks":
            if a.step is None or not a.when:
                print("--step and --when are required", file=sys.stderr)
                return 1
            res = step_hooks(cfg, a.step, a.when, roster)
            emit({"step": state.resolve_step(a.step), "when": a.when, "hooks": res})
            return 2 if any(h["type"] == "missing" for h in res) else 0
        if a.command == "resolve":
            host = host_of(cfg)
            found = [(r, resolve(r, roster, host)) for r in a.ref]
            emit({"refs": [dict(ref=r, found=e is not None, invoke=invocation(e, host) if e else None, path=e["path"] if e else None)
                           for r, e in found]})
            return 2 if any(e is None for _r, e in found) else 0
        problems = check_refs(cfg, roster) + [{"level": l, "where": w, "message": m} for l, w, m in check_hook_keys(cfg)]
        emit({"problems": problems, "roster_size": len(roster)})
        return 1 if any(p["level"] == "error" for p in problems) else 0
    except (OSError, sdlclib.YamlError) as exc:
        emit({"error": str(exc)})
        return 1


if __name__ == "__main__":
    sys.exit(main())
