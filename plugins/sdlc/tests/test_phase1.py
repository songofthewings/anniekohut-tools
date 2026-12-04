"""Phase 1 tests. Run: python3 -I plugins/sdlc/tests/test_phase1.py  (stdlib unittest only)."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import sdlclib  # noqa: E402
import detect  # noqa: E402
import init_config  # noqa: E402
import doctor  # noqa: E402

GIT_ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")


def make_project(name, subjects):
    tmp = tempfile.mkdtemp(prefix="sdlc-test-")
    dest = os.path.join(tmp, name)
    shutil.copytree(os.path.join(HERE, "fixtures", name), dest)
    for cmd in (["init", "-q", "-b", "main"], ["add", "-A"]):
        subprocess.run(["git", "-C", dest] + cmd, check=True, env=GIT_ENV)
    for s in subjects:
        subprocess.run(["git", "-C", dest, "commit", "-q", "--allow-empty", "-m", s], check=True, env=GIT_ENV)
    return dest


def slurp(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def run_detect(*argv):
    with contextlib.redirect_stdout(io.StringIO()):
        return detect.main(list(argv))


def run_init(project, *args, answers=None):
    argv = ["--project", project] + list(args)
    if answers is not None:
        path = os.path.join(project, "..", "answers.json")
        with open(path, "w") as fh:
            json.dump(answers, fh)
        argv += ["--answers", path]
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = init_config.main(argv)
    return code, out.getvalue()


class YamlTests(unittest.TestCase):
    def test_round_trip(self):
        data = {"schema": 1, "a": {"b": ["x", "y z"], "c": {}, "d": None, "e": "{env}", "f": "true", "g": "a: b"},
                "t": [{"paths": ["**/m/**"], "agent": "project:x", "steps": [5, 7]}]}
        self.assertEqual(sdlclib.loads(sdlclib.dumps(data)), data)

    def test_block_list_of_maps_and_comments(self):
        text = "a:\n  - k: 1  # c\n    j: [1, 2]\n  - 'q'\nb: {x: \"a: b\", y: z}\n"
        self.assertEqual(sdlclib.loads(text), {"a": [{"k": 1, "j": [1, 2]}, "q"], "b": {"x": "a: b", "y": "z"}})

    def test_rejects_unsupported(self):
        for bad in ("a: |\n  x\n", "a: 1\na: 2\n", "a: [1, 2\n"):
            with self.assertRaises(sdlclib.YamlError):
                sdlclib.loads(bad)


class PresetAndTemplateTests(unittest.TestCase):
    def test_presets_parse(self):
        for rel in ("build/maven.yaml", "build/python.yaml", "deploy/github-actions.yaml", "deploy/none.yaml"):
            self.assertIsInstance(sdlclib.load_file(os.path.join(ROOT, "presets", rel)), dict)

    def test_templates_exist(self):
        for name in ("commit", "pr", "review", "ticket", "plan", "requirements", "adr"):
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "templates", name + ".md")), name)

    def test_schema_loads(self):
        self.assertEqual(sdlclib.load_schema()["properties"]["schema"]["const"], sdlclib.SCHEMA_VERSION)


class InitFixtureTests(unittest.TestCase):
    """Phase 1 exit criterion: init produces a valid config on the Maven and Python fixtures."""

    def check_valid(self, project):
        cfg = sdlclib.load_file(os.path.join(project, ".sdlc", "config.yaml"))
        findings = sdlclib.check_config(cfg, project)
        self.assertEqual([f for f in findings if f["level"] == "error"], [])
        return cfg, findings

    def test_maven_fixture(self):
        p = make_project("maven-app", ["ABC-1: initial", "ABC-2: add greeter", "XYZ-7: fix typo"])
        code, out = run_init(p)
        self.assertEqual(code, 0, out)
        cfg, findings = self.check_valid(p)
        self.assertEqual(cfg["project"], {"name": "demo-service", "languages": ["java"]})
        self.assertEqual(cfg["build"]["tool"], "maven")
        self.assertIn("mvn -B", cfg["build"]["commands"]["test"])
        self.assertNotIn("{mvn}", json.dumps(cfg))
        self.assertEqual(cfg["tickets"]["prefixes"][0], "ABC")
        self.assertEqual(cfg["deploy"]["provider"], "none")
        self.assertIn("{test}", cfg["build"]["commands"]["test_single"])
        self.assertTrue(os.path.isfile(os.path.join(p, ".sdlc", "templates", "commit.md")))
        self.assertIn("{key}: ", slurp(os.path.join(p, ".sdlc", "templates", "commit.md")))
        self.assertEqual([f for f in findings if f["level"] == "warn" and f["where"] != "tickets.jira.site"], [])

    def test_python_fixture(self):
        p = make_project("python-app", ["feat: add greet", "fix: handle empty name", "chore: tidy"])
        code, out = run_init(p)
        self.assertEqual(code, 0, out)
        cfg, _ = self.check_valid(p)
        self.assertEqual(cfg["build"]["tool"], "python")
        self.assertEqual(cfg["deploy"]["provider"], "github-actions")
        self.assertEqual(cfg["deploy"]["workflow"], "build-and-deploy.yml")
        self.assertEqual(cfg["vcs"]["pr_template"], ".github/pull_request_template.md")
        self.assertEqual(cfg["review"]["tools"], {"python": ["ruff"]})
        self.assertIn("<type>(<scope>)", slurp(os.path.join(p, ".sdlc", "templates", "commit.md")))

    def test_answers_override_and_local(self):
        p = make_project("maven-app", ["ABC-1: initial"])
        code, out = run_init(p, answers={
            "tickets": {"jira": {"site": "example.atlassian.net"}},
            "deploy": {"provider": "github-actions", "workflow": "ci.yml", "envs": ["dev", "qa"], "default_env": "qa"},
            "_local": {"tools": {"mvn": "/opt/maven/bin/mvn"}}})
        self.assertEqual(code, 0, out)
        cfg, _ = self.check_valid(p)
        self.assertEqual(cfg["tickets"]["jira"]["site"], "example.atlassian.net")
        self.assertEqual(cfg["deploy"]["default_env"], "qa")
        self.assertIn("config.local.yaml", slurp(os.path.join(p, ".gitignore")))
        self.assertEqual(sdlclib.load_file(os.path.join(p, ".sdlc", "config.local.yaml"))["tools"]["mvn"], "/opt/maven/bin/mvn")

    def test_invalid_answers_are_rejected_and_nothing_written(self):
        p = make_project("maven-app", [])
        code, out = run_init(p, answers={"deploy": {"provider": "github-actions", "workflow": "ci.yml",
                                                    "envs": ["dev"], "default_env": "prod"}})
        self.assertEqual(code, 1)
        self.assertIn("deploy.default_env", out)
        self.assertFalse(os.path.exists(os.path.join(p, ".sdlc")))

    def test_dry_run_writes_nothing(self):
        p = make_project("python-app", [])
        code, out = run_init(p, "--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("CREATE .sdlc/config.yaml", out)
        self.assertFalse(os.path.exists(os.path.join(p, ".sdlc")))
        self.assertFalse(os.path.exists(os.path.join(p, "CLAUDE.md")))

    def test_refuses_overwrite_and_section_rerun(self):
        p = make_project("python-app", [])
        self.assertEqual(run_init(p)[0], 0)
        with self.assertRaises(SystemExit):
            run_init(p)
        code, out = run_init(p, "--section", "deploy", answers={"deploy": {"provider": "none"}})
        self.assertEqual(code, 0, out)
        cfg, _ = self.check_valid(p)
        self.assertEqual(cfg["deploy"], {"provider": "none"})
        self.assertEqual(cfg["build"]["tool"], "python")

    def test_claude_md_block_is_small_and_idempotent(self):
        p = make_project("maven-app", [])
        with open(os.path.join(p, "CLAUDE.md"), "w") as fh:
            fh.write("# Project\n\nExisting notes.\n")
        run_init(p)
        run_init(p, "--force")
        text = slurp(os.path.join(p, "CLAUDE.md"))
        self.assertIn("Existing notes.", text)
        self.assertEqual(text.count("sdlc:begin"), 1)
        block = text[text.index("<!-- sdlc:begin"):text.index("<!-- sdlc:end -->")].splitlines()
        self.assertLessEqual(len(block) + 1, 15)


class DoctorTests(unittest.TestCase):
    def test_missing_config(self):
        p = make_project("maven-app", [])
        self.assertEqual(doctor.check_project(p)[0]["level"], "error")

    def test_detects_semantic_errors(self):
        base = {"schema": 1, "project": {"name": "x"}}
        cases = [
            ({"tickets": {"trackers": ["jira"], "primary": "github"}}, "tickets.primary"),
            ({"build": {"tool": "custom", "commands": {"build": "make"}}}, "build.commands.test"),
            ({"deploy": {"provider": "github-actions"}}, "deploy.workflow"),
            ({"docs": {"confluence": {"enabled": True}}}, "docs.confluence.site"),
            ({"tickets": {"branch_pattern": "{type}/{key}-{foo}"}}, "tickets.branch_pattern"),
            ({"bogus": 1}, "schema"),
            ({"schema": 2}, "schema"),
        ]
        for extra, where in cases:
            cfg = dict(base, **extra)
            errs = [f["where"] for f in sdlclib.check_config(cfg) if f["level"] == "error"]
            self.assertIn(where, errs, (extra, errs))

    def test_valid_after_init(self):
        p = make_project("python-app", ["feat: x"])
        run_init(p)
        results = doctor.check_project(p)
        self.assertEqual([r for r in results if r["level"] == "error"], [])


class MismatchTests(unittest.TestCase):
    def test_ticket_template_without_tracker_warns(self):
        p = make_project("maven-app", [])
        code, _ = run_init(p, answers={"_commit_style": "ticket-prefix"})
        self.assertEqual(code, 0)
        warns = [r["where"] for r in doctor.check_project(p) if r["level"] == "warn"]
        self.assertIn("vcs.commit_template", warns)


class HostTests(unittest.TestCase):
    def test_default_is_claude_only(self):
        p = make_project("maven-app", [])
        run_init(p)
        self.assertEqual(sdlclib.load_file(os.path.join(p, ".sdlc", "config.yaml"))["hosts"], ["claude"])
        self.assertTrue(os.path.exists(os.path.join(p, "CLAUDE.md")))
        self.assertFalse(os.path.exists(os.path.join(p, "AGENTS.md")))

    def test_host_selections_write_the_instruction_files(self):
        cases = ((["codex"], {"AGENTS.md"}), (["opencode"], {"AGENTS.md"}), (["claude", "codex"], {"AGENTS.md", "CLAUDE.md"}),
                 (["codex", "opencode"], {"AGENTS.md"}), (["claude", "codex", "opencode"], {"AGENTS.md", "CLAUDE.md"}))
        for hosts, expect in cases:
            p = make_project("python-app", [])
            code, out = run_init(p, answers={"hosts": hosts, "models_codex": {"planner": "some-model"}})
            self.assertEqual(code, 0, out)
            self.assertEqual(sdlclib.load_file(os.path.join(p, ".sdlc", "config.yaml"))["hosts"], hosts)
            files = {f for f in ("AGENTS.md", "CLAUDE.md") if os.path.exists(os.path.join(p, f))}
            self.assertEqual(files, expect, hosts)

    def test_legacy_host_answer_becomes_hosts(self):
        for host, hosts in (("codex", ["codex"]), ("both", ["claude", "codex", "opencode"])):
            p = make_project("python-app", [])
            code, out = run_init(p, answers={"host": host})
            self.assertEqual(code, 0, out)
            cfg = sdlclib.load_file(os.path.join(p, ".sdlc", "config.yaml"))
            self.assertEqual(cfg["hosts"], hosts)
            self.assertNotIn("host", cfg)

    def test_claude_model_defaults_only_when_claude_is_a_host(self):
        for hosts, has_models in ((["claude"], True), (["claude", "codex"], True), (["codex"], False), (["opencode"], False),
                                  (["codex", "opencode"], False)):
            p = make_project("python-app", [])
            code, out = run_init(p, answers={"hosts": hosts})
            self.assertEqual(code, 0, out)
            cfg = sdlclib.load_file(os.path.join(p, ".sdlc", "config.yaml"))
            self.assertEqual("models" in cfg, has_models, hosts)
            if has_models:
                self.assertEqual(cfg["models"]["planner"], "opus")

    def test_invalid_hosts_rejected(self):
        for bad in (["gemini"], [], ["claude", "claude"], ["claude", "codex", "opencode", "claude"], "claude"):
            p = make_project("python-app", [])
            self.assertEqual(run_init(p, answers={"hosts": bad})[0], 1, bad)
        p = make_project("python-app", [])
        self.assertEqual(run_init(p, answers={"host": "gemini"})[0], 1)

    def test_source_host_must_be_one_of_hosts(self):
        base = {"schema": 1, "project": {"name": "x"}}
        def where(cfg, level):
            return [f["where"] for f in sdlclib.check_config(cfg) if f["level"] == level]
        self.assertIn("source_host", where(dict(base, hosts=["claude", "codex"]), "warn"))
        self.assertNotIn("source_host", where(dict(base, hosts=["claude", "codex"], source_host="codex"), "warn"))
        self.assertNotIn("source_host", where(dict(base, hosts=["claude"]), "warn"))
        self.assertIn("source_host", where(dict(base, hosts=["claude", "codex"], source_host="opencode"), "error"))

    def test_init_writes_source_host(self):
        p = make_project("python-app", [])
        code, out = run_init(p, answers={"hosts": ["claude", "opencode"], "source_host": "opencode"})
        self.assertEqual(code, 0, out)
        cfg = sdlclib.load_file(os.path.join(p, ".sdlc", "config.yaml"))
        self.assertEqual(cfg["source_host"], "opencode")
        p = make_project("python-app", [])
        self.assertEqual(run_init(p, answers={"hosts": ["claude"], "source_host": "codex"})[0], 1)

    def test_hosts_of_and_active_host(self):
        self.assertEqual(sdlclib.hosts_of({}), ["claude"])
        self.assertEqual(sdlclib.hosts_of({"host": "both"}), ["claude", "codex", "opencode"])
        self.assertEqual(sdlclib.hosts_of({"hosts": ["opencode", "claude"]}), ["opencode", "claude"])
        cfg = {"hosts": ["claude", "opencode"]}
        old = os.environ.pop("SDLC_HOST", None)
        try:
            self.assertEqual(sdlclib.active_host(cfg), "claude")
            os.environ["SDLC_HOST"] = "opencode"
            self.assertEqual(sdlclib.active_host(cfg), "opencode")
            os.environ["SDLC_HOST"] = "codex"  # not configured: ignored
            self.assertEqual(sdlclib.active_host(cfg), "claude")
        finally:
            os.environ.pop("SDLC_HOST", None)
            if old is not None:
                os.environ["SDLC_HOST"] = old

    def test_legacy_host_config_warns_and_both_keys_error(self):
        base = {"schema": 1, "project": {"name": "x"}}
        warns = sdlclib.check_config(dict(base, host="both"))
        self.assertEqual([f["level"] for f in warns if f["where"] == "host"], ["warn"])
        errs = sdlclib.check_config(dict(base, host="claude", hosts=["claude"]))
        self.assertTrue(any(f["level"] == "error" and f["where"] == "hosts" for f in errs))

    def test_old_config_without_host_is_valid(self):
        self.assertEqual([f for f in sdlclib.check_config({"schema": 1, "project": {"name": "x"}})
                          if f["level"] == "error"], [])


class LocalToolTests(unittest.TestCase):
    def fake_mvn(self, ok=True):
        d = tempfile.mkdtemp(prefix="sdlc-mvn-")
        os.makedirs(os.path.join(d, "bin"))
        path = os.path.join(d, "bin", "mvn")
        body = '#!/bin/sh\necho "Apache Maven 3.9.9"\n' if ok else '#!/bin/sh\necho "The JAVA_HOME environment variable is not defined correctly" >&2\nexit 1\n'
        with open(path, "w") as fh:
            fh.write(body)
        os.chmod(path, 0o755)
        return d, path

    def test_check_tool_accepts_file_bin_dir_and_home(self):
        home, path = self.fake_mvn()
        for given in (path, os.path.dirname(path), home):
            res = detect.check_tool(given)
            self.assertTrue(res["ok"], given)
            self.assertEqual(res["path"], path)
            self.assertIn("Apache Maven", res["version"])

    def test_check_tool_errors(self):
        self.assertEqual(detect.check_tool("/nonexistent/mvn")["error"], "no such file")
        _, bad = self.fake_mvn(ok=False)
        res = detect.check_tool(bad)
        self.assertFalse(res["ok"])
        self.assertEqual(res["hint"], "check JAVA_HOME")
        plain = os.path.join(tempfile.mkdtemp(), "mvn")
        open(plain, "w").close()
        self.assertEqual(detect.check_tool(plain)["error"], "not executable")

    def test_maven_not_on_path_is_reported_with_candidates(self):
        p = make_project("maven-app", [])
        home, path = self.fake_mvn()
        old = dict(os.environ)
        try:
            os.environ["PATH"] = "/usr/bin:/bin"
            os.environ["MAVEN_HOME"] = home
            build = detect.detect(p)["builds"][0]
        finally:
            os.environ.clear()
            os.environ.update(old)
        import shutil as _sh
        if not _sh.which("mvn", path="/usr/bin:/bin"):
            self.assertFalse(build["available"])
            self.assertIn(path, build["candidates"])

    def test_wrapper_counts_as_available(self):
        p = make_project("maven-app", [])
        w = os.path.join(p, "mvnw")
        with open(w, "w") as fh:
            fh.write("#!/bin/sh\n")
        os.chmod(w, 0o755)
        self.assertTrue(detect.detect(p)["builds"][0]["available"])

    def test_doctor_warns_when_tool_missing_and_accepts_local_path(self):
        p = make_project("maven-app", [])
        cfg = {"schema": 1, "project": {"name": "x"},
               "build": {"tool": "custom", "commands": {"build": "nonexistent-tool-xyz build", "test": "true"}}}
        os.makedirs(os.path.join(p, ".sdlc"), exist_ok=True)
        with open(os.path.join(p, ".sdlc", "config.yaml"), "w") as fh:
            fh.write(sdlclib.dumps(cfg))
        warns = [r["where"] for r in doctor.check_project(p) if r["level"] == "warn"]
        self.assertIn("build.commands.build", warns)
        _, path = self.fake_mvn()
        with open(os.path.join(p, ".sdlc", "config.local.yaml"), "w") as fh:
            fh.write(sdlclib.dumps({"tools": {"nonexistent-tool-xyz": path}}))
        res = doctor.check_project(p)
        self.assertNotIn("build.commands.build", [r["where"] for r in res if r["level"] == "warn"])
        self.assertIn("tools.nonexistent-tool-xyz", [r["where"] for r in res if r["level"] == "ok"])

    def test_cli_check_tool_exit_code(self):
        _, path = self.fake_mvn()
        self.assertEqual(run_detect("--check-tool", path), 0)
        self.assertEqual(run_detect("--check-tool", "/nope/mvn"), 1)

    def test_init_writes_local_tool_path(self):
        p = make_project("maven-app", [])
        _, path = self.fake_mvn()
        self.assertEqual(run_init(p, answers={"_local": {"tools": {"mvn": path}}})[0], 0)
        self.assertEqual(sdlclib.load_file(os.path.join(p, ".sdlc", "config.local.yaml"))["tools"]["mvn"], path)
        self.assertNotIn(path, slurp(os.path.join(p, ".sdlc", "config.yaml")))
        self.assertIn("tools.mvn", [r["where"] for r in doctor.check_project(p) if r["level"] == "ok"])


class DetectTests(unittest.TestCase):
    def test_ticket_prefixes_and_style(self):
        p = make_project("maven-app", ["ABC-1: a", "ABC-2: b", "ABC-3: c", "XYZ-4: d", "ISO-8601 note"])
        facts = detect.detect(p)
        self.assertEqual(facts["git"]["ticket_prefixes"][0], "ABC")
        self.assertNotIn("ISO", facts["git"]["ticket_prefixes"])
        self.assertEqual(facts["git"]["commit_style"], "ticket-prefix")
        self.assertEqual(facts["git"]["base_branch"], "main")

    def test_non_git_directory(self):
        tmp = tempfile.mkdtemp(prefix="sdlc-test-")
        self.assertFalse(detect.detect(tmp)["git"]["is_repo"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
