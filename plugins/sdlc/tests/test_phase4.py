"""Phase 4 tests: review scope, findings report, scoring, seeded fixture. Run: python3 -I plugins/sdlc/tests/test_phase4.py"""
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
import review_report  # noqa: E402
import review_scope  # noqa: E402

SEEDED = os.path.join(HERE, "fixtures", "seeded")
GIT_ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")


def git(d, *args):
    subprocess.run(["git", "-C", d] + list(args), check=True, capture_output=True, env=GIT_ENV)


def spit(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def repo():
    d = tempfile.mkdtemp(prefix="sdlc-p4-")
    git(d, "init", "-q")
    spit(os.path.join(d, "README.md"), "x\n")
    git(d, "add", "-A")
    git(d, "commit", "-q", "-m", "init")
    return d


def finding(i, loc, sev="major", ver="confirmed", lens="correctness", **kw):
    f = {"id": "F%d" % i, "severity": sev, "title": "t%d" % i, "location": loc, "lens": lens,
         "evidence": "e", "fix": "f", "verification": ver, "decision": "pending"}
    f.update(kw)
    return f


class ScopeTests(unittest.TestCase):
    def test_scope_lists_changes_and_languages(self):
        d = repo()
        spit(os.path.join(d, "a.py"), "x = 1\n")
        spit(os.path.join(d, "B.java"), "class B {}\n")
        spit(os.path.join(d, "notes.txt"), "n\n")
        run = tempfile.mkdtemp()
        res = review_scope.scope(d, run)
        self.assertEqual(res["files"], ["B.java", "a.py", "notes.txt"])
        self.assertEqual(sorted(res["languages"]), ["java", "python"])
        self.assertEqual(res["other_files"], ["notes.txt"])
        with open(res["diff_file"], encoding="utf-8") as fh:
            self.assertIn("+x = 1", fh.read())

    def test_baseline_files_are_excluded(self):
        d = repo()
        spit(os.path.join(d, "old.py"), "old = 1\n")
        run = tempfile.mkdtemp()
        base = subprocess.run(["git", "-C", d, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        spit(os.path.join(run, "baseline.json"), json.dumps({"head": base, "preexisting_changes": ["?? old.py"]}))
        spit(os.path.join(d, "new.py"), "new = 1\n")
        res = review_scope.scope(d, run)
        self.assertEqual(res["files"], ["new.py"])
        self.assertEqual(res["excluded_preexisting"], ["old.py"])

    def test_committed_and_modified_changes_since_base(self):
        d = repo()
        base = subprocess.run(["git", "-C", d, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        spit(os.path.join(d, "c.py"), "c = 1\n")
        git(d, "add", "-A")
        git(d, "commit", "-q", "-m", "c")
        spit(os.path.join(d, "README.md"), "changed\n")
        res = review_scope.scope(d, None, base)
        self.assertEqual(res["files"], ["README.md", "c.py"])

    def test_new_directories_are_listed_file_by_file(self):
        d = repo()
        spit(os.path.join(d, "src", "deep", "a.py"), "a = 1\n")
        self.assertEqual(review_scope.scope(d)["files"], ["src/deep/a.py"])

    def test_empty(self):
        self.assertTrue(review_scope.scope(repo())["empty"])

    def test_styleguide_resolution(self):
        d = repo()
        spit(os.path.join(d, ".sdlc", "config.yaml"),
             "schema: 1\nproject: {name: x}\nreview:\n  styleguides:\n    java: project:docs/java.md\n    php: external:vetted\n")
        res = review_scope.styleguide(d, ["python", "java", "php"])
        self.assertEqual(res["python"]["source"], "bundled")
        self.assertTrue(res["python"]["exists"])
        self.assertEqual(res["java"]["source"], "project")
        self.assertFalse(res["java"]["exists"])
        self.assertEqual(res["php"]["source"], "external")

    def test_bundled_guides_exist_with_rule_ids(self):
        for lang, prefix in (("java", "JV-"), ("python", "PY-"), ("php", "PH-")):
            with open(os.path.join(ROOT, "styleguides", lang + ".md"), encoding="utf-8") as fh:
                self.assertIn("| %s01 |" % prefix, fh.read())


class ReportTests(unittest.TestCase):
    def test_render_orders_by_severity_and_lists_dropped(self):
        data = {"title": "ABC-1", "languages": ["python"], "summary": "ok",
                "findings": [finding(1, "a.py:3", "minor"), finding(2, "a.py:9", "critical"),
                             finding(3, "a.py:5", ver="dropped", verify_note="guarded by caller")]}
        text = review_report.render(data)
        self.assertLess(text.index("### F2"), text.index("### F1"))
        self.assertNotIn("### F3", text)
        self.assertIn("guarded by caller", text)
        self.assertIn("| F2 | pending |", text)

    def test_render_rejects_bad_findings(self):
        bad = {"findings": [finding(1, "nolocation", sev="huge")]}
        with self.assertRaises(ValueError) as cm:
            review_report.render(bad)
        self.assertIn("severity", str(cm.exception))
        self.assertIn("location", str(cm.exception))

    def test_tally(self):
        data = {"findings": [finding(1, "a:1"), finding(2, "a:2", ver="dropped"),
                             finding(3, "a:3", "minor", decision="fix")]}
        t = review_report.tally(data)
        self.assertEqual((t["total"], t["dropped"], t["open"]), (2, 1, 1))
        self.assertEqual(t["decision"], {"pending": 1, "fix": 1})

    def test_decide_cli(self):
        d = tempfile.mkdtemp()
        path = os.path.join(d, "f.json")
        spit(path, json.dumps({"findings": [finding(1, "a.py:1")]}))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = review_report.main(["decide", "--findings", path, "--id", "F1", "--decision", "ticket", "--ticket", "ABC-9"])
        self.assertEqual(code, 0)
        with open(path) as fh:
            f = json.load(fh)["findings"][0]
        self.assertEqual((f["decision"], f["ticket"]), ("ticket", "ABC-9"))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(review_report.main(["decide", "--findings", path, "--id", "F9", "--decision", "fix"]), 1)
            self.assertEqual(review_report.main(["decide", "--findings", path, "--id", "F1", "--decision", "pending"]), 1)


class PrCommentTests(unittest.TestCase):
    def test_pr_comment_is_labelled_and_filtered(self):
        data = {"findings": [finding(1, "a.py:1", decision="pr-comment", note="check with Sam"),
                             finding(2, "a.py:2", decision="fix"),
                             finding(3, "a.py:3", ver="dropped", decision="pr-comment")]}
        text = review_report.pr_comment(data)
        self.assertTrue(text.startswith("> 🤖 **AI review comment.**"))
        self.assertIn("a.py:1", text)
        self.assertIn("check with Sam", text)
        self.assertNotIn("a.py:2", text)
        self.assertNotIn("a.py:3", text)

    def test_none_when_no_finding_chosen(self):
        self.assertIsNone(review_report.pr_comment({"findings": [finding(1, "a.py:1")]}))

    def test_cli_writes_file(self):
        d = tempfile.mkdtemp()
        path, out = os.path.join(d, "f.json"), os.path.join(d, "c.md")
        spit(path, json.dumps({"findings": [finding(1, "a.py:1")]}))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(review_report.main(["decide", "--findings", path, "--id", "F1", "--decision", "pr-comment"]), 0)
            self.assertEqual(review_report.main(["pr-comment", "--findings", path, "--out", out]), 0)
        self.assertIn("AI review comment", open(out, encoding="utf-8").read())


class SeededTests(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(SEEDED, "expected.json"), encoding="utf-8") as fh:
            self.expected = json.load(fh)

    def line(self, rel, n):
        with open(os.path.join(SEEDED, rel), encoding="utf-8") as fh:
            return fh.read().splitlines()[n - 1]

    def test_expected_lines_point_at_code(self):
        keys = {"PY-mutable-default": "items=[]", "PY-sql-injection": "SELECT", "PY-empty-average": "len(values)",
                "JV-resource-leak": "FileReader", "JV-string-equals": "a == b", "JV-swallowed-exception": "catch (Exception",
                "PH-sql-injection": "SELECT", "PH-loose-in-array": "in_array", "PH-error-suppression": "@file_get_contents"}
        for d in self.expected["defects"]:
            self.assertIn(keys[d["id"]], self.line(d["file"], d["line"]), d["id"])
        for t in self.expected["clean"]:
            self.assertTrue(self.line(t["file"], t["line"]).strip(), t)

    def test_perfect_review_scores_full_recall(self):
        fs = [finding(i + 1, "%s:%d" % (d["file"], d["line"])) for i, d in enumerate(self.expected["defects"])]
        res = review_report.score({"findings": fs}, self.expected)
        self.assertEqual((res["recall"], res["false_positive_rate"], res["missed"]), (1.0, 0.0, []))

    def test_misses_false_positives_and_traps(self):
        d = self.expected["defects"]
        fs = [finding(1, "%s:%d" % (d[0]["file"], d[0]["line"] + 2)),
              finding(2, "src/billing.py:21"),                       # trap, also a false positive
              finding(3, "src/billing.py:5", ver="dropped"),         # dropped does not count
              finding(4, "src/Invoice.java:100")]
        res = review_report.score({"findings": fs}, self.expected)
        self.assertEqual(res["found"], 1)
        self.assertEqual(res["false_positives"], ["F2", "F4"])
        self.assertEqual(res["trap_hits"], ["F2"])
        self.assertAlmostEqual(res["recall"], 1 / 9, places=3)

    def test_one_finding_matches_one_defect_only(self):
        res = review_report.score({"findings": [finding(1, "src/billing.py:11")]},
                                  {"defects": [{"id": "A", "file": "src/billing.py", "line": 10},
                                               {"id": "B", "file": "src/billing.py", "line": 12}]})
        self.assertEqual(res["found"], 1)


if __name__ == "__main__":
    unittest.main()
