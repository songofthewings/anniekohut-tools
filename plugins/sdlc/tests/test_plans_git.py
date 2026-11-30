"""docs.local.plans_in_git: init writes or removes the .gitignore entry; commit lists run docs accordingly.
Run: python3 -I plugins/sdlc/tests/test_plans_git.py"""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
sys.path.insert(0, HERE)
import commit  # noqa: E402
import sdlclib  # noqa: E402
import state  # noqa: E402
from test_phase1 import make_project, run_init, slurp  # noqa: E402


def docs(in_git):
    return {"docs": {"local": {"root": "docs", "plans": "docs/plans", "plans_in_git": in_git, "decisions": "docs/decisions"}}}


class InitTests(unittest.TestCase):
    def test_default_is_tracked_and_nothing_ignored(self):
        p = make_project("python-app", [])
        self.assertEqual(run_init(p, answers={})[0], 0)
        cfg = sdlclib.load_file(os.path.join(p, ".sdlc", "config.yaml"))
        self.assertTrue(cfg["docs"]["local"]["plans_in_git"])
        self.assertNotIn("docs/plans", slurp(os.path.join(p, ".gitignore")))
        self.assertTrue(os.path.isfile(os.path.join(p, "docs", "plans", ".gitkeep")))

    def test_ignored_adds_marked_entry_without_gitkeep(self):
        p = make_project("python-app", [])
        code, out = run_init(p, answers=docs(False))
        self.assertEqual(code, 0, out)
        gi = slurp(os.path.join(p, ".gitignore"))
        self.assertIn("# sdlc run folders (docs.local.plans_in_git: false)\ndocs/plans/\n", gi)
        self.assertFalse(os.path.exists(os.path.join(p, "docs", "plans", ".gitkeep")))
        self.assertNotIn("WARN docs.local.plans_in_git", out)

    def test_switch_back_removes_only_our_entry(self):
        p = make_project("python-app", [])
        with open(os.path.join(p, ".gitignore"), "a") as fh:
            fh.write("build/\n")
        run_init(p, answers=docs(False))
        code, out = run_init(p, "--section", "docs", answers=docs(True))
        self.assertEqual(code, 0, out)
        gi = slurp(os.path.join(p, ".gitignore"))
        self.assertNotIn("docs/plans", gi)
        self.assertNotIn("sdlc run folders", gi)
        self.assertIn("build/", gi)

    def test_existing_user_entry_is_kept_and_not_duplicated(self):
        p = make_project("python-app", [])
        with open(os.path.join(p, ".gitignore"), "a") as fh:
            fh.write("docs/plans\n")
        run_init(p, answers=docs(False))
        self.assertEqual(slurp(os.path.join(p, ".gitignore")).count("docs/plans"), 1)
        run_init(p, "--section", "docs", answers=docs(True))
        self.assertIn("docs/plans", slurp(os.path.join(p, ".gitignore")))  # not ours, so untouched

    def test_doctor_warns_when_entry_is_missing(self):
        p = make_project("python-app", [])
        run_init(p, answers=docs(False))
        with open(os.path.join(p, ".gitignore"), "w") as fh:
            fh.write(".sdlc/config.local.yaml\n")
        cfg = sdlclib.load_file(os.path.join(p, ".sdlc", "config.yaml"))
        wheres = [f["where"] for f in sdlclib.check_config(cfg, p)]
        self.assertIn("docs.local.plans_in_git", wheres)


class CommitTests(unittest.TestCase):
    def make(self, in_git):
        p = make_project("python-app", ["init"])
        run_init(p, answers=docs(in_git))
        run = os.path.join(p, "docs", "plans", "ABC-1-add-thing")
        os.makedirs(run)
        for name in ("plan.md", "review.md", "state.json", "baseline.json", "review.diff"):
            with open(os.path.join(run, name), "w") as fh:
                fh.write("x\n")
        with open(os.path.join(p, "src", "demo", "new.py"), "w") as fh:
            fh.write("x = 1\n")
        return p, run

    def test_tracked_includes_markdown_only(self):
        p, run = self.make(True)
        res = commit.plan(p, run)
        self.assertIn("src/demo/new.py", res["files"])
        self.assertEqual(sorted(res["run_docs_included"]),
                         ["docs/plans/ABC-1-add-thing/plan.md", "docs/plans/ABC-1-add-thing/review.md"])
        self.assertEqual(sorted(os.path.basename(f) for f in res["left_out"]["run_docs"]), ["baseline.json", "review.diff", "state.json"])

    def test_exclude_flag_and_ignored_folder(self):
        p, run = self.make(True)
        res = commit.plan(p, run, exclude_run_docs=True)
        self.assertEqual(res["run_docs_included"], [])
        p, run = self.make(False)
        res = commit.plan(p, run)
        self.assertEqual(res["run_docs_included"], [])
        self.assertFalse(any("docs/plans" in f for f in res["files"]))


if __name__ == "__main__":
    unittest.main()
