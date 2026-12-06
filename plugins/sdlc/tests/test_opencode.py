"""opencode host support: plugin package, ported skills, config schema, roster discovery, adopt, doctor.
Run: python3 -I plugins/sdlc/tests/test_opencode.py"""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import adopt  # noqa: E402
import doctor  # noqa: E402
import init_config  # noqa: E402
import port_opencode  # noqa: E402
import roster  # noqa: E402
import sdlclib  # noqa: E402

AGENT_MD = ("---\nname: helper\ndescription: Helps with things.\n---\nDo help.\n")
SKILL_MD = ("---\nname: thing\ndescription: Does a thing.\n---\nDo the thing.\n")


def spit(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def call(mod, *argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = mod.main(list(argv))
    text = out.getvalue()
    return code, (json.loads(text) if text.strip().startswith(("{", "[")) else text)


def project(host="opencode", agents=True, instructions=True):  # host: a host name, "both" (all three) or a list
    d = tempfile.mkdtemp(prefix="sdlc-oc-")
    subprocess.run(["git", "-C", d, "init", "-q", "-b", "main"], check=True)
    spit(os.path.join(d, ".sdlc", "config.yaml"),
         "schema: 1\nhosts: [%s]\nproject: {name: x, languages: [python]}\nvcs: {base_branch: main}\n"
         % ", ".join(sdlclib.LEGACY_HOSTS.get(host, host) if isinstance(host, str) else host))
    if agents:
        spit(os.path.join(d, ".opencode", "agent", "helper.md"), AGENT_MD)
        spit(os.path.join(d, ".opencode", "skills", "thing", "SKILL.md"), SKILL_MD)
    if instructions:
        spit(os.path.join(d, "AGENTS.md"), "# Project\n\nBuild: `make all`.\n")
    return d


class PackageTests(unittest.TestCase):
    def test_package_manifest(self):
        with open(os.path.join(ROOT, "package.json"), encoding="utf-8") as fh:
            pkg = json.load(fh)
        self.assertEqual(pkg["exports"]["."], "./.opencode-plugin/index.ts")
        for f in (os.path.join(".opencode-plugin", "index.ts"), os.path.join(".opencode-plugin", "content.ts"), os.path.join(".opencode-plugin", "guards.ts")):
            self.assertTrue(os.path.isfile(os.path.join(ROOT, f)), f)
        with open(os.path.join(ROOT, ".opencode-plugin", "index.ts"), encoding="utf-8") as fh:
            src = fh.read()
        for needle in ("SDLC_PLUGIN_ROOT", "guardCheck", "ctx.agent.transform", "ctx.command.transform", "ctx.skill.transform"):
            self.assertIn(needle, src)


class PortTests(unittest.TestCase):
    def test_every_skill_is_ported(self):
        sources = [d for d in os.listdir(os.path.join(ROOT, "skills")) if os.path.isfile(os.path.join(ROOT, "skills", d, "SKILL.md"))]
        for name in sources:
            port = os.path.join(ROOT, ".opencode-plugin", "skills", "sdlc-" + name, "SKILL.md")
            self.assertTrue(os.path.isfile(port), "no port for skill %s" % name)

    def test_ports_are_current_and_clean(self):
        code, _ = call(port_opencode, "--check")
        self.assertEqual(code, 0)

    def test_ports_have_no_claude_only_bits(self):
        for name in os.listdir(os.path.join(ROOT, ".opencode-plugin", "skills")):
            with open(os.path.join(ROOT, ".opencode-plugin", "skills", name, "SKILL.md"), encoding="utf-8") as fh:
                text = fh.read()
            if name == "sdlc-help":  # the host-names section says on purpose that /sdlc:<name> is found too
                text = text.replace("the `/sdlc:<name>` form is found too", "")
            for forbidden in ("${CLAUDE_PLUGIN_ROOT}", "AskUserQuestion", "allowed-tools:", "argument-hint:", "sdlc:"):
                self.assertNotIn(forbidden, text, "%s still contains %s" % (name, forbidden))
            self.assertEqual(text.split("\n")[1], "name: %s" % name, "%s: name must match the folder" % name)

    def test_every_skill_is_a_command(self):
        # one command per ported skill: each Claude skill has an opencode skill folder that loadCommands() registers
        claude = sorted(os.listdir(os.path.join(ROOT, "skills")))
        ported = sorted(n[len("sdlc-"):] for n in os.listdir(os.path.join(ROOT, ".opencode-plugin", "skills")))
        self.assertEqual(claude, ported)
        with open(os.path.join(ROOT, ".opencode-plugin", "content.ts"), encoding="utf-8") as fh:
            self.assertNotIn(".filter(", fh.read().split("export function loadCommands")[1])


class SchemaTests(unittest.TestCase):
    def test_host_opencode_and_models(self):
        cfg = sdlclib.loads("schema: 1\nhost: opencode\nproject: {name: x}\n"
                             "models_opencode: {planner: anthropic/claude-sonnet-4-6, implementer: anthropic/claude-haiku-4-5}\n")
        errors = [f for f in sdlclib.check_config(cfg) if f["level"] == "error"]
        self.assertEqual(errors, [])

    def test_unknown_host_is_rejected(self):
        cfg = sdlclib.loads("schema: 1\nhost: vscode\nproject: {name: x}\n")
        self.assertTrue(any(f["level"] == "error" and f["where"] == "schema" and "vscode" in f["message"]
                            for f in sdlclib.check_config(cfg)))


class InitTests(unittest.TestCase):
    def test_instruction_files(self):
        self.assertEqual(init_config.instruction_files("opencode"), [("AGENTS.md", "opencode")])
        self.assertEqual(init_config.instruction_files("claude"), [("CLAUDE.md", "claude")])

    def test_block_uses_dash_commands_for_opencode(self):
        cfg = sdlclib.loads("schema: 1\nhost: opencode\nproject: {name: x}\nbuild: {tool: python, commands: {build: make, test: make test}}\n")
        block = init_config.render_claude_block(cfg, "opencode")
        self.assertIn("`/sdlc-doctor`", block)
        self.assertIn("`/sdlc-run <ticket|text>`", block)
        self.assertNotIn("`/sdlc:", block)  # the block markers keep their sdlc: wording; commands must not
        self.assertIn("`/sdlc:doctor`", init_config.render_claude_block(cfg, "claude"))

    def test_plan_changes_writes_agents_md_for_opencode(self):
        d = project()
        facts = {"name": "x", "languages": ["python"], "git": {"is_repo": True, "ticket_prefixes": [], "github_repo": False},
                 "builds": [{"tool": "python", "has_ruff": True}], "github_workflows": [], "pr_template": None}
        cfg = init_config.build_defaults(facts)
        cfg["hosts"] = ["opencode"]
        changes, _notes, final = init_config.plan_changes(d, cfg, {}, facts, None, True)
        agents_md = [c for c in changes if c["path"] == os.path.join(d, "AGENTS.md")]
        self.assertTrue(agents_md, "the managed block must go to AGENTS.md")
        self.assertIn("`/sdlc-run <ticket|text>`", agents_md[0]["content"])
        self.assertFalse([c for c in changes if c["path"] == os.path.join(d, "CLAUDE.md")])
        errors = [f for f in sdlclib.check_config(final, d) if f["level"] == "error"]
        self.assertEqual(errors, [])


class RosterTests(unittest.TestCase):
    def test_discovers_opencode_layout(self):
        d = project()
        refs = {e["ref"]: e for e in roster.discover(d)}
        self.assertIn("project:helper", refs)
        self.assertEqual(refs["project:helper"]["kind"], "agent")
        self.assertIn("project:thing", refs)
        self.assertEqual(refs["project:thing"]["kind"], "skill")

    def test_discovers_user_level_opencode(self):
        home = tempfile.mkdtemp(prefix="sdlc-oc-home-")
        spit(os.path.join(home, ".config", "opencode", "agents", "global-helper.md"),
             "---\nname: global-helper\ndescription: Helps globally.\n---\nDo help.\n")
        refs = {e["ref"] for e in roster.discover(project(), home)}
        self.assertIn("user:global-helper", refs)

    def test_invocation_is_host_aware(self):
        d = project()
        entries = {e["ref"]: e for e in roster.discover(d)}
        core = entries["sdlc:implementer"]
        self.assertEqual(roster.invocation(core), {"tool": "Agent", "subagent_type": "sdlc:implementer"})
        self.assertEqual(roster.invocation(core, "opencode"), {"tool": "task", "subagent_type": "sdlc-implementer"})
        # an opencode-only agent has no copy Claude reads: plan 003 step 5 runs it as a generic subagent
        fb = roster.invocation(entries["project:helper"])
        self.assertEqual((fb["tool"], fb["subagent_type"], fb["fallback"]), ("Agent", "general-purpose", True))
        self.assertEqual(roster.invocation(entries["project:helper"], "opencode"), {"tool": "task", "subagent_type": "helper"})
        self.assertEqual(roster.invocation(entries["project:thing"], "opencode"), {"tool": "skill", "skill": "thing"})

    def test_select_and_check_use_the_host(self):
        d = project()
        cfg = sdlclib.loads(open(os.path.join(d, ".sdlc", "config.yaml")).read() +
                            "extensions:\n  triggers:\n    - { paths: [\"**/migrations/**\"], agent: \"project:helper\", steps: [implement] }\n")
        roster_all = roster.build_roster(d, cfg)
        res = roster.select(cfg, roster_all, "implement", ["db/migrations/001.sql"])
        self.assertEqual(res["triggered"][0]["invoke"], {"tool": "task", "subagent_type": "helper"})
        problems = roster.check_refs(cfg, roster_all)
        self.assertEqual(problems, [])
        bad = sdlclib.loads("host: opencode\nextensions:\n  triggers:\n    - { paths: [\"x\"], agent: \"project:nope\" }\n")
        problems = roster.check_refs(bad, roster_all)
        self.assertIn(".opencode/", problems[0]["message"])


class AdoptTests(unittest.TestCase):
    def test_opencode_host_reads_agents_md(self):
        d = project()
        res = adopt.propose(d)
        self.assertEqual(res["instruction_files"], ["AGENTS.md"])
        self.assertEqual(res["claude_md"]["path"], os.path.join(d, "AGENTS.md"))
        code, out = call(adopt, "propose", "--project", d, "--write")
        self.assertEqual(code, 0)
        names = sorted(os.path.basename(p) for p in out["written"])
        self.assertEqual(names, ["AGENTS.md.orig", "AGENTS.slim.md", "proposal.md"])
        with open(os.path.join(d, ".sdlc", "adopt", "proposal.md"), encoding="utf-8") as fh:
            self.assertIn("AGENTS.md (", fh.read())

    def test_both_hosts_look_at_both_files(self):
        d = project(host="both")
        spit(os.path.join(d, "CLAUDE.md"), "# Project\n\nBuild: `make all`.\n")
        res = adopt.propose(d)
        self.assertEqual(res["instruction_files"], ["CLAUDE.md", "AGENTS.md"])
        self.assertEqual([f["name"] for f in res["claude_md_files"]], ["CLAUDE.md", "AGENTS.md"])
        code, out = call(adopt, "propose", "--project", d, "--write")
        self.assertEqual(code, 0)
        names = sorted(os.path.basename(p) for p in out["written"])
        self.assertEqual(names, ["AGENTS.md.orig", "AGENTS.slim.md", "CLAUDE.md.orig", "CLAUDE.slim.md", "proposal.md"])

    def test_claude_host_still_reads_claude_md(self):
        d = project(host="claude", agents=False, instructions=False)
        spit(os.path.join(d, "CLAUDE.md"), "# Project\n\nBuild: `make all`.\n")
        res = adopt.propose(d)
        self.assertEqual(res["instruction_files"], ["CLAUDE.md"])


class DoctorTests(unittest.TestCase):
    def test_opencode_mcp_servers(self):
        d = project()
        self.assertIsNone(doctor.opencode_mcp_servers(d))
        spit(os.path.join(d, "opencode.json"), json.dumps({"mcp": {"atlassian": {"type": "remote", "url": "https://example"}}}))
        self.assertEqual(set(doctor.opencode_mcp_servers(d)), {"atlassian"})

    def test_atlassian_check_for_opencode_host(self):
        d = project()
        cfg = sdlclib.loads(open(os.path.join(d, ".sdlc", "config.yaml")).read() +
                            "tickets: {trackers: [jira], primary: jira}\n")
        findings = [f for f in doctor.check_environment(d, cfg) if f["where"] == "atlassian mcp"]
        self.assertEqual(findings[0]["level"], "warn")  # no opencode.json: cannot check
        spit(os.path.join(d, "opencode.json"), json.dumps({"mcp": {"atlassian": {"type": "remote", "url": "https://example"}}}))
        findings = [f for f in doctor.check_environment(d, cfg) if f["where"] == "atlassian mcp"]
        self.assertEqual(findings[0]["level"], "ok")


if __name__ == "__main__":
    unittest.main()
