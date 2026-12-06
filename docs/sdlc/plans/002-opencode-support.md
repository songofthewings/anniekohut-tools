# SDLC plugin support for opencode

Status: **in progress (implementation landed, not yet verified in a live session)**

Implemented so far: the TS plugin part (`plugins/sdlc/.opencode-plugin/`: `index.ts` with one entrypoint exporting the V1 `server()` and the V2 `setup()` — agents, commands, skills and the `SDLC_PLUGIN_ROOT` shell injection all register through it; `guards.ts` maps opencode tool events to the Claude shapes `guard.py` parses and runs both guards on `tool.execute.before`), the generated skills in `.opencode-plugin/skills/` (`scripts/port_opencode.py` ports all 20 skills and `--check` verifies them), `host: opencode` + `models_opencode` in the schema, host-aware `init_config.py` (managed `AGENTS.md` block, `sdlc-` command names), `roster.py` (`.opencode/agent(s)`, `.opencode/skill(s)`, `~/.config/opencode` and opencode plugin packages; `task`/`skill` invocations with `sdlc-` names), `adopt.py` (`AGENTS.md` in, `AGENTS.slim.md` out), `doctor.py` (opencode CLI, MCP servers from `opencode.json`) and `audit.py` (`AGENTS.md`). Tests: `plugins/sdlc/tests/test_opencode.py` (19 tests); `validate-all.sh` runs the port check. The plugin was smoke-tested with plain Node 22 (module loads, registrations enumerate, `git commit` blocked with the right reason) but not yet inside a live opencode session.

Status: proposed. The plugin root is `plugins/sdlc/` (its `package.json` points at `.opencode-plugin/index.ts`), so the Git selector and the local path both use `plugins/sdlc`.

Support the gated, resumable SDLC workflow in opencode (terminal, desktop and web). Keep one plugin at `plugins/sdlc/` with shared Python scripts, templates, config and run state, and keep Claude Code and Codex support. opencode becomes the third host; runs stay resumable across hosts because state lives on disk.

