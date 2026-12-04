#!/usr/bin/env python3
"""Backend for `/sdlc:init`: build, validate and write `.sdlc/config.yaml` and its companions.

The interview (in the skill) collects answers; this script does the deterministic part:
detect -> defaults -> merge answers -> resolve presets -> validate -> diff or write.

Usage:
  python3 -I init_config.py --project DIR [--answers FILE|-] [--section NAME] [--dry-run] [--force]

Answers file: JSON, a partial config in the same shape as config.yaml, plus optional keys
  "_local":        mapping written to .sdlc/config.local.yaml (machine-specific values)
  "_commit_style": "ticket-prefix" | "conventional" | "plain" (overrides detection)
  "vcs": {"commit_format": "short"} (default: subject plus at most one short sentence) | "full" (free body)

Sections (for --section): identity, tracker, docs, build, deploy, conventions, review, autotests, extensions, autonomy.
An answer for deploy, review, autotests, extensions, gates or models replaces the whole block (it is not merged with detected defaults).
Nothing outside .sdlc/, docs dirs from config, .gitignore and the managed CLAUDE.md / AGENTS.md block is touched.
Exit code: 0 ok, 1 invalid config, 2 usage or refusal.
"""
import argparse
import difflib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sdlclib  # noqa: E402
import detect as detect_mod  # noqa: E402

SECTIONS = {
    "identity": ["hosts", "host", "source_host", "project"],
    "tracker": ["tickets"],
    "docs": ["docs"],
    "build": ["build"],
    "deploy": ["deploy"],
    "conventions": ["vcs"],
    "review": ["review"],
    "autotests": ["autotests"],
    "extensions": ["extensions"],
    "autonomy": ["gates", "models"],
}
# Blocks the interview answers completely: an answer replaces the detected defaults instead of merging into them.
REPLACED_BLOCKS = ("deploy", "review", "autotests", "extensions", "gates", "models")
BLOCK_BEGIN = "<!-- sdlc:begin (managed by /sdlc:init; edits are overwritten) -->"
BLOCK_END = "<!-- sdlc:end -->"
TEMPLATES_COPIED = ["review.md", "ticket.md"]


def plugin_path(*parts):
    return os.path.join(sdlclib.plugin_root(), *parts)


