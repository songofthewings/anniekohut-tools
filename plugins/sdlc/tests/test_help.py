"""/sdlc:help must list every skill and every flag a skill declares. Run: python3 -I plugins/sdlc/tests/test_help.py"""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS = os.path.join(ROOT, "skills")
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import state  # noqa: E402


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


class HelpTests(unittest.TestCase):
    def setUp(self):
        self.help = read(os.path.join(SKILLS, "help", "SKILL.md"))

    def test_every_skill_is_listed_with_an_example(self):
        for name in sorted(os.listdir(SKILLS)):
            self.assertIn("`/sdlc:%s`" % name, self.help, name)
            self.assertRegex(self.help, r"`/sdlc:%s[ `]" % name, "no example for " + name)

    def test_every_declared_flag_is_listed(self):
        for name in sorted(os.listdir(SKILLS)):
            text = read(os.path.join(SKILLS, name, "SKILL.md"))
            m = re.search(r'^argument-hint: "(.*)"$', text, re.M)
            for flag in re.findall(r"--[a-z-]+", m.group(1) if m else ""):
                self.assertIn(flag, self.help, "%s: %s" % (name, flag))

    def test_every_step_script_name_in_flow(self):
        for n, alias in enumerate(state.ORDER, 1):
            self.assertRegex(self.help, r"\| %d \| `%s` \|" % (n, alias))

    def test_range_examples(self):
        for example in ("--from commit --to pr", "--from verify --to commit", "--from deploy-decision --to deploy", "--skip deploy-decision,deploy"):
            self.assertIn(example, self.help)

    def test_reconfigure_section_lists_every_init_section(self):
        self.assertIn("Changing the configuration later", self.help)
        for section in ("identity", "tracker", "docs", "build", "deploy", "conventions", "review", "autotests", "extensions", "autonomy"):
            self.assertIn("/sdlc:init --section %s" % section, self.help)
        self.assertIn("/sdlc:init --force", self.help)

    def test_every_init_section_in_the_skill_is_documented(self):
        init = read(os.path.join(SKILLS, "init", "SKILL.md"))
        hint = re.search(r'^argument-hint: "(.*)"$', init, re.M).group(1)
        for section in re.search(r"--section ([a-z|]+)", hint).group(1).split("|"):
            self.assertIn("/sdlc:init --section %s" % section, self.help, section)

    def test_extension_topics(self):
        for word in ("triggers", "step_hooks", "SDLC_GUARD=off", "/sdlc:adopt"):
            self.assertIn(word, self.help)

    def test_frontmatter(self):
        self.assertTrue(self.help.startswith("---\nname: help\n"))
        self.assertIn("allowed-tools: Read", self.help)

    def test_command_names_by_host(self):
        self.assertIn("## Command names by host", self.help)
        self.assertIn("`$sdlc:<name>`", self.help)
        self.assertIn("`/sdlc-<name>`", self.help)
        self.assertIn("`/sdlc:<name>`", self.help)

    def test_opencode_port_uses_dash_names_and_mentions_colon_form(self):
        with open(os.path.join(os.path.dirname(SKILLS), ".opencode-plugin", "skills", "sdlc-help", "SKILL.md"), encoding="utf-8") as fh:
            port = fh.read()
        self.assertIn("`/sdlc-run ABC-123`", port)
        self.assertIn("the `/sdlc:<name>` form is found too", port)
        self.assertNotIn("$sdlc:", port)
        self.assertNotIn("| Codex |", port)


if __name__ == "__main__":
    unittest.main()
