"""Claude-usage audit (CLAUDE.md, agents, skills, complexity). Run: python3 -I plugins/sdlc/tests/test_audit.py"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
import audit  # noqa: E402
import doctor  # noqa: E402


def write(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def project():
    d = tempfile.mkdtemp(prefix="sdlc-audit-")
    subprocess.run(["git", "-C", d, "init", "-q"], check=True)
    return d


def agent(name, desc, body="Do the work."):
    return "---\nname: %s\ndescription: %s\n---\n%s\n" % (name, desc, body)


def run(d, deep=False, home=None, config=None):
    home = home or tempfile.mkdtemp(prefix="sdlc-home-")
    res, facts = audit.audit(d, home, config, deep)
    return res, facts


def wheres(res, level):
    return [r["where"] + ": " + r["message"] for r in res if r["level"] == level]


class ClaudeMdTests(unittest.TestCase):
    def test_missing_claude_md_warns(self):
        res, facts = run(project())
        self.assertFalse(facts["claude_md"]["exists"])
        self.assertTrue(any("no CLAUDE.md" in w for w in wheres(res, "warn")))

    def test_oversized_and_absolute_paths_and_secret(self):
        d = project()
        body = "# Commands\n`pytest -q`\n" + "\n".join("line number %d about something" % i for i in range(230))
        body += "\nsee /Users/example/code\napi_key = abcdefghijklmnop1234\n"
        write(d, "CLAUDE.md", body)
        warns = " | ".join(wheres(run(d)[0], "warn"))
        self.assertIn("over 200", warns)
        self.assertIn("absolute local paths", warns)
        self.assertIn("secret", warns)

    def test_drift_missing_paths_and_commands(self):
        d = project()
        write(d, "src/app.py", "x = 1\n")
        write(d, "package.json", json.dumps({"scripts": {"lint": "x"}}))
        write(d, "CLAUDE.md", "# Dev\nRun `npm run gone` and `make deploy`.\nCode is in `src/app.py` and `src/old/module.py`.\n"
                              "```\n./scripts/build.sh\n```\n" + "filler line here\n" * 6)
        warns = " | ".join(wheres(run(d, deep=True)[0], "warn"))
        self.assertIn("src/old/module.py", warns)
        self.assertNotIn("src/app.py", warns)
        self.assertIn("npm run gone", warns)
        self.assertIn("make deploy", warns)
        self.assertIn("./scripts/build.sh", warns)

    def test_drift_is_not_checked_without_deep(self):
        d = project()
        write(d, "CLAUDE.md", "# Dev\n`src/old/module.py`\n" + "filler line here\n" * 6)
        self.assertNotIn("src/old/module.py", " | ".join(wheres(run(d)[0], "warn")))


class AgentTests(unittest.TestCase):
    def test_same_name_in_project_and_user_and_identical_text(self):
        d, home = project(), tempfile.mkdtemp()
        write(d, ".claude/agents/db.md", agent("db-helper", "Reviews database migrations for safety and locking problems"))
        write(home, ".claude/agents/db.md", agent("db-helper", "Reviews database migrations for safety and locking problems"))
        res = audit.audit(d, home, None, False)[0]
        self.assertTrue(any("'db-helper' is defined 2 times" in m for m in wheres(res, "warn")))

    def test_near_duplicate_and_core_overlap_only_in_deep(self):
        d, home = project(), tempfile.mkdtemp()
        write(d, ".claude/agents/a.md", agent("sql-reviewer", "Reviews database migration scripts for locking, rollback and data loss problems"))
        write(d, ".claude/agents/b.md", agent("migration-checker", "Checks database migration scripts for locking, rollback and data loss risks"))
        write(d, ".claude/agents/c.md", agent("code-reviewer", "Reviews code"))
        light = " | ".join(wheres(audit.audit(d, home, None, False)[0], "warn"))
        self.assertNotIn("look like the same", light)
        deep_res = audit.audit(d, home, None, True)[0]
        self.assertIn("sql-reviewer", " | ".join(wheres(deep_res, "warn")))
        self.assertIn("overlaps the core agent sdlc:reviewer", " | ".join(wheres(deep_res, "info")))

    def test_missing_description(self):
        d = project()
        write(d, ".claude/agents/x.md", "---\nname: x\n---\nbody\n")
        self.assertTrue(any("no description" in m for m in wheres(run(d)[0], "warn")))

    def test_agent_with_dead_paths(self):
        d = project()
        write(d, ".claude/agents/x.md", agent("billing-expert", "Knows the billing module and its rules well", "Read `src/billing/core.py` first."))
        self.assertTrue(any("src/billing/core.py" in m for m in wheres(run(d, deep=True)[0], "warn")))

    def test_coverage_proposes_and_recognises(self):
        d = project()
        for i in range(3):
            write(d, "db/migrations/00%d.sql" % i, "select 1;\n")
        info = " | ".join(wheres(run(d, deep=True)[0], "info"))
        self.assertIn("db-migration-reviewer", info)
        write(d, ".claude/agents/m.md", agent("migration-reviewer", "Reviews database migrations for safety and locking"))
        res = run(d, deep=True)[0]
        self.assertNotIn("propose.agent: database", " | ".join(wheres(res, "info")))
        self.assertTrue(any("database" in m and "covered by project:migration-reviewer" in m for m in wheres(res, "ok")))

    def test_trigger_hint_when_covered_but_not_attached(self):
        d = project()
        for i in range(3):
            write(d, "db/migrations/00%d.sql" % i, "select 1;\n")
        write(d, ".claude/agents/m.md", agent("migration-reviewer", "Reviews database migrations for safety and locking"))
        res = run(d, deep=True, config={"extensions": {"triggers": []}})[0]
        self.assertTrue(any("no trigger attaches it" in m for m in wheres(res, "info")))


class ComplexityTests(unittest.TestCase):
    def test_tiers(self):
        d = project()
        write(d, "src/a.py", "x = 1\n" * 100)
        write(d, "tests/test_a.py", "y = 1\n" * 20)
        res, facts = run(d, deep=True)
        self.assertEqual(facts["complexity"]["tier"], "small")
        self.assertEqual(facts["complexity"]["loc"], 120)
        big = project()
        write(big, "src/a.py", "x = 1\n" * 60000)
        self.assertEqual(run(big, deep=True)[1]["complexity"]["tier"], "large")

    def test_fixtures_are_not_counted(self):
        d = project()
        write(d, "src/a.py", "x = 1\n" * 10)
        write(d, "tests/fixtures/app/big.py", "x = 1\n" * 99999)
        self.assertEqual(run(d, deep=True)[1]["complexity"]["loc"], 10)


class ConfluenceTests(unittest.TestCase):
    def test_enabled_reports_facts(self):
        d = project()
        cfg = {"docs": {"confluence": {"enabled": True, "space": "ENG", "parent_page_id": 123}}}
        res, facts = run(d, deep=True, config=cfg)
        self.assertEqual(facts["confluence"]["space"], "ENG")
        self.assertTrue(any(r["where"] == "confluence" for r in res))

    def test_link_without_enabling(self):
        d = project()
        write(d, "CLAUDE.md", "# Docs\nSee https://example.atlassian.net/wiki/spaces/ENG/overview\n" + "filler line here\n" * 6)
        res, _ = run(d, deep=True)
        self.assertTrue(any("not enabled" in m for m in wheres(res, "info")))


class DoctorIntegrationTests(unittest.TestCase):
    def test_deep_flag_adds_facts_and_never_errors(self):
        d = project()
        write(d, "src/a.py", "x = 1\n")
        out = subprocess.run([sys.executable, "-I", os.path.join(os.path.dirname(HERE), "scripts", "doctor.py"), "--project", d,
                              "--skip-tools", "--json", "--deep", "--home", tempfile.mkdtemp()], capture_output=True, text=True)
        doc = json.loads(out.stdout)
        self.assertIn("deep", doc)
        self.assertIn("complexity", doc["deep"])
        self.assertFalse([r for r in doc["results"] if r["where"].startswith(("claude.md", "complexity", "agents")) and r["level"] == "error"])
        light = subprocess.run([sys.executable, "-I", os.path.join(os.path.dirname(HERE), "scripts", "doctor.py"), "--project", d,
                                "--skip-tools", "--json", "--home", tempfile.mkdtemp()], capture_output=True, text=True)
        self.assertNotIn("deep", json.loads(light.stdout))
        self.assertTrue(any("no CLAUDE.md" in r["message"] for r in json.loads(light.stdout)["results"]))


if __name__ == "__main__":
    unittest.main()
