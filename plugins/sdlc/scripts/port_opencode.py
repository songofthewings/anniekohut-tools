#!/usr/bin/env python3
"""Generate the opencode port of the skills: .opencode-plugin/skills/sdlc-<name>/SKILL.md from skills/<name>/SKILL.md.

Maintainer tool, run after editing a skill (the ported copies are committed):

  python3 -I port_opencode.py            write the ported skills
  python3 -I port_opencode.py --check    exit 1 when a port is missing, stale or has Claude-only leftovers

The port is mechanical: frontmatter is reduced to name (prefixed sdlc-) and description, the body is
rewritten with the replacements below and a port note is prepended. Lines that still look Claude-specific
after the replacements are reported so they can be turned into an OVERRIDE. The agents are not ported:
the opencode plugin reads agents/*.md directly. Stdlib only.
"""
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "skills")
DST = os.path.join(ROOT, ".opencode-plugin", "skills")

PORT_NOTE = ("> *opencode port:* `$SDLC_PLUGIN_ROOT` (set in every Bash command) is the plugin's install directory. "
             "Read bundled files through Bash: `cat \"$SDLC_PLUGIN_ROOT/<path>\"`.\n\n")

# Applied in order. Tool names first (so later host wording cannot disturb them), then host wording.
REPLACES = [
    ("${CLAUDE_PLUGIN_ROOT}", "${SDLC_PLUGIN_ROOT}"),
    ("AskUserQuestion call", "question tool call"),
    ("`AskUserQuestion`", "the `question` tool"),
    ("AskUserQuestion", "the question tool"),
    ("Skill(skill: ", "skill(name: "),
    ("the Skill tool", "the skill tool"),
    ("`Skill`", "`skill`"),
    ("the Agent tool", "the task tool"),
    ("`Agent`", "`task`"),
    ("the Bash tool", "the bash tool"),
    ("sdlc:", "sdlc-"),
    ("mcp__atlassian__*", "Atlassian MCP tools"),
    (".claude/settings.json", "opencode.json"),
    ("CLAUDE.slim.md", "AGENTS.slim.md"),
    ("~/.claude", "~/.config/opencode"),
    (".claude/", ".opencode/"),
    ("claude plugin marketplace update", "opencode plugin check"),
    ("claude plugin", "opencode plugin"),
    ("`claude mcp list`", "the host's MCP configuration"),
    ("Claude Code", "opencode"),
    ("starting Claude", "starting opencode"),
    ("`/reload-plugins`", "restart opencode"),
    ("claude.md", "AGENTS.md"),
    ("CLAUDE.md", "AGENTS.md"),
    ("Claude", "opencode"),
]

# Post-pass fixes for lines the mechanical replacements cannot get right. Keyed by skill name.
OVERRIDES = {
    "help": [
        ("opencode plugin update sdlc@anniekohut-tools", "opencode plugin update"),
        ("claude plugin update sdlc@anniekohut-tools", "opencode plugin update"),
        ("opencode plugin check (refresh the catalog)", "opencode plugin check (report plugin updates)"),
        ("| Update the plugin | opencode: `opencode plugin update`, then restart opencode. Codex: `codex plugin marketplace upgrade anniekohut-tools`, then a fresh session. opencode: `opencode plugin update`, then restart (see \"Updating the plugin\") |".replace("opencode: `opencode plugin update`, then restart opencode. Codex", "opencode: `opencode plugin update`, then restart opencode. Codex"),
         "| Update the plugin | `opencode plugin update` (1.19: `git pull` the checkout), then restart opencode (see \"Updating the plugin\") |"),
        ("After a plugin update (and restart opencode, a fresh Codex session or an opencode restart):",
         "After a plugin update (and a restart of opencode):"),
    ],
    "init": [
        # after REPLACES ("Claude Code" -> "opencode"): the host question stays a three-way multi-select, and
        # the Claude model tiers still apply when `claude` is ticked
        ("1. **opencode**: `claude`. Instructions go to `AGENTS.md`.", "1. **Claude Code**: `claude`. Instructions go to `CLAUDE.md`."),
        ("These are opencode model tiers, written to `models`.", "These are Claude Code model tiers, written to `models`."),
        ("`AGENTS.md` and `AGENTS.md`", "`CLAUDE.md` and `AGENTS.md`"),
        ("the permissions allowlist snippet in step 11 is shown for opencode only",
         "the permissions allowlist snippet in step 11 is written for opencode"),
        ('{ "permissions": { "allow": ["Bash(<test command prefix>:*)"] } }',
         '{ "permission": { "bash": { "<test command prefix>*": "allow" } } }'),
        ("a AGENTS.md", "an AGENTS.md"),
    ],
}

