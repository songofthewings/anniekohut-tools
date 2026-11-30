"""Phase 2 tests: run state and gate protocol. Run: python3 -I plugins/sdlc/tests/test_phase2.py"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
import state  # noqa: E402
import cfg as cfgmod  # noqa: E402


def cli(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = state.main(list(argv))
    return code, json.loads(out.getvalue())


class RunTests(unittest.TestCase):
    def setUp(self):
        self.plans = tempfile.mkdtemp(prefix="sdlc-plans-")

    def new(self, *extra, ticket="ABC-12", title="Add retry to the importer!"):
        args = ["new", "--plans-dir", self.plans, "--title", title] + (["--ticket", ticket] if ticket else []) + list(extra)
        code, res = cli(*args)
        self.assertEqual(code, 0, res)
        return res["run"]

    def finish(self, run, *steps):
        for n in steps:
            self.assertEqual(cli("step", "--run", run, "--step", str(n), "--status", "done")[0], 0)

    def test_folder_name_and_initial_state(self):
        run = self.new()
        self.assertEqual(os.path.basename(run), "ABC-12-add-retry-to-the-importer")
        code, nxt = cli("next", "--run", run)
        self.assertEqual((nxt["action"], nxt["step"], nxt["skill"]), ("step", 1, "analyze"))

    def test_no_ticket_gets_generated_key(self):
        run = self.new(ticket=None, title="Quick fix")
        self.assertTrue(os.path.basename(run).startswith("RUN-"))

    def test_reaches_g1_then_stop_and_resume(self):
        """Phase 2 exit criterion."""
        run = self.new()
        self.finish(run, 1, 2, 3, 4)
        code, nxt = cli("next", "--run", run)
        self.assertEqual((nxt["action"], nxt["gate"], nxt["after_step"]), ("gate", "G1", 4))
        # cannot run step 5 unnoticed: next keeps returning the gate until approved
        self.assertEqual(cli("next", "--run", run)[1]["gate"], "G1")
        # user stops at G1
        self.assertEqual(cli("gate", "--run", run, "--gate", "G1", "--decision", "stop", "--note", "split it")[0], 0)
        self.assertEqual(cli("next", "--run", run)[1]["action"], "stopped")
        # resume from disk in a "new session": state is the only source of truth
        self.assertTrue(state.load(run)["stopped"])
        self.assertEqual(cli("resume", "--run", run)[0], 0)
        self.assertEqual(cli("next", "--run", run)[1]["gate"], "G1")
        cli("gate", "--run", run, "--gate", "G1", "--decision", "approve")
        self.assertEqual(cli("next", "--run", run)[1]["step"], 5)
        hist = state.load(run)["gates"]["G1"]["history"]
        self.assertEqual([h["decision"] for h in hist], ["stop", "approve"])

    def test_adjust_reopens_plan_step(self):
        run = self.new()
        self.finish(run, 1, 2, 3, 4)
        cli("gate", "--run", run, "--gate", "G1", "--decision", "adjust", "--note", "smaller scope")
        nxt = cli("next", "--run", run)[1]
        self.assertEqual((nxt["action"], nxt["step"]), ("step", 4))

    def test_gate_before_step_done_rejected(self):
        run = self.new()
        code, res = cli("gate", "--run", run, "--gate", "G1", "--decision", "approve")
        self.assertEqual(code, 1)
        self.assertIn("not finished", res["error"])

    def test_bad_gate_decision_rejected(self):
        run = self.new()
        self.finish(run, 1, 2, 3, 4)
        self.assertEqual(cli("gate", "--run", run, "--gate", "G1", "--decision", "maybe")[0], 1)
        self.assertEqual(cli("gate", "--run", run, "--gate", "G9", "--decision", "approve")[0], 1)

    def test_skip_and_range(self):
        run = self.new("--skip", "2", "--to", "4")
        st = state.load(run)
        self.assertEqual(st["steps"]["2"]["status"], "skipped")
        self.assertEqual(st["steps"]["5"]["status"], "skipped")
        self.finish(run, 1, 3, 4)
        cli("gate", "--run", run, "--gate", "G1", "--decision", "approve")
        self.assertEqual(cli("next", "--run", run)[1]["action"], "done")

    def test_unskippable_step_rejected(self):
        code, res = cli("new", "--plans-dir", self.plans, "--title", "x", "--skip", "1")
        self.assertEqual(code, 1)
        self.assertIn("cannot be skipped", res["error"])

    def test_skipped_deploy_skips_its_gate(self):
        run = self.new("--skip", "9,10,11,12", "--from", "8")
        self.finish(run, 8)
        cli("gate", "--run", run, "--gate", "G3", "--decision", "user-commits")
        self.finish(run, 13)
        self.assertEqual(cli("next", "--run", run)[1]["action"], "done")

    def test_duplicate_run_refused(self):
        self.new()
        code, res = cli("new", "--plans-dir", self.plans, "--ticket", "ABC-12", "--title", "Add retry to the importer!")
        self.assertEqual(code, 1)

    def test_set_validates(self):
        run = self.new()
        self.assertEqual(cli("set", "size=M", "branch=feat/abc-12-x", "--run", run)[0], 0)
        self.assertEqual(cli("set", "size=XXL", "--run", run)[0], 1)
        self.assertEqual(cli("set", "ticket=Z-1", "--run", run)[0], 1)
        self.assertEqual(state.load(run)["size"], "M")

    def test_add_commit_and_unknown_field(self):
        run = self.new()
        self.assertEqual(cli("add", "--run", run, "--field", "commits", "--value", "abc123")[0], 0)
        self.assertEqual(state.load(run)["commits"], ["abc123"])
        self.assertEqual(cli("add", "--run", run, "--field", "gates", "--value", "x")[0], 1)

    def test_revise_plan_resets_steps_and_gates(self):
        run = self.new()
        self.finish(run, 1, 2, 3, 4, 5, 6, 7)
        cli("gate", "--run", run, "--gate", "G1", "--decision", "approve")
        cli("revise-plan", "--run", run)
        st = state.load(run)
        self.assertEqual(st["plan_revision"], 2)
        self.assertEqual([st["steps"][str(n)]["status"] for n in range(4, 8)], ["pending"] * 4)
        self.assertEqual(st["steps"]["1"]["status"], "done")
        self.assertNotIn("G1", st["gates"])
        self.assertEqual(cli("next", "--run", run)[1]["step"], 4)

    def test_failed_step_blocks(self):
        run = self.new()
        cli("step", "--run", run, "--step", "1", "--status", "failed", "--note", "tool error")
        nxt = cli("next", "--run", run)[1]
        self.assertEqual((nxt["action"], nxt["note"]), ("failed", "tool error"))

    def test_running_step_is_resumed(self):
        run = self.new()
        cli("step", "--run", run, "--step", "1", "--status", "running")
        self.assertTrue(cli("next", "--run", run)[1]["resumed"])

    def test_list_newest_first_and_hides_finished(self):
        a = self.new(ticket="ABC-1", title="one")
        b = self.new(ticket="ABC-2", title="two")
        cli("step", "--run", a, "--step", "1", "--status", "done")  # touches a: now newest
        runs = cli("list", "--plans-dir", self.plans)[1]
        self.assertEqual([r["ticket"] for r in runs], ["ABC-1", "ABC-2"])
        self.finish(b, 1, 2, 3, 4)
        cli("gate", "--run", b, "--gate", "G1", "--decision", "stop")
        self.assertEqual([r["ticket"] for r in cli("list", "--plans-dir", self.plans)[1]], ["ABC-1"])
        self.assertEqual(len(cli("list", "--plans-dir", self.plans, "--all")[1]), 2)

    def test_missing_and_corrupt_state(self):
        self.assertEqual(cli("show", "--run", os.path.join(self.plans, "nope"))[0], 2)
        run = self.new()
        with open(os.path.join(run, "state.json"), "w") as fh:
            fh.write("{broken")
        self.assertEqual(cli("show", "--run", run)[0], 1)

    def test_write_is_atomic_no_temp_left(self):
        run = self.new()
        self.finish(run, 1)
        self.assertEqual([f for f in os.listdir(run) if f.startswith(".state-")], [])


class CfgTests(unittest.TestCase):
    def test_get_and_local_overlay(self):
        d = tempfile.mkdtemp(prefix="sdlc-cfg-")
        os.makedirs(os.path.join(d, ".sdlc"))
        with open(os.path.join(d, ".sdlc", "config.yaml"), "w") as fh:
            fh.write("schema: 1\nproject: {name: x}\ndocs:\n  local:\n    plans: docs/plans\n")
        with open(os.path.join(d, ".sdlc", "config.local.yaml"), "w") as fh:
            fh.write("docs:\n  local:\n    plans: other/plans\n")
        cfg = cfgmod.load_config(d)
        self.assertEqual(cfgmod.get(cfg, "docs.local.plans"), "other/plans")
        self.assertIsNone(cfgmod.get(cfg, "docs.nope.x"))
        with self.assertRaises(FileNotFoundError):
            cfgmod.load_config(tempfile.mkdtemp())


if __name__ == "__main__":
    unittest.main(verbosity=2)
