"""Phase 6 tests: roster discovery, triggers, step hooks, guard hooks, init sections 7-10, adopt.
Run: python3 -I plugins/sdlc/tests/test_phase6.py"""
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
import adopt  # noqa: E402
import doctor  # noqa: E402
import guard  # noqa: E402
import init_config  # noqa: E402
import roster  # noqa: E402
import sdlclib  # noqa: E402
import state  # noqa: E402

os.environ.pop("SDLC_GUARD", None)
SPECIALIST = ("---\nname: db-migration-specialist\n"
              "description: Writes and reviews database migration scripts: locking, rollbacks, data backfills for the invoices tables.\n"
              "tools: Read, Grep\n---\nWork on `**/migrations/**`.\n")


def spit(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def call(mod, *argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = mod.main(list(argv))
    text = out.getvalue()
    return code, (json.loads(text) if text.strip().startswith(("{", "[")) else text)


def project(config_extra="", agents=(), docs_guard=True, gate_guard=True):
    d = tempfile.mkdtemp(prefix="sdlc-p6-")
    subprocess.run(["git", "-C", d, "init", "-q", "-b", "main"], check=True)
    cfg = ("schema: 1\nproject: {name: x}\nvcs: {base_branch: main}\n"
           "docs:\n  local: {root: docs, plans: docs/plans, decisions: docs/decisions}\n  write: [docs/**]\n"
           "  confluence: {enabled: true, site: example.atlassian.net, space: ENG, parent_page_id: \"100\", write_scope: subtree}\n"
           "gates: {mode: strict, disabled: [], guard: %s, docs_guard: %s}\n" % (str(gate_guard).lower(), str(docs_guard).lower()))
    spit(os.path.join(d, ".sdlc", "config.yaml"), cfg + config_extra)
    for name, text in agents:
        spit(os.path.join(d, ".claude", "agents", name + ".md"), text)
    return d


def home():
    return tempfile.mkdtemp(prefix="sdlc-home-")


def make_run(d, **gates):
    plans = os.path.join(d, "docs", "plans")
    run, st = state.new_run(plans, "ABC-1", "Add thing")
    for g, decision in gates.items():
        step = next(n for n, v in state.STEPS.items() if v[2] == g)
        state.set_step(st, step, "done")
        state.record_gate(st, g, decision)
    state.save(run, st)
    return run


TRIGGER_CFG = ("extensions:\n  roster: auto\n  triggers:\n"
               "    - { paths: [\"**/migrations/**\"], agent: \"project:db-migration-specialist\", steps: [implement, review] }\n"
               "  step_hooks: { before_implement: [\"run:echo prepare\"], after_verify: [\"project:db-migration-specialist\"] }\n"
               "review:\n  extra_reviewers: [\"project:db-migration-specialist\"]\n")


class RosterTests(unittest.TestCase):
    def test_frontmatter_forms(self):
        fm = roster.parse_frontmatter("---\nname: a\ndescription: \"quoted: text\"\nlong: >\n  one\n  two\n---\nbody: x\n")
        self.assertEqual(fm["name"], "a")
        self.assertEqual(fm["description"], "quoted: text")
        self.assertEqual(fm["long"], "one two")
        self.assertEqual(roster.parse_frontmatter("no frontmatter"), {})

    def test_discover_core_project_user_plugin(self):
        d, h = project(agents=[("db-migration-specialist", SPECIALIST)]), home()
        spit(os.path.join(d, ".claude", "skills", "release-notes", "SKILL.md"), "---\nname: release-notes\ndescription: Drafts notes.\n---\n")
        spit(os.path.join(h, ".claude", "agents", "poet.md"), "---\nname: poet\ndescription: Writes verse.\n---\n")
        plug = os.path.join(h, "plugins-src", "acme")
        spit(os.path.join(plug, ".claude-plugin", "plugin.json"), '{"name": "acme"}')
        spit(os.path.join(plug, "agents", "linter.md"), "---\nname: linter\ndescription: Lints.\n---\n")
        spit(os.path.join(h, ".claude", "plugins", "installed_plugins.json"), json.dumps({"plugins": {"acme@m": [{"installPath": plug}]}}))
        refs = {e["ref"]: e for e in roster.discover(d, h)}
        for want in ("sdlc:implementer", "sdlc:reviewer", "project:db-migration-specialist", "project:release-notes",
                     "user:poet", "acme:linter"):
            self.assertIn(want, refs)
        self.assertEqual(refs["project:release-notes"]["kind"], "skill")
        self.assertEqual(roster.invocation(refs["acme:linter"]), {"tool": "Agent", "subagent_type": "acme:linter"})
        self.assertEqual(roster.invocation(refs["project:db-migration-specialist"])["subagent_type"], "db-migration-specialist")
        self.assertEqual(roster.invocation(refs["project:release-notes"]), {"tool": "Skill", "skill": "release-notes"})

    def test_manual_roster_has_core_plus_named_only(self):
        d, h = project(agents=[("db-migration-specialist", SPECIALIST), ("other", "---\nname: other\ndescription: x\n---\n")]), home()
        cfg = sdlclib.loads("extensions:\n  roster: manual\n  triggers:\n    - { paths: [\"a/**\"], agent: \"project:other\" }\n")
        refs = {e["ref"] for e in roster.build_roster(d, cfg, h)}
        self.assertIn("project:other", refs)
        self.assertNotIn("project:db-migration-specialist", refs)
        self.assertIn("sdlc:reviewer", refs)

    def test_glob(self):
        m = roster.glob_match
        self.assertTrue(m("**/migrations/**", "db/migrations/V1.sql"))
        self.assertTrue(m("**/migrations/**", "migrations/V1.sql"))
        self.assertTrue(m("src/*.py", "src/a.py"))
        self.assertFalse(m("src/*.py", "src/sub/a.py"))
        self.assertTrue(m("src/**/*.py", "src/sub/deep/a.py"))
        self.assertTrue(m("src/**/*.py", "src/a.py"))
        self.assertFalse(m("**/migrations/**", "db/migration/V1.sql"))
        self.assertTrue(m("./docs/**", "docs/a.md"))
        self.assertFalse(m("*.md", "docs/a.md"))

    def test_triggers_and_steps(self):
        cfg = sdlclib.loads(TRIGGER_CFG)
        files = ["db/migrations/V2.sql", "src/App.java"]
        self.assertEqual(roster.match_triggers(cfg, files, "implement")[0]["files"], ["db/migrations/V2.sql"])
        self.assertEqual(roster.match_triggers(cfg, files, "verify"), [])  # trigger limited to implement and review
        self.assertEqual(roster.match_triggers(cfg, ["src/App.java"], 5), [])

    def test_suggest_needs_two_shared_words_and_skips_core(self):
        d = project(agents=[("db-migration-specialist", SPECIALIST)])
        r = roster.discover(d, home())
        got = roster.suggest("add a rollback and backfill to the invoices migration", r)
        self.assertEqual(got[0]["ref"], "project:db-migration-specialist")
        self.assertEqual(roster.suggest("rename a variable", r), [])
        self.assertFalse(any(g["ref"].startswith("sdlc:") for g in roster.suggest("review diff correctness security", r)))

    def test_hooks_resolution(self):
        d, h = project(TRIGGER_CFG, [("db-migration-specialist", SPECIALIST)]), home()
        cfg = sdlclib.loads(TRIGGER_CFG)
        r = roster.build_roster(d, cfg, h)
        self.assertEqual(roster.step_hooks(cfg, "implement", "before", r)[0], {"raw": "run:echo prepare", "type": "run", "command": "echo prepare"})
        after = roster.step_hooks(cfg, "verify", "after", r)[0]
        self.assertEqual((after["type"], after["invoke"]["subagent_type"]), ("agent", "db-migration-specialist"))
        self.assertEqual(roster.step_hooks(cfg, "review", "before", r), [])

    def test_check_refs_and_keys(self):
        d, h = project(), home()
        cfg = sdlclib.loads(TRIGGER_CFG)
        probs = roster.check_refs(cfg, roster.build_roster(d, cfg, h))
        self.assertEqual({p["level"] for p in probs}, {"warn"})  # agent file missing: three references
        self.assertEqual(len(probs), 3)
        bad = sdlclib.loads("extensions:\n  step_hooks: { before_20: [\"run:x\"], later: [\"a:b\"], after_implement: [\"nocolon\", \"run:\"] }\n")
        msgs = [p[2] for p in roster.check_hook_keys(bad)]
        self.assertEqual(len(msgs), 4)

    def test_numeric_hook_keys_and_trigger_steps_warn_and_still_resolve(self):
        cfg = sdlclib.loads("extensions:\n  step_hooks: { before_7: [\"run:x\"], before_implement: [\"run:y\"] }\n  triggers: [{ paths: [\"a\"], agent: \"p:x\", steps: [7] }]\n")
        levels = [(p[0], p[1]) for p in roster.check_hook_keys(cfg)]
        self.assertEqual(sorted(l for l, _ in levels), ["warn", "warn"])
        hooks = roster.step_hooks(cfg, "implement", "before", [])
        self.assertEqual([h["command"] for h in hooks], ["y", "x"])
        self.assertEqual(len(roster.match_triggers(cfg, ["a"], "implement")), 1)

    def test_schema_rejects_bad_refs_and_hook_keys(self):
        base = {"schema": 1, "project": {"name": "x"}}
        bad_ref = dict(base, extensions={"triggers": [{"paths": ["a"], "agent": "no-colon"}]})
        self.assertTrue([f for f in sdlclib.check_config(bad_ref) if f["level"] == "error"])
        bad_key = dict(base, extensions={"step_hooks": {"before_99": ["run:x"]}})
        self.assertTrue([f for f in sdlclib.check_config(bad_key) if f["level"] == "error"])
        good = dict(base, gates={"mode": "strict", "guard": True, "docs_guard": False},
                    extensions={"triggers": [{"paths": ["a"], "agent": "project:x", "steps": ["implement"]}], "step_hooks": {"after_verify": ["run:make"]}})
        self.assertEqual([f for f in sdlclib.check_config(good) if f["level"] == "error"], [])

    def test_doctor_reports_missing_reference_and_guard_state(self):
        d = project(TRIGGER_CFG)
        res = doctor.check_project(d)
        self.assertTrue(any(r["where"].startswith("extensions.triggers") and r["level"] == "warn" for r in res))
        self.assertTrue(any(r["where"] == "gates" and "gate guard and docs write guard" in r["message"] for r in res))

    def test_cli_build_select_hooks(self):
        d, h = project(TRIGGER_CFG, [("db-migration-specialist", SPECIALIST)]), home()
        run = make_run(d)
        code, out = call(roster, "build", "--project", d, "--home", h, "--run", run)
        self.assertEqual(code, 0)
        self.assertIn("project:db-migration-specialist", out["custom"])
        self.assertTrue(os.path.isfile(os.path.join(run, "roster.json")))
        code, out = call(roster, "select", "--project", d, "--home", h, "--step", "implement", "--files", "db/migrations/V3.sql")
        self.assertEqual(code, 0)
        self.assertEqual(out["triggered"][0]["invoke"]["subagent_type"], "db-migration-specialist")
        code, out = call(roster, "hooks", "--project", d, "--home", h, "--step", "verify", "--when", "after")
        self.assertEqual(out["hooks"][0]["type"], "agent")
        code, out = call(roster, "hooks", "--project", project(TRIGGER_CFG), "--home", h, "--step", "verify", "--when", "after")
        self.assertEqual(code, 2)  # reference not found


class GuardTests(unittest.TestCase):
    def bash(self, d, command):
        return {"tool_name": "Bash", "cwd": d, "tool_input": {"command": command}}

    def blocked(self, event, kind="gate"):
        try:
            (guard.check_gate if kind == "gate" else guard.check_docs)(event)
        except guard.Block as exc:
            return str(exc)
        return None

    def test_commit_needs_commit_for_me(self):
        d = project()
        make_run(d)
        msg = self.blocked(self.bash(d, 'git commit -m "x"'))
        self.assertIn("G3", msg)
        d2 = project()
        make_run(d2, G1="approve", G2="done", G3="commit-for-me")
        self.assertIsNone(self.blocked(self.bash(d2, 'git commit -m "x"')))
        d3 = project()
        make_run(d3, G1="approve", G2="done", G3="user-commits")
        self.assertIn("G3", self.blocked(self.bash(d3, "git commit -m x")))

    def test_commands_detected_in_all_forms(self):
        d = project()
        make_run(d)
        for cmd in ("git -C . commit -m x", "git -c user.name=a commit -m x", "cd x && git commit -am y", "FOO=1 git push origin main",
                    "sudo git push", "bash -c 'git push'", 'git commit -m "$(cat <<EOF\nmsg\nEOF\n)"', "echo hi; git push --force",
                    "gh pr create --title t", "gh -R o/r pr create", "gh workflow run build.yml -f environment=dev", "env X=1 gh workflow run a.yml"):
            self.assertIsNotNone(self.blocked(self.bash(d, cmd)), cmd)

    def test_harmless_commands_pass(self):
        d = project()
        make_run(d)
        for cmd in ("git status", "git log --oneline", "git diff", "git add -A", "gh pr view 3", "gh pr list", "gh workflow list",
                    "git push --dry-run", "git push -n", "git commit --dry-run", "ls", "echo git commit", "python3 -I scripts/commit.py commit --run r"):
            self.assertIsNone(self.blocked(self.bash(d, cmd)), cmd)

    def test_quoted_text_and_heredoc_bodies_are_data(self):
        d = project()
        make_run(d, G1="approve", G2="done", G3="commit-for-me")  # commit allowed; push, PR and workflow are not
        for cmd in ('git commit -m "fix a; git push now"', "git commit -m 'a && git push'", 'git commit -m "x | gh pr create"',
                    "git commit -m \"$(cat <<'EOF'\nSummary\n\ngit push the branch\ngh workflow run x.yml\nEOF\n)\"",
                    'git commit -m "msg" # then git push', "echo 'git push' > notes.txt", "git log --grep='gh pr create'",
                    "git commit -m x 2>&1", "git commit -m x &>/dev/null"):
            self.assertIsNone(self.blocked(self.bash(d, cmd)), cmd)
        for cmd in ("git commit -m x && git push", "git commit -m 'a; b'; git push", "echo \"$(git push)\"", "echo `git push`",
                    "(cd x; git push)", "git commit -m x &\ngit push", "cat <<EOF\nhi\nEOF\ngit push"):
            self.assertIn("push", self.blocked(self.bash(d, cmd)) or "", cmd)

    def test_push_and_workflow_and_pr_gates(self):
        d = project()
        run = make_run(d, G1="approve", G2="done", G3="commit-for-me")
        self.assertIn("no gate allows a push", self.blocked(self.bash(d, "git push origin b")))
        self.assertIn("G4", self.blocked(self.bash(d, "gh workflow run a.yml")))
        self.assertIn("G5", self.blocked(self.bash(d, "gh pr create")))
        st = state.load(run)
        state.set_step(st, "deploy-decision", "done")
        state.record_gate(st, "G4", "deploy")
        state.set_step(st, "pr", "done")
        state.record_gate(st, "G5", "update-pr")
        state.save(run, st)
        self.assertIsNone(self.blocked(self.bash(d, "git push origin b")))
        self.assertIsNone(self.blocked(self.bash(d, "gh workflow run a.yml")))
        self.assertIn("G5", self.blocked(self.bash(d, "gh pr create")))  # update-pr does not allow creating a PR

    def test_inactive_cases_allow(self):
        d = project()  # no run
        self.assertIsNone(self.blocked(self.bash(d, "git commit -m x")))
        d = project(gate_guard=False)
        make_run(d)
        self.assertIsNone(self.blocked(self.bash(d, "git commit -m x")))
        d = project()
        run = make_run(d)
        st = state.load(run)
        st["stopped"] = True
        state.save(run, st)
        self.assertIsNone(self.blocked(self.bash(d, "git commit -m x")))  # stopped run is not active
        self.assertIsNone(self.blocked(self.bash(tempfile.mkdtemp(), "git commit -m x")))  # not a framework project
        d = project()
        make_run(d)
        os.environ["SDLC_GUARD"] = "off"
        try:
            self.assertIsNone(self.blocked(self.bash(d, "git commit -m x")))
        finally:
            os.environ.pop("SDLC_GUARD")

    def test_stale_run_is_not_active(self):
        import datetime
        d = project()
        run = make_run(d)
        st = state.load(run)
        st["updated"] = (datetime.datetime.now().astimezone() - datetime.timedelta(hours=30)).isoformat()
        with open(state.path_of(run), "w", encoding="utf-8") as fh:
            json.dump(st, fh)
        self.assertIsNone(self.blocked(self.bash(d, "git commit -m x")))

    def test_other_repository_is_not_guarded(self):
        d = project()
        make_run(d)
        other = tempfile.mkdtemp()
        self.assertIsNone(self.blocked(self.bash(d, "git -C %s commit -m x" % other)))

    def test_main_exit_codes(self):
        d = project()
        make_run(d)
        ev = json.dumps(self.bash(d, "git commit -m x"))
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(guard.main(["gate"], io.StringIO(ev)), 2)
            self.assertEqual(guard.main(["gate"], io.StringIO("not json")), 1)  # never blocks on its own failure
        self.assertIn("gate guard", err.getvalue())
        self.assertEqual(guard.main(["gate"], io.StringIO(json.dumps(self.bash(d, "git status")))), 0)

    def test_docs_guard_files(self):
        d = project()
        make_run(d)

        def write(path, tool="Write"):
            return {"tool_name": tool, "cwd": d, "tool_input": {"file_path": os.path.join(d, path)}}
        self.assertIsNone(self.blocked(write("docs/guide.md"), "docs"))
        self.assertIsNone(self.blocked(write("src/App.java"), "docs"))
        self.assertIsNone(self.blocked(write("requirements.txt"), "docs"))
        self.assertIsNone(self.blocked(write("CLAUDE.md"), "docs"))
        self.assertIsNone(self.blocked(write(".claude/agents/x.md"), "docs"))
        self.assertIsNone(self.blocked(write("docs/plans/ABC-1-add-thing/plan.md", "Edit"), "docs"))
        self.assertIsNone(self.blocked({"tool_name": "Write", "cwd": d, "tool_input": {"file_path": "/tmp/outside/notes.md"}}, "docs"))
        for bad in ("README.md", "notes/design.md", "src/main/README.md", "docs2/x.rst"):
            self.assertIn("outside docs.write", self.blocked(write(bad), "docs"), bad)
        self.assertIn("outside docs.write", self.blocked(write("NOTES.md", "NotebookEdit"), "docs"))

    def test_docs_guard_reads_codex_apply_patch(self):
        d = project()
        make_run(d)

        def patch(body, key="command"):
            return {"tool_name": "apply_patch", "cwd": d, "tool_input": {key: "*** Begin Patch\n" + body + "*** End Patch\n"}}
        self.assertIsNone(self.blocked(patch("*** Update File: src/App.java\n@@\n-a\n+b\n"), "docs"))
        self.assertIsNone(self.blocked(patch("*** Add File: docs/guide.md\n+x\n"), "docs"))
        self.assertIn("README.md", self.blocked(patch("*** Update File: README.md\n@@\n-a\n+b\n"), "docs"))
        self.assertIn("notes/a.md", self.blocked(patch("*** Add File: notes/a.md\n+x\n", "input"), "docs"))
        self.assertIn("README.md", self.blocked(patch("*** Delete File: README.md\n"), "docs"))
        # a move is judged by both ends: from an allowed place to a forbidden one is blocked, and the reverse
        self.assertIn("notes/b.md", self.blocked(patch("*** Update File: docs/a.md\n*** Move to: notes/b.md\n@@\n-a\n+b\n"), "docs"))
        self.assertIn("notes/a.md", self.blocked(patch("*** Update File: notes/a.md\n*** Move to: docs/b.md\n@@\n-a\n+b\n"), "docs"))
        self.assertIsNone(self.blocked({"tool_name": "apply_patch", "cwd": d, "tool_input": {"command": ["apply_patch", "not a patch"]}}, "docs"))

    def test_confluence_nested_parent_content_id(self):
        d = project()
        make_run(d)
        ev = lambda parent: {"tool_name": "mcp__atlassian__createConfluenceContent", "cwd": d,
                             "tool_input": {"title": "t", "parent": {"parentContentId": parent}}}
        self.assertIsNone(self.blocked(ev("100"), "docs"))
        self.assertIn("parent page", self.blocked(ev("555"), "docs"))

    def test_docs_guard_off_or_no_run(self):
        d = project(docs_guard=False)
        make_run(d)
        self.assertIsNone(self.blocked({"tool_name": "Write", "cwd": d, "tool_input": {"file_path": os.path.join(d, "README.md")}}, "docs"))
        d = project()
        self.assertIsNone(self.blocked({"tool_name": "Write", "cwd": d, "tool_input": {"file_path": os.path.join(d, "README.md")}}, "docs"))

    def test_confluence_writes(self):
        d = project()
        run = make_run(d)

        def ev(tool, **inp):
            return {"tool_name": "mcp__atlassian__" + tool, "cwd": d, "tool_input": inp}
        self.assertIsNone(self.blocked(ev("getConfluenceContent", pageId="999"), "docs"))
        self.assertIsNone(self.blocked(ev("searchConfluence", query="x"), "docs"))
        self.assertIsNone(self.blocked(ev("createConfluenceContent", parentId="100", title="t"), "docs"))
        self.assertIn("parent page", self.blocked(ev("createConfluenceContent", parentId="555", title="t"), "docs"))
        self.assertIn("parent page", self.blocked(ev("createConfluenceContent", title="t"), "docs"))
        self.assertIn("a page", self.blocked(ev("updateConfluenceContent", pageId="777"), "docs"))
        self.assertIn("space", self.blocked(ev("createConfluenceContent", parentId="100", spaceKey="OPS"), "docs"))
        self.assertIn("a page", self.blocked({"tool_name": "mcp__atlassian__executeWrite", "cwd": d,
                                              "tool_input": {"name": "updateConfluencePage", "inputs": {"pageId": "777"}}}, "docs"))
        with contextlib.redirect_stdout(io.StringIO()):
            state.main(["add", "--run", run, "--field", "confluence_pages", "--value", "777"])
        self.assertIsNone(self.blocked(ev("updateConfluenceContent", pageId="777"), "docs"))

    def test_confluence_off(self):
        d = project()
        spit(os.path.join(d, ".sdlc", "config.yaml"), open(os.path.join(d, ".sdlc", "config.yaml")).read().replace("enabled: true", "enabled: false"))
        make_run(d)
        ev = {"tool_name": "mcp__atlassian__createConfluenceContent", "cwd": d, "tool_input": {"parentId": "100"}}
        self.assertIn("off", self.blocked(ev, "docs"))

    def test_hooks_json(self):
        with open(os.path.join(ROOT, "hooks", "hooks.json"), encoding="utf-8") as fh:
            hooks = json.load(fh)["hooks"]["PreToolUse"]
        self.assertEqual(hooks[0]["matcher"], "Bash")
        self.assertIn("apply_patch", hooks[1]["matcher"])
        cmds = [h["command"] for entry in hooks for h in entry["hooks"]]
        self.assertTrue(all("${CLAUDE_PLUGIN_ROOT}/scripts/guard.py" in c and "python3 -I" in c for c in cmds))
        self.assertEqual([c.split()[-1] for c in cmds], ["gate", "docs"])
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "scripts", "guard.py")))


