# sdlc

A lightweight plugin for Claude Code, Codex and opencode that runs a gated, resumable SDLC flow, from requirement to done report. No services and no dependencies (bash and the Python standard library): install it once, and each project keeps only a small `.sdlc/config.yaml`, a few templates and a short managed block in its instruction file (`CLAUDE.md` or `AGENTS.md`). Every irreversible or outward-facing action (commit, push, deploy, PR, ticket creation) goes through an explicit gate.

**Status: beta (initial version), work in progress.** Fixes and new features land often: update every few days, then run `/sdlc:doctor`, which tells you whether the changelog asks you to redo a config section ([`CHANGELOG.md`](CHANGELOG.md)). Not verified yet: the Codex and opencode guard hooks in a live session, and resuming a Claude run in Codex. Codex was tested on codex-cli 0.173.0.

- [Install](#install) · [Update](#update) · [Commands by host](#commands-by-host) · [Quick start](#quick-start) · [Steps and skills](#steps-and-skills) · [More](#more)

## Install

### Claude Code

```
claude plugin marketplace add songofthewings/anniekohut-tools --scope user
claude plugin install sdlc@anniekohut-tools --scope user
```

Or from a marketplace added elsewhere: `/plugin install sdlc --marketplace songofthewings/anniekohut-tools`. To try a local checkout without installing: `claude --plugin-dir <path_to_base_dir>/plugins/sdlc`.

### Codex

```
codex plugin marketplace add songofthewings/anniekohut-tools
codex plugin add sdlc@anniekohut-tools
```

From a local checkout, run `codex plugin marketplace add .` from the repository root instead of the first line. Check with `codex plugin list --marketplace anniekohut-tools --json`, then open a fresh Codex session in your project. Choose `codex` in `hosts` when `$sdlc:init` asks (instructions go to `AGENTS.md`).

### OpenCode

**opencode 2.\***

```
opencode plugin add 'github:songofthewings/anniekohut-tools#main::path:plugins/sdlc'
```

From a local checkout, add `"./plugins/sdlc"` to `plugins` in `opencode.json`.

**opencode 1.19.\*** (the old `opencode-ai` npm line) has no `opencode plugin add`. Clone the repository once and point the `plugin` key (singular) at the entrypoint, in the project's `opencode.json` or in `~/.config/opencode/opencode.json` for all projects:

```bash
git clone https://github.com/songofthewings/anniekohut-tools.git ~/anniekohut-tools
```

```json
{ "plugin": ["file:///home/you/anniekohut-tools/plugins/sdlc/.opencode-plugin/index.ts"] }
```

Replace `/home/you` with your home directory (the path must be absolute); for a checkout inside the project, `"./plugins/sdlc/.opencode-plugin/index.ts"` works too. The 2.x `plugins` key is ignored by 1.19. Choose `opencode` in `hosts` when `/sdlc-init` asks (instructions go to `AGENTS.md`).

`SDLC_GUARD=off` switches the guard hooks off for a session on any host.

## Update

Plugins from a third-party marketplace do not update on their own unless you turn auto-update on (Claude Code only). Users only get a new version when the plugin's `version` in `plugin.json` changes.

| Host | Update | Then |
|---|---|---|
| Claude Code | `claude plugin marketplace update`, then `claude plugin update sdlc@anniekohut-tools` (or `/plugin`, Installed or Marketplaces tab) | `/reload-plugins` or restart, then `/sdlc:doctor` |
| Codex | `codex plugin marketplace upgrade anniekohut-tools` (from a local checkout: `git pull` first) | Start a fresh Codex session, then `$sdlc:doctor` |
| opencode 2.x | `opencode plugin update` (`opencode plugin check` reports new versions; a `#main` target updates itself) | Restart opencode, then `/sdlc-doctor` |
| opencode 1.19 | `git -C ~/anniekohut-tools pull` in the checkout the `plugin` key points to | Restart opencode, then `/sdlc-doctor` |

To update automatically on Claude Code: `/plugin`, Marketplaces tab, select `anniekohut-tools`, choose **Turn on auto-update**. For a marketplace added straight from GitHub, also use Check for updates or turn on Sync automatically in the plugin settings. A background update never interrupts a running session: when it has downloaded, Claude asks you to run `/reload-plugins`, otherwise it loads at the next start.

**A run in progress:** updating is fine at any time, but do not reload or restart (and do not accept the reload prompt) in the session where a run is going on. Finish the run, or stop it at a gate, then reload or restart. A newer version converts the state of older runs when it opens them, and an older plugin cannot read them afterwards.

## Commands by host

The same commands, written the way each host expects. `/sdlc:help` prints the names of the host you run in.

| | Claude Code | Codex | opencode |
|---|---|---|---|
| Run the flow | `/sdlc:run ABC-123` | `$sdlc:run ABC-123` | `/sdlc-run ABC-123` (`/sdlc:run` is found too) |
| One step | `/sdlc:verify` | `$sdlc:verify` | `/sdlc-verify` |
| How they are called | slash commands | skills, picked from the picker or mentioned with `$` | slash commands, one per skill (`/sdlc-run`, `/sdlc-init`, `/sdlc-analyze`, ...) |
| Arguments | `--resume`, `--from`, `--to`, `--skip` | the same | the same |
| Instruction file | `CLAUDE.md` | `AGENTS.md` | `AGENTS.md` |
| Guard hooks | verified | not verified yet | not verified yet |

The examples below use Claude Code names.

## Quick start

In the project you want to work on:

```
cd my-project
claude
```

Then, inside Claude Code:

```
/sdlc:init                      # once per project; writes .sdlc/config.yaml (offers /sdlc:doctor --deep at the end)
/sdlc:doctor                    # checks the config and the tools it needs
/sdlc:run ABC-123               # a ticket key, or free text:
/sdlc:run "add retry to the importer"
```

The flow stops at gates (plan approval, review triage, commit, deploy, pull request) and waits for your decision. Nothing is committed, pushed, deployed or opened without one.

**Run one step only.** Use the step's own command, or `--from` and `--to` with the same alias:

```
/sdlc:verify                                         # build, test and lint the current working tree
/sdlc:run "add retry to the importer" --from verify --to verify
```

Run a range of steps, or drop skippable ones (aliases are listed under [Steps and skills](#steps-and-skills); a number also works but is a position that shifts when steps change):

```
/sdlc:run "add retry to the importer" --from verify --to commit
/sdlc:run ABC-123 --to plan                          # stop at the plan gate
/sdlc:run "add retry" --skip research,challenge
```

Resume an interrupted run:

```
/sdlc:status                    # where is it?
/sdlc:run --resume              # continue at the same gate
```

Already have a long `CLAUDE.md` and your own agents? Start with `/sdlc:adopt`.

## Steps and skills

`/sdlc:run` runs these steps in order. Each is also a skill you can call alone. Gates (G1 to G6) are where the flow stops for your decision.

| Step (alias) | Skill | What it does |
|---|---|---|
| analyze | `/sdlc:analyze` | Turns the ticket or request into `requirements.md`: problem, numbered requirements, out of scope, open questions, acceptance criteria. |
| challenge | `/sdlc:challenge` | Finds what the acceptance criteria leave undecided and asks you to decide each point, never assuming. Skippable. |
| research | `/sdlc:research` | Gathers project docs, Confluence pages, the Jira epic and linked tickets, and the relevant code into `research.md`. Read-only. Skippable. |
| assess | `/sdlc:assess` | Scores complexity and assigns size S, M, L or XL, which decides how implementation is delegated. |
| plan | `/sdlc:plan` | Offers 2 to 5 implementation options, then writes `plan.md` for the one you choose. **Gate G1**: approve, adjust or stop. |
| (branch) | `/sdlc:branch` | Creates or picks the branch before any code changes. |
| implement | `/sdlc:implement` | Implements the plan and writes unit tests: S in the session, M with subagents, L as parallel slices in worktrees; XL is not implemented, split it. |
| verify | `/sdlc:verify` | Runs the configured build, tests and lint; fixes and retries up to 3 times, never weakening tests. |
| review | `/sdlc:review` | Reviews the diff with parallel lenses (correctness, security, style, tests) and an adversarial check of each finding. **Gate G2**; `--triage` walks the findings. |
| commit | `/sdlc:commit` | Prepares the exact files and message from your template. **Gate G3**; never stages unrelated changes, never pushes. |
| deploy-decision, deploy | `/sdlc:deploy` | Prepares the deploy decision (**G4**), then triggers and watches the workflow. Skipped when there is no provider. |
| pr | `/sdlc:pr` | Drafts the pull request and opens or updates it. **Gate G5**. |
| autotest-guide | `/sdlc:autotest-guide` | Writes a guide for the person who writes the automated tests; the framework never writes them. **Gate G6**. |
| report | `/sdlc:report` | Writes `report.md`: steps, gates, branch, commits, PR link, and the open items left for a person. |

Other commands:

| Command | What it does |
|---|---|
| `/sdlc:run <ticket\|text>` | Drives the whole flow above; `--resume` continues an interrupted run. |
| `/sdlc:init` | Interview wizard: detects languages, build tool, ticket prefixes and commit style, writes `.sdlc/config.yaml` after showing a diff. `--section` redoes one part. |
| `/sdlc:doctor` | Checks the tools the flow needs and validates the config; audits how the project uses Claude. `--deep` adds the full analysis. |
| `/sdlc:adopt` | For a project with a long `CLAUDE.md` and its own agents: proposes what moves into the config, which agents overlap, and a slimmer instruction file. Writes only `.sdlc/adopt/` until you approve; never deletes. `--sync-hosts` copies your agents to the other hosts. |
| `/sdlc:status` | Shows where each run stands and the next action. |
| `/sdlc:help` | Short list; `--verbose` for everything, `/sdlc:help review` for one command, `--update` and other flags for one section. |

## More

- **Core agents:** `requirements-analyst`, `researcher`, `implementer`, `test-writer`, `doc-writer` (documentation tasks, inside `docs.write`), `reviewer`, `review-verifier`, `autotest-analyst`.
- **Your own agents and skills:** found in `.claude/`, `~/.claude/`, `.opencode/`, `.codex/` and installed plugins at the start of every run; attached to files with path triggers (`extensions.triggers`) and to steps with hooks (`extensions.step_hooks`: an agent, a skill or `run:<command>`). A matching trigger beats a core agent.
- **Several hosts:** with more than one host in `hosts`, set `source_host` (the host whose agents you maintain by hand). `/sdlc:adopt --sync-hosts` shows what the other hosts cannot see and, after you approve, writes native copies marked `generated-by: sdlc-sync` (commit them). Hand-written files are never overwritten. `/sdlc:doctor` warns about invisible, stale and hand-edited copies; CI can run `python3 -I plugins/sdlc/scripts/hostsync.py --check`. Until a copy exists, the run falls back to a generic subagent and says so in the run log. Design: `docs/sdlc/plans/003-multi-host-agents.md`.
- **Guard hooks:** on by default after init and active only during a run. The gate guard blocks `git commit`, `git push`, `gh pr create` and `gh workflow run` until the matching gate is recorded; the docs write guard blocks documentation files outside `docs.write` and Confluence writes outside the configured subtree. See `docs/guidelines/gates.md`.

### Known limits

- The guard hooks are protection against accidents, not a security boundary: they read the text of a call, do not follow scripts or aliases, and act only during an active run.
- Codex and opencode: the guard hooks are not verified in a live session (whether a hook error blocks the call cleanly in every version is still being checked).
- Discovery of installed plugins depends on the plugin registry layout and has not been checked against every Claude Code version.
- `/sdlc:adopt` sorts instruction-file sections by keywords. Treat its proposal as a starting point and read the table before approving anything.

## Author

Anna Kohut · [anniekohut.com](https://anniekohut.com) · [GitHub](https://github.com/songofthewings)

## License

MIT, see [LICENSE](../../LICENSE).
