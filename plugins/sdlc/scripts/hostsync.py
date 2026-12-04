#!/usr/bin/env python3
"""Mirror the project's own agents and skills from the source host to the other configured hosts (plan 003, step 3).

  python3 -I hostsync.py [--project DIR] [--dry-run | --check] [--symlink] [--home DIR]

The source is `source_host` in .sdlc/config.yaml. Every other host in `hosts` gets a native copy marked
`generated-by: sdlc-sync` with the hash of its source. A hand-written file (no marker) is never overwritten.
Output is JSON. Exit codes: 0 in sync (or written), 1 usage or config problem, 3 --check found drift.
Anything with no equivalent in the target host is listed under `unmapped`, never guessed; the safe side
(read-only) is chosen when the source says nothing about tools. Stdlib only.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sdlclib  # noqa: E402
import roster  # noqa: E402

MARK = roster.GEN_MARKER
AGENT_DIR = {"claude": ".claude/agents", "opencode": ".opencode/agents", "codex": ".codex/agents"}
AGENT_EXT = {"claude": ".md", "opencode": ".md", "codex": ".toml"}
SKILL_DIR = {"claude": ".claude/skills", "opencode": ".opencode/skills", "codex": ".agents/skills"}
CLAUDE_READ = {"Read", "Grep", "Glob", "LS", "NotebookRead"}
CLAUDE_TOOL = {"Write": "write", "Edit": "edit", "MultiEdit": "edit", "Bash": "bash"}
OC_READ_TOOLS = {"read", "grep", "glob", "list"}


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


# ------------------------------------------------------------------ parse: any host to the neutral record

def split_front(text):
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", text, re.S)
    return (m.group(1), m.group(2)) if m else ("", text)


def parse_claude(path, text):
    raw, body = split_front(text)
    fm = roster.parse_frontmatter(text)
    tools = fm.get("tools")
    caps, unmapped = set(), []
    if tools is None:
        caps = {"read", "write", "edit", "bash"}  # no `tools` line: Claude gives the agent everything
    else:
        for t in [t.strip() for t in tools.split(",") if t.strip()]:
            if t in CLAUDE_READ:
                caps.add("read")
            elif t in CLAUDE_TOOL:
                caps.add(CLAUDE_TOOL[t])
            else:
                unmapped.append("tool %s" % t)
    return {"name": fm.get("name") or os.path.splitext(os.path.basename(path))[0], "description": fm.get("description", ""),
            "body": body, "caps": caps, "model": fm.get("model"), "unmapped": unmapped}


def parse_opencode(path, text):
    raw, body = split_front(text)
    fm = roster.parse_frontmatter(text)
    caps, unmapped = set(), []
    block = re.search(r"^tools:\s*\n((?:[ \t]+\S.*\n?)+)", raw + "\n", re.M)
    if block:
        for k, v in re.findall(r"^[ \t]+([\w*-]+):\s*(\w+)", block.group(1), re.M):
            if v != "true":
                continue
            if k in OC_READ_TOOLS:
                caps.add("read")
            elif k in ("write", "edit", "bash"):
                caps.add(k)
            else:
                unmapped.append("tool %s" % k)
    else:
        caps = {"read", "write", "edit", "bash"}
    return {"name": os.path.splitext(os.path.basename(path))[0], "description": fm.get("description", ""), "body": body,
            "caps": caps, "model": fm.get("model"), "unmapped": unmapped}


def toml_str(text, key):
    m = re.search(r'^%s\s*=\s*"""(.*?)"""' % key, text, re.S | re.M)
    if m:
        return m.group(1).strip("\n")
    m = re.search(r'^%s\s*=\s*"((?:[^"\\\n]|\\.)*)"' % key, text, re.M)
    return json.loads('"%s"' % m.group(1)) if m else None


def parse_codex(path, text):
    mode = toml_str(text, "sandbox_mode") or "read-only"
    caps = {"read"} if mode == "read-only" else {"read", "write", "edit", "bash"}
    return {"name": toml_str(text, "name") or os.path.splitext(os.path.basename(path))[0],
            "description": toml_str(text, "description") or "", "body": (toml_str(text, "developer_instructions") or "") + "\n",
            "caps": caps, "model": toml_str(text, "model"), "unmapped": []}


PARSE = {"claude": parse_claude, "opencode": parse_opencode, "codex": parse_codex}


# ------------------------------------------------------------------ render: the neutral record to a host

def model_for(rec, host, cfg, report):
    """Map a model alias through models_<host> when the alias is a configured role key; otherwise omit and report."""
    m = rec["model"]
    if not m or m == "inherit":
        return None
    table = cfg.get("models_%s" % host) or {}
    if m in table:
        return table[m]
    if host == "claude" and "/" not in m:
        return m
    report.append("model '%s' has no entry in models_%s; left out" % (m, host))
    return None


def marker_lines(src_hash):
    return ["generated-by: %s" % MARK, "source-hash: %s" % src_hash]


def render_claude(rec, src_hash, cfg, report):
    tools = ["Read", "Grep", "Glob"] + [t for t, c in (("Write", "write"), ("Edit", "edit"), ("Bash", "bash")) if c in rec["caps"]]
    lines = ["---", "name: %s" % rec["name"], "description: %s" % json.dumps(rec["description"]), "tools: %s" % ", ".join(tools)]
    model = model_for(rec, "claude", cfg, report)
    if model:
        lines.append("model: %s" % model)
    return "\n".join(lines + marker_lines(src_hash) + ["---", ""]) + rec["body"].lstrip("\n")


def render_opencode(rec, src_hash, cfg, report):
    lines = ["---", "description: %s" % json.dumps(rec["description"]), "mode: subagent"]
    model = model_for(rec, "opencode", cfg, report)
    if model:
        lines.append("model: %s" % model)
    lines.append("tools:")
    for tool in ("write", "edit", "bash"):
        lines.append("  %s: %s" % (tool, "true" if tool in rec["caps"] else "false"))
    return "\n".join(lines + marker_lines(src_hash) + ["---", ""]) + rec["body"].lstrip("\n")


def render_codex(rec, src_hash, cfg, report):
    writes = bool(rec["caps"] & {"write", "edit", "bash"})
    if "bash" in rec["caps"] and not rec["caps"] & {"write", "edit"}:
        report.append("Bash without Write/Edit becomes sandbox_mode workspace-write (Codex has no shell-only mode)")
    out = ["# generated-by: %s" % MARK, "# source-hash: %s" % src_hash, "name = %s" % json.dumps(rec["name"]),
           "description = %s" % json.dumps(rec["description"])]
    model = model_for(rec, "codex", cfg, report)
    if model:
        out.append("model = %s" % json.dumps(model))
    out.append('sandbox_mode = "%s"' % ("workspace-write" if writes else "read-only"))
    body = rec["body"].strip("\n").replace("\\", "\\\\").replace('"""', '\\"\\"\\"')
    out.append('developer_instructions = """\n%s\n"""' % body)
    return "\n".join(out) + "\n"