def read_text(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return None


# ------------------------------------------------------------------ defaults

def build_defaults(facts):
    langs = facts["languages"]
    git = facts["git"]
    prefixes = git.get("ticket_prefixes", []) if git.get("is_repo") else []
    cfg = {"schema": sdlclib.SCHEMA_VERSION, "hosts": ["claude"],
           "project": {"name": facts["name"], "languages": langs}}

    trackers = ["jira"] if prefixes else (["github"] if git.get("github_repo") else [])
    tickets = {"trackers": trackers, "primary": trackers[0] if trackers else None,
               "prefixes": prefixes[:3], "branch_pattern": "{type}/{key}-{slug}"}
    if "jira" in trackers:
        tickets["jira"] = {"site": None, "default_project": prefixes[0]}
    cfg["tickets"] = tickets

    cfg["docs"] = {"local": {"root": "docs", "plans": "docs/plans", "plans_in_git": True, "decisions": "docs/decisions"},
                   "read": ["docs/**"], "write": ["docs/**"], "confluence": {"enabled": False}}

    builds = facts["builds"]
    if builds:
        b = builds[0]
        preset_file = plugin_path("presets", "build", "%s.yaml" % b["tool"])
        if os.path.isfile(preset_file):
            preset = sdlclib.load_file(preset_file)
            runner = b.get("runner", "mvn")
            cmds = {k: v.replace("{mvn}", runner) for k, v in preset["commands"].items()}
            if b["tool"] == "python" and not b.get("has_ruff"):
                cmds["lint"] = None
            cfg["build"] = {"tool": b["tool"], "commands": cmds}
        else:
            cfg["build"] = {"tool": "custom",
                            "commands": {"build": None, "test": None, "test_single": None, "lint": None, "coverage": None}}

    workflows = facts.get("github_workflows", [])
    if workflows:
        preset = sdlclib.load_file(plugin_path("presets", "deploy", "github-actions.yaml"))
        preset["workflow"] = next((w for w in workflows if "deploy" in w), workflows[0])
        cfg["deploy"] = preset
    else:
        cfg["deploy"] = sdlclib.load_file(plugin_path("presets", "deploy", "none.yaml"))

    cfg["vcs"] = {"base_branch": git.get("base_branch") or "main",
                  "commit_template": ".sdlc/templates/commit.md",
                  "commit_format": "short",
                  "pr_template": facts.get("pr_template") or ".sdlc/templates/pr.md"}

    cfg["review"] = {"styleguides": {l: "bundled" for l in langs}, "adversarial_pass": True}
    tools = {}
    for b in builds:
        if b["tool"] == "maven":
            tools["java"] = ["checkstyle"]
        elif b["tool"] == "python" and b.get("has_ruff"):
            tools["python"] = ["ruff"]
    if tools:
        cfg["review"]["tools"] = tools
    cfg["autotests"] = {"location": "none", "read_only": True}
    cfg["extensions"] = {"roster": "auto"}
    cfg["gates"] = {"mode": "strict", "disabled": [], "guard": True, "docs_guard": True}
    return cfg


# ------------------------------------------------------------------ rendered files

def render_commit_template(style, fmt="short"):
    text = read_text(plugin_path("templates", "commit-full.md" if fmt == "full" else "commit.md"))
    subject = {
        "ticket-prefix": "{key}: <imperative summary, 72 characters max>",
        "conventional": "<type>(<scope>): <imperative summary, 72 characters max>",
    }.get(style, "<Imperative summary, 72 characters max>")
    footer = "" if style == "ticket-prefix" else "Refs: {key}"
    text = text.replace("{{SUBJECT_FORMAT}}", subject).replace("{{TICKET_FOOTER}}", footer)
    return text.rstrip() + "\n"


def instruction_files(hosts):
    """Project instruction files that get the managed block, with their host's command style:
    CLAUDE.md (Claude Code), AGENTS.md (Codex, opencode). AGENTS.md is written once; when Codex and opencode are
    both configured the block uses the Codex style (colon names), since the two share one file."""
    if isinstance(hosts, str):
        hosts = sdlclib.LEGACY_HOSTS.get(hosts, [])
    out = []
    if "claude" in hosts:
        out.append(("CLAUDE.md", "claude"))
    if "codex" in hosts:
        out.append(("AGENTS.md", "codex"))
    elif "opencode" in hosts:
        out.append(("AGENTS.md", "opencode"))
    return out


def render_claude_block(cfg, style="claude"):
    dash = style == "opencode"  # opencode commands use a dash, Claude and Codex a colon
    doctor, run, review, verify = ("/sdlc-doctor", "/sdlc-run", "/sdlc-review", "/sdlc-verify") if dash \
        else ("/sdlc:doctor", "/sdlc:run", "/sdlc:review", "/sdlc:verify")
    test = (cfg.get("build", {}).get("commands") or {}).get("test")
    lines = [
        BLOCK_BEGIN,
        "## SDLC framework",
        "- Config: `.sdlc/config.yaml`. Check it with `%s`." % doctor,
        "- Flow: `%s <ticket|text>`. Each step also runs alone (`%s`, `%s`, ...)." % (run, review, verify),
        "- Run folders: `%s/<TICKET>-<slug>/`; state is in `state.json`." % cfg.get("docs", {}).get("local", {}).get("plans", "docs/plans"),
        "- Commit, push, deploy, PR and ticket creation happen only after the matching gate is approved.",
    ]
    if test:
        lines.append("- Test: `%s`. Base branch: `%s`." % (test, cfg.get("vcs", {}).get("base_branch", "main")))
    lines.append(BLOCK_END)
    return "\n".join(lines) + "\n"


def merge_claude_md(existing, block):
    if existing is None:
        return block
    pattern = re.compile(re.escape(BLOCK_BEGIN.split(" (")[0]) + r".*?" + re.escape(BLOCK_END) + r"\n?", re.S)
    if pattern.search(existing):
        return pattern.sub(lambda _m: block, existing, count=1)
    return existing.rstrip("\n") + "\n\n" + block


# ------------------------------------------------------------------ planning changes

def plan_changes(project, cfg, answers, facts, section, force):
    """Return (changes, notes). change = {path, content, action}. Never touches the disk."""
    changes, notes = [], []
    root = os.path.join(project, ".sdlc")
    cfg_path = os.path.join(root, "config.yaml")
    existing = read_text(cfg_path)

    if section:
        if existing is None:
            raise SystemExit("--section needs an existing .sdlc/config.yaml: run init without --section first")
        merged = sdlclib.loads(existing)
        for key in SECTIONS[section]:
            if key in cfg:
                merged[key] = cfg[key]
        cfg = merged
    elif existing is not None and not force:
        raise SystemExit("refusing to overwrite existing .sdlc/config.yaml: use --section NAME or --force")

    header = "# SDLC framework config (schema %d). Validate with /sdlc:doctor.\n" % sdlclib.SCHEMA_VERSION
    content = header + sdlclib.dumps(cfg)
    changes.append({"path": cfg_path, "content": content, "action": "update" if existing else "create"})

    local = answers.get("_local")
    if local:
        lp = os.path.join(root, "config.local.yaml")
        old = read_text(lp)
        merged_local = sdlclib.deep_merge(sdlclib.loads(old) if old else {}, local)
        changes.append({"path": lp, "content": "# Machine-specific values. Not committed.\n" + sdlclib.dumps(merged_local),
                        "action": "update" if old else "create"})

    wanted = []
    vcs = cfg.get("vcs", {})
    style = answers.get("_commit_style") or facts["git"].get("commit_style", "plain")
    if (not section or section == "conventions") and vcs.get("commit_template") == ".sdlc/templates/commit.md":
        wanted.append(("commit.md", render_commit_template(style, vcs.get("commit_format", "short"))))
    if (not section or section == "conventions") and vcs.get("pr_template") == ".sdlc/templates/pr.md":
        wanted.append(("pr.md", read_text(plugin_path("templates", "pr.md"))))
    if not section or section == "conventions":
        for name in TEMPLATES_COPIED:
            wanted.append((name, read_text(plugin_path("templates", name))))
    for name, text in wanted:
        tp = os.path.join(root, "templates", name)
        if os.path.exists(tp):
            notes.append("kept existing .sdlc/templates/%s" % name)
        else:
            changes.append({"path": tp, "content": text, "action": "create"})

    gi = os.path.join(project, ".gitignore")
    old_gi = read_text(gi)
    new_gi = old_gi or ""
    if old_gi is None or ".sdlc/config.local.yaml" not in old_gi.split() and ".sdlc/" not in old_gi.split():
        new_gi = (new_gi.rstrip("\n") + "\n" if new_gi else "") + ".sdlc/config.local.yaml\n"
    local_docs = cfg.get("docs", {}).get("local", {})
    if local_docs.get("plans") and (not section or section == "docs"):
        new_gi = set_plans_ignored(new_gi, local_docs["plans"], local_docs.get("plans_in_git", True) is False)
    if new_gi != (old_gi or ""):
        changes.append({"path": gi, "content": new_gi, "action": "update" if old_gi is not None else "create"})

    for fname, style in instruction_files(sdlclib.hosts_of(cfg)):
        cm = os.path.join(project, fname)
        old_cm = read_text(cm)
        new_cm = merge_claude_md(old_cm, render_claude_block(cfg, style))
        if new_cm != old_cm:
            changes.append({"path": cm, "content": new_cm, "action": "update" if old_cm is not None else "create"})

    if not section or section == "docs":
        for key in ("root", "plans", "decisions"):
            d = cfg.get("docs", {}).get("local", {}).get(key)
            if key == "plans" and cfg.get("docs", {}).get("local", {}).get("plans_in_git") is False:
                continue  # an ignored folder needs no .gitkeep; runs create it
            if d and not os.path.isdir(os.path.join(project, d)):
                changes.append({"path": os.path.join(project, d, ".gitkeep"), "content": "", "action": "create"})
    return changes, notes, cfg


PLANS_MARK = "# sdlc run folders (docs.local.plans_in_git: false)"


def set_plans_ignored(text, plans, ignored):
    """Add or remove the .gitignore entry for the plans dir. Only the entry this tool wrote (marker plus entry) is removed."""
    entry = plans.strip("/") + "/"
    lines = text.split("\n")
    present = any(l.strip().rstrip("/") == entry.rstrip("/") for l in lines)
    if ignored:
        if present:
            return text
        return (text.rstrip("\n") + "\n" if text.strip() else "") + PLANS_MARK + "\n" + entry + "\n"
    out, i = [], 0
    while i < len(lines):
        if lines[i] == PLANS_MARK and i + 1 < len(lines) and lines[i + 1].strip().rstrip("/") == entry.rstrip("/"):
            i += 2
            continue
        out.append(lines[i])
        i += 1
    return "\n".join(out)


def apply(changes):
    for c in changes:
        os.makedirs(os.path.dirname(c["path"]), exist_ok=True)
        with open(c["path"], "w", encoding="utf-8") as fh:
            fh.write(c["content"])


def show_diffs(project, changes):
    for c in changes:
        old = read_text(c["path"]) or ""
        rel = os.path.relpath(c["path"], project)
        print("=== %s %s" % (c["action"].upper(), rel))
        for line in difflib.unified_diff(old.splitlines(), c["content"].splitlines(), "a/" + rel, "b/" + rel, lineterm="", n=1):
            print(line)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", default=".")
    ap.add_argument("--answers", help="JSON file with answers, or - for stdin")
    ap.add_argument("--section", choices=sorted(SECTIONS))
    ap.add_argument("--dry-run", action="store_true", help="print diffs, write nothing")
    ap.add_argument("--force", action="store_true", help="overwrite an existing config.yaml")
    args = ap.parse_args(argv)

    project = os.path.abspath(args.project)
    answers = {}
    if args.answers:
        raw = sys.stdin.read() if args.answers == "-" else open(args.answers, encoding="utf-8").read()
        answers = json.loads(raw)

    facts = detect_mod.detect(project)
    overrides = {k: v for k, v in answers.items() if not k.startswith("_")}
    if "host" in overrides and overrides["host"] in sdlclib.LEGACY_HOSTS and "hosts" not in overrides:
        overrides["hosts"] = sdlclib.LEGACY_HOSTS[overrides.pop("host")]  # the old single-choice answer
    cfg = sdlclib.deep_merge(build_defaults(facts), overrides)
    for block in REPLACED_BLOCKS:
        if block in overrides:
            cfg[block] = overrides[block]  # the interview answers the whole block: no leftovers from detected defaults
    if "models" not in overrides and "claude" in sdlclib.hosts_of(cfg):
        # opus/sonnet are Claude Code model tiers; the codex and opencode hosts have no fixed model defaults
        # (models_codex / models_opencode are set by the user only, per role, and merge key by key)
        cfg["models"] = {"planner": "opus", "implementer": "sonnet", "reviewer": "sonnet", "verifier": "opus"}
    if cfg.get("deploy", {}).get("provider") == "none":
        cfg["deploy"] = {"provider": "none"}  # no leftover keys from detected defaults

    changes, notes, final_cfg = plan_changes(project, cfg, answers, facts, args.section, args.force)
    findings = sdlclib.check_config(final_cfg)
    errors = [f for f in findings if f["level"] == "error"]
    if errors:
        for f in errors:
            print("ERROR %s: %s" % (f["where"], f["message"]), file=sys.stderr)
        return 1

    if args.dry_run:
        show_diffs(project, changes)
    else:
        apply(changes)
        # re-check with the filesystem in place (templates, docs dirs)
        findings = sdlclib.check_config(final_cfg, project)
    for n in notes:
        print("note: " + n)
    for f in findings:
        print("%s %s: %s" % (f["level"].upper(), f["where"], f["message"]))
    print("%s %d file(s)." % ("Would write" if args.dry_run else "Wrote",
                              len(changes)) + "".join("\n  " + os.path.relpath(c["path"], project) for c in changes))
    return 0


if __name__ == "__main__":
    sys.exit(main())
