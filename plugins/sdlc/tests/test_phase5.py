"""Phase 5 tests: commit, deploy, PR and report helpers, gate guards, dry-run. Run: python3 -I plugins/sdlc/tests/test_phase5.py"""
import contextlib
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
import commit  # noqa: E402
import deploy  # noqa: E402
import pr  # noqa: E402
import report  # noqa: E402
import review_report  # noqa: E402
import shiplib  # noqa: E402
import state  # noqa: E402

GIT_ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")
os.environ.update({k: v for k, v in GIT_ENV.items() if k.startswith("GIT_")})


def spit(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def git(d, *args):
    return subprocess.run(["git", "-C", d] + list(args), check=True, capture_output=True, text=True).stdout.strip()


def call(mod, *argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = mod.main(list(argv))
    return code, json.loads(out.getvalue())


def project(deploy_yaml="deploy:\n  provider: none\n"):
    d = tempfile.mkdtemp(prefix="sdlc-p5-")
    git(d, "init", "-q", "-b", "main")
    spit(os.path.join(d, ".sdlc", "config.yaml"), "schema: 1\nproject: {name: x}\nvcs: {base_branch: main}\n" + deploy_yaml)
    spit(os.path.join(d, "README.md"), "x\n")
    git(d, "add", "-A")
    git(d, "commit", "-q", "-m", "init")
    return d


def make_run(d):
    plans = os.path.join(d, "docs", "plans")
    code, res = call(state, "new", "--plans-dir", plans, "--ticket", "ABC-1", "--title", "Add thing", "--source", "s")
    return res["run"]


def gate(run, g, decision):
    st = state.load(run)
    for n in st["steps"]:
        st["steps"][n]["status"] = "done"
    state.save(run, st)
    st = state.load(run)
    state.record_gate(st, g, decision)
    state.save(run, st)


def fake_gh_log():
    for d in os.environ["PATH"].split(os.pathsep):
        if os.path.isfile(os.path.join(d, "gh")) and os.path.isfile(os.path.join(d, "calls.log")):
            return os.path.join(d, "gh")
    raise AssertionError("no fake gh")


def fake_gh(script_body):
    """Put a fake `gh` first on PATH. script_body is a python function body reading sys.argv."""
    d = tempfile.mkdtemp(prefix="fakegh-")
    path = os.path.join(d, "gh")
    spit(path, "#!/usr/bin/env python3\nimport sys, json\nargs = sys.argv[1:]\nlog = open(%r, 'a'); log.write(' '.join(args) + '\\n'); log.close()\n%s\n"
         % (os.path.join(d, "calls.log"), script_body))
    os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)
    os.environ["PATH"] = d + os.pathsep + os.environ["PATH"]
    return d


class CommitTests(unittest.TestCase):
    def test_plan_leaves_out_secrets_run_docs_and_preexisting(self):
        d = project()
        spit(os.path.join(d, "old.py"), "old\n")
        run = make_run(d)
        spit(os.path.join(run, "baseline.json"), json.dumps({"head": git(d, "rev-parse", "HEAD"), "preexisting_changes": ["?? old.py"]}))
        spit(os.path.join(d, "src", "a.py"), "a\n")
        spit(os.path.join(d, ".env"), "TOKEN=1\n")
        code, res = call(commit, "plan", "--project", d, "--run", run)
        self.assertEqual(res["files"], ["src/a.py"])
        self.assertEqual(res["left_out"]["preexisting"], ["old.py"])
        self.assertEqual(res["left_out"]["sensitive"], [".env"])
        self.assertTrue(any("state.json" in f for f in res["left_out"]["run_docs"]))

    def test_plan_flags_base_branch(self):
        d = project()
        spit(os.path.join(d, "a.py"), "a\n")
        self.assertTrue(commit.plan(d)["on_base_branch"])

    def test_message_checks(self):
        self.assertEqual(commit.check_message("ABC-1: add retry\n\nWhy.", "ABC-1", "ticket-prefix"), [])
        self.assertTrue(commit.check_message("add retry", "ABC-1", "ticket-prefix"))
        self.assertTrue(commit.check_message("x" * 80))
        self.assertTrue(commit.check_message("Add retry.\n"))
        self.assertTrue(commit.check_message("Add retry\nno blank line"))
        self.assertTrue(commit.check_message("fix: thing", "ABC-1", "conventional"))  # key missing
        self.assertEqual(commit.check_message("fix(api): thing\n\nRefs: ABC-1", "ABC-1", "conventional"), [])
        self.assertTrue(commit.check_message("{key}: <imperative summary>"))
        # short format (default): at most one short sentence of body, footers do not count
        self.assertEqual(commit.check_message("Fix retry\n\nThe API times out under load.\n\nRefs: ABC-1", "ABC-1"), [])
        self.assertTrue(commit.check_message("Fix retry\n\nOne.\nTwo."))
        self.assertTrue(commit.check_message("Fix retry\n\n" + "x" * 101))
        self.assertEqual(commit.check_message("Fix retry\n\nOne.\nTwo.", fmt="full"), [])

    def test_commit_refused_without_gate(self):
        d = project()
        run = make_run(d)
        spit(os.path.join(d, "a.py"), "a\n")
        spit(os.path.join(run, "m.txt"), "ABC-1: add a\n")
        code, res = call(commit, "commit", "--project", d, "--run", run, "--files", "a.py", "--message-file", os.path.join(run, "m.txt"))
        self.assertEqual(code, 1)
        self.assertIn("G3", res["error"])
        self.assertEqual(git(d, "rev-list", "--count", "HEAD"), "1")

    def test_commit_dry_run_and_real(self):
        d = project()
        run = make_run(d)
        gate(run, "G3", "commit-for-me")
        spit(os.path.join(d, "a.py"), "a\n")
        spit(os.path.join(d, "unrelated.py"), "u\n")
        msg = os.path.join(run, "m.txt")
        spit(msg, "ABC-1: add a\n")
        code, res = call(commit, "commit", "--project", d, "--run", run, "--files", "a.py", "--message-file", msg, "--dry-run")
        self.assertEqual((code, res["dry_run"], res["sha"]), (0, True, None))
        self.assertEqual(git(d, "rev-list", "--count", "HEAD"), "1")
        code, res = call(commit, "commit", "--project", d, "--run", run, "--files", "a.py", "--message-file", msg)
        self.assertEqual(code, 0)
        self.assertEqual(git(d, "rev-parse", "HEAD"), res["sha"])
        self.assertEqual(git(d, "show", "--name-only", "--format=", "HEAD"), "a.py")
        self.assertIn("unrelated.py", git(d, "status", "--porcelain"))
        self.assertEqual(state.load(run)["commits"], [res["sha"]])

    def test_commit_refuses_secrets(self):
        d = project()
        run = make_run(d)
        gate(run, "G3", "commit-for-me")
        spit(os.path.join(d, ".env"), "T=1\n")
        spit(os.path.join(run, "m.txt"), "m\n")
        code, res = call(commit, "commit", "--project", d, "--run", run, "--files", ".env", "--message-file", os.path.join(run, "m.txt"))
        self.assertEqual(code, 1)
        self.assertIn("secrets", res["error"])

    def test_record_user_commits(self):
        d = project()
        run = make_run(d)
        spit(os.path.join(run, "baseline.json"), json.dumps({"head": git(d, "rev-parse", "HEAD"), "preexisting_changes": []}))
        gate(run, "G3", "user-commits")
        spit(os.path.join(d, "a.py"), "a\n")
        git(d, "add", "-A")
        git(d, "commit", "-q", "-m", "mine")
        code, res = call(commit, "record", "--project", d, "--run", run)
        self.assertEqual(len(res["recorded"]), 1)
        self.assertEqual(call(commit, "record", "--project", d, "--run", run)[1]["recorded"], [])


class DeployTests(unittest.TestCase):
    GHA = ("deploy:\n  provider: github-actions\n  workflow: build-and-deploy.yml\n  default_env: dev\n  envs: [dev, qa]\n"
           "  inputs: {environment: \"{env}\"}\n  watch: {timeout_min: 1}\n  auto_tests: {job_pattern: \"^test\"}\n")

    def test_plan_none_and_gha(self):
        self.assertFalse(call(deploy, "plan", "--project", project())[1]["available"])
        d = project(self.GHA)
        res = call(deploy, "plan", "--project", d, "--env", "qa", "--ref", "feat/x")[1]
        self.assertEqual(res["command"], ["gh", "workflow", "run", "build-and-deploy.yml", "--ref", "feat/x", "-f", "environment=qa"])
        code, res = call(deploy, "plan", "--project", d, "--env", "prod")
        self.assertEqual(code, 1)

    def test_trigger_needs_g4_and_dry_run(self):
        d = project(self.GHA)
        run = make_run(d)
        code, res = call(deploy, "trigger", "--project", d, "--run", run, "--env", "dev", "--ref", "b", "--dry-run")
        self.assertEqual(code, 1)
        gate(run, "G4", "no")
        self.assertEqual(call(deploy, "trigger", "--project", d, "--run", run, "--env", "dev", "--ref", "b", "--dry-run")[0], 1)
        gate(run, "G4", "deploy")
        code, res = call(deploy, "trigger", "--project", d, "--run", run, "--env", "dev", "--ref", "b", "--dry-run")
        self.assertEqual(code, 0)
        self.assertTrue(res["result"]["dry_run"])
        self.assertIn("gh workflow run build-and-deploy.yml --ref b -f environment=dev", res["result"]["cmd"])

    def test_locate_watch_report_with_fake_gh(self):
        fake_gh("""
if args[:2] == ['run', 'list']:
    print(json.dumps([{"databaseId": 7, "headSha": "abc1234ffff", "status": "queued", "createdAt": "2026-01-02"},
                      {"databaseId": 6, "headSha": "zzz", "status": "completed", "createdAt": "2026-01-01"}]))
elif args[:2] == ['run', 'view']:
    print(json.dumps({"status": "completed", "conclusion": "failure", "url": "https://x/runs/7",
        "jobs": [{"name": "build", "status": "completed", "conclusion": "success"},
                 {"name": "test-api", "status": "completed", "conclusion": "failure"}]}))
""")
        d = project(self.GHA)
        res = deploy.locate(d, "feat/x", "abc1234ffff")
        self.assertEqual(res["run"]["databaseId"], 7)
        self.assertFalse(deploy.locate(d, "feat/x", "nomatch")["found"])
        w = deploy.watch(7, 1, 0, sleep=lambda s: None)
        self.assertEqual((w["finished"], w["conclusion"]), (True, "failure"))
        rep = deploy.report(7, "^test")
        self.assertEqual([j["name"] for j in rep["auto_test_jobs"]], ["test-api"])
        self.assertEqual([j["name"] for j in rep["jobs"]], ["build"])
        self.assertEqual(rep["failed_jobs"], ["test-api"])

    def test_locate_saves_run_id_in_state(self):
        fake_gh("""
print(json.dumps([{"databaseId": 99, "headSha": "abc1234ffff", "status": "completed", "createdAt": "2026-01-02"}]))
""")
        d = project(self.GHA)
        run = make_run(d)
        code, res = call(deploy, "locate", "--project", d, "--run", run, "--ref", "feat/x", "--sha", "abc1234ffff")
        self.assertEqual((code, res["saved_to_state"]), (0, True))
        self.assertEqual(state.load(run)["deploy_run_id"], "99")
        code, res = call(deploy, "locate", "--project", d, "--run", run, "--ref", "feat/x", "--sha", "nomatch")
        self.assertNotIn("saved_to_state", res)

    def test_watch_times_out(self):
        fake_gh("print(json.dumps({'status': 'in_progress', 'jobs': []}))")
        ticks = iter(range(0, 10000, 40))
        w = deploy.watch(1, 1, 0, sleep=lambda s: None, clock=lambda: next(ticks))
        self.assertEqual((w["finished"], w["timed_out"]), (False, True))


class PrTests(unittest.TestCase):
    def test_create_needs_gate_and_saves_url(self):
        d = project()
        run = make_run(d)
        spit(os.path.join(run, "body.md"), "body\n")
        args = ["create", "--project", d, "--run", run, "--title", "ABC-1 add", "--body-file", os.path.join(run, "body.md"),
                "--base", "main", "--head", "feat/x"]
        self.assertEqual(call(pr, *args)[0], 1)
        gate(run, "G5", "create-pr")
        fake_gh("print('https://github.com/o/r/pull/12')")
        code, res = call(pr, *args)
        self.assertEqual((code, res["url"]), (0, "https://github.com/o/r/pull/12"))
        self.assertEqual(state.load(run)["pr_url"], "https://github.com/o/r/pull/12")

    def test_dry_run_creates_nothing(self):
        d = project()
        run = make_run(d)
        gate(run, "G5", "create-pr")
        code, res = call(pr, "create", "--project", d, "--run", run, "--title", "t", "--body-file", "b", "--base", "main", "--head", "h", "--dry-run")
        self.assertEqual((code, res["url"], res["result"]["dry_run"]), (0, None, True))
        self.assertIsNone(state.load(run)["pr_url"])

    def test_push_allowed_by_g4_deploy_or_g5(self):
        d = project()
        run = make_run(d)
        self.assertEqual(call(pr, "push", "--project", d, "--run", run, "--branch", "b", "--dry-run")[0], 1)
        gate(run, "G4", "deploy")
        self.assertEqual(call(pr, "push", "--project", d, "--run", run, "--branch", "b", "--dry-run")[0], 0)

    def test_comment_requires_ai_label(self):
        d = project()
        run = make_run(d)
        gate(run, "G5", "create-pr")
        plain = os.path.join(run, "plain.md")
        spit(plain, "Looks bad\n")
        code, res = call(pr, "comment", "--project", d, "--run", run, "--file", plain, "--pr", "12", "--dry-run")
        self.assertEqual(code, 1)
        self.assertIn("AI review comment", res["error"])
        findings = {"findings": [{"id": "F1", "severity": "major", "title": "t", "location": "a.py:1", "lens": "correctness",
                                  "evidence": "e", "fix": "f", "verification": "confirmed", "decision": "pr-comment"}]}
        good = os.path.join(run, "review-pr-comment.md")
        spit(good, review_report.pr_comment(findings))
        code, res = call(pr, "comment", "--project", d, "--run", run, "--file", good, "--pr", "12", "--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("gh pr comment 12 --body-file", res["result"]["cmd"])

    def test_title_check(self):
        self.assertEqual(pr.check_title("ABC-1 add thing", "ABC-1"), [])
        self.assertTrue(pr.check_title("add thing", "ABC-1"))


class ExistingPrTests(unittest.TestCase):
    PR = {"number": 1, "url": "https://github.com/o/r/pull/1", "title": "feat: a", "body": "old body",
          "baseRefName": "main", "headRefName": "feat/x", "isDraft": False}

    def repo_with_remote(self):
        d = project()
        bare = tempfile.mkdtemp(prefix="sdlc-bare-")
        subprocess.run(["git", "init", "-q", "--bare", bare], check=True)
        git(d, "remote", "add", "origin", bare)
        git(d, "switch", "-q", "-c", "feat/x")
        git(d, "push", "-q", "-u", "origin", "feat/x")
        return d

    def test_no_open_pr_keeps_the_old_options(self):
        fake_gh("print('[]')")
        d = self.repo_with_remote()
        res = pr.existing(d, "feat/x")
        self.assertEqual((res["found"], res["options"]), (False, ["create-pr", "no", "stop"]))

    def test_open_pr_already_containing_everything(self):
        fake_gh("print(json.dumps([%r]))" % self.PR)
        d = self.repo_with_remote()
        res = pr.existing(d, "feat/x")
        self.assertTrue(res["found"])
        self.assertEqual(res["unpushed"], 0)
        self.assertEqual(res["options"], ["update-pr", "stop"])
        self.assertIn("would be empty", res["note"])

    def test_open_pr_with_new_commits_offers_new_branch(self):
        fake_gh("print(json.dumps([%r]))" % self.PR)
        d = self.repo_with_remote()
        spit(os.path.join(d, "n.py"), "n\n")
        git(d, "add", "-A")
        git(d, "commit", "-q", "-m", "more")
        res = pr.existing(d, "feat/x")
        self.assertEqual((res["unpushed"], res["options"]), (1, ["update-pr", "new-branch-pr", "stop"]))
        self.assertNotIn("create-pr", res["options"])

    def test_update_saves_previous_text_and_needs_its_gate(self):
        fake_gh("""
if args[:2] == ['pr', 'view']:
    print(json.dumps({'title': 'old title', 'body': 'old body'}))
""")
        d = project()
        run = make_run(d)
        body = os.path.join(run, "pr-body.md")
        spit(body, "new body\n")
        prev = os.path.join(run, "pr-previous-body.md")
        args = ["update", "--project", d, "--run", run, "--pr", "1", "--title", "new title", "--body-file", body, "--previous-file", prev]
        self.assertEqual(call(pr, *args)[0], 1)  # no gate yet
        gate(run, "G5", "create-pr")
        self.assertEqual(call(pr, *args)[0], 1)  # create-pr does not allow editing an existing PR
        gate(run, "G5", "update-pr")
        code, res = call(pr, *args)
        self.assertEqual(code, 0, res)
        with open(prev, encoding="utf-8") as fh:
            self.assertIn("old title", fh.read())
        with open(os.path.join(os.path.dirname(fake_gh_log()), "calls.log")) as fh:
            self.assertIn("pr edit 1 --title new title --body-file", fh.read())

    def test_new_branch_pr_may_create_but_not_update(self):
        d = project()
        run = make_run(d)
        gate(run, "G5", "new-branch-pr")
        code, res = call(pr, "create", "--project", d, "--run", run, "--title", "t", "--body-file", "b", "--base", "feat/x", "--head", "feat/y", "--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("--base feat/x --head feat/y", res["result"]["cmd"])
        code, res = call(pr, "update", "--project", d, "--run", run, "--pr", "1", "--title", "t", "--body-file", "b", "--previous-file", "p", "--dry-run")
        self.assertEqual(code, 1)
        self.assertEqual(call(pr, "push", "--project", d, "--run", run, "--branch", "feat/y", "--dry-run")[0], 0)

    def test_state_accepts_new_g5_decisions(self):
        for dec in ("update-pr", "new-branch-pr"):
            d = project()
            run = make_run(d)
            gate(run, "G5", dec)
            self.assertNotEqual(state.next_action(state.load(run)).get("gate"), "G5")
            self.assertIn(dec, state.PASSING["G5"])


class ReportTests(unittest.TestCase):
    def test_report_lists_open_items(self):
        d = project()
        run = make_run(d)
        st = state.load(run)
        for n in state.ORDER[:state.ORDER.index("review") + 1]:
            state.set_step(st, n, "done")
        state.set_step(st, "deploy-decision", "skipped", "no deploy provider")
        state.set_step(st, "deploy", "skipped", "no deploy provider")
        st["commits"].append("a" * 40)
        state.save(run, st)
        findings = {"findings": [
            {"id": "F1", "severity": "major", "title": "t1", "location": "a.py:1", "lens": "correctness", "evidence": "e", "fix": "f",
             "verification": "confirmed", "decision": "accept", "note": "later"},
            {"id": "F2", "severity": "minor", "title": "t2", "location": "a.py:2", "lens": "style", "evidence": "e", "fix": "f",
             "verification": "confirmed", "decision": "pr-comment"},
            {"id": "F3", "severity": "minor", "title": "t3", "location": "a.py:3", "lens": "style", "evidence": "e", "fix": "f",
             "verification": "confirmed", "decision": "ticket", "ticket": "ABC-9"}]}
        spit(os.path.join(run, "review-findings.json"), json.dumps(findings))
        code, res = call(report, "render", "--run", run)
        self.assertEqual(code, 0)
        with open(os.path.join(run, "report.md"), encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("# Done report: ABC-1", text)
        items = "\n".join(res["open_items"])
        self.assertIn("F1 [major] t1 accepted without a fix: later", items)
        self.assertIn("F2 is in review-pr-comment.md but no PR was created", items)
        self.assertIn("F3 tracked in ABC-9", items)
        self.assertIn("Step deploy-decision was skipped", items)
        self.assertIn("aaaaaaaaa", text)
        self.assertIn("| %d | report | done | this report |" % (state.position("report")), text)


class DryRunScenario(unittest.TestCase):
    """Exit criterion: the ship steps pass end to end in dry-run mode and change nothing outside the working tree."""

    def test_commit_deploy_pr_comment_in_dry_run(self):
        d = project(DeployTests.GHA)
        run = make_run(d)
        git(d, "switch", "-q", "-c", "feat/ABC-1-add")
        spit(os.path.join(d, "a.py"), "a\n")
        spit(os.path.join(run, "m.txt"), "ABC-1: add a\n")
        for g, dec in (("G3", "commit-for-me"), ("G4", "deploy"), ("G5", "create-pr")):
            gate(run, g, dec)
        results = [
            call(commit, "commit", "--project", d, "--run", run, "--files", "a.py", "--message-file", os.path.join(run, "m.txt"), "--dry-run"),
            call(pr, "push", "--project", d, "--run", run, "--branch", "feat/ABC-1-add", "--dry-run"),
            call(deploy, "trigger", "--project", d, "--run", run, "--env", "dev", "--ref", "feat/ABC-1-add", "--dry-run"),
            call(pr, "create", "--project", d, "--run", run, "--title", "ABC-1 add", "--body-file", "b", "--base", "main", "--head", "feat/ABC-1-add", "--dry-run"),
        ]
        self.assertTrue(all(code == 0 for code, _ in results))
        self.assertEqual(git(d, "rev-list", "--count", "HEAD"), "1")
        self.assertEqual(state.load(run)["commits"], [])
        self.assertIsNone(state.load(run)["pr_url"])


if __name__ == "__main__":
    unittest.main()