RENDER = {"claude": render_claude, "opencode": render_opencode, "codex": render_codex}


# ------------------------------------------------------------------ planning

def source_files(project, host):
    d = os.path.join(project, AGENT_DIR[host])
    ext = AGENT_EXT[host]
    return [os.path.join(d, f) for f in sorted(os.listdir(d)) if f.endswith(ext)] if os.path.isdir(d) else []


def plan_agents(project, cfg, source, targets):
    """[{action, host, path, content, report}] for every agent x target host."""
    out = []
    for spath in source_files(project, source):
        with open(spath, encoding="utf-8") as fh:
            text = fh.read()
        if roster.generated_marker(text)["generated"]:
            continue  # a generated file is never a source
        rec = PARSE[source](spath, text)
        src_hash = sha(text)
        for host in targets:
            report = ["no equivalent for %s" % u for u in rec["unmapped"]]
            content = RENDER[host](rec, src_hash, cfg, report)
            path = os.path.join(project, AGENT_DIR[host], rec["name"] + AGENT_EXT[host])
            out.append(dict(classify(path, content, src_hash), host=host, kind="agent", name=rec["name"], path=path,
                            content=content, report=report))
    return out


def classify(path, content, src_hash):
    if not os.path.exists(path):
        return {"action": "create"}
    with open(path, encoding="utf-8") as fh:
        have = fh.read()
    mark = roster.generated_marker(have)
    if not mark["generated"]:
        return {"action": "skip-handwritten"}
    if mark["source_hash"] != src_hash:
        return {"action": "update"}
    return {"action": "ok"} if have == content else {"action": "hand-edited"}