class InitSectionTests(unittest.TestCase):
    def init(self, d, answers, *extra):
        f = os.path.join(tempfile.mkdtemp(), "a.json")
        spit(f, json.dumps(answers))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = init_config.main(["--project", d, "--answers", f] + list(extra))
        return code, out.getvalue()

    def test_new_sections_exist_and_replace_whole_blocks(self):
        d = project()
        spit(os.path.join(d, ".sdlc", "config.yaml"), "schema: 1\nproject: {name: x}\nvcs: {base_branch: main}\n"
                                                      "review:\n  styleguides: {python: bundled}\n  tools: {python: [ruff]}\n")
        code, _ = self.init(d, {"review": {"styleguides": {"python": "bundled"}, "adversarial_pass": False}}, "--section", "review")
        self.assertEqual(code, 0)
        cfg = sdlclib.load_file(os.path.join(d, ".sdlc", "config.yaml"))
        self.assertEqual(cfg["review"], {"styleguides": {"python": "bundled"}, "adversarial_pass": False})  # no tools left over
        self.assertEqual(cfg["vcs"], {"base_branch": "main"})  # other keys untouched

    def test_extensions_autotests_autonomy(self):
        d = project(agents=[("db-migration-specialist", SPECIALIST)])
        ext = {"roster": "auto", "triggers": [{"paths": ["**/migrations/**"], "agent": "project:db-migration-specialist", "steps": ["implement", "review"]}],
               "step_hooks": {"before_5": ["run:echo go"]}}
        self.assertEqual(self.init(d, {"extensions": ext}, "--section", "extensions")[0], 0)
        self.assertEqual(self.init(d, {"autotests": {"location": "path:./autotests", "read_only": True}}, "--section", "autotests")[0], 0)
        os.makedirs(os.path.join(d, "autotests"))
        gates = {"mode": "relaxed", "disabled": [], "guard": False, "docs_guard": True}
        self.assertEqual(self.init(d, {"gates": gates, "models": {"planner": "opus", "implementer": "sonnet"}}, "--section", "autonomy")[0], 0)
        cfg = sdlclib.load_file(os.path.join(d, ".sdlc", "config.yaml"))
        self.assertEqual(cfg["extensions"]["triggers"][0]["agent"], "project:db-migration-specialist")
        self.assertEqual(cfg["extensions"]["step_hooks"], {"before_5": ["run:echo go"]})
        self.assertEqual(cfg["autotests"]["location"], "path:./autotests")
        self.assertEqual((cfg["gates"]["mode"], cfg["gates"]["guard"]), ("relaxed", False))
        self.assertEqual(cfg["models"], {"planner": "opus", "implementer": "sonnet"})

    def test_invalid_extension_answer_is_refused(self):
        d = project()
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code, _ = self.init(d, {"extensions": {"step_hooks": {"before_40": ["run:x"]}}}, "--section", "extensions")
        self.assertEqual(code, 1)
        self.assertIn("before_<step>", err.getvalue())

    def test_defaults_turn_guards_on(self):
        d = tempfile.mkdtemp()
        subprocess.run(["git", "-C", d, "init", "-q", "-b", "main"], check=True)
        self.assertEqual(self.init(d, {})[0], 0)
        gates = sdlclib.load_file(os.path.join(d, ".sdlc", "config.yaml"))["gates"]
        self.assertEqual((gates["guard"], gates["docs_guard"]), (True, True))


