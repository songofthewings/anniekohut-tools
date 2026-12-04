# Multi-host support for the project's own agents and skills

Status: **implemented** (steps 1 to 6). Open decisions below keep the defaults taken in code. Live-host checks on Codex and opencode installs: done.

The plugin installs and runs in Claude Code, Codex and opencode. What does not work across hosts is the project's own assets. Each host discovers `.claude/agents` and `.claude/skills` but cannot use them: the formats and locations differ. `adopt` does nothing about it, and `doctor` does not warn that an agent is invisible to a configured host.

## Locations and formats

| Host | Agents | Skills | Instructions |
|---|---|---|---|
| Claude Code | `.claude/agents/*.md`: frontmatter `name`, `description`, `tools: Read, Grep`, `model: sonnet` | `.claude/skills/<n>/SKILL.md` | `CLAUDE.md` |
| opencode | `.opencode/agents/*.md`: frontmatter `description`, `mode: subagent`, `model: provider/model`, `tools` or `permission` map; the name is the file name | `.opencode/skills/<n>/SKILL.md`; also reads `.claude/skills` and `.agents/skills` directly | `AGENTS.md` |
| Codex | `.codex/agents/*.toml`: `name`, `description`, `developer_instructions`, `model`, `sandbox_mode` | `.agents/skills/<n>/SKILL.md` | `AGENTS.md` |

Skills share the `SKILL.md` format, so they can be mirrored. Agents cannot be symlinked: Codex needs another file type, and opencode would receive Claude-only values.

## Design

The user decides which host's extensions (agents and skills) are the source of truth: `source_host` in the config, one of `hosts`, asked by `init` whenever more than one host is ticked (nothing to ask with one host). Nothing is assumed: a project that keeps its agents in `.claude/` picks `claude`, one that keeps them in `.opencode/` picks `opencode`. For every other configured host the plugin generates a native copy, marks it as generated and keeps it in sync. When a host still has no native copy, delegation falls back to running the source host's agent file as a plain role prompt.

- **Source.** The files of `source_host` (for example `.claude/agents/*.md`). With several hosts ticked and no `source_host`, `doctor` warns and no sync runs. A hand-written file in a target location always wins and is never overwritten. A generated file carries a marker (`generated-by: sdlc-sync`, plus a hash of the source) so that `sync` can tell it from a hand-written one.
- **Translation** (new `scripts/hostsync.py`, a sibling of `port_opencode.py`):
  - Every source/target pair goes through one neutral record (name, description, body, read-only or write-capable, tool capabilities, model alias), so any host can be the source. The pairs below are the Claude-sourced examples:
  - Claude to opencode: add `mode: subagent`; drop `name`; map `model` through `models_opencode`; map `tools` to a `tools` map (`Read`/`Grep`/`Glob` to read tools, `Write`/`Edit` to `write`/`edit`, `Bash` to `bash`); body unchanged.
  - Claude to Codex: write TOML; the body becomes `developer_instructions`; map `model` through `models_codex`; choose `sandbox_mode`: `read-only` when there is no `Write`/`Edit`/`Bash`, otherwise `workspace-write`.
  - Skills: copy (or symlink when the user asks for it) to `.agents/skills` and `.opencode/skills`; opencode also reads `.claude/skills` and `.agents/skills`, so only the missing locations are written.
  - Anything with no equivalent (unknown tool, `model: inherit` with a pinned host model) is reported, never guessed. The default is the safer side (read-only).
- **Roster** (`roster.py`). Resolve agents for each active host: a native file wins, then a generated one, then the Claude file through the fallback. Each entry records `hosts_visible`.
- **`adopt`** adds a cross-host section to the proposal under `.sdlc/adopt/`: which agents and skills each host cannot see, the files `sync` would write, and the unmapped fields. After approval it writes them. `--sync-hosts` re-runs only this part.
- **`doctor`** (read-only). For each host in `hosts` and each project agent or skill, warn when it is not visible there. The warning names the asset, the host and the fix (`/sdlc:adopt --sync-hosts`). It also reports generated files that are stale against their source, hand-edited generated files, and fields with no mapping. Triggers and step hooks that reference an invisible agent are errors for that host.
- **Commit policy.** Generated files are committed (a teammate on another host needs them without running anything). `doctor` reports drift; CI can run `hostsync.py --check`.

## Steps

1. **`hosts` and `source_host` in the config (first).** Replace `host` with `hosts`, a list of one to three of `claude`, `codex`, `opencode`. `init` asks with checkmarks, then, when more than one is ticked, which of them is the source of truth for agents and skills (`source_host`; the config check requires it to be one of `hosts`). The legacy `host` (including `both`, which means all three hosts) still loads and maps to `hosts`; `doctor` warns and `init` rewrites it. One helper `sdlclib.hosts_of(cfg)` is the only place that reads the key.
2. **Inventory (done).** `roster.discover` now also scans `.codex/agents/*.toml` and `.agents/skills`, and each entry carries `readers`, `generated`, `source_hash` and `hosts_visible`; `roster.invisible_hosts(roster, hosts)` lists what a configured host cannot see. Tests: `tests/test_hostvisibility.py`. The `adopt`/`doctor`/`init` wiring is step 4. Original scope: extend `roster.py` with per-host visibility and the generated-file marker; share it between `adopt`, `doctor` and `init`.
3. **Translators and `hostsync.py` (done; `scripts/hostsync.py`, `tests/test_hostsync.py`).** Any host can be the source. Defaults taken: `Bash` without `Write`/`Edit` becomes `workspace-write` in Codex and is reported; models map only through `models_<host>` keys, otherwise the model is left out and reported; skills are copied, `--symlink` links them. Original scope: Agents and skills as above, with `--check`, `--dry-run` and tests for each field mapping.
4. **`adopt` and `doctor` (done; `hostsync.cross_host` and `doctor_findings`, `adopt.py --sync-hosts [--apply]`, `tests/test_hostsync_cli.py`).** Original scope: The cross-host proposal, `--sync-hosts`, and the doctor checks above.
5. **Delegation fallback (done; `roster.resolve(ref, roster, host)` prefers a copy the host reads, `roster.fallback_invocation`, `FallbackTests`; the run, implement and review skills use `invoke.fallback`).** Original scope: When no native copy exists, the run skills spawn a generic subagent with the source agent's body as the prompt, and say so in the run log.
6. **Verify and document (done; fixture `tests/fixtures/multihost`, `tests/test_multihost_smoke.py`, README, changelog, notes in plans 001 and 002).** Original scope: A fixture project with a Claude agent and skill; a smoke test per host; README and changelog; a note in the Codex and opencode plans that discovery of project agents is closed by this plan.

## Open decisions

- **Default for `source_host`.** None today: the user must choose. Whether `init` may preselect the host whose folder already holds agents (detected) is open.
- **Generated files in git.** Committed (recommended) or git-ignored and regenerated by `doctor --fix`.
- **Lossy tool mapping.** Whether `Bash` in a Claude agent becomes `workspace-write` in Codex, or the sync refuses and warns.
- **Skills: copy or symlink.** Copies are portable; symlinks do not drift. Default copy, symlink on request.
- **Legacy `host`.** How long it keeps loading before it becomes an error.
- **Verify formats on live installs.** Done: the tables above were checked against live Codex and opencode installs and confirmed.
