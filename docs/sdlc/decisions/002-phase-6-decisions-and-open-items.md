# ADR 002: Phase 6 decisions and open items

Status: accepted for 0.1.0; open items below are not yet confirmed.

## Decisions

| Topic | Decision | Why |
|---|---|---|
| Guard default | `gates.guard` and `gates.docs_guard` are written as `true` by new inits; a config without the keys means off. | Protection is the point of the hooks, but existing projects must not change behaviour on update. |
| Active run | A run folder that is not done or stopped and was updated in the last 24 hours (constant `ACTIVE_HOURS` in `guard.py`). | A forgotten open run must not block `git commit` for ever. Cost: a long-idle run is unguarded when resumed. |
| Docs guard scope | Applies to `.md`, `.mdx`, `.rst`, `.adoc` only, outside `docs.write`; exempt: run folders, `.sdlc/`, `.claude/`, `.github/`, `CLAUDE.md`, `AGENTS.md`. | Plan §10 says "writes outside `docs.write`"; blocking code writes would break every run. |
| Commit rule | The guard allows `git commit` only when G3 is `commit-for-me`. | `user-commits` means the user commits, not Claude. |
| Language of hooks | Python (`guard.py`), not the `gate-guard.sh` / `docs-write-guard.sh` named in plan §12. | Testable with the standard library; the plan's "bash and stdlib only" rule still holds. |
| Reference syntax | `<scope>:<name>` for agents and skills; `run:<command>` for step hooks only; an agent wins over a skill of the same reference. | One grammar for triggers, hooks and `extra_reviewers`; matches `subagent_type` naming from ADR 001. |
| Confluence guard | Page IDs checked against `parent_page_id` plus `state.json` `confluence_pages`. | A hook cannot query ancestry. |
| Init answers | Answers for deploy, review, autotests, extensions, gates and models replace the whole block. | Detected defaults must not leak into what the user answered. |
| Adopt | Writes only `.sdlc/adopt/`; replacing `CLAUDE.md` is a separate, explicit approval; never deletes. | Plan §5. |

## Still unconfirmed

1. **Plugin registry layout.** `roster.discover` reads `~/.claude/plugins/installed_plugins.json` (any `installPath` / `path` value) and falls back to `~/.claude/plugins/cache/**/.claude-plugin/plugin.json`. The format was not verified against a real install; tests use a made-up file. Check with `roster.py discover` on a machine with plugins installed.
2. **Live session test.** Nothing in Phase 6 has run inside Claude Code: the hook wiring in `hooks/hooks.json` (matchers, `${CLAUDE_PLUGIN_ROOT}`, exit code 2 blocking), the Agent calls with `subagent_type` from `roster.py`, and the `AskUserQuestion` flows of init sections 7-10 and `/sdlc:adopt`. `claude plugin validate` passes. Exit criterion "custom agent attached via trigger and exercised end to end" is met at script level only (`test_phase6.py`, `EndToEndTests`).
3. **Confluence tool names.** The docs guard recognises writes by tool name pattern and by `name` inside `executeWrite` / `executeDestructive`. Real parameter names (`pageId`, `parentId`, `spaceKey`) were assumed from the connector's naming.
4. **`doc-writer` agent** from plan §3 and §12 does not exist yet (7 of the 8 core agents).
5. **Adopt heuristics** (keyword areas, core-agent aliases, the 5-shared-words overlap threshold) have been tried on one small fixture only.
