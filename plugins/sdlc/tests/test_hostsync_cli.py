"""Plan 003 step 4: adopt --sync-hosts and the doctor cross-host checks."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
sys.path.insert(0, HERE)
import adopt  # noqa: E402
import doctor  # noqa: E402
import hostsync  # noqa: E402
from test_hostsync import make, spit  # noqa: E402


def call(fn, *args):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = fn(list(args))
    return code, buf.getvalue()


class AdoptSyncTests(unittest.TestCase):
    def test_preview_changes_nothing_and_apply_writes(self):
        d = make()
        code, out = call(adopt.main, "propose", "--project", d, "--sync-hosts", "--home", tempfile.mkdtemp())
        res = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual({v["ref"] for v in res["invisible"]}, {"project:scout", "project:fixer", "project:s"})
        self.assertTrue(any(f["path"].endswith("scout.toml") for f in res["files"]))
        self.assertFalse(os.path.exists(os.path.join(d, ".codex")))
        code, out = call(adopt.main, "propose", "--project", d, "--sync-hosts", "--apply", "--home", tempfile.mkdtemp())
        self.assertTrue(os.path.isfile(os.path.join(d, ".codex", "agents", "scout.toml")))
        self.assertIn(".opencode/agents/fixer.md", json.loads(out)["written"])

    def test_full_proposal_has_other_hosts_section(self):
        d = make()
        res = adopt.propose(d, tempfile.mkdtemp())
        self.assertIn("## Other hosts", adopt.render_report(res))

    def test_apply_refused_without_source_host(self):
        d = make()
        spit(os.path.join(d, ".sdlc", "config.yaml"), "hosts: [claude, codex]\n")
        code, out = call(adopt.main, "propose", "--project", d, "--sync-hosts", "--apply")
        self.assertEqual(code, 1)
        self.assertFalse(os.path.exists(os.path.join(d, ".codex")))


class DoctorTests(unittest.TestCase):
    def test_warns_invisible_then_clean_after_sync(self):
        d = make()
        home = tempfile.mkdtemp()
        cfg = hostsync.load_cfg(d)
        before = hostsync.doctor_findings(d, cfg, home)
        self.assertTrue(any(f["level"] == "warn" and "scout" in f["message"] and "codex" in f["message"]
                            and f["fix"] == "/sdlc:adopt --sync-hosts" for f in before))
        hostsync.main(["--project", d])
        after = [f for f in hostsync.doctor_findings(d, cfg, home) if f["level"] in ("warn", "error")]
        self.assertEqual(after, [])

    def test_stale_and_hand_edited(self):
        d = make()
        hostsync.main(["--project", d])
        cfg = hostsync.load_cfg(d)
        spit(os.path.join(d, ".claude", "agents", "scout.md"), "---\nname: scout\ndescription: new\ntools: Read\n---\nchanged\n")
        p = os.path.join(d, ".codex", "agents", "fixer.toml")
        spit(p, open(p).read() + "# mine\n")
        msgs = [f["message"] for f in hostsync.doctor_findings(d, cfg, tempfile.mkdtemp())]
        self.assertTrue(any("stale" in m and "scout" in m for m in msgs))
        self.assertTrue(any("edited by hand" in m and "fixer" in m for m in msgs))

    def test_trigger_on_invisible_agent_is_an_error(self):
        d = make(extra="extensions:\n  triggers:\n    - { paths: [\"a/**\"], agent: \"project:scout\" }\n")
        errs = [f for f in hostsync.doctor_findings(d, hostsync.load_cfg(d), tempfile.mkdtemp()) if f["level"] == "error"]
        self.assertEqual(len(errs), 1)
        self.assertIn("project:scout", errs[0]["message"])

    def test_single_host_silent(self):
        d = make(hosts="[claude]")
        self.assertEqual(hostsync.doctor_findings(d, hostsync.load_cfg(d)), [])

    def test_doctor_cli_includes_findings(self):
        d = make()
        code, out = call(doctor.main, "--project", d, "--skip-tools", "--json", "--home", tempfile.mkdtemp())
        self.assertTrue(any(r["where"].startswith("hosts.") for r in json.loads(out)["results"]))


if __name__ == "__main__":
    unittest.main()
