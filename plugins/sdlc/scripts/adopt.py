#!/usr/bin/env python3
"""Backend for `/sdlc:adopt`: read the project's instruction file(s) and agents, propose a slimmer setup. Stdlib only.

Usage: python3 -I adopt.py propose --project DIR [--home DIR] [--include-user] [--write]
       python3 -I adopt.py propose --project DIR --sync-hosts [--apply] [--symlink]

--sync-hosts runs only the cross-host part (plan 003): which agents and skills each configured host cannot see, the files
hostsync would write and the fields with no mapping. It prints that part as JSON and changes nothing. After the user has
approved it, --apply (with --sync-hosts) writes the generated copies through hostsync; generated files carry the
`generated-by: sdlc-sync` marker and hand-written files are never overwritten. The full proposal contains the same part.

The instruction files follow the configured hosts: CLAUDE.md for claude, AGENTS.md for codex and opencode, both files when
hosts has both kinds (and CLAUDE.md as a fallback when there is no config yet).

Prints JSON: every section of each instruction file with a disposition (keep, move-to-config, covered-by-framework) and the
config area it belongs to, the agents with what overlaps the framework's core agents and what looks like a specialist worth
attaching with a trigger, facts found in the text (build commands, ticket prefixes, workflow files, Confluence space), and a
slimmed version of each instruction file. With --write the proposal goes to `.sdlc/adopt/`: `proposal.md` plus, per
instruction file, `<name minus .md>.slim.md` and the backup `<name>.orig`.

This script never edits an instruction file or an agent file and never deletes anything. Files under `.sdlc/adopt/` are the only writes.
Exit codes: 0 ok, 1 nothing to adopt (no instruction file and no agents) or usage error.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import init_config  # noqa: E402
import roster  # noqa: E402
import sdlclib  # noqa: E402

# area: (config area it belongs to, keywords). A heading counts three times.
AREAS = {
    "build": ("build", ["mvn", "maven", "gradle", "pytest", "npm test", "run tests", "unit test", "compile", "ruff", "checkstyle",
                        "build command", "test command", "lint"]),
    "deploy": ("deploy", ["deploy", "workflow_dispatch", "gh workflow", "staging", "github actions", "pipeline", "release", "environment"]),
    "tickets": ("tickets", ["jira", "ticket", "branch name", "branch naming", "issue key", "key prefix"]),
    "commits": ("vcs", ["commit message", "conventional commit", "commit style", "commit format", "co-authored"]),
    "pr": ("vcs", ["pull request", "pr template", "pr description"]),
    "docs": ("docs", ["confluence", "documentation", "adr", "docs/", "wiki"]),
    "review": ("review", ["code review", "review checklist", "style guide", "reviewer", "checkstyle", "pep 8", "psr-12", "per-cs"]),
    "agents": ("extensions", ["subagent", "sub-agent", "agent", "delegate", ".claude/agents"]),
    "flow": ("framework flow", ["process", "workflow", "step 1", "approval", "approve", "gate", "before committing", "definition of done",
                                "plan first", "ask before", "never commit", "do not commit"]),
}
MOVE_AT = 2
CORE_ALIASES = {
    "reviewer": "reviewer", "code-reviewer": "reviewer", "code-review": "reviewer", "review": "reviewer", "pr-reviewer": "reviewer",
    "implementer": "implementer", "developer": "implementer", "coder": "implementer", "engineer": "implementer",
    "test-writer": "test-writer", "tester": "test-writer", "qa": "test-writer", "test-engineer": "test-writer",
    "researcher": "researcher", "research": "researcher", "explorer": "researcher",
    "requirements-analyst": "requirements-analyst", "analyst": "requirements-analyst", "business-analyst": "requirements-analyst",
    "autotest-analyst": "autotest-analyst",
}
GENERIC_PREFIXES = {"UTF", "SHA", "ISO", "HTTP", "TLS", "RFC", "AES", "RSA", "MD", "CVE", "PEP", "JDK", "JSR", "WCAG"}
BUILD_CMD = re.compile(r"^(?:\$\s*)?((?:\./)?mvnw?|(?:\./)?gradlew?|pytest|python3?\s+-m\s+(?:pytest|ruff|unittest)|ruff|npm\s+(?:run\s+)?\w+|make\s+\w+|composer\s+\w+|phpunit|phpcs)\b.*$")


def read_text(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return None


# ------------------------------------------------------------------ CLAUDE.md

def split_sections(text):
    """Chunks at every markdown heading outside code fences. The text before the first heading is its own chunk."""
    chunks, cur, fence = [], {"title": None, "level": 0, "start": 1, "lines": []}, False
    for n, line in enumerate(text.split("\n"), 1):
        if line.lstrip().startswith("```"):
            fence = not fence
        m = None if fence else re.match(r"^(#{1,6})\s+(.*\S)\s*$", line)
        if m:
            chunks.append(cur)
            cur = {"title": m.group(2), "level": len(m.group(1)), "start": n, "lines": [line]}
        else:
            cur["lines"].append(line)
    chunks.append(cur)
    out = []
    for c in chunks:
        body = "\n".join(c["lines"]).rstrip("\n")
        if c["title"] is None and not body.strip():
            continue
        out.append({"title": c["title"], "level": c["level"], "start": c["start"], "text": body,
                    "lines": len([l for l in c["lines"] if l.strip()])})
    return out


def score_chunk(title, text):
    low_t, low_b = (title or "").lower(), text.lower()
    scores = {}
    for area, (_target, words) in AREAS.items():
        s = sum(3 * low_t.count(w) + low_b.count(w) for w in words)
        if s:
            scores[area] = s
    return scores


def classify_chunk(chunk):
    """Disposition for one section: keep, move-to-config or covered-by-framework."""
    if chunk["title"] is None or chunk["level"] == 1 and chunk["lines"] <= 4:
        return {"disposition": "keep", "area": None, "reason": "introduction"}
    scores = score_chunk(chunk["title"], chunk["text"])
    if not scores:
        return {"disposition": "keep", "area": None, "reason": "project knowledge: no framework area matches"}
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    top_area, top = ranked[0]
    if top < MOVE_AT or (len(ranked) > 1 and ranked[1][1] == top):
        why = "unclear which area it belongs to" if top >= MOVE_AT else "too little overlap with a framework area"
        return {"disposition": "keep", "area": None, "reason": why, "scores": scores}
    target = AREAS[top_area][0]
    if top_area == "flow":
        return {"disposition": "covered-by-framework", "area": target, "reason": "process rules the framework's gates and /sdlc:run already enforce",
                "scores": scores}
    return {"disposition": "move-to-config", "area": target, "reason": "facts that belong in .sdlc/config.yaml (%s)" % target, "scores": scores}


def extract_hints(text):
    hints = {"build_commands": [], "ticket_prefixes": [], "workflows": [], "confluence": None}
    in_code = False
    for line in text.split("\n"):
        if line.lstrip().startswith("```"):
            in_code = not in_code
            continue
        cands = [line.strip()] if in_code else re.findall(r"`([^`]+)`", line)
        for cand in cands:
            m = BUILD_CMD.match(cand.strip())
            if m and cand.strip() not in [h["command"] for h in hints["build_commands"]]:
                c = cand.strip().lstrip("$ ").strip()
                low = c.lower()
                guess = "lint" if re.search(r"ruff|checkstyle|phpcs|lint", low) else \
                    "test" if re.search(r"test|pytest|phpunit|unittest", low) else \
                    "build" if re.search(r"build|package|install|compile|verify", low) else "unknown"
                hints["build_commands"].append({"command": c, "guess": guess})
    prefixes = {}
    for m in re.finditer(r"\b([A-Z][A-Z0-9]{1,9})-\d+\b", text):
        if m.group(1) not in GENERIC_PREFIXES:
            prefixes[m.group(1)] = prefixes.get(m.group(1), 0) + 1
    hints["ticket_prefixes"] = [p for p, _ in sorted(prefixes.items(), key=lambda kv: (-kv[1], kv[0]))]
    for m in re.finditer(r"(?:\.github/workflows/|gh workflow run\s+)([\w.-]+\.ya?ml)", text):
        if m.group(1) not in hints["workflows"]:
            hints["workflows"].append(m.group(1))
    m = re.search(r"https?://([\w.-]+)/wiki/spaces/(\w+)", text)
    if m:
        hints["confluence"] = {"site": m.group(1), "space": m.group(2)}
    return hints


def slim_text(sections, block, moved, md_name):
    keep = [c["text"] for c, d in sections if d["disposition"] == "keep"]
    out = "\n\n".join(keep).strip("\n")
    if block:
        out = (out + "\n\n" if out else "") + block.strip("\n")
    else:
        out = (out + "\n\n" if out else "") + "<!-- run /sdlc:init to add the SDLC block here -->"
    if moved:
        out += "\n\n<!-- sdlc:adopt: removed from this file (originals in .sdlc/adopt/%s.orig): %s -->" % (md_name, "; ".join(moved))
    return out.rstrip("\n") + "\n"


# ------------------------------------------------------------------ agents

def normalize_name(name):
    return re.sub(r"[^a-z0-9-]", "-", name.lower()).strip("-")


def analyze_agent(e, core, text):
    name = normalize_name(e["name"])
    core_hit = CORE_ALIASES.get(name)
    desc_tokens = roster.tokens(e["description"])
    if not core_hit:
        best = max(((len(desc_tokens & roster.tokens(c["description"])), c["name"]) for c in core), default=(0, None))
        if best[0] >= 5:
            core_hit = best[1]
    globs = sorted({g for g in re.findall(r"[\w./-]*\*[\w./*-]*", text) if "/" in g or g.startswith("*.")})
    facts = extract_hints(text)
    embedded = []
    if facts["build_commands"]:
        embedded.append("build commands: " + ", ".join(h["command"] for h in facts["build_commands"][:3]))
    if facts["ticket_prefixes"]:
        embedded.append("ticket prefixes: " + ", ".join(facts["ticket_prefixes"][:3]))
    if re.search(r"/(?:Users|home)/\w+", text):
        embedded.append("absolute local paths")
    if re.search(r"https?://", text):
        embedded.append("URLs")
    reviewish = bool(re.search(r"review|audit|security", name + " " + e["description"].lower()))
    out = {"ref": e["ref"], "name": e["name"], "scope": e["scope"], "path": e["path"], "description": e["description"],
           "lines": len([l for l in text.split("\n") if l.strip()]), "overlaps_core": core_hit,
           "embedded_facts": embedded, "path_patterns": globs}
    if core_hit:
        out["disposition"] = "overlaps-core"
        out["advice"] = ("The framework's sdlc:%s does this generically. Keep this agent only if it holds project rules the core agent "
                         "lacks; move facts such as commands and prefixes into config, and consider retiring it yourself." % core_hit)
    else:
        out["disposition"] = "attach"
        if reviewish:
            out["suggest"] = {"review.extra_reviewers": e["ref"]}
        if globs:
            out["suggest_trigger"] = {"paths": globs[:5], "agent": e["ref"], "steps": ["implement", "review"]}
        out["advice"] = ("A specialist the framework does not replace. Attach it with a trigger on the paths it owns%s."
                         % (" or as an extra reviewer" if reviewish else ""))
    return out


# ------------------------------------------------------------------ proposal

def hostsync_pending(project, cfg, home):
    import hostsync
    ch = hostsync.cross_host(project, cfg or {}, home)
    return bool(ch["invisible"] or ch["files"])


def propose(project, home=None, include_user=False):
    cfg_path = os.path.join(project, ".sdlc", "config.yaml")
    cfg = None
    if os.path.isfile(cfg_path):
        try:
            cfg = sdlclib.load_file(cfg_path)
        except (sdlclib.YamlError, OSError):
            cfg = None
    # every instruction file of the configured hosts: CLAUDE.md for Claude, AGENTS.md for Codex and
    # opencode (init_config.instruction_files owns that mapping)
    found = []
    for name, style in init_config.instruction_files(sdlclib.hosts_of(cfg)):
        text = read_text(os.path.join(project, name))
        if text is not None:
            found.append((name, style, text))
    entries = [e for e in roster.discover(project, home, include_core=True)
               if e["kind"] == "agent" and (e["scope"] == "project" or e["scope"] == "core" or (include_user and e["scope"] == "user"))]
    core = [e for e in entries if e["scope"] == "core"]
    mine = [e for e in entries if e["scope"] != "core"]
    if not found and not mine and not hostsync_pending(project, cfg, home):
        return None
    result = {"project": project, "instruction_files": [n for n, _s, _t in found],
              "claude_md_files": [], "claude_md": None, "agents": [], "hints": {}, "answers_hint": {}, "notes": []}

    result["has_config"] = cfg is not None
    import hostsync
    result["cross_host"] = hostsync.cross_host(project, cfg or {}, home)

    pat = re.compile(re.escape(init_config.BLOCK_BEGIN.split(" (")[0]) + r".*?" + re.escape(init_config.BLOCK_END) + r"\n?", re.S)
    for name, style, text in found:
        claude_path = os.path.join(project, name)
        had_block = bool(pat.search(text))
        body = pat.sub("", text)
        sections = [(c, classify_chunk(c)) for c in split_sections(body)]
        moved = [c["title"] for c, d in sections if d["disposition"] != "keep" and c["title"]]
        block = init_config.render_claude_block(cfg, style) if cfg else None
        slim = slim_text(sections, block, moved, name)
        before = len([l for l in text.split("\n") if l.strip()])
        after = len([l for l in slim.split("\n") if l.strip()])
        entry = {"name": name,
                 "path": claude_path, "lines": before, "lines_after": after, "had_managed_block": had_block,
                 "sections": [{"title": c["title"] or "(top of file)", "line": c["start"], "lines": c["lines"], **d} for c, d in sections],
                 "slim": slim}
        result["claude_md_files"].append(entry)
        if result["claude_md"] is None:
            result["claude_md"] = entry  # the first file, for callers that expect one
        if before <= 40:
            result["notes"].append("%s is already short (%d lines): little to gain from slimming it." % (name, before))
    if result["claude_md_files"]:
        body = "\n".join(pat.sub("", t) for _n, _s, t in found)
        result["hints"] = extract_hints(body)
    for e in mine:
        result["agents"].append(analyze_agent(e, core, read_text(e["path"]) or ""))

    triggers = [a["suggest_trigger"] for a in result["agents"] if a.get("suggest_trigger")]
    extras = [a["suggest"]["review.extra_reviewers"] for a in result["agents"] if a.get("suggest")]
    if triggers or extras:
        ext = {}
        if triggers:
            ext["extensions"] = {"roster": "auto", "triggers": triggers}
        if extras:
            ext["review"] = {"extra_reviewers": extras}
        result["answers_hint"] = ext
    return result


def render_report(res):
    files = res.get("claude_md_files") or ([res["claude_md"]] if res.get("claude_md") else [])
    written = (", the slim version and the backup of each of %s" % ", ".join(f["name"] for f in files)) if files else ""
    lines = ["# SDLC adopt: proposal", "",
             "Nothing was changed. This file%s is the only thing written." % written,
             ""]
    for cm in files:
        md_name = cm.get("name") or os.path.basename(cm["path"])
        lines += ["## %s (%d lines, slim version %d lines)" % (md_name, cm["lines"], cm["lines_after"]), "",
                  "| Section | Line | Lines | What to do | Why |", "|---|---|---|---|---|"]
        for s in cm["sections"]:
            what = {"keep": "keep", "move-to-config": "move to config: %s" % s["area"],
                    "covered-by-framework": "drop: framework covers it"}[s["disposition"]]
            lines.append("| %s | %d | %d | %s | %s |" % (s["title"], s["line"], s["lines"], what, s["reason"]))
        lines.append("")
    h = res.get("hints") or {}
    if any(h.get(k) for k in ("build_commands", "ticket_prefixes", "workflows", "confluence")):
        lines += ["## Facts found in the text (candidates for config, confirm each)", ""]
        for c in h.get("build_commands", []):
            lines.append("- build command (%s): `%s`" % (c["guess"], c["command"]))
        if h.get("ticket_prefixes"):
            lines.append("- ticket prefixes: " + ", ".join(h["ticket_prefixes"]))
        if h.get("workflows"):
            lines.append("- workflow files: " + ", ".join(h["workflows"]))
        if h.get("confluence"):
            lines.append("- Confluence: site `%(site)s`, space `%(space)s`" % h["confluence"])
        lines.append("")
    if res["agents"]:
        lines += ["## Agents", "", "| Agent | Lines | Verdict | Advice |", "|---|---|---|---|"]
        for a in res["agents"]:
            verdict = ("overlaps sdlc:%s" % a["overlaps_core"]) if a["overlaps_core"] else "specialist"
            lines.append("| %s | %d | %s | %s |" % (a["ref"], a["lines"], verdict, a["advice"]))
        for a in res["agents"]:
            if a["embedded_facts"]:
                lines.append("")
                lines.append("`%s` embeds: %s. Move these to `.sdlc/config.yaml` or the project docs." % (a["ref"], "; ".join(a["embedded_facts"])))
        lines.append("")
    ch = res.get("cross_host") or {}
    if ch.get("invisible") or ch.get("files") or ch.get("problem"):
        lines += ["## Other hosts (%s)" % ", ".join(ch["hosts"]), ""]
        if ch.get("problem"):
            lines += ["Cannot sync: %s." % ch["problem"], ""]
        else:
            lines.append("Source of truth: `%s`. Run `/sdlc:adopt --sync-hosts` to write the files below after you approve them." % ch["source_host"])
            lines.append("")
        for v in ch["invisible"]:
            lines.append("- %s `%s` is not visible to %s" % (v["kind"], v["ref"], ", ".join(v["hosts"])))
        for f in ch["files"]:
            lines.append("- would %s `%s` (%s for %s)" % (f["action"], f["path"], f["kind"], f["host"]))
        for u in ch["unmapped"]:
            lines.append("- no exact mapping, %s for %s: %s" % (u["name"], u["host"], u["note"]))
        lines.append("")
    if res.get("answers_hint"):
        lines += ["## Proposed config (not applied)", "", "```json", json.dumps(res["answers_hint"], indent=2), "```", ""]
    for n in res["notes"]:
        lines.append("Note: " + n)
    return "\n".join(lines).rstrip("\n") + "\n"


def write_files(project, res):
    d = os.path.join(project, ".sdlc", "adopt")
    os.makedirs(d, exist_ok=True)
    written = []

    def put(name, content):
        with open(os.path.join(d, name), "w", encoding="utf-8") as fh:
            fh.write(content)
        written.append(os.path.join(d, name))

    for cm in res.get("claude_md_files") or ([res["claude_md"]] if res.get("claude_md") else []):
        md_name = cm.get("name") or os.path.basename(cm["path"])
        base = md_name[:-3] if md_name.endswith(".md") else md_name
        put(md_name + ".orig", read_text(cm["path"]) or "")
        put(base + ".slim.md", cm["slim"])
    put("proposal.md", render_report(res))
    return written


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["propose"])
    ap.add_argument("--project", default=".")
    ap.add_argument("--home")
    ap.add_argument("--include-user", action="store_true", help="also analyse agents in ~/.claude/agents")
    ap.add_argument("--write", action="store_true", help="write the proposal files under .sdlc/adopt/")
    ap.add_argument("--sync-hosts", action="store_true", help="only the cross-host part: show what hostsync would write")
    ap.add_argument("--apply", action="store_true", help="with --sync-hosts: write the generated copies (after approval)")
    ap.add_argument("--symlink", action="store_true", help="with --sync-hosts: link skills instead of copying them")
    a = ap.parse_args(argv)
    project = os.path.abspath(a.project)
    if a.sync_hosts:
        import hostsync
        cfg = hostsync.load_cfg(project)
        res = hostsync.cross_host(project, cfg, a.home, a.symlink)
        if a.apply:
            if res["problem"]:
                print(json.dumps(res))
                return 1
            items, _p = hostsync.plan(project, cfg, a.symlink)
            res["written"] = [os.path.relpath(p, project) for p in hostsync.apply(items)]
        json.dump(res, sys.stdout, indent=2)
        print()
        return 1 if res["problem"] else 0
    res = propose(project, a.home, a.include_user)
    if res is None:
        print(json.dumps({"error": "no instruction file (CLAUDE.md or AGENTS.md) and no project agents: nothing to adopt. Run /sdlc:init instead."}))
        return 1
    if a.write:
        res["written"] = write_files(project, res)
    json.dump(res, sys.stdout, indent=2)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
