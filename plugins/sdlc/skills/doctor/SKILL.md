---
name: doctor
description: Check the SDLC framework setup for the current project. Verifies the tools the configured flow needs (python3, git, gh with login and write access to the origin repo, jq, the build, test and lint programs and the pytest or ruff module, language runtimes, review tools, the Atlassian connector for Jira and Confluence) and validates .sdlc/config.yaml against the schema, reporting errors and warnings with fixes. Use after /sdlc:init, after editing the config, or when a run fails unexpectedly.
allowed-tools: Bash(python3 -I *), Read
---

# /sdlc:doctor

Run the checker and report the result. Do not change any files.

1. Run:
   ```
   python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/doctor.py" --project "$PWD"
   ```
2. Show the output as a short list grouped as errors, warnings, ok. Quote the `fix` hint when one is given.
3. Beyond what the script can see:
   - **Connectors.** The script lists connectors with `claude mcp list`. If it reports "cannot check the Atlassian connector", or when `tickets.trackers` includes `jira` or `docs.confluence.enabled` is true, check that the Atlassian tools are available in this session (look for `mcp__atlassian__*`). If they are not, tell the user to connect it through `/mcp`.
   - **Install source.** Run `claude plugin list` and check that `sdlc` comes from a known marketplace. If the command is unavailable, say so and skip this check.
4. For each error, say which key to change and offer to fix it. Offer `/sdlc:init --section <name>` when a whole section needs to be redone. Apply a fix only after the user agrees.

The script exits non-zero when there is at least one error.