FORBIDDEN = ("CLAUDE_PLUGIN_ROOT", "AskUserQuestion", "allowed-tools:", "argument-hint:", "sdlc:", "CLAUDE.md", "mcp__atlassian")
# Host-wording that survives the replacements; reported as a leftover for manual review.
# Claude Code stays named where the skill offers it as one of the hosts (init's host question and model tiers).
INTENDED = ("**Claude Code**", "Claude Code model tiers")
LEFTOVER = re.compile(r"(?<![`\"])\b(claude|Claude Code|AskUserQuestion)\b(?![`\"])")


def split_frontmatter(text):
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        return [], text
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        return [], text
    return lines[1:end], "\n".join(lines[end + 1:])


def port_frontmatter(fm_lines, name):
    out = []
    for line in fm_lines:
        m = re.match(r"^(name|description):\s*(.*)$", line)
        if not m:
            continue  # allowed-tools, argument-hint and other Claude-only frontmatter
        key, val = m.group(1), m.group(2).strip()
        for old, new in REPLACES:
            val = val.replace(old, new)
        if key == "name":
            val = "sdlc-" + name
        out.append("%s: %s" % (key, val))
    return out


HOST_NAMES_RE = re.compile(r"<!-- host-names -->.*?<!-- /host-names -->\n?", re.S)
OPENCODE_HOST_NAMES = """## Command names by host

This is opencode. Commands are written `/sdlc-<name>`, for example `/sdlc-run ABC-123 --to plan`; the `/sdlc:<name>` form is found too. Skills are called with the `skill` tool and subagents with the `task` tool. Instructions live in `AGENTS.md`. Update with `opencode plugin update`, then restart opencode.
"""


UPDATE_HOSTS_RE = re.compile(r"<!-- update-hosts -->.*?<!-- /update-hosts -->\n?", re.S)
OPENCODE_UPDATE = """| I want to | Do |
|---|---|
| Update by hand (opencode 2.x) | `opencode plugin check` (report new versions), then `opencode plugin update`. A `#main` target updates itself |
| Update by hand (opencode 1.19) | `git -C ~/anniekohut-tools pull` in the checkout the `plugin` key points to |
| Apply the update | Restart opencode, then `/sdlc-doctor` |
| Update automatically | Not available for a pinned version; run the command again |
"""


def port_body(body, name):
    text = UPDATE_HOSTS_RE.sub(lambda _m: "\x00UPDATE\x00\n", body)
    text = HOST_NAMES_RE.sub(lambda _m: "\x00HOSTNAMES\x00\n", text)
    for old, new in REPLACES:
        text = text.replace(old, new)
    for old, new in OVERRIDES.get(name, []):
        text = text.replace(old, new)
    text = text.replace("\x00UPDATE\x00", OPENCODE_UPDATE.rstrip("\n"))
    text = text.replace("\x00HOSTNAMES\x00", OPENCODE_HOST_NAMES.rstrip("\n"))  # after the replacements: it names /sdlc:<name> on purpose
    return PORT_NOTE + text.strip() + "\n"


def port_skill(src_path, name):
    with open(src_path, encoding="utf-8") as fh:
        raw = fh.read()
    fm_lines, body = split_frontmatter(raw)
    fm = port_frontmatter(fm_lines, name)
    return "---\n%s\n---\n\n%s" % ("\n".join(fm), port_body(body, name))


def source_skills():
    return sorted(d for d in os.listdir(SRC) if os.path.isfile(os.path.join(SRC, d, "SKILL.md")))


def leftover_lines(text):
    def clean(line):
        for ok in INTENDED:
            line = line.replace(ok, "")
        return line
    return [l.strip() for l in text.split("\n") if LEFTOVER.search(clean(l))]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="verify the ports are current; write nothing")
    a = ap.parse_args(argv)
    problems, leftovers = [], []
    for name in source_skills():
        rel = os.path.join(".opencode-plugin", "skills", "sdlc-%s" % name, "SKILL.md")
        want = port_skill(os.path.join(SRC, name, "SKILL.md"), name)
        dst = os.path.join(DST, "sdlc-" + name, "SKILL.md")
        have = None
        if os.path.isfile(dst):
            with open(dst, encoding="utf-8") as fh:
                have = fh.read()
        if have != want:
            problems.append("%s: %s" % (rel, "missing" if have is None else "stale"))
        if have is not None or want:
            leftovers += ["%s: %s" % (rel, l) for l in leftover_lines(want)]
        if not a.check and have != want:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "w", encoding="utf-8") as fh:
                fh.write(want)
    if a.check:
        for p in problems:
            print("PORT %s" % p)
        if problems:
            print("run: python3 -I scripts/port_opencode.py", file=sys.stderr)
            return 1
    else:
        print("ported %d skill(s) to .opencode-plugin/skills/" % len(source_skills()))
    if leftovers:
        print("review (Claude-specific wording the replacements left):")
        for l in leftovers:
            print("  " + l)
    return 0


if __name__ == "__main__":
    sys.exit(main())
