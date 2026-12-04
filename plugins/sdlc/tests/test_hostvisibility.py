"""Plan 003 step 2: per-host visibility and the generated-file marker in the roster inventory."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import roster  # noqa: E402


def spit(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def inv(d):
    home = tempfile.mkdtemp(prefix="sdlc-hv-home-")
    return {(e["kind"], e["name"]): e for e in roster.discover(d, home) if e["scope"] == "project"}


class VisibilityTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="sdlc-hv-")

    def test_claude_agent_is_visible_to_claude_only(self):
        spit(os.path.join(self.d, ".claude", "agents", "a.md"), "---\nname: a\ndescription: x\n---\nbody\n")
        e = inv(self.d)[("agent", "a")]
        self.assertEqual(e["hosts_visible"], ["claude"])

    def test_claude_skill_is_also_visible_to_opencode(self):
        spit(os.path.join(self.d, ".claude", "skills", "s", "SKILL.md"), "---\nname: s\ndescription: x\n---\n")
        self.assertEqual(inv(self.d)[("skill", "s")]["hosts_visible"], ["claude", "opencode"])

    def test_native_copies_union(self):
        spit(os.path.join(self.d, ".claude", "agents", "a.md"), "---\nname: a\ndescription: x\n---\n")
        spit(os.path.join(self.d, ".opencode", "agents", "a.md"), "---\ndescription: x\nmode: subagent\n---\n")
        spit(os.path.join(self.d, ".codex", "agents", "a.toml"), 'name = "a"\ndescription = "x"\ndeveloper_instructions = "b"\n')
        e = inv(self.d)[("agent", "a")]
        self.assertEqual(e["hosts_visible"], ["claude", "codex", "opencode"])

    def test_codex_skill_location(self):
        spit(os.path.join(self.d, ".agents", "skills", "s", "SKILL.md"), "---\nname: s\ndescription: x\n---\n")
        self.assertEqual(inv(self.d)[("skill", "s")]["hosts_visible"], ["codex", "opencode"])

    def test_generated_marker_markdown_and_toml(self):
        spit(os.path.join(self.d, ".opencode", "agents", "g.md"),
             "---\ndescription: x\ngenerated-by: sdlc-sync\nsource-hash: abc123\n---\nb\n")
        spit(os.path.join(self.d, ".codex", "agents", "g.toml"),
             '# generated-by: sdlc-sync\n# source-hash: abc123\nname = "g"\ndescription = "x"\n')
        spit(os.path.join(self.d, ".opencode", "agents", "h.md"), "---\ndescription: hand written\n---\nb\n")
        found = inv(self.d)
        self.assertTrue(found[("agent", "g")]["generated"])
        self.assertEqual(found[("agent", "g")]["source_hash"], "abc123")
        self.assertFalse(found[("agent", "h")]["generated"])

    def test_invisible_hosts(self):
        spit(os.path.join(self.d, ".claude", "agents", "a.md"), "---\nname: a\ndescription: x\n---\n")
        r = roster.discover(self.d, tempfile.mkdtemp())
        miss = {e["name"]: m for e, m in roster.invisible_hosts(r, ["claude", "codex", "opencode"])}
        self.assertEqual(miss["a"], ["codex", "opencode"])

    def test_core_visible_everywhere(self):
        r = roster.discover(self.d, tempfile.mkdtemp())
        core = [e for e in r if e["scope"] == "core"]
        self.assertTrue(core)
        self.assertTrue(all(e["hosts_visible"] == ["claude", "codex", "opencode"] for e in core))


if __name__ == "__main__":
    unittest.main()


class FallbackTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="sdlc-fb-")
        spit(os.path.join(self.d, ".claude", "agents", "a.md"), "---\nname: a\ndescription: x\n---\nbody\n")
        spit(os.path.join(self.d, ".claude", "skills", "k", "SKILL.md"), "---\nname: k\ndescription: x\n---\n")
        spit(os.path.join(self.d, ".codex", "agents", "c.toml"), 'name = "c"\ndescription = "x"\n')
        self.r = roster.discover(self.d, tempfile.mkdtemp())

    def test_agent_falls_back_to_generic_subagent(self):
        e = roster.resolve("project:a", self.r, "opencode")
        inv = roster.invocation(e, "opencode")
        self.assertEqual((inv["tool"], inv["subagent_type"], inv["fallback"]), ("task", "general", True))
        self.assertTrue(inv["prompt_file"].endswith("a.md"))
        self.assertIn("project:a", inv["log"])
        self.assertEqual(roster.invocation(e, "claude"), {"tool": "Agent", "subagent_type": "a"})

    def test_native_copy_wins_over_source(self):
        spit(os.path.join(self.d, ".opencode", "agents", "a.md"), "---\ndescription: x\n---\nb\n")
        spit(os.path.join(self.d, ".opencode", "agents", "z.md"), "---\ndescription: z\ngenerated-by: sdlc-sync\n---\nb\n")
        r = roster.discover(self.d, tempfile.mkdtemp())
        e = roster.resolve("project:a", r, "opencode")
        self.assertTrue(e["path"].endswith(os.path.join(".opencode", "agents", "a.md")))
        self.assertNotIn("fallback", roster.invocation(e, "opencode"))

    def test_skill_fallback_for_codex_only_when_unseen(self):
        e = roster.resolve("project:k", self.r, "codex")
        inv = roster.invocation(e, "codex")
        self.assertTrue(inv["fallback"])
        self.assertTrue(inv["follow_file"].endswith("SKILL.md"))
        self.assertNotIn("fallback", roster.invocation(roster.resolve("project:k", self.r, "opencode"), "opencode"))

    def test_core_never_falls_back(self):
        e = roster.resolve("sdlc:implementer", self.r, "codex")
        self.assertNotIn("fallback", roster.invocation(e, "codex"))