def skill_dirs(project, host):
    d = os.path.join(project, SKILL_DIR[host])
    return [os.path.join(d, n) for n in sorted(os.listdir(d)) if os.path.isfile(os.path.join(d, n, "SKILL.md"))] if os.path.isdir(d) else []


def with_marker(text, src_hash):
    raw, body = split_front(text)
    if not raw:
        return "---\n%s\n---\n%s" % ("\n".join(marker_lines(src_hash)), text)
    return "---\n%s\n%s\n---\n%s" % (raw, "\n".join(marker_lines(src_hash)), body)


def plan_skills(project, source, targets, symlink=False):
    """Skills are mirrored only to the folders the target hosts do not already read."""
    out = []
    readers = {os.path.normpath(".claude/skills"): {"claude", "opencode"}, ".opencode/skills": {"opencode"},
               ".agents/skills": {"codex", "opencode"}}
    for sdir in skill_dirs(project, source):
        name = os.path.basename(sdir)
        with open(os.path.join(sdir, "SKILL.md"), encoding="utf-8") as fh:
            text = fh.read()
        if roster.generated_marker(text)["generated"]:
            continue
        src_hash = sha(text)
        seen = set(readers[SKILL_DIR[source]])
        for host in sorted(targets, key=lambda h: h != "codex"):  # codex first: .agents/skills also serves opencode
            if host in seen:
                continue
            folder = SKILL_DIR[host]
            seen |= readers[folder]
            dest = os.path.join(project, folder, name)
            target_md = os.path.join(dest, "SKILL.md")
            content = with_marker(text, src_hash)
            if os.path.islink(dest):
                info = {"action": "ok" if os.path.realpath(dest) == os.path.realpath(sdir) else "skip-handwritten"}
            elif symlink and not os.path.exists(dest):
                info = {"action": "create"}
            else:
                info = classify(target_md, content, src_hash)
            out.append(dict(info, host=host, kind="skill", name=name, path=dest, source=sdir, content=content, report=[],
                            symlink=symlink))
    return out


def apply_item(item):
    if item["action"] not in ("create", "update"):
        return
    if item["kind"] == "agent":
        os.makedirs(os.path.dirname(item["path"]), exist_ok=True)
        with open(item["path"], "w", encoding="utf-8") as fh:
            fh.write(item["content"])
        return
    dest = item["path"]
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if item.get("symlink"):
        os.symlink(os.path.relpath(item["source"], os.path.dirname(dest)), dest)
        return
    os.makedirs(dest, exist_ok=True)
    for fn in os.listdir(item["source"]):
        src = os.path.join(item["source"], fn)
        out = os.path.join(dest, fn)
        if fn == "SKILL.md" or os.path.exists(out):
            continue
        if os.path.isdir(src):
            shutil.copytree(src, out)
        else:
            shutil.copy2(src, out)
    with open(os.path.join(dest, "SKILL.md"), "w", encoding="utf-8") as fh:
        fh.write(item["content"])


def plan(project, cfg, symlink=False):
    """Returns (items, problem). problem is a string when nothing can run."""
    hosts = sdlclib.hosts_of(cfg)
    if len(hosts) < 2:
        return [], None
    source = cfg.get("source_host")
    if not source:
        return [], "several hosts are configured but source_host is not set; run /sdlc:init --section identity"
    if source not in hosts:
        return [], "source_host '%s' is not one of hosts" % source
    targets = [h for h in hosts if h != source]
    return plan_agents(project, cfg, source, targets) + plan_skills(project, source, targets, symlink), None


