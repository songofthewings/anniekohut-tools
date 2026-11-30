"""Doctor tool checks driven by the config. Run: python3 -I plugins/sdlc/tests/test_tools.py"""
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
import doctor  # noqa: E402


def project(origin=None):
    d = tempfile.mkdtemp(prefix="sdlc-tools-")
    subprocess.run(["git", "-C", d, "init", "-q"], check=True)
    if origin:
        subprocess.run(["git", "-C", d, "remote", "add", "origin", origin], check=True)
    return d


def which_only(*present):
    return lambda name: "/bin/" + name if name in present else None


class CommandToolTests(unittest.TestCase):
    cfg = {"build": {"commands": {"build": "python3 -m compileall -q .", "test": "python3 -m pytest -q", "lint": "ruff check ."}}}

    def test_missing_pytest_and_ruff(self):
        def fake_run(cmd):
            return (1, "no module") if "pytest" in cmd or "import pytest" in cmd else (0, "ok")
        with mock.patch.object(doctor.shutil, "which", which_only("python3")), mock.patch.object(doctor, "run", fake_run):
            res = doctor.check_command_tools(project(), self.cfg)
        warns = {r["where"]: r for r in res if r["level"] == "warn"}
        self.assertIn("build.commands.test", warns)
        self.assertIn("pip install pytest", warns["build.commands.test"]["fix"])
        self.assertIn("build.commands.lint", warns)
        self.assertIn("pip install ruff", warns["build.commands.lint"]["fix"])
        self.assertNotIn("build.commands.build", warns)

    def test_all_present(self):
        with mock.patch.object(doctor.shutil, "which", which_only("python3", "ruff")), mock.patch.object(doctor, "run", lambda c: (0, "ok")):
            res = doctor.check_command_tools(project(), self.cfg)
        self.assertEqual([r for r in res if r["level"] != "ok"], [])


class EnvironmentTests(unittest.TestCase):
    def check(self, cfg, origin=None, present=("gh", "python3", "java", "php", "composer"), runs=None, mcp=None):
        real_run = doctor.run

        def fake_run(cmd):
            if cmd[0] == "git":
                return real_run(cmd)
            key = " ".join(cmd)
            for k, v in (runs or {}).items():
                if k in key:
                    return v
            return (0, "ok")
        with mock.patch.object(doctor.shutil, "which", which_only(*present)), mock.patch.object(doctor, "run", fake_run), \
                mock.patch.object(doctor, "mcp_list", lambda: mcp):
            return doctor.check_environment(project(origin), cfg)

    def levels(self, res):
        return {r["where"]: r["level"] for r in res}

    def test_gh_missing_when_github_actions(self):
        res = self.check({"deploy": {"provider": "github-actions"}}, present=("python3",))
        self.assertEqual(self.levels(res).get("gh"), "warn")

    def test_gh_not_needed_without_github(self):
        self.assertNotIn("gh", self.levels(self.check({"deploy": {"provider": "none"}})))

    def test_gh_read_only_is_flagged(self):
        res = self.check({}, origin="git@github.com-me:me/app.git",
                         runs={"viewerPermission": (0, "READ"), "api user": (0, "someone")})
        r = [x for x in res if x["where"] == "gh.repo"][0]
        self.assertEqual(r["level"], "warn")
        self.assertIn("someone", r["message"])
        self.assertIn("me/app", r["message"])

    def test_gh_write_access_ok_and_not_logged_in(self):
        res = self.check({}, origin="https://github.com/me/app.git", runs={"viewerPermission": (0, "WRITE"), "api user": (0, "me")})
        self.assertEqual(self.levels(res)["gh.repo"], "ok")
        res = self.check({}, origin="https://github.com/me/app.git", runs={"auth status": (1, "no")})
        self.assertEqual(self.levels(res)["gh"], "warn")

    def test_language_runtimes(self):
        cfg = {"project": {"languages": ["python", "java", "php"]}}
        res = self.check(cfg, present=("python3",))
        lv = self.levels(res)
        self.assertEqual((lv["python3"], lv["java"], lv["php"], lv["composer"]), ("ok", "warn", "warn", "warn"))

    def test_review_tools(self):
        res = self.check({"review": {"tools": {"python": ["ruff"], "java": ["checkstyle"]}}}, present=("ruff",))
        self.assertEqual(self.levels(res)["review.tools.python"], "ok")
        self.assertEqual(self.levels(res)["review.tools.java"], "warn")

    def test_atlassian_connector(self):
        jira = {"tickets": {"trackers": ["jira"]}}
        self.assertEqual(self.levels(self.check(jira, mcp="atlassian: https://x - ✓ Connected"))["atlassian mcp"], "ok")
        self.assertEqual(self.levels(self.check(jira, mcp="other: ✓ Connected"))["atlassian mcp"], "warn")
        self.assertEqual(self.levels(self.check(jira, mcp=None))["atlassian mcp"], "warn")
        self.assertEqual(self.levels(self.check(jira, mcp="atlassian: https://x - ✗ Failed to connect"))["atlassian mcp"], "warn")
        conf = {"docs": {"confluence": {"enabled": True}}}
        self.assertIn("Confluence", [r for r in self.check(conf, mcp="")][0]["message"])
        self.assertNotIn("atlassian mcp", self.levels(self.check({"tickets": {"trackers": ["github"]}}, mcp="")))


if __name__ == "__main__":
    unittest.main()
