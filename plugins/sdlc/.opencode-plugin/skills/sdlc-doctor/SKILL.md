---
name: sdlc-doctor
description: Check the SDLC framework setup for the current project. Verifies the tools the configured flow needs (python3, git, gh with login and write access to the origin repo, jq, the build, test and lint programs and the pytest or ruff module, language runtimes, review tools, the Atlassian connector for Jira and Confluence) and validates .sdlc/config.yaml against the schema, reporting errors and warnings with fixes. Also audits how the project uses opencode: AGENTS.md present and short, no duplicate agents or skills. With --deep it adds project complexity, AGENTS.md and agent drift against the code, duplicate and overlap analysis, coverage of the project's areas by agents with proposals for new ones, and a Confluence freshness check. Use after /sdlc-init, after editing the config, or when a run fails unexpectedly.
---

> *opencode port:* `$SDLC_PLUGIN_ROOT` (set in every Bash command) is the plugin's install directory. Read bundled files through Bash: `cat "$SDLC_PLUGIN_ROOT/<path>"`.

# /sdlc-doctor

Run the checker and report the result. Do not change any files.

With several hosts configured the script also reports project agents and skills a host cannot see, generated copies that are stale or hand-edited, and fields with no mapping (`hosts.*` rows, fix `/sdlc-adopt --sync-hosts`); a trigger or step hook on an agent a host cannot see is an error.

Usage: `/sdlc-doctor` (setup and quick opencode-usage checks) or `/sdlc-doctor --deep` (adds the full analysis; slower, reads the code and the git history).

1. Run (add `--deep --json` when the user passed `--deep`):
   ```
   python3 -I "${SDLC_PLUGIN_ROOT}/scripts/doctor.py" --project "$PWD"
   ```
   The opencode-usage findings use the levels `ok`, `info` (a proposal or a fact) and `warn`. They never make the run fail.
2. Show the output as a short list grouped as errors, warnings, ok. Quote the `fix` hint when one is given.
3. Beyond what the script can see:
   - **Connectors.** The script lists connectors with the host's MCP configuration. If it reports "cannot check the Atlassian connector", or when `tickets.trackers` includes `jira` or `docs.confluence.enabled` is true, check that the Atlassian tools are available in this session (look for `Atlassian MCP tools`). If they are not, tell the user to connect it through `/mcp`.
   - **Install source.** Run `opencode plugin list` and check that `sdlc` comes from a known marketplace. If the command is unavailable, say so and skip this check.
4. **Deep analysis** (only with `--deep`). The script gives facts under `deep` in the JSON; you add the judgement. Keep it short and concrete, and rank proposals by value.
   - **Complexity.** State the tier and what drives it (`deep.complexity`), then what that means for opencode usage (the script's advice line).
   - **AGENTS.md.** If missing, offer `/init` (or `/sdlc-adopt` when rules live elsewhere). If present, read it once and compare with the code: do the stated commands, structure and conventions still hold? Use the `AGENTS.md drift` findings as the starting point and spot-check two or three claims yourself (Grep/Read). Propose cuts (long procedures into skills, per-module AGENTS.md files, `@imports`), missing essentials (how to build, test, run one test; where things live; rules that are easy to get wrong) and vague lines to replace.
   - **Agents and skills.** Read `deep.roster` and the `agents drift`, `duplicates` and `coverage` findings. For every duplicate or overlap, recommend one action: merge (say into which), delete (say which copy), rename, or sharpen descriptions plus a trigger. For each `propose.agent` or `propose.skill` finding, say whether it is worth it for this project's tier (a small project rarely needs one) and, if yes, offer a draft: name, one-line description, what it checks, and the `extensions.triggers` entry that attaches it. Do not write the files unless the user agrees.
   - **Agents up to date.** For each project agent, skim it against the code it names (its paths, commands, conventions) and say which parts are stale.
   - **Confluence.** Only when `deep.confluence.enabled` is true (or `deep.confluence.urls_in_claude_md` is not empty) and the `Atlassian MCP tools` tools are available. Read the page `parent_page_id` and its child pages (`getConfluenceContent`, `searchConfluence` in the space), read only. For each page compare its last-modified date with `deep.confluence.code_commits_90d` and `git log` on the code it describes, and check the commands, module names, paths and diagrams it states against the repository. Report each page as current, probably stale (say what differs) or unchecked. Never write to Confluence from the doctor. If the connector is missing, say the check was skipped.
5. For each error, say which key to change and offer to fix it. Offer `/sdlc-init --section <name>` when a whole section needs to be redone. Apply a fix only after the user agrees.

The script exits non-zero when there is at least one error.