class AdoptTests(unittest.TestCase):
    CLAUDE = ("# Billing\n\nInvoice service.\n\n## Build and test\nRun `mvn -B verify`, then `mvn -B test`. Lint: `mvn checkstyle:check`.\n\n"
              "## Process\nNever commit without approval. Plan first, then the approval gate.\n\n"
              "## Tickets\nJira keys BILL-12 and BILL-45; branch naming follows the ticket.\n\n"
              "## Architecture\nThe api calls core. No framework types in core.\n")

    def setUp(self):
        self.d, self.h = project(agents=[("db-migration-specialist", SPECIALIST),
                                         ("code-reviewer", "---\nname: code-reviewer\ndescription: Reviews code.\n---\nSee /Users/x/notes\n")]), home()
        spit(os.path.join(self.d, "CLAUDE.md"), self.CLAUDE)

    def test_sections_and_hints(self):
        res = adopt.propose(self.d, self.h)
        disp = {s["title"]: (s["disposition"], s["area"]) for s in res["claude_md"]["sections"]}
        self.assertEqual(disp["Build and test"], ("move-to-config", "build"))
        self.assertEqual(disp["Process"], ("covered-by-framework", "framework flow"))
        self.assertEqual(disp["Tickets"], ("move-to-config", "tickets"))
        self.assertEqual(disp["Architecture"], ("keep", None))
        self.assertEqual(disp["Billing"], ("keep", None))
        self.assertEqual(res["hints"]["ticket_prefixes"], ["BILL"])
        self.assertEqual([c["guess"] for c in res["hints"]["build_commands"]], ["build", "test", "lint"])
        slim = res["claude_md"]["slim"]
        self.assertIn("## Architecture", slim)
        self.assertNotIn("Never commit", slim)
        self.assertIn("removed from this file", slim)

    def test_agents(self):
        res = adopt.propose(self.d, self.h)
        by = {a["name"]: a for a in res["agents"]}
        self.assertEqual(by["code-reviewer"]["overlaps_core"], "reviewer")
        self.assertEqual(by["code-reviewer"]["disposition"], "overlaps-core")
        self.assertIn("absolute local paths", by["code-reviewer"]["embedded_facts"])
        spec = by["db-migration-specialist"]
        self.assertEqual(spec["disposition"], "attach")
        self.assertEqual(spec["suggest_trigger"]["paths"], ["**/migrations/**"])
        self.assertEqual(res["answers_hint"]["review"]["extra_reviewers"], ["project:db-migration-specialist"])

    def test_write_only_touches_adopt_dir_and_never_deletes(self):
        agent = os.path.join(self.d, ".claude", "agents", "code-reviewer.md")
        before = {p: open(p, encoding="utf-8").read() for p in (os.path.join(self.d, "CLAUDE.md"), agent)}
        code, res = call(adopt, "propose", "--project", self.d, "--home", self.h, "--write")
        self.assertEqual(code, 0)
        for p, text in before.items():
            self.assertEqual(open(p, encoding="utf-8").read(), text)
        names = sorted(os.listdir(os.path.join(self.d, ".sdlc", "adopt")))
        self.assertEqual(names, ["CLAUDE.md.orig", "CLAUDE.slim.md", "proposal.md"])
        self.assertEqual(open(os.path.join(self.d, ".sdlc", "adopt", "CLAUDE.md.orig"), encoding="utf-8").read(), self.CLAUDE)
        report = open(os.path.join(self.d, ".sdlc", "adopt", "proposal.md"), encoding="utf-8").read()
        self.assertIn("Nothing was changed", report)
        self.assertIn("overlaps sdlc:reviewer", report)
        self.assertIn("Proposed config (not applied)", report)

    def test_managed_block_is_kept_out_of_the_analysis_and_reused(self):
        cfg = sdlclib.load_file(os.path.join(self.d, ".sdlc", "config.yaml"))
        spit(os.path.join(self.d, "CLAUDE.md"), self.CLAUDE + "\n" + init_config.render_claude_block(cfg))
        res = adopt.propose(self.d, self.h)
        self.assertTrue(res["claude_md"]["had_managed_block"])
        self.assertEqual(res["claude_md"]["slim"].count("<!-- sdlc:begin"), 1)

    def test_nothing_to_adopt(self):
        d = tempfile.mkdtemp()
        self.assertIsNone(adopt.propose(d, self.h))
        self.assertEqual(call(adopt, "propose", "--project", d, "--home", self.h)[0], 1)


