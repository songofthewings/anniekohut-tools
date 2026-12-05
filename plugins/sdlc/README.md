# sdlc

A gated, resumable SDLC flow for Claude Code, from requirement to done report, configured per project through a small `.sdlc/config.yaml`.

Install the plugin once; each project keeps only its config, templates and a short managed block in `CLAUDE.md`. Every irreversible or outward-facing action (commit, push, deploy, PR, ticket creation) goes through an explicit gate.

**Status: beta (initial version).** Works in Claude Code, Codex and opencode: set `hosts` in the config to any of them (see [Install](#install) for each). Codex was tested on codex-cli 0.173.0 (skills with arguments, scripts found from another repository, a run to gate G1, resume from a fresh session, the commit, push, deploy and PR paths); the Codex guard hooks and resuming a Claude run in Codex are not verified yet, and the opencode guards are not verified in a live session either. The project's own agents and skills are found for every configured host, and `/sdlc:adopt --sync-hosts` generates the missing native copies. `/sdlc:help` prints the command names of the host you run in (`/sdlc:run`, `$sdlc:run`, `/sdlc-run`).

**Work in progress: update often.** Fixes and new features land frequently. About once every few days, update the plugin and reload it (see [Update](#update)), then run `/sdlc:doctor` to see whether the changelog asks you to redo a config section. See `CHANGELOG.md` for what changed.

## Install

```
claude plugin marketplace add songofthewings/anniekohut-tools --scope user
claude plugin install sdlc@anniekohut-tools --scope user
```

Or, from a marketplace added elsewhere: `/plugin install sdlc --marketplace songofthewings/anniekohut-tools`.

### Codex

```
codex plugin marketplace add songofthewings/anniekohut-tools
codex plugin add sdlc@anniekohut-tools
```

From a local checkout, run these from the root of the repository instead of the first line: `codex plugin marketplace add .`. Check the install with `codex plugin list --marketplace anniekohut-tools --json`, then open a fresh Codex session in your project. `codex plugin marketplace upgrade anniekohut-tools` refreshes a GitHub marketplace snapshot.

In Codex pick a skill from the picker or mention it with `$`: `$sdlc:help` replaces `/sdlc:help`, and `$sdlc:run ABC-123 --to plan` takes the same arguments as the Claude command. Choose `codex` in `hosts` when `$sdlc:init` asks (instructions go to `AGENTS.md`). Tested on codex-cli 0.173.0: a run to gate G1, resume from a fresh session, and the commit, push, deploy and PR paths; the guard hooks are not verified yet (see Status above). `SDLC_GUARD=off` switches the guards off.

### opencode

**opencode 2.\***

```
opencode plugin add 'github:songofthewings/anniekohut-tools#main::path:plugins/sdlc'
```

From a local checkout, add `"./plugins/sdlc"` to `plugins` in `opencode.json`. `opencode plugin update` updates it (a branch target such as `#main` updates itself).

**opencode 1.19.\*** (the old `opencode-ai` npm line): there is no `opencode plugin add`. Clone the repository once and point the `plugin` key (singular) at the entrypoint — in the project's `opencode.json`, or `~/.config/opencode/opencode.json` for all projects:

```bash
git clone https://github.com/songofthewings/anniekohut-tools.git ~/anniekohut-tools
```

```json
{ "plugin": ["file:///home/you/anniekohut-tools/plugins/sdlc/.opencode-plugin/index.ts"] }
```

Replace `/home/you` with your home directory (the path must be absolute). For a checkout inside the project, `"./plugins/sdlc/.opencode-plugin/index.ts"` works too. Update by pulling (`git -C ~/anniekohut-tools pull`) and restarting opencode. The 2.x `plugins` key is ignored by 1.19.

The commands are `/sdlc-run`, `/sdlc-init`, `/sdlc-status`, `/sdlc-help`, `/sdlc-doctor` and `/sdlc-adopt`; instructions go to `AGENTS.md` (`opencode` in `hosts` in the config). The gate and docs-write guards have not yet been verified in a live opencode session (either version); `SDLC_GUARD=off` switches them off.

## Update

Plugins from a third-party marketplace such as this one do not update on their own unless you turn auto-update on (Claude Code only). Users only get a new version when the plugin's `version` in `plugin.json` changes.

| Host | Update | Then |
|---|---|---|
| Claude Code | `claude plugin marketplace update`, then `claude plugin update sdlc@anniekohut-tools` (or `/plugin`, Installed or Marketplaces tab) | `/reload-plugins` or restart, then `/sdlc:doctor` |
| Codex | `codex plugin marketplace upgrade anniekohut-tools` (from a local checkout: `git pull` first) | Start a fresh Codex session, then `$sdlc:doctor` |
| opencode 2.x | `opencode plugin update` (`opencode plugin check` reports new versions; a `#main` target updates itself) | Restart opencode, then `/sdlc-doctor` |
| opencode 1.19 | `git -C ~/anniekohut-tools pull` in the checkout the `plugin` key points to | Restart opencode, then `/sdlc-doctor` |

The changelog says whether a config section must be redone after the update.

To update automatically on Claude Code: `/plugin`, Marketplaces tab, select `anniekohut-tools`, choose **Turn on auto-update**. For a marketplace added straight from GitHub, also use Check for updates or turn on Sync automatically in the plugin settings. A background update never interrupts a running session: when it has downloaded, Claude asks you to run `/reload-plugins`, otherwise it loads at the next start.

**A run in progress:** updating is fine at any time, but do not reload or restart (and do not accept the reload prompt) in the session where a run is going on. Finish the run, or stop it at a gate, then reload or restart. A newer version converts the state of older runs when it opens them, and an older plugin cannot read them afterwards.

## Quick start

```
/sdlc:init                      # once per project (at the end it offers /sdlc:doctor --deep)
/sdlc:doctor                    # checks config and tools (add --deep for the Claude-usage analysis)
/sdlc:run ABC-123               # or: /sdlc:run "add retry to the importer"
/sdlc:run --resume              # continue an interrupted run
/sdlc:adopt                     # already have a long CLAUDE.md and your own agents? start here
/sdlc:help                      # short list (/sdlc:help --verbose for everything, /sdlc:help review for one command, /sdlc:help --update for one section)
```

## Available now

- Core agents: `requirements-analyst`, `researcher`, `implementer`, `test-writer`, `doc-writer` (documentation tasks, inside `docs.write`), `reviewer`, `review-verifier`, `autotest-analyst`.
- `/sdlc:init`: interview wizard that detects languages, build tool, ticket prefixes and commit style, then writes `.sdlc/config.yaml` after showing a diff. Sections: identity, tracker, docs, build, deploy, conventions, review, autotests, extensions, autonomy; `--section` redoes one.
- Your own agents and skills: found in `.claude/`, `~/.claude/` and installed plugins at the start of every run, attached to files with path triggers (`extensions.triggers`) and to steps with hooks (`extensions.step_hooks`, an agent, a skill or `run:<command>`). A matching trigger always beats a core agent.
- Guard hooks, on by default after init and active only during a run: the gate guard blocks `git commit`, `git push`, `gh pr create` and `gh workflow run` until the matching gate is recorded; the docs write guard blocks documentation files outside `docs.write` and Confluence writes outside the configured subtree. `SDLC_GUARD=off` switches them off for a session. See `docs/guidelines/gates.md`.
- `/sdlc:adopt`: for a project with a long `CLAUDE.md` and its own agents. Proposes what moves into the config, which agents overlap the core ones and which specialists to attach, and a slimmer `CLAUDE.md`. Writes only `.sdlc/adopt/` until you approve each change, and never deletes anything.
- `/sdlc:run <ticket|text>`: drives the whole flow: requirements, requirements challenge (asks you to decide what the acceptance criteria leave open, never assumes), research, complexity, plan (gate G1), implementation by size, build and test with up to 3 automatic fix attempts, code review with an adversarial pass (G2), commit (G3), deploy (G4), pull request (G5), autotest guide (G6) and a done report. `--resume` continues an interrupted run. Commit, deploy and PR only happen after their gate.
- `/sdlc:status`, and each step alone: `/sdlc:analyze`, `/sdlc:challenge`, `/sdlc:research`, `/sdlc:assess`, `/sdlc:plan`, `/sdlc:implement`, `/sdlc:verify`, `/sdlc:review`, `/sdlc:commit`, `/sdlc:deploy`, `/sdlc:pr`, `/sdlc:autotest-guide`, `/sdlc:report`. `/sdlc:help` lists everything with examples.
- `/sdlc:doctor`: (`--deep` for the full Claude-usage analysis; `/sdlc:init` offers it at the end and waits for your answer) checks the tools the configured flow needs (python3, git, gh with login and write access, build, test and lint programs, language runtimes, review tools, the Atlassian connector for Jira and Confluence) and validates the config against `schema/config.schema.json`. It also audits how the project uses Claude: a quick check on every run (CLAUDE.md exists and is not over 200 lines, no duplicate agent or skill names), and with `/sdlc:doctor --deep` the full analysis: project complexity, CLAUDE.md and agents compared with the code (missing paths and commands, changes since they were last updated), duplicate and overlapping agents with a recommended action, which areas (frontend, database, infra, security, API) have no agent, proposals for new agents and skills, and whether the Confluence pages are still current.

## Known limits

- The guard hooks are protection against accidents, not a security boundary: they read the text of a call and do not follow scripts or aliases, and they act only during an active run. Details in `docs/guidelines/gates.md`.
- Custom agents and skills are found by looking in `.claude/`, `~/.claude/` and installed plugins; discovery of installed plugins depends on the plugin registry layout and has not been checked against every Claude Code version.
- `/sdlc:adopt` sorts `CLAUDE.md` sections by keywords. Treat its proposal as a starting point and read the table before approving anything.
- Codex (`codex` in `hosts`) works partially: the project's own agents are discovered (`.codex/agents`, `.agents/skills`) and synced from `source_host` (see below); the guard hooks are Claude Code only for Codex.
- For opencode the guards run through the plugin's tool hooks; whether a thrown hook error blocks the call cleanly in every opencode version is still being verified.

Scripts use bash and the Python standard library only.

Plan: `docs/sdlc/plans/000-framework-implementation-plan.md` in the marketplace repo. Test locally with `claude --plugin-dir <path_to_base_dir>/plugins/sdlc`.

Author: Anna Kohut, [anniekohut.com](https://anniekohut.com). MIT licence.

## Several hosts: your own agents and skills

With more than one host in `hosts`, set `source_host` (the host whose `.claude/agents`, `.opencode/agents` or `.codex/agents` you maintain by hand). `/sdlc:adopt --sync-hosts` shows which agents and skills the other hosts cannot see and, after you approve, writes native copies marked `generated-by: sdlc-sync` (commit them). Hand-written files are never overwritten. `/sdlc:doctor` warns about invisible, stale and hand-edited copies; CI can run `python3 -I plugins/sdlc/scripts/hostsync.py --check`. Until a copy exists, the run falls back to a generic subagent that gets the source agent's body as its instructions, and says so in the run log. Design: `docs/sdlc/plans/003-multi-host-agents.md`.
