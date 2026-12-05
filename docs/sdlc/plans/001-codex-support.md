# SDLC plugin support for Codex

Status: in progress. Done offline: the `AGENTS.md` block uses Codex names, project agents and skills are discovered and synced (plan 003), and in step 4 the docs guard reads `apply_patch` (both paths of a move) and the Confluence guard reads `parent.parentContentId`. Verified on codex-cli 0.173.0: the skills appear and take arguments, bundled scripts are found from another repository, a free-text run reaches G1, and it resumes from a fresh session. The commit, push, deploy and PR paths were tested too. Not yet tested: Claude-to-Codex resume, whether the guard hooks run and are honoured, and the `apply_patch` payload shape.

Support the gated, resumable SDLC workflow in local Codex CLI and the ChatGPT desktop app. Keep one plugin at `plugins/sdlc/` with shared Python scripts, templates, config and run state. Keep Claude Code support and make runs resumable across the two hosts.

Codex CLI 0.172.0 lists `sdlc@anniekohut-tools` v0.0.6 as installed and enabled from the existing GitHub marketplace, and the skills appear in Codex. The Python test suite and Claude manifest validation passed. Installed skill execution, interactive gates and hook enforcement still need to be verified in Codex. The `host: codex | both` setup already writes a managed `AGENTS.md` block, but that block still advertises Claude commands.

## Install in Codex

Choose one marketplace source. To install the version published on GitHub:

```sh
codex plugin marketplace add songofthewings/anniekohut-tools
codex plugin add sdlc@anniekohut-tools
```

To test a local checkout, run these commands from the root of the `anniekohut-tools` repository:

```sh
codex plugin marketplace add .
codex plugin add sdlc@anniekohut-tools
```

Check that the plugin is installed, then open a fresh Codex session in a test project:

```sh
codex plugin list --marketplace anniekohut-tools --json
codex -C /path/to/test-project
```

To refresh a GitHub marketplace snapshot, run `codex plugin marketplace upgrade anniekohut-tools`.