opencode has no marketplace manifest to reuse. A plugin is a TypeScript package: one entrypoint that registers agents, commands, skills, tools and hooks programmatically, distributed through the opencode plugin CLI (npm specs and Git targets, including repository-subdirectory selectors). The current OpenCode 2 API provides domain transforms (`ctx.agent`, `ctx.command`, `ctx.skill`, `ctx.tool`) and runtime hooks (`ctx.tool.hook("execute.before" | "execute.after")`, `ctx.shell.hook("create.before")`); OpenCode 1 expects a default-export function returning a hooks object. One entrypoint can support both by exporting a V1 `server()` alongside the V2 `Plugin.define` result. The blocking semantics of `execute.before` and the MCP tool naming for the Confluence guard still need verification against a live install. [Building plugins](https://opencode.ai/docs/build/plugins) · [Server part](https://opencode.ai/docs/build/plugins/server)

> **Update:** discovery of the project's own agents and skills for opencode is closed by [plan 003](003-multi-host-agents.md) (`.opencode/agents`, `.opencode/skills`, `.claude/skills` and `.agents/skills` are read; `hostsync.py` generates the missing copies).

## Install in opencode

To install the version published on GitHub (the repository-subdirectory selector loads the plugin from this repository):

```sh
opencode plugin add 'github:songofthewings/anniekohut-tools#main::path:plugins/sdlc'
```

To test a local checkout, add the plugin directory to `opencode.json(c)` in the project (local paths must be directories):

```jsonc
{
  "plugins": ["./plugins/sdlc"]
}
```

Check that the plugin is installed, then open a fresh opencode session in a test project:

```sh
opencode plugin list
```

A branch-tracking target (`#main`) updates itself when OpenCode checks for updates; a commit hash or exact version stays pinned. `opencode plugin check` reports and `opencode plugin update` installs newer versions. Direct `.ts` and `.js` files and plugin package directories under `.opencode/plugins/` are also discovered automatically. [Configure plugins](https://opencode.ai/docs/plugins)

## Usage differences from Claude Code

- Commands replace the `/sdlc:*` skills: the plugin registers every skill as an opencode command (`sdlc-run`, `sdlc-init`, `sdlc-status`, `sdlc-help`, `sdlc-doctor`, `sdlc-adopt` and one per step: `sdlc-analyze`, `sdlc-plan`, `sdlc-verify`, ...) and also as an opencode skill the agent can invoke through the `skill` tool. The flat `sdlc-` prefix keeps the grouping visible and avoids collisions with built-in commands such as opencode's `/init`.
- Gates ask through the `question` tool (the `AskUserQuestion` equivalent); subagents are spawned through the `task` tool with the registered agent names.
- The guard hooks are enforced by the plugin's `execute.before` hooks, not by `hooks/hooks.json`; `SDLC_GUARD=off` in the environment before starting opencode still switches them off for a session.
- Project instructions go to a managed block in `AGENTS.md` (opencode reads `AGENTS.md`, not `CLAUDE.md`), and the permission allowlist snippet for build and test commands goes into `opencode.json` `permission` instead of `.claude/settings.json`.
- Model names carry a provider prefix (`anthropic/claude-...`), set per role in `models_opencode`.

These usage instructions describe the intended opencode support. Document verified differences in both READMEs and link to the shared command reference. [SDLC command reference](../../../plugins/sdlc/skills/help/SKILL.md)

## Implementation

1. **Create the plugin package.** Add `package.json` at `plugins/sdlc/` (so the Git selector and a local path point at the plugin root; `exports["."]` → `./.opencode-plugin/index.ts`, `files` shipping the Python `scripts/`, `templates/`, `styleguides/`, `presets/` and `schema/`) and the TypeScript part under `plugins/sdlc/.opencode-plugin/` (the opencode counterpart of `.claude-plugin/`): an entrypoint that exports the V2 `Plugin.define({ id, setup })` result with a V1 `server()` alongside. Keep the existing Claude Code and Codex packaging untouched. [Plugin package layout](https://opencode.ai/docs/build/plugins)

2. **Register agents, commands and skills.** In `setup`, resolve the plugin's own directory (module location or `ctx.location`) and substitute it for `${CLAUDE_PLUGIN_ROOT}` in the ported skill and agent text. Register the eight agents through `ctx.agent.transform` (prompts read from the bundled `agents/*.md`, `mode: subagent`, provider-prefixed models), the commands through `ctx.command.transform` (registered under the `sdlc-` prefix — `sdlc-run`, `sdlc-init`, `sdlc-status`, `sdlc-help`, `sdlc-doctor`, `sdlc-adopt`; each `execute` sends the ported skill body through `ctx.session.prompt`, with `$ARGUMENTS` filled in), and the step skills through `ctx.skill.transform` (`editor.add` with id, name, description and content). If a file-based override is wanted later, the same content can ship under `.opencode/` instead. The first milestone is the same as Codex: a free-text run on the Python fixture that reaches G1, stops, resumes from a fresh session, verifies the change and produces a report. [Run driver](../../../plugins/sdlc/skills/run/SKILL.md) · [Gate protocol](../../../plugins/sdlc/docs/guidelines/gates.md)

3. **Port the guards.** Subscribe with `ctx.tool.hook("execute.before")` and call `guard.py` with the event JSON it already parses, mapping tool names and inputs (`bash` → `Bash` with `command`; `edit`/`write` → the `Write`/`Edit` path fields). Adapt the Confluence write detection to opencode's MCP tool naming. Verify the blocking mechanism on a live install (throwing in the hook versus `ctx.permission.assert`) before enabling shipping and remote writes; keep the script checks for G3–G5, the 24-hour active-run window and `SDLC_GUARD=off`. [Guard implementation](../../../plugins/sdlc/scripts/guard.py) · [Shipping gate checks](../../../plugins/sdlc/scripts/shiplib.py)

4. **Adapt setup, diagnostics and delegation.** Extend `host` with `opencode` (next to `claude`, `codex`, `both`) and add `models_opencode` next to `models_codex`. Render opencode command names in the managed `AGENTS.md` block and offer the `permission` snippet instead of the `.claude/settings.json` one. Extend `roster.py` discovery with `.opencode/agent(s)`, `.opencode/skill(s)`, `~/.config/opencode` and installed opencode plugin packages, following the shared inventory and adoption design in the Codex plan. `doctor.py` checks MCP availability for the opencode host from the session or config instead of `claude mcp list`. [Setup](../../../plugins/sdlc/scripts/init_config.py) · [Roster](../../../plugins/sdlc/scripts/roster.py) · [Codex plan](001-codex-support.md)

5. **Verify the host and update the release docs.** Add an opencode smoke test on the Python fixture: a run to G1, resume from a fresh session, a local commit explicitly approved at G3, and the done report. Add pytest coverage for the opencode discovery paths, the guard event mapping and the init host answers, and keep the Claude and Codex tests. Extend `validate-all.sh` and `prepublish-check.sh` to the `opencode/` directory. Update both READMEs with the install command and the verified usage differences, update the changelog, and record the tested opencode version. [Python fixture](../../../plugins/sdlc/tests/fixtures/python-app) · [CI](../../../.github/workflows/check.yml)

## Open decisions

- **Command naming (decided).** Flat `sdlc-` prefix: `sdlc-run`, `sdlc-init`, `sdlc-status`, `sdlc-help`, `sdlc-doctor`, `sdlc-adopt`.
- **`host` values.** Extending the existing enum keeps `.sdlc/config.yaml` compatible; a `hosts:` list is cleaner for three hosts but needs a migration.
- **Guard blocking.** Confirm on a live install whether throwing in `execute.before` blocks the call cleanly or `permission.assert` is needed.
- **Confluence guard naming.** Confirm the shape of opencode MCP tool names before adapting `is_confluence_write`.
- **npm publication.** Git-target install works without publishing; decide whether to also publish an npm package for version pinning and faster installs.
