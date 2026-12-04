"""Plan 003 step 3: hostsync translators and sync."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import hostsync  # noqa: E402
import roster  # noqa: E402

CLAUDE_RO = '---\nname: scout\ndescription: "Finds things: fast"\ntools: Read, Grep\nmodel: sonnet\n---\nLook around.\n'
CLAUDE_RW = "---\nname: fixer\ndescription: Fixes\ntools: Read, Edit, Bash\n---\nFix it.\n"
SKILL = "---\nname: s\ndescription: a skill\n---\nDo it.\n"


def spit(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def slurp(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def make(hosts="[claude, codex, opencode]", source="claude", extra=""):
    d = tempfile.mkdtemp(prefix="sdlc-hs-")
    spit(os.path.join(d, ".sdlc", "config.yaml"), "hosts: %s\nsource_host: %s\n%s" % (hosts, source, extra))
    spit(os.path.join(d, ".claude", "agents", "scout.md"), CLAUDE_RO)
    spit(os.path.join(d, ".claude", "agents", "fixer.md"), CLAUDE_RW)
    spit(os.path.join(d, ".claude", "skills", "s", "SKILL.md"), SKILL)
    return d


def run(d, *args):
    import io
    import contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = hostsync.main(["--project", d] + list(args))
    return code, json.loads(buf.getvalue())


class SyncTests(unittest.TestCase):
    def test_claude_to_opencode(self):
        d = make()
        run(d)
        t = slurp(os.path.join(d, ".opencode", "agents", "scout.md"))
        self.assertIn("mode: subagent", t)
        self.assertNotIn("name:", t)
        self.assertIn("generated-by: sdlc-sync", t)
        self.assertIn("  edit: false", t)
        self.assertIn("  bash: false", t)
        self.assertNotIn("model:", t)  # no models_opencode entry: left out, reported
        self.assertTrue(t.endswith("Look around.\n"))
        rw = slurp(os.path.join(d, ".opencode", "agents", "fixer.md"))
        self.assertIn("  edit: true", rw)
        self.assertIn("  bash: true", rw)

    def test_claude_to_codex(self):
        d = make()
        run(d)
        ro = slurp(os.path.join(d, ".codex", "agents", "scout.toml"))
        self.assertIn('sandbox_mode = "read-only"', ro)
        self.assertIn('developer_instructions = """\nLook around.\n"""', ro)
        self.assertIn('# generated-by: sdlc-sync', ro)
        self.assertIn('workspace-write', slurp(os.path.join(d, ".codex", "agents", "fixer.toml")))

    def test_model_mapping_only_through_config(self):
        d = make(extra="models_opencode:\n  sonnet: anthropic/claude-sonnet-4-6\n")
        run(d)
        self.assertIn("model: anthropic/claude-sonnet-4-6", slurp(os.path.join(d, ".opencode", "agents", "scout.md")))

    def test_handwritten_never_overwritten_and_idempotent(self):
        d = make()
        spit(os.path.join(d, ".opencode", "agents", "scout.md"), "---\ndescription: mine\n---\nmine\n")
        run(d)
        self.assertEqual(slurp(os.path.join(d, ".opencode", "agents", "scout.md")), "---\ndescription: mine\n---\nmine\n")
        code, out = run(d, "--check")
        actions = {(i["name"], i["host"]): i["action"] for i in out["items"]}
        self.assertEqual(actions[("scout", "opencode")], "skip-handwritten")
        self.assertEqual(code, 0)  # nothing left to write

    def test_check_detects_stale_and_hand_edited(self):
        d = make()
        run(d)
        self.assertEqual(run(d, "--check")[0], 0)
        spit(os.path.join(d, ".claude", "agents", "scout.md"), CLAUDE_RO + "More.\n")
        code, out = run(d, "--check")
        self.assertEqual(code, 3)
        self.assertIn("update", {i["action"] for i in out["items"]})
        run(d)
        p = os.path.join(d, ".codex", "agents", "scout.toml")
        spit(p, slurp(p) + "# hand edit\n")
        self.assertIn("hand-edited", {i["action"] for i in run(d, "--check")[1]["items"]})

    def test_dry_run_writes_nothing(self):
        d = make()
        run(d, "--dry-run")
        self.assertFalse(os.path.exists(os.path.join(d, ".codex")))

    def test_skills_only_to_missing_locations(self):
        d = make()
        run(d)
        # codex gets .agents/skills, which opencode also reads, so .opencode/skills is not written
        self.assertTrue(os.path.isfile(os.path.join(d, ".agents", "skills", "s", "SKILL.md")))
        self.assertFalse(os.path.exists(os.path.join(d, ".opencode", "skills")))
        self.assertIn("generated-by: sdlc-sync", slurp(os.path.join(d, ".agents", "skills", "s", "SKILL.md")))

    def test_skill_symlink(self):
        d = make(hosts="[claude, codex]")
        run(d, "--symlink")
        self.assertTrue(os.path.islink(os.path.join(d, ".agents", "skills", "s")))

    def test_needs_source_host(self):
        d = make()
        spit(os.path.join(d, ".sdlc", "config.yaml"), "hosts: [claude, codex]\n")
        code, out = run(d)
        self.assertEqual(code, 1)
        self.assertIn("source_host", out["error"])

    def test_single_host_is_a_noop(self):
        d = make(hosts="[claude]")
        self.assertEqual(run(d)[1]["items"], [])

    def test_any_host_can_be_source(self):
        d = tempfile.mkdtemp(prefix="sdlc-hs-")
        spit(os.path.join(d, ".sdlc", "config.yaml"), "hosts: [codex, claude]\nsource_host: codex\n")
        spit(os.path.join(d, ".codex", "agents", "w.toml"),
             'name = "w"\ndescription = "d"\nsandbox_mode = "workspace-write"\ndeveloper_instructions = """\nbody\n"""\n')
        run(d)
        t = slurp(os.path.join(d, ".claude", "agents", "w.md"))
        self.assertIn("name: w", t)
        self.assertIn("Edit", t)
        self.assertTrue(t.endswith("body\n"))

    def test_generated_files_are_visible_in_roster(self):
        d = make()
        run(d)
        agents = {e["name"]: e for e in roster.discover(d, tempfile.mkdtemp()) if e["kind"] == "agent" and e["scope"] == "project"}
        self.assertEqual(agents["scout"]["hosts_visible"], ["claude", "codex", "opencode"])


if __name__ == "__main__":
    unittest.main()
