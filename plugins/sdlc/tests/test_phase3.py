"""Phase 3 tests: check runner, branch helper, attempt counter. Run: python3 -I plugins/sdlc/tests/test_phase3.py"""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
import branch  # noqa: E402
import run_checks  # noqa: E402
import state  # noqa: E402

GIT_ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")


def slurp(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def spit(path, text):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def call(mod, *argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = mod.main(list(argv))
    return code, json.loads(out.getvalue())


def project(commands, tool="custom", local=None):
    d = tempfile.mkdtemp(prefix="sdlc-p3-")
    os.makedirs(os.path.join(d, ".sdlc"))
    lines = ["schema: 1", "project: {name: x}", "build:", "  tool: %s" % tool, "  commands:"]
    for k, v in commands.items():
        lines.append("    %s: %s" % (k, json.dumps(v)))
    with open(os.path.join(d, ".sdlc", "config.yaml"), "w") as fh:
        fh.write("\n".join(lines) + "\n")
    if local:
        with open(os.path.join(d, ".sdlc", "config.local.yaml"), "w") as fh:
            fh.write(local)
    return d


class CheckTests(unittest.TestCase):
    def test_all_pass(self):
        p = project({"build": "true", "test": "echo ok", "lint": None})
        code, res = call(run_checks, "--project", p)
        self.assertEqual(code, 0)
        self.assertEqual([c["status"] for c in res["checks"]], ["pass", "pass", "skipped"])

    def test_build_failure_skips_tests(self):
        p = project({"build": "echo '[ERROR] COMPILATION ERROR'; exit 1", "test": "echo should-not-run", "lint": None})
        code, res = call(run_checks, "--project", p)
        self.assertEqual(code, 1)
        build, test, _ = res["checks"]
        self.assertEqual((build["status"], build["kind"]), ("fail", "failure"))
        self.assertEqual((test["status"], test["reason"]), ("skipped", "build failed"))

    def test_lint_failure_is_advisory(self):
        p = project({"build": "true", "test": "true", "lint": "echo style problem; exit 3"})
        code, res = call(run_checks, "--project", p)
        self.assertEqual(code, 0)
        self.assertTrue(res["ok"])
        self.assertEqual(res["checks"][2]["status"], "fail")

    def test_command_not_found_is_environment(self):
        p = project({"build": "true", "test": "definitely-not-a-command-xyz", "lint": None})
        code, res = call(run_checks, "--project", p)
        self.assertEqual(code, 1)
        self.assertEqual(res["checks"][1]["kind"], "environment")

    def test_timeout(self):
        p = project({"build": "sleep 5", "test": "true", "lint": None})
        code, res = call(run_checks, "--project", p, "--timeout", "1")
        self.assertEqual((code, res["checks"][0]["kind"]), (1, "timeout"))

    def test_missing_required_command_is_config_error(self):
        p = project({"build": "true", "test": None})
        code, res = call(run_checks, "--project", p)
        self.assertEqual(code, 2)
        self.assertIn("test", res["error"])

    def test_no_config(self):
        self.assertEqual(call(run_checks, "--project", tempfile.mkdtemp())[0], 2)

    def test_local_tool_path_replaces_executable(self):
        self.assertEqual(run_checks.apply_local_tools("mvn -B test", {"mvn": "/opt/m/bin/mvn"}), "/opt/m/bin/mvn -B test")
        self.assertEqual(run_checks.apply_local_tools("./mvnw test", {"mvnw": "/x/mvnw"}), "/x/mvnw test")
        self.assertEqual(run_checks.apply_local_tools("pytest", {}), "pytest")
        p = project({"build": "mytool", "test": "true"}, local="tools:\n  mytool: echo\n")
        self.assertEqual(call(run_checks, "--project", p, "--only", "build")[0], 0)

    def test_only_restricts_checks(self):
        p = project({"build": "true", "test": "exit 1"})
        code, res = call(run_checks, "--project", p, "--only", "build")
        self.assertEqual((code, [c["name"] for c in res["checks"]]), (0, ["build"]))

    def test_writes_verify_md_per_attempt(self):
        p = project({"build": "true", "test": "echo 'FAILED tests/test_a.py::test_x - assert 1 == 2'; exit 1"}, tool="python")
        run = tempfile.mkdtemp()
        call(run_checks, "--project", p, "--run", run, "--attempt", "1")
        call(run_checks, "--project", p, "--run", run, "--attempt", "2")
        text = slurp(os.path.join(run, "verify.md"))
        self.assertEqual(text.count("# Verification"), 1)
        self.assertIn("## Attempt 1", text)
        self.assertIn("## Attempt 2", text)
        self.assertIn("FAILED tests/test_a.py::test_x", text)

    def test_failure_extractors(self):
        maven = "\n".join(["[INFO] Running a.B", "[ERROR] Tests run: 3, Failures: 1, Errors: 0, Skipped: 0",
                           "[ERROR] a.B.t:12 expected:<1> but was:<2>", "[ERROR] -> [Help 1]",
                           "[ERROR] Failed to execute goal org.apache:surefire"])
        got = run_checks.extract_failures("maven", maven)
        self.assertEqual(len(got), 2)
        self.assertTrue(all("Help" not in l and "Failed to execute" not in l for l in got))
        py = "x\nFAILED tests/t.py::a - E\nE   assert 1 == 2\nok line"
        self.assertEqual(run_checks.extract_failures("python", py), ["FAILED tests/t.py::a - E", "E   assert 1 == 2"])
        self.assertEqual(run_checks.extract_failures("custom", "a\n\nb"), ["a", "b"])


class BranchTests(unittest.TestCase):
    def test_names(self):
        self.assertEqual(branch.render("{type}/{key}-{slug}", "feat", "ABC-12", "Add retry to importer!"),
                         "feat/ABC-12-add-retry-to-importer")
        self.assertEqual(branch.render("{type}/{key}-{slug}", "fix", "#34", "Null pointer"), "fix/34-null-pointer")
        self.assertEqual(branch.render("{key}-{slug}", "feat", "ABC-1", ""), "ABC-1-change")

    def test_ticket_number_only_pattern(self):
        self.assertEqual(branch.render("{key}", "feat", "DB-123", "Anything here"), "DB-123")
        self.assertEqual(branch.render("{key}", "fix", "#34", "x"), "34")
        with self.assertRaises(ValueError):
            branch.render("{type}/{slug}", "feat", "DB-123", "x")

    def test_invalid(self):
        with self.assertRaises(ValueError):
            branch.render("{type}-{slug}", "feat", "A-1", "x")
        with self.assertRaises(ValueError):
            branch.render("{type}/{key}", "wip", "A-1", "x")

    def test_info_and_snapshot(self):
        d = tempfile.mkdtemp(prefix="sdlc-git-")
        for c in (["init", "-q", "-b", "main"],):
            subprocess.run(["git", "-C", d] + c, check=True, env=GIT_ENV)
        self.assertIsNone(call(branch, "info", "--project", d)[1]["head"])
        spit(os.path.join(d, "a.txt"), "1")
        subprocess.run(["git", "-C", d, "add", "-A"], check=True, env=GIT_ENV)
        subprocess.run(["git", "-C", d, "commit", "-qm", "init"], check=True, env=GIT_ENV)
        spit(os.path.join(d, "unrelated.txt"), "keep me out")
        run = tempfile.mkdtemp()
        code, res = call(branch, "snapshot", "--project", d, "--run", run)
        self.assertEqual(code, 0)
        self.assertEqual(res["branch"], "main")
        base = json.loads(slurp(os.path.join(run, "baseline.json")))
        self.assertEqual(base["preexisting_changes"], ["?? unrelated.txt"])
        self.assertEqual(base["head"], res["head"])

    def test_not_a_repo(self):
        self.assertEqual(call(branch, "info", "--project", tempfile.mkdtemp())[0], 1)


class AttemptTests(unittest.TestCase):
    def test_counter_and_reset(self):
        plans = tempfile.mkdtemp()
        code, res = call(state, "new", "--plans-dir", plans, "--title", "t", "--ticket", "A-1")
        run = res["run"]
        counts = [call(state, "attempt", "--run", run)[1]["verify_attempts"] for _ in range(3)]
        self.assertEqual(counts, [1, 2, 3])
        self.assertEqual(call(state, "attempt", "--run", run, "--reset")[1]["verify_attempts"], 0)

    def test_failed_verify_blocks_then_reopens(self):
        plans = tempfile.mkdtemp()
        run = call(state, "new", "--plans-dir", plans, "--title", "t", "--ticket", "A-1", "--from", "implement")[1]["run"]
        call(state, "step", "--run", run, "--step", "verify", "--status", "failed", "--note", "3 attempts used")
        nxt = call(state, "next", "--run", run)[1]
        self.assertEqual((nxt["action"], nxt["step"]), ("step", "implement"))  # implement still pending
        call(state, "step", "--run", run, "--step", "implement", "--status", "done")
        nxt = call(state, "next", "--run", run)[1]
        self.assertEqual((nxt["action"], nxt["step"], nxt["note"]), ("failed", "verify", "3 attempts used"))
        call(state, "step", "--run", run, "--step", "verify", "--status", "pending")
        self.assertEqual(call(state, "next", "--run", run)[1]["step"], "verify")


if __name__ == "__main__":
    unittest.main(verbosity=2)