[Current marketplace](../../../.claude-plugin/marketplace.json) · [Codex packaging and distribution](https://developers.openai.com/plugins/build/plugins)

## Usage differences from Claude Code

- In a Codex session, select the skill from the picker or use a `$` mention. For example, `$sdlc:help` replaces `/sdlc:help`, and `$sdlc:run ABC-123 --to plan` takes the same arguments as the Claude command. Start by checking `$sdlc:help` and `$sdlc:status` after installing. Use the existing reference for the workflow, flags and gates. [SDLC command reference](../../../plugins/sdlc/skills/help/SKILL.md)
- In `$sdlc:init`, choose `codex` for Codex projects or `both` for projects you use in both clients. Codex reads the managed block in `AGENTS.md`. Choosing `both` adds managed blocks to `AGENTS.md` and `CLAUDE.md`. [Setup](../../../plugins/sdlc/scripts/init_config.py)
- When Codex presents a decision in chat, reply there or resume with `$sdlc:run --resume` if you left the session. Review bundled hooks in `/hooks` in the CLI or **Settings > Hooks** in the desktop app. [Gate protocol](../../../plugins/sdlc/docs/guidelines/gates.md) · [Codex hooks](https://learn.chatgpt.com/docs/hooks)

These usage instructions describe the intended Codex support. Document verified differences in both READMEs and link to the shared command reference.

## Implementation

1. **Verify the installed plugin.** Install from the existing marketplace in a test environment. Confirm the skill picker exposes the expected names, a skill receives arguments, and it can locate a bundled script when the working directory is a different repository. Keep the existing marketplace. Add a Codex manifest if separate skill or hook paths are needed. [Plugin manifest](../../../plugins/sdlc/.claude-plugin/plugin.json)

2. **Port the driver and approval prompts.** Reuse the fallback that dispatches a step by reading its bundled `SKILL.md`. Read skill arguments from the invocation and resolve scripts and templates relative to the installed skill. Present the gate summary and use a structured question where the client provides one. Otherwise ask in chat and leave the gate pending until the user replies. Continue to record decisions through `state.py`, and keep the main session responsible for gates. The first milestone is a free-text run on the Python fixture that reaches G1, stops there, resumes from a fresh session, verifies the change and produces a report. Use a disposable checkout with external steps skipped and explicitly approve the local commit at G3. [Run driver](../../../plugins/sdlc/skills/run/SKILL.md) · [Gate protocol](../../../plugins/sdlc/docs/guidelines/gates.md)

3. **Adapt setup, diagnostics and delegation.** Render Codex skill names in the managed `AGENTS.md` block. Share discovery across both hosts and resolve extensions for the active host, including in projects configured for `both`. Follow the adoption flow below for existing assets. Diagnose Codex connector availability from the current session where possible. Start with inline execution and reuse the existing role prompts. For delegated runs, wire those roles into Codex subagents, apply `models_codex` where the runtime supports role-specific selection, and verify triggers, step hooks and isolated worktree integration. [Setup](../../../plugins/sdlc/scripts/init_config.py) · [Diagnostics](../../../plugins/sdlc/scripts/doctor.py) · [Roster](../../../plugins/sdlc/scripts/roster.py) · [Codex subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents)

4. **Port the guards before enabling shipping and remote writes.** Keep the script checks for G3–G5. Verify that Codex runs the Bash guard on `git commit`, `git push`, `gh pr create` and `gh workflow run` and honors its refusal. Extend the docs guard to extract paths from Codex's `apply_patch` payload, including both paths in a move. Adapt the Confluence guard to the connector's direct and generic write payloads. The current create tool sends `parent.parentContentId`, which the guard does not recognize. Verify allowed and blocked calls, preserve the project's configured write scope, and have `doctor` distinguish configured guards from hooks confirmed to be active. Document how to review and trust the hooks in Codex. [Guard implementation](../../../plugins/sdlc/scripts/guard.py) · [Shipping gate checks](../../../plugins/sdlc/scripts/shiplib.py) · [Codex hooks](https://learn.chatgpt.com/docs/hooks)

5. **Verify both hosts and update the release docs.** Add a Codex smoke test on the existing Python fixture. Resume a run started in Claude without resetting state or duplicating a recorded decision. Test commit, push, deployment and PR paths with dry runs or a disposable remote. Cover the adoption cases below, keep the Claude regression tests, and run the existing publish checks. Update both READMEs with Codex install commands and the verified usage differences from Claude. Update the changelog, test discovery and a gate in each advertised Codex client, and record the tested versions. [Python fixture](../../../plugins/sdlc/tests/fixtures/python-app) · [CI](../../../.github/workflows/check.yml)

## Discover and adopt existing agents and plugins

> **Update:** discovery of the project's own agents and skills for this host is closed by [plan 003](003-multi-host-agents.md): `roster.py` scans the host's folders, `hostsync.py` generates native copies from `source_host`, and `doctor` and `adopt` report what a host cannot see. The adoption options below that this plan does not cover (installed plugins, marketplaces) are still open.

Use one inventory for `adopt`, `doctor` and `init`. Always check both `.claude/` and `.codex/` at project scope. Include Codex's `.agents/skills` and `.agents/plugins/marketplace.json`, and consult both hosts' plugin settings and install records. Discover user-level assets from both hosts where applicable. Use `adopt --include-user` to include user-level assets in the adoption proposal. For each item, record its origin, scope, source path or marketplace, compatible hosts and whether it is enabled there. A marketplace entry alone is evidence of availability. A workflow run resolves agents, skills and plugin extensions for its active host. [Existing discovery](../../../plugins/sdlc/scripts/roster.py) · [Codex skill locations](https://learn.chatgpt.com/docs/build-skills) · [Codex marketplaces](https://developers.openai.com/plugins/build/plugins)

An inconsistency is an asset needed on a selected host where it is unavailable, an extension reference the active host cannot resolve, or multiple copies that make a reference ambiguous. With `host: both`, an asset available on only one host needs a decision about whether to make it available on both or keep it host-specific. A single-host selection needs a decision when a relevant asset comes from the other host. A deliberately ignored or host-specific item can be recorded so it does not keep prompting the user. A reference configured to run where the item is unavailable still warrants a warning.

- **`adopt` owns the decision.** Ask about discovered project assets when `both` is selected or when the selected host differs from an asset's origin. Show the source, target, format and any conflict. Offer symlink, copy, move, convert, keep on the original host, or ignore as appropriate. A symlink only helps if the receiving host can load its format. For installed plugins, offer install or enable from the source marketplace where supported, or keep or ignore the plugin. Use the host's plugin manager for those changes. Write the proposal under `.sdlc/adopt/`, show the exact paths, commands and effects on the original host, and apply only the choices the user explicitly approves. [Adopt skill](../../../plugins/sdlc/skills/adopt/SKILL.md)
- **`doctor` reports inconsistencies.** Read both inventories and warn about missing or disabled plugins, ambiguous duplicates, incompatible agent formats and unresolved references that affect the selected hosts. Include the asset, origin, affected host and how to address it with `adopt`. Keep this check read-only. [Doctor checks](../../../plugins/sdlc/scripts/doctor.py)
- **`init` asks whether to adopt first.** After the user chooses a host and before writing config, run the same check. If inconsistencies are found, show the affected assets and ask whether to run `adopt` first, continue setup with those items unresolved, or stop. Pass the selected host into `adopt` even on a fresh project so it can make the proposal before config exists. Retain the init answers for when the user returns. [Init skill](../../../plugins/sdlc/skills/init/SKILL.md)

Verify Claude assets with `codex` selected, Codex assets with `claude` selected, and `both` with assets present on one or both hosts. Include a conflicting duplicate, a format that needs conversion, a plugin available but disabled, a declined adoption, and an intentionally host-specific item. Confirm each client can resolve the approved assets and `doctor` still reports any unresolved references.