class EndToEndTests(unittest.TestCase):
    """A custom agent is attached through init, found at run start, chosen by its trigger, and guarded by the hooks."""

    def test_custom_agent_attached_by_trigger(self):
        d, h = project(agents=[("db-migration-specialist", SPECIALIST)]), home()
        spit(os.path.join(d, ".sdlc", "config.yaml"), "schema: 1\nproject: {name: x}\nvcs: {base_branch: main}\n"
                                                      "docs:\n  local: {root: docs, plans: docs/plans, decisions: docs/decisions}\n  write: [docs/**]\n")
        # adopt proposes the trigger, init section extensions writes it (the answers come from the proposal)
        hint = adopt.propose(d, h)["answers_hint"]
        f = os.path.join(tempfile.mkdtemp(), "a.json")
        spit(f, json.dumps({"extensions": hint["extensions"], "review": hint["review"],
                            "gates": {"mode": "strict", "disabled": [], "guard": True, "docs_guard": True}}))
        for section in ("extensions", "review", "autonomy"):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(init_config.main(["--project", d, "--answers", f, "--section", section]), 0, section)
        cfg = sdlclib.load_file(os.path.join(d, ".sdlc", "config.yaml"))
        self.assertEqual([f for f in sdlclib.check_config(cfg, d) if f["level"] == "error"], [])
        self.assertEqual([p for p in roster.check_refs(cfg, roster.build_roster(d, cfg, h))], [])
        # run start: the roster is built and saved with the run
        run = make_run(d)
        self.assertEqual(call(roster, "build", "--project", d, "--home", h, "--run", run)[0], 0)
        saved = json.load(open(os.path.join(run, "roster.json"), encoding="utf-8"))
        self.assertIn("project:db-migration-specialist", [e["ref"] for e in saved["roster"]])
        # step 5 and 7: the changed migration file selects the specialist; an unrelated file does not
        for step in ("implement", "review"):
            code, sel = call(roster, "select", "--project", d, "--home", h, "--step", step, "--files", "db/migrations/V9__add_col.sql,src/A.java")
            self.assertEqual((code, sel["triggered"][0]["agent"]), (0, "project:db-migration-specialist"))
            self.assertEqual(sel["triggered"][0]["files"], ["db/migrations/V9__add_col.sql"])
        self.assertEqual(call(roster, "select", "--project", d, "--home", h, "--step", "implement", "--files", "src/A.java")[1]["triggered"], [])
        # the guard hooks act on this run
        ev = {"tool_name": "Bash", "cwd": d, "tool_input": {"command": "git commit -m x"}}
        self.assertRaises(guard.Block, guard.check_gate, ev)
        self.assertRaises(guard.Block, guard.check_docs, {"tool_name": "Write", "cwd": d, "tool_input": {"file_path": os.path.join(d, "README.md")}})


if __name__ == "__main__":
    unittest.main()
