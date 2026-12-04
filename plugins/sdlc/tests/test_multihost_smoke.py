"""Plan 003 step 6: a Claude-sourced fixture project, one smoke test per host (before and after the sync)."""
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import hostsync  # noqa: E402
import roster  # noqa: E402

FIXTURE = os.path.join(HERE, "fixtures", "multihost")


def copy_fixture():
    d = os.path.join(tempfile.mkdtemp(prefix="sdlc-mh-"), "p")
    # only the source host's files: generated copies that may sit in the fixture folder must not leak into the tests
    shutil.copytree(FIXTURE, d, ignore=shutil.ignore_patterns(".codex", ".opencode", ".agents"))
    return d


def invoke(d, host, ref="project:db-specialist"):
    cfg = hostsync.load_cfg(d)
    ros = roster.build_roster(d, cfg, tempfile.mkdtemp())
    e = roster.resolve(ref, ros, host)
    return e, roster.invocation(e, host)


class SmokeTests(unittest.TestCase):
    def test_before_sync_claude_native_others_fall_back(self):
        d = copy_fixture()
        _e, inv = invoke(d, "claude")
        self.assertEqual(inv, {"tool": "Agent", "subagent_type": "db-specialist"})
        for host in ("codex", "opencode"):
            _e, inv = invoke(d, host)
            self.assertTrue(inv["fallback"], host)
            self.assertTrue(inv["prompt_file"].endswith(os.path.join(".claude", "agents", "db-specialist.md")))
        _e, skill = invoke(d, "codex", "project:release-notes")
        self.assertTrue(skill["fallback"])
        _e, skill = invoke(d, "opencode", "project:release-notes")
        self.assertNotIn("fallback", skill)  # opencode reads .claude/skills itself

    def test_after_sync_every_host_has_a_native_copy(self):
        d = copy_fixture()
        self.assertEqual(hostsync.main(["--project", d]), 0)
        self.assertEqual(hostsync.main(["--project", d, "--check"]), 0)
        for host in ("claude", "codex", "opencode"):
            e, inv = invoke(d, host)
            self.assertNotIn("fallback", inv, host)
            self.assertIn(host, e["readers"])
        self.assertEqual(invoke(d, "opencode")[1], {"tool": "task", "subagent_type": "db-specialist"})
        _e, sel = None, roster.select(hostsync.load_cfg(d), roster.build_roster(d, hostsync.load_cfg(d), tempfile.mkdtemp()),
                                      "implement", ["db/migrations/001.sql"])
        self.assertTrue(sel["triggered"][0]["found"])

    def test_doctor_is_clean_after_sync(self):
        d = copy_fixture()
        cfg = hostsync.load_cfg(d)
        home = tempfile.mkdtemp()
        self.assertTrue([f for f in hostsync.doctor_findings(d, cfg, home) if f["level"] == "error"])  # trigger on an invisible agent
        hostsync.main(["--project", d])
        self.assertEqual([f for f in hostsync.doctor_findings(d, cfg, home) if f["level"] in ("warn", "error")], [])

    def test_fixture_config_is_valid(self):
        import sdlclib
        errors = [f for f in sdlclib.check_config(hostsync.load_cfg(FIXTURE), FIXTURE) if f["level"] == "error"]
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
