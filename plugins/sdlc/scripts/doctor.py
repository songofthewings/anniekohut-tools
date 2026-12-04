#!/usr/bin/env python3
"""Backend for `/sdlc:doctor`: preflight tools plus config validation.

Usage: python3 -I doctor.py [--project DIR] [--json] [--skip-tools] [--deep] [--home DIR]

Tool checks come in two parts. Without a config, only the base tools (python3, git, gh, jq). With a config, also what the
configured flow needs: build, test and lint programs (and the pytest or ruff module), language runtimes, review tools,
gh login and write access to the origin repo, and the Atlassian connector when Jira or Confluence is used.
Claude-usage checks (scripts/audit.py) always run in a light form: CLAUDE.md exists and is not oversized, no duplicate agent or skill names.
`--deep` adds the full analysis: project complexity, CLAUDE.md and agent drift against the code, duplicate and overlap analysis,
coverage of the project's areas by agents, proposals for new agents and skills, and the facts for the Confluence freshness check.
These findings are "ok", "info" or "warn", never "error", so they do not change the exit code.
Exit code: 0 = ok or warnings only, 1 = at least one error.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sdlclib  # noqa: E402


def run(cmd):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        return r.returncode, (r.stdout + r.stderr).strip()
    except (OSError, subprocess.SubprocessError) as exc:
        return 127, str(exc)


def preflight():
    """Check required and optional tools. Each result: {level, where, message, fix?}."""
    out = []

    def add(level, where, msg, fix=None):
        item = {"level": level, "where": where, "message": msg}
        if fix:
            item["fix"] = fix
        out.append(item)

    if sys.version_info < (3, 8):
        add("error", "python3", "Python 3.8+ required, found %d.%d" % sys.version_info[:2])
    else:
        add("ok", "python3", "Python %d.%d.%d" % sys.version_info[:3])
    if shutil.which("git"):
        add("ok", "git", run(["git", "--version"])[1])
    else:
        add("error", "git", "git not found", "brew install git")
    if shutil.which("gh"):
        code, text = run(["gh", "auth", "status"])
        if code == 0:
            add("ok", "gh", "installed and authenticated")
        else:
            add("warn", "gh", "installed but not authenticated (needed for deploy and PR steps)", "gh auth login")
    else:
        add("warn", "gh", "gh not found (needed for deploy and PR steps)", "brew install gh")
    if shutil.which("jq"):
        add("ok", "jq", "installed")
    else:
        add("warn", "jq", "jq not found (used by hook scripts in later phases)", "brew install jq")
    return out


def check_project(project):
    path = os.path.join(project, ".sdlc", "config.yaml")
    if not os.path.isfile(path):
        return [{"level": "error", "where": ".sdlc/config.yaml", "message": "not found: run /sdlc:init"}]
    try:
        config = sdlclib.load_file(path)
    except (sdlclib.YamlError, OSError) as exc:
        return [{"level": "error", "where": ".sdlc/config.yaml", "message": "cannot parse: %s" % exc}]
    findings = sdlclib.check_config(config, project)
    local = os.path.join(project, ".sdlc", "config.local.yaml")
    if os.path.isfile(local):
        try:
            sdlclib.load_file(local)
        except (sdlclib.YamlError, OSError) as exc:
            findings.append({"level": "error", "where": ".sdlc/config.local.yaml", "message": "cannot parse: %s" % exc})
        gi = os.path.join(project, ".gitignore")
        text = open(gi, encoding="utf-8").read() if os.path.isfile(gi) else ""
        if ".sdlc/config.local.yaml" not in text and ".sdlc/" not in text:
            findings.append({"level": "warn", "where": ".gitignore",
                             "message": "config.local.yaml is not git-ignored"})
    findings += check_extensions(project, config)
    findings += check_command_tools(project, config)
    if not any(f["level"] == "error" for f in findings):
        findings.append({"level": "ok", "where": ".sdlc/config.yaml", "message": "valid"})
    return findings


def check_extensions(project, config):
    """Roster references that do not resolve, and what the guard hooks will do. Needs the file system."""
    import roster
    out = []
    ext = config.get("extensions") or {}
    if ext.get("triggers") or ext.get("step_hooks") or (config.get("review") or {}).get("extra_reviewers"):
        out += roster.check_refs(config, roster.build_roster(project, config))
    gates = config.get("gates") or {}
    if gates.get("guard") or gates.get("docs_guard"):
        on = [n for n, k in (("gate guard", "guard"), ("docs write guard", "docs_guard")) if gates.get(k)]
        out.append({"level": "ok", "where": "gates", "message": "%s on while a run is active (hooks ship with the plugin; SDLC_GUARD=off switches them off)" % " and ".join(on)})
    if gates.get("docs_guard") and config.get("docs", {}).get("write") is None:
        out.append({"level": "warn", "where": "docs.write", "message": "docs_guard is on but docs.write is not set: nothing is enforced"})
    return out


FIX_HINTS = {
    "mvn": "brew install maven (or give the location in /sdlc:init --section build)",
    "java": "brew install openjdk",
    "pytest": "python3 -m pip install pytest",
    "ruff": "python3 -m pip install ruff",
    "php": "brew install php",
    "composer": "brew install composer",
    "phpcs": "composer global require squizlabs/php_codesniffer",
    "checkstyle": "brew install checkstyle",
    "gh": "brew install gh",
}


def local_tools(project):
    lp = os.path.join(project, ".sdlc", "config.local.yaml")
    if os.path.isfile(lp):
        try:
            return (sdlclib.load_file(lp) or {}).get("tools") or {}
        except (sdlclib.YamlError, OSError):
            pass
    return {}


def check_command_tools(project, config):
    """Warn when the program behind build, test or lint commands cannot be found.

    Looks at the first word of each command (PATH, wrapper such as ./mvnw, or tools: in config.local.yaml) and at
    the module for `python3 -m <module>` commands, so a missing pytest is found before verify stops.
    """
    cmds = (config.get("build") or {}).get("commands") or {}
    local = local_tools(project)
    out, seen = [], set()
    for name in ("build", "test", "lint"):
        cmd = cmds.get(name)
        words = cmd.split() if cmd else []
        if not words:
            continue
        first = words[0]
        base = os.path.basename(first)
        where = "build.commands.%s" % name
        if base.startswith("python") and len(words) > 2 and words[1] == "-m":
            mod = words[2]
            if ("module", mod) in seen:
                continue
            seen.add(("module", mod))
            if not shutil.which(first):
                out.append({"level": "warn", "where": where, "message": "'%s' is not on PATH" % first,
                            "fix": "brew install python"})
            elif run([first, "-m", mod, "--version"])[0] != 0 and run([first, "-c", "import " + mod])[0] != 0:
                out.append({"level": "warn", "where": where,
                            "message": "Python module '%s' is not installed for %s: %s will stop" % (mod, first, "verify" if name != "lint" else "lint"),
                            "fix": FIX_HINTS.get(mod, "python3 -m pip install %s" % mod)})
            else:
                out.append({"level": "ok", "where": "python module %s" % mod, "message": "installed for %s" % first})
            continue
        if base in seen:
            continue
        seen.add(base)
        override = local.get(base) or local.get(first)
        if override:
            if os.path.isfile(os.path.expanduser(override)) and os.access(os.path.expanduser(override), os.X_OK):
                out.append({"level": "ok", "where": "tools.%s" % base, "message": "local path %s" % override})
            else:
                out.append({"level": "warn", "where": "tools.%s" % base,
                            "message": "path %s in config.local.yaml is not an executable file" % override,
                            "fix": "run /sdlc:init --section build"})
            continue
        if first.startswith("./") or os.path.isabs(first):
            found = os.access(os.path.join(project, first), os.X_OK)
        else:
            found = bool(shutil.which(first))
        if not found:
            out.append({"level": "warn", "where": where,
                        "message": "'%s' is not on PATH and no local path is configured: %s will stop" % (first, "verify" if name != "lint" else "lint"),
                        "fix": FIX_HINTS.get(base, "run /sdlc:init --section build and give the %s location" % base)})
    return out


def mcp_list():
    """Output of `claude mcp list`, or None when the claude CLI cannot be run."""
    if not shutil.which("claude"):
        return None
    code, text = run(["claude", "mcp", "list"])
    return text if code == 0 else None


def opencode_mcp_servers(project):
    """Names of the MCP servers in the project's or the user's opencode.json(c), or None when no config exists."""
    paths = []
    for name in ("opencode.json", "opencode.jsonc"):
        paths.append(os.path.join(project, name))
        paths.append(os.path.join(project, ".opencode", name))
        paths.append(os.path.join(os.path.expanduser("~/.config/opencode"), name))
    servers = None
    for p in paths:
        if not os.path.isfile(p):
            continue
        try:
            with open(p, encoding="utf-8") as fh:
                doc = json.load(fh)
        except (OSError, ValueError):
            continue
        mcp = (doc or {}).get("mcp") or (doc or {}).get("mcpServers") or {}
        if isinstance(mcp, dict):
            servers = dict(servers or {}, **mcp)
    return servers


def origin_slug(project):
    code, url = run(["git", "-C", project, "remote", "get-url", "origin"])
    if code != 0:
        return None, None
    m = re.search(r"github[^:/]*[:/]([^/:]+/[^/]+?)(?:\.git)?/?$", url)
    return url, (m.group(1) if m else None)


def check_environment(project, config):
    """Tools and connectors the configured flow needs: gh, language tools, review tools, Atlassian connector."""
    out = []

    def add(level, where, msg, fix=None):
        item = {"level": level, "where": where, "message": msg}
        if fix:
            item["fix"] = fix
        out.append(item)

    tickets = config.get("tickets") or {}
    deploy = config.get("deploy") or {}
    docs = config.get("docs") or {}
    url, slug = origin_slug(project)
    reasons = []
    if "github" in (tickets.get("trackers") or []):
        reasons.append("GitHub Issues")
    if deploy.get("provider") == "github-actions":
        reasons.append("GitHub Actions deploy")
    if slug:
        reasons.append("pull requests on the GitHub remote")
    if reasons:
        if not shutil.which("gh"):
            add("warn", "gh", "gh is needed for %s but is not installed" % ", ".join(reasons), FIX_HINTS["gh"])
        elif run(["gh", "auth", "status"])[0] != 0:
            add("warn", "gh", "gh is installed but not logged in (needed for %s)" % ", ".join(reasons), "gh auth login")
        else:
            if slug:
                code, who = run(["gh", "api", "user", "-q", ".login"])
                code2, perm = run(["gh", "repo", "view", slug, "--json", "viewerPermission", "-q", ".viewerPermission"])
                perm = perm.strip()
                if code2 != 0:
                    add("warn", "gh.repo", "gh cannot read %s (wrong account or no access)" % slug, "gh auth login")
                elif perm not in ("WRITE", "MAINTAIN", "ADMIN"):
                    add("warn", "gh.repo", "gh account %s has %s access on %s: opening PRs, comments and deploys will fail"
                        % (who.strip() or "?", perm or "no", slug), "gh auth switch (or gh auth login as the repo owner)")
                else:
                    add("ok", "gh.repo", "%s can write to %s" % (who.strip() or "gh account", slug))

    langs = (config.get("project") or {}).get("languages") or []
    needs = {"python": ["python3"], "java": ["java"], "php": ["php"]}
    for lang in langs:
        for exe in needs.get(lang, []):
            if exe == "java":
                found = bool(shutil.which("java")) and run(["java", "-version"])[0] == 0
            else:
                found = bool(shutil.which(exe))
            if found:
                add("ok", exe, "found (%s project)" % lang)
            else:
                add("warn", exe, "%s is not installed or not working (project language: %s)" % (exe, lang), FIX_HINTS.get(exe, "brew install " + exe))
    if "php" in langs and not shutil.which("composer"):
        add("warn", "composer", "composer not found (project language: php)", FIX_HINTS["composer"])

    local = local_tools(project)
    review_tools = (config.get("review") or {}).get("tools") or {}
    done = set()
    for lang, tools in review_tools.items():
        for tool in tools or []:
            exe = tool.split()[0]
            if exe in done:
                continue
            done.add(exe)
            if shutil.which(exe) or local.get(exe):
                add("ok", "review.tools.%s" % lang, "%s found" % exe)
            else:
                add("warn", "review.tools.%s" % lang, "%s is not installed: the review step will skip it" % exe, FIX_HINTS.get(exe))

    wants = []
    if "jira" in (tickets.get("trackers") or []):
        wants.append("Jira")
    if (docs.get("confluence") or {}).get("enabled"):
        wants.append("Confluence")
    if wants:
        what = " and ".join(wants)
        if sdlclib.hosts_of(config) == ["opencode"]:  # no Claude Code: check opencode.json instead of `claude mcp list`
            servers = opencode_mcp_servers(project)
            if servers is None:
                add("warn", "atlassian mcp", "cannot check the Atlassian connector (no opencode.json found); %s needs it" % what,
                    "add the Atlassian MCP server to the mcp section of opencode.json")
            elif not any("atlassian" in k.lower() for k in servers):
                add("warn", "atlassian mcp", "%s is configured but the Atlassian MCP server is not in opencode.json" % what,
                    "add the Atlassian MCP server to the mcp section of opencode.json")
            else:
                add("ok", "atlassian mcp", "connector configured (%s)" % what)
        else:
            listing = mcp_list()
            if listing is None:
                add("warn", "atlassian mcp", "cannot check the Atlassian connector (claude CLI not available here); %s needs it" % what,
                    "check /mcp inside Claude Code")
            elif "atlassian" not in listing.lower():
                add("warn", "atlassian mcp", "%s is configured but the Atlassian connector is not connected" % what,
                    "connect the Atlassian MCP server in /mcp (or: claude mcp add)")
            else:
                line = next((l for l in listing.splitlines() if "atlassian" in l.lower()), "")
                if re.search(r"needs auth|✗|failed|error", line, re.I):
                    add("warn", "atlassian mcp", "connector found but not healthy: %s" % line.strip(), "re-authenticate in /mcp")
                else:
                    add("ok", "atlassian mcp", "connector found (%s)" % what)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--project", default=".")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--skip-tools", action="store_true")
    ap.add_argument("--deep", action="store_true", help="full Claude-usage analysis (complexity, drift, duplicates, coverage, proposals)")
    ap.add_argument("--home", help="replaces ~ when looking for user agents and skills (tests)")
    args = ap.parse_args(argv)
    project = os.path.abspath(args.project)
    results = ([] if args.skip_tools else preflight())
    hosts = ["claude"]
    try:
        hosts = sdlclib.hosts_of(sdlclib.load_file(os.path.join(project, ".sdlc", "config.yaml")))
    except (sdlclib.YamlError, OSError, AttributeError):
        pass
    if "codex" in hosts and not args.skip_tools:
        if shutil.which("codex"):
            results.append({"level": "ok", "where": "codex", "message": run(["codex", "--version"])[1]
                            + " (Codex support is experimental)"})
        else:
            results.append({"level": "warn", "where": "codex", "message": "hosts include codex but codex is not installed",
                            "fix": "npm install -g @openai/codex"})
    if "opencode" in hosts and not args.skip_tools:
        if shutil.which("opencode"):
            results.append({"level": "ok", "where": "opencode", "message": run(["opencode", "--version"])[1]})
        else:
            results.append({"level": "warn", "where": "opencode", "message": "hosts include opencode but the opencode CLI is not installed",
                            "fix": "curl -fsSL https://opencode.ai/v2/install | bash"})
    results += check_project(project)
    if not args.skip_tools:
        try:
            config = sdlclib.load_file(os.path.join(project, ".sdlc", "config.yaml"))
        except (sdlclib.YamlError, OSError):
            config = None
        if isinstance(config, dict):
            results += check_environment(project, config)
    config = None
    try:
        loaded = sdlclib.load_file(os.path.join(project, ".sdlc", "config.yaml"))
        config = loaded if isinstance(loaded, dict) else None
    except (sdlclib.YamlError, OSError):
        pass
    if config:
        import hostsync
        results += hostsync.doctor_findings(project, config, args.home)
    import audit
    audit_results, facts = audit.audit(project, args.home, config, args.deep)
    results += audit_results
    errors = sum(1 for r in results if r["level"] == "error")
    if args.json:
        doc = {"ok": errors == 0, "results": results}
        if args.deep:
            doc["deep"] = facts
        json.dump(doc, sys.stdout, indent=2)
        print()
    else:
        mark = {"ok": "ok   ", "info": "info ", "warn": "WARN ", "error": "ERROR"}
        for r in results:
            line = "%s %-28s %s" % (mark[r["level"]], r["where"], r["message"])
            if r.get("fix"):
                line += "  (fix: %s)" % r["fix"]
            print(line)
        print("\n%d error(s), %d warning(s)" % (errors, sum(1 for r in results if r["level"] == "warn")))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
