# ADR 001: Plugin mechanics (Phase 0 findings)

Status: accepted; items 1-3 confirmed by spike, item 4 untested by a local test (`claude --plugin-dir`).
Source: Claude Code plugin, hooks, skills and sub-agent docs, read via a research subagent.

## Confirmed from docs

| Topic | Finding | Consequence for the design |
|---|---|---|
| Layout | `.claude-plugin/plugin.json` (only `name` required) and `.claude-plugin/marketplace.json` (`name`, `owner`, `plugins[]`). `skills/`, `agents/`, `hooks/hooks.json` at plugin root. | Superseded by plan §17: the marketplace repo holds this plugin in `plugins/sdlc/` (relative source). Run `claude plugin validate . --strict` in CI for both repos. |
| Namespacing | Skills `/sdlc:<skill>`, agents `sdlc:<agent>`. | The planned `/sdlc:*` names work. A skill's directory name is the command name. |
| Hook matchers | The matcher sees only the tool name, not the command text. The handler `if: "Bash(git push*)"` can match content but is best-effort. | The guard hook matches `Bash` and the script inspects `tool_input.command` itself. `if` is only a cheap pre-filter. Block with exit 2 plus a reason on stderr. |
| Plugin agents | May not use `hooks`, `mcpServers`, `permissionMode`. They support `tools`, `model`, `isolation: worktree`, `skills`, `maxTurns`. | Hooks live only in `hooks/hooks.json`. Core agents declare `tools` and `model`. Worktree slices use `isolation: worktree`. |
| Auto-loaded context | A plugin-root `CLAUDE.md` is NOT loaded. SessionStart hook stdout is added as context. | `/sdlc:init` writes the small managed block into the project's `CLAUDE.md`. A SessionStart hook injects a 5-line status (config found or not, active run) and nothing else. |
| Versioning | `version` in `plugin.json` wins over the marketplace entry. If unset, the git SHA is the version. | Set the version in `plugin.json` only, with semver. Don't repeat it in `marketplace.json`. |
| Team sharing | `extraKnownMarketplaces` plus `enabledPlugins` in `.claude/settings.json`. Each teammate still runs `claude plugin install sdlc@<marketplace> --scope project`, and must accept the folder trust dialog. | The README describes both steps. `/sdlc:doctor` warns when the plugin is missing. |
| Repo visibility | Decision: the repo is **public**, so installs need no credentials. (A private fork would need `gh auth login` and `gh auth setup-git`; `GITHUB_TOKEN` alone does not work.) | README documents the public install. A short note covers private forks. |
| Auto-update | Off by default for third-party marketplaces. Enable with `"autoUpdate": true` on the marketplace entry. | The README recommends enabling it. |
| Local testing | `claude --plugin-dir ./`, `/reload-plugins`, `claude plugin validate`, `claude plugin eval`. | Use this for every phase. `plugin eval` is a candidate for the Phase 4 review fixtures. |
| Nesting | Subagents can spawn subagents (default depth 3). | The driver stays in the main session because gates need the user, not because of a nesting limit. Reviewer lenses may use a nested verifier. |

## Still unconfirmed: verify in the spike

1. Can a **skill** call `AskUserQuestion`? If not, fall back to plain-text gates (numbered options in the reply). The gate protocol must therefore be written against an abstraction.
2. Can a skill call the **Agent** tool directly? The docs only show `context: fork` with `agent:`. If not, the driver is a skill with `context` left unset in the main session and spawns agents the normal way. Verify this.
3. What exact `subagent_type` string addresses a plugin agent (expected `sdlc:implementer`)?
4. Whether a plugin can ship auto-loaded rules. Not documented, so not relied upon.

## Spike script (next step)

Create the minimal plugin: one skill `ping` that asks a question with `AskUserQuestion` and spawns `sdlc:echo`, plus a PreToolUse guard that denies `git push*`. Run it with `claude --plugin-dir .`. Record the four answers here.

## Spike results (2026-11-30, `claude -p --plugin-dir`, headless)

| # | Question | Result |
|---|---|---|
| 1 | Can a skill call `AskUserQuestion`? | **Yes.** Headless `-p` mode cannot test it (tool absent), but an interactive `/sdlc:init` run showed the multi-question tabbed prompt with options and "Other". The plain-text fallback is still kept for non-interactive use. |
| 2 | Can a skill call the Agent tool? | **Yes.** A skill with `allowed-tools: Agent` spawned a plugin agent. |
| 3 | `subagent_type` for a plugin agent | **`<plugin>:<agent>`**, e.g. `spike:echo`, so `sdlc:implementer`. Plugin agents appear in the session's agent list under that name. |
| 4 | Auto-loaded plugin rules | Not tested; still not relied upon. |