def summarize(items, project):
    return [{k: i[k] for k in ("action", "kind", "host", "name")} | {"path": os.path.relpath(i["path"], project), "report": i["report"]}
            for i in items]


def load_cfg(project):
    import cfg as cfgmod
    return cfgmod.load_config(project)


def apply(items):
    """Write every create/update item. Returns the paths written."""
    done = []
    for i in items:
        if i["action"] in ("create", "update"):
            apply_item(i)
            done.append(i["path"])
    return done


def cross_host(project, cfg, home=None, symlink=False):
    """The cross-host section of the adopt proposal: what each host cannot see, the files a sync would write, the unmapped fields."""
    hosts = sdlclib.hosts_of(cfg)
    if len(hosts) < 2:
        return {"hosts": hosts, "source_host": cfg.get("source_host"), "invisible": [], "files": [], "unmapped": [], "problem": None}
    items, problem = plan(project, cfg, symlink)
    ros = roster.discover(project, home, include_core=False)
    return {"hosts": hosts, "source_host": cfg.get("source_host"), "problem": problem,
            "invisible": [{"ref": e["ref"], "kind": e["kind"], "hosts": m}
                          for e, m in roster.invisible_hosts(ros, hosts) if e["scope"] == "project"],
            "files": [i for i in summarize(items, project) if i["action"] in ("create", "update")],
            "unmapped": [{"name": i["name"], "host": i["host"], "note": r} for i in items for r in i["report"]]}


def doctor_findings(project, cfg, home=None):
    """Read-only checks for /sdlc:doctor: [{level, where, message, fix}]. Nothing for a single-host project."""
    hosts = sdlclib.hosts_of(cfg)
    if len(hosts) < 2:
        return []
    fix = "/sdlc:adopt --sync-hosts"
    out = []
    ros = roster.discover(project, home, include_core=False)
    hidden = {}
    for e, missing in roster.invisible_hosts(ros, hosts):
        if e["scope"] != "project":
            continue
        if e["kind"] == "agent":
            hidden[e["name"]] = missing
        out.append({"level": "warn", "where": "hosts.%s" % e["ref"],
                    "message": "%s '%s' is not visible to %s" % (e["kind"], e["name"], ", ".join(missing)), "fix": fix})
    for where, ref in roster.config_refs(cfg):
        if isinstance(ref, str) and ref.startswith("project:") and ref[8:] in hidden:
            out.append({"level": "error", "where": where,
                        "message": "%s refers to an agent that %s cannot see" % (ref, ", ".join(hidden[ref[8:]])), "fix": fix})
    items, problem = plan(project, cfg)
    for i in items:
        label = "%s %s for %s (%s)" % (i["kind"], i["name"], i["host"], os.path.relpath(i["path"], project))
        if i["action"] == "update":
            out.append({"level": "warn", "where": "hosts.sync", "message": "generated %s is stale against its source" % label, "fix": fix})
        elif i["action"] == "hand-edited":
            out.append({"level": "warn", "where": "hosts.sync",
                        "message": "generated %s was edited by hand; the next sync overwrites it" % label,
                        "fix": "move the edit to the source file, or delete the marker to keep it hand-written"})
        for note in i["report"]:
            out.append({"level": "info", "where": "hosts.sync", "message": "%s: %s" % (label, note)})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", default=".")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--symlink", action="store_true", help="link skills instead of copying them")
    a = ap.parse_args(argv)
    project = os.path.abspath(a.project)
    try:
        cfg = load_cfg(project)
    except (OSError, sdlclib.YamlError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 1
    items, problem = plan(project, cfg, a.symlink)
    if problem:
        print(json.dumps({"error": problem}))
        return 1
    drift = [i for i in items if i["action"] in ("create", "update", "hand-edited")]
    if not (a.dry_run or a.check):
        apply(items)
    summary = summarize(items, project)
    print(json.dumps({"mode": "check" if a.check else "dry-run" if a.dry_run else "write", "items": summary}, indent=2))
    return 3 if a.check and drift else 0


if __name__ == "__main__":
    sys.exit(main())
