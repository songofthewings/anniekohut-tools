"""Interactive deploy section of init: backend behaviour and workflow checks. Run: python3 -I plugins/sdlc/tests/test_deploy_init.py"""
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
sys.path.insert(0, HERE)
import detect  # noqa: E402
import sdlclib  # noqa: E402
from test_phase1 import make_project, run_init, slurp  # noqa: E402

WORKFLOW = """name: Deploy app
on:
  push:
    branches: [main]
  workflow_dispatch:
    inputs:
      environment:
        required: true
      version:
        required: false
jobs:
  build:
    runs-on: ubuntu-latest
  test-smoke:
    needs: build
    runs-on: ubuntu-latest
"""


def add_workflow(project, name, text):
    d = os.path.join(project, ".github", "workflows")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, name), "w", encoding="utf-8") as fh:
        fh.write(text)


class DetectWorkflowTests(unittest.TestCase):
    def test_details(self):
        p = make_project("python-app", [])
        add_workflow(p, "deploy.yml", WORKFLOW)
        add_workflow(p, "ci.yml", "on: [push]\njobs:\n  lint:\n    runs-on: x\n")
        det = {w["file"]: w for w in detect.detect(p)["workflow_details"]}
        d = det["deploy.yml"]
        self.assertEqual((d["name"], d["dispatch"], d["push"]), ("Deploy app", True, True))
        self.assertEqual(d["inputs"], ["environment", "version"])
        self.assertEqual(d["jobs"], ["build", "test-smoke"])
        self.assertEqual((det["ci.yml"]["dispatch"], det["ci.yml"]["push"], det["ci.yml"]["jobs"]), (False, True, ["lint"]))


class InitDeployTests(unittest.TestCase):
    ANSWERS = {"deploy": {"provider": "github-actions", "workflow": "deploy.yml", "default_env": "qa", "envs": ["dev", "qa"],
                          "inputs": {"environment": "{env}"}, "watch": {"timeout_min": 12},
                          "auto_tests": {"job_pattern": "^test"}}}

    def project(self):
        p = make_project("python-app", [])
        add_workflow(p, "deploy.yml", WORKFLOW)
        return p

    def test_answers_replace_detected_defaults(self):
        p = self.project()
        code, out = run_init(p, answers=self.ANSWERS)
        self.assertEqual(code, 0, out)
        d = sdlclib.load_file(os.path.join(p, ".sdlc", "config.yaml"))["deploy"]
        self.assertEqual((d["workflow"], d["default_env"], d["watch"]["timeout_min"]), ("deploy.yml", "qa", 12))
        self.assertEqual(d["auto_tests"], {"job_pattern": "^test"})
        self.assertNotIn("repo", d["auto_tests"])
        self.assertNotIn("WARN deploy", out)

    def test_section_deploy_only_changes_deploy(self):
        p = self.project()
        run_init(p, answers={"deploy": {"provider": "none"}})
        before = sdlclib.load_file(os.path.join(p, ".sdlc", "config.yaml"))
        code, out = run_init(p, "--section", "deploy", answers=self.ANSWERS)
        self.assertEqual(code, 0, out)
        after = sdlclib.load_file(os.path.join(p, ".sdlc", "config.yaml"))
        self.assertEqual(after["deploy"]["provider"], "github-actions")
        self.assertEqual({k: v for k, v in after.items() if k != "deploy"}, {k: v for k, v in before.items() if k != "deploy"})

    def test_custom_provider_needs_both_commands(self):
        p = self.project()
        code, out = run_init(p, answers={"deploy": {"provider": "custom", "start_command": "./deploy.sh {env}"}})
        self.assertEqual(code, 1)
        self.assertIn("start_command and status_command", out)
        code, out = run_init(p, answers={"deploy": {"provider": "custom", "start_command": "./deploy.sh {env}", "status_command": "./status.sh"}})
        self.assertEqual(code, 0, out)

    def test_default_env_must_be_listed(self):
        code, out = run_init(self.project(), answers={"deploy": dict(self.ANSWERS["deploy"], default_env="prod")})
        self.assertEqual(code, 1)
        self.assertIn("deploy.default_env", out)

    def test_invalid_job_pattern_is_an_error(self):
        code, out = run_init(self.project(), answers={"deploy": dict(self.ANSWERS["deploy"], auto_tests={"job_pattern": "(["})})
        self.assertEqual(code, 1)
        self.assertIn("regular expression", out)


class WorkflowCheckTests(unittest.TestCase):
    def check(self, files, deploy):
        d = tempfile.mkdtemp()
        for name, text in files.items():
            add_workflow(d, name, text)
        cfg = {"schema": 1, "project": {"name": "x"}, "deploy": dict({"provider": "github-actions", "workflow": "deploy.yml"}, **deploy)}
        return [f for f in sdlclib.check_config(cfg, d) if f["where"].startswith("deploy")]

    def test_clean(self):
        self.assertEqual(self.check({"deploy.yml": WORKFLOW}, {"inputs": {"environment": "{env}"}, "auto_tests": {"job_pattern": "^test"}}), [])

    def test_missing_file(self):
        res = self.check({}, {})
        self.assertEqual((res[0]["level"], res[0]["where"]), ("warn", "deploy.workflow"))

    def test_no_dispatch(self):
        res = self.check({"deploy.yml": "on: [push]\njobs:\n  a:\n    runs-on: x\n"}, {})
        self.assertIn("workflow_dispatch", res[0]["message"])

    def test_unknown_input_and_job_pattern(self):
        res = self.check({"deploy.yml": WORKFLOW}, {"inputs": {"env": "{env}"}, "auto_tests": {"job_pattern": "^e2e"}})
        wheres = [r["where"] for r in res]
        self.assertIn("deploy.inputs", wheres)
        self.assertIn("deploy.auto_tests.job_pattern", wheres)


if __name__ == "__main__":
    unittest.main()
