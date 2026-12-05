---
name: help
description: Short reference of the SDLC commands (start here, one line per command, how to get more). With --verbose the full reference (flow, gates, running some steps, updating, configuration, extensions, recipes, files); with a section flag such as --flow or --update just that section; with a command name the details of that command. Use when the user asks what the framework can do, how to run one step, how to resume, skip, stop or update, or types /sdlc:help. Read-only.
argument-hint: "[command] [--verbose|--commands|--flow|--gates|--steps|--update|--config|--extend|--recipes|--files]"
allowed-tools: Read
---

# /sdlc:help

Read-only. Print part of the reference below, chosen by `$ARGUMENTS`. Keep the examples as written; do not invent options that are not listed here. If the user asks about something not covered, say so and point to the skill's own `SKILL.md`.

| `$ARGUMENTS` | Print |
|---|---|
| none | The short output: `## Start here`, `## Commands` (the compact table) and `## Help`. Nothing else. Use this host's command names. |
| `--verbose` | The full reference: every section below in file order, with `## Commands in full` in place of `## Commands`, and without `## Help`. |
| `--commands` | `## Commands in full`, then `## Command names by host` |
| `--flow` (or `flow`) | `## Flow` |
| `--gates` (or `gates`) | `## Gates` |
| `--steps` | `## Running only some steps` |
| `--update` | `## Updating the plugin` |
| `--config` | `## Changing the configuration later` |
| `--extend` | `## Your own agents, step hooks and guards` |
| `--recipes` | `## Common recipes` |
| `--files` (or `files`) | `## Files` |
| a command name such as `review` | The row of that command from `## Commands in full`, with its example |

Print the chosen text as it is written here (tables stay tables), with the command names, update steps and instruction file of the host this session runs under, as `## Command names by host` says. After a section or a command, add one line: "More: `/sdlc:help`, `/sdlc:help --verbose`."

## Start here

| I want to | Run |
|---|---|
| Set up a project once | `/sdlc:init` |
| Check my setup | `/sdlc:doctor` |
| Move an existing CLAUDE.md and agents setup over | `/sdlc:adopt` |
| Change the setup after the project or the plugin changed | `/sdlc:init --section <name>` |
| Do a whole piece of work, ticket to done report | `/sdlc:run ABC-123` |
| See where a run stands | `/sdlc:status` |
| Continue an interrupted run | `/sdlc:run --resume` |
| Read the full reference | `/sdlc:help --verbose` |
| Update the plugin | Claude: `claude plugin update sdlc@anniekohut-tools`, then `/reload-plugins`. Codex: `codex plugin marketplace upgrade anniekohut-tools`, then a fresh session. opencode: `opencode plugin update`, then restart (see "Updating the plugin") |

## Commands

| Command | What it does |
|---|---|
| `/sdlc:init` | Set up a project once: interview, writes `.sdlc/config.yaml` |
| `/sdlc:doctor` | Check tools and config; `--deep` audits how the project uses Claude |
| `/sdlc:adopt` | Move a long CLAUDE.md and your own agents onto the framework |
| `/sdlc:run` | The whole flow, ticket or text to done report; `--resume` continues |
| `/sdlc:status` | Where a run stands and what comes next |
| `/sdlc:analyze` | Step: requirements from the ticket or request |
| `/sdlc:challenge` | Step: you decide what the requirements leave open |
| `/sdlc:research` | Step: docs, tickets and code into `research.md` |
| `/sdlc:assess` | Step: size S, M, L or XL |
| `/sdlc:plan` | Step: pick an implementation option, write `plan.md` (gate G1) |
| `/sdlc:branch` | Step: new branch or stay, before any code changes |
| `/sdlc:implement` | Step: code and unit tests, delegated by size |
| `/sdlc:verify` | Step: build, test, lint with up to 3 fix attempts |
| `/sdlc:review` | Step: four review lenses and a check of each finding (gate G2) |
| `/sdlc:commit` | Step: exact files and message (gate G3); never pushes |
| `/sdlc:deploy` | Steps: deploy decision (G4), then trigger and watch |
| `/sdlc:pr` | Step: draft and open the pull request (gate G5) |
| `/sdlc:autotest-guide` | Step: guide for the autotest developer (gate G6) |
| `/sdlc:report` | Step: `report.md` with open items |
| `/sdlc:help` | This list; `--verbose` for everything |

Step commands take a run folder; `/sdlc:run` calls them for you.

## Help

- `/sdlc:help <command>`: details and an example of one command, for example `/sdlc:help review`.
- `/sdlc:help --verbose`: the full reference.
- One section only: `--commands` (every command with options and examples), `--flow` (the 15 steps), `--gates`, `--steps` (run only some steps), `--update` (update the plugin), `--config` (change the configuration later), `--extend` (your own agents, hooks and guards), `--recipes`, `--files`.
- Each skill's own `SKILL.md` has the details of its step.

## Commands in full

| Command | What it does | Options | Example |
|---|---|---|---|
| `/sdlc:init` | Interview that detects the project and writes `.sdlc/config.yaml`, templates and a CLAUDE.md block. Tracker, docs (and whether plans go to git), build, deploy, conventions, review, autotests, extensions (your own agents, triggers, step hooks), autonomy (gate mode, guard hooks). At the end it offers `/sdlc:doctor --deep` and waits for your answer. | `--section identity\|tracker\|docs\|build\|deploy\|conventions\|review\|autotests\|extensions\|autonomy` redoes one part; `--force` starts over | `/sdlc:init --section deploy` |
| `/sdlc:doctor` | Checks the config and the tools it needs: python3, git, gh (login and write access), build, test and lint programs, language runtimes, review tools, the Atlassian connector for Jira and Confluence. Also checks CLAUDE.md and agent/skill duplicates; `--deep` adds complexity, drift against the code, coverage, proposals and a Confluence freshness check. | `--deep` | `/sdlc:doctor --deep` |
| `/sdlc:adopt` | For a project with a long CLAUDE.md and its own agents. Proposes what moves into the config, what the framework already covers, which agents overlap the core ones and which specialists to attach by trigger, and a slimmer CLAUDE.md. Writes only a proposal under `.sdlc/adopt/` until you approve; never deletes. | `--include-user` also reads `~/.claude/agents`; `--sync-hosts` only the other-hosts part: writes generated copies of your agents and skills for the other configured hosts after you approve | `/sdlc:adopt`<br>`/sdlc:adopt --sync-hosts` |
| `/sdlc:run` | The driver. Runs every step in the flow order (see "Flow"), stops at gates, keeps state on disk. | `<ticket\|text>` the work; `--resume` continue; `--from STEP` / `--to STEP` run a range; `--skip research,deploy-decision` skip skippable steps (STEP is an alias; a number means the position in the flow); `--yolo-gates=G1,G2` auto-approve G1, G2 or G6 (never G3, G4, G5) | `/sdlc:run ABC-123`<br>`/sdlc:run "list installed python modules" --skip research`<br>`/sdlc:run "deploy feat/x" --from deploy-decision --to deploy` |
| `/sdlc:status` | Shows runs: steps done, next action or gate, size, plan revision. | `[run-folder\|ticket]` | `/sdlc:status ABC-123` |
| `/sdlc:analyze` | Step `analyze`. Requirements into `requirements.md`; asks only blocking questions. | `<run-folder>` | `/sdlc:analyze docs/plans/ABC-123-retry` |
| `/sdlc:research` | Step `research`. Docs, epic, linked tickets and code into `research.md`. | `<run-folder>` | `/sdlc:research docs/plans/ABC-123-retry` |
| `/sdlc:challenge` | Step `challenge`, right after `analyze`. Challenges the requirements: asks you to decide what the acceptance criteria leave open (for a new DB role: migration, existing role, grants, who may create it; with Jira: a ticket for the DB change review and its prefix). Never assumes. Writes `challenge.md`. | `<run-folder>` | `/sdlc:challenge docs/plans/ABC-123-retry` |
| `/sdlc:assess` | Step `assess`. Size S, M, L or XL with the reason. | `<run-folder>` | `/sdlc:assess docs/plans/ABC-123-retry` |
| `/sdlc:plan` | Step `plan`. First offers 2 to 5 implementation options (2 when the change is small) and asks you to pick one or write your own; then `plan.md` with tasks, files, agents and acceptance criteria; a replan appends a revision. Then gate G1. | `<run-folder>` | `/sdlc:plan docs/plans/ABC-123-retry` |
| `/sdlc:branch` | Step `branch`, after the plan is approved and before any code changes. Asks whether to create a new branch from the current one or stay, creates and switches to it, and records it. | `<run-folder>` | `/sdlc:branch docs/plans/ABC-123-retry` |
| `/sdlc:implement` | Step `implement`. Needs the branch (runs `branch` first if missing), then builds and writes tests, delegated by size (S inline, M agents, L worktree slices, XL refused). | `<run-folder>` | `/sdlc:implement docs/plans/ABC-123-retry` |
| `/sdlc:verify` | Step `verify`. Build, tests and lint; up to 3 fix attempts, then asks you. Alone with no run: one check of the working tree. | `[run-folder]` | `/sdlc:verify` |
| `/sdlc:review` | Step `review`. Four lenses plus an adversarial pass, `review.md`. Alone: reviews the current diff, a branch or a PR. | `[run-folder]`; `--triage` decide per finding (fix, accept, add to PR comment, ticket, dismiss); `--target diff\|branch:<name>\|pr:<n>`; `--post` post to the PR after you confirm | `/sdlc:review`<br>`/sdlc:review --target pr:12` |
| `/sdlc:commit` | Step `commit`. Lists exactly the files and message for gate G3, then commits them or records yours. Never pushes. | `<run-folder>`; `--execute` after G3 | `/sdlc:commit docs/plans/ABC-123-retry --execute` |
| `/sdlc:deploy` | Steps `deploy-decision` and `deploy`. Decision for gate G4, then trigger, watch and report the workflow. Skipped when no provider. | `<run-folder>`; `--watch` for the `deploy` step | `/sdlc:deploy docs/plans/ABC-123-retry --watch` |
| `/sdlc:pr` | Step `pr`. Drafts the pull request for gate G5, then pushes, opens it and posts the AI review comment if you chose one. If the branch already has an open PR it offers to update that PR (new commits, refreshed description) or to open a stacked PR from a new branch. Never merges. | `<run-folder>`; `--execute` after G5 | `/sdlc:pr docs/plans/ABC-123-retry --execute` |
| `/sdlc:autotest-guide` | Step `autotest-guide`. Guide for the autotest developer from the change and the existing autotests (read-only). | `<run-folder>` | `/sdlc:autotest-guide docs/plans/ABC-123-retry` |
| `/sdlc:report` | Step `report`. `report.md` with steps, gates, commits, links and open items. | `<run-folder>` | `/sdlc:report docs/plans/ABC-123-retry` |
| `/sdlc:help` | Short reference; more on request. | `[command]`; `--verbose` everything; `--commands --flow --gates --steps --update --config --extend --recipes --files` one section | `/sdlc:help --update` |

Step commands take a run folder. Normally `/sdlc:run` calls them for you; call one directly to redo or run a single step.

<!-- host-names -->
## Command names by host

The reference is written with Claude Code names. Everything printed, in any section and in every example, uses the names of the host this session runs under (you know which one that is):

| Host | A command is written | Example | Also different |
|---|---|---|---|
| Claude Code | `/sdlc:<name>` | `/sdlc:run ABC-123 --to plan` | as written |
| Codex | `$sdlc:<name>` (pick it from the skill list or mention it with `$`) | `$sdlc:run ABC-123 --to plan` | Replace every `/sdlc:` with `$sdlc:`; the arguments stay the same. Instructions live in `AGENTS.md`, not `CLAUDE.md`. Update as the Codex row of "Updating the plugin" says. Guard hooks and `SDLC_GUARD=off` work as described only where Codex runs the hooks. |
| opencode | `/sdlc-<name>` (also found as `/sdlc:<name>`) | `/sdlc-run ABC-123 --to plan` | Instructions live in `AGENTS.md`. Update as the opencode rows of "Updating the plugin" say. |

<!-- /host-names -->

## Flow

| # | Alias | Step | Command | Gate after | Skippable |
|---|---|---|---|---|---|
| 1 | `analyze` | Requirements | analyze | none | no |
| 2 | `challenge` | Requirements challenge | challenge | none | yes |
| 3 | `research` | Research | research | none | yes |
| 4 | `assess` | Complexity | assess | none | no |
| 5 | `plan` | Plan | plan | **G1** approve / adjust / stop | no |
| 6 | `branch` | Create and switch to the branch | branch | none | no |
| 7 | `implement` | Implement and unit tests | implement | none | no |
| 8 | `verify` | Build and test | verify | none (3 attempts) | no |
| 9 | `review` | Code review | review | **G2** done / loop-to-plan / stop | yes |
| 10 | `commit` | Commit | commit | **G3** commit-for-me / user-commits / stop | no |
| 11 | `deploy-decision` | Deploy decision | deploy | **G4** deploy / no / stop | yes |
| 12 | `deploy` | Deploy and watch | deploy --watch | none | only if deploy-decision is no |
| 13 | `pr` | Pull request | pr | **G5** create-pr / no / stop; when the branch already has an open PR: update-pr / new-branch-pr / stop | yes |
| 14 | `autotest-guide` | Autotest guide | autotest-guide | **G6** proceed / no / stop | yes |
| 15 | `report` | Done report | report | none | no |

Steps are named by alias. The `#` is only the current position in the flow and shifts when a step is added or split, so scripts, hooks and notes should use the alias; numbers are still accepted.

## Gates

A gate is where the run stops and you decide. `adjust` redoes the step with your note. `stop` ends the session; `/sdlc:run --resume` asks the same gate again. `loop-to-plan` appends a plan revision and reruns `plan`, `implement`, `verify` and `review` (the branch stays). Commit, deploy and PR actions refuse to run unless their gate is recorded. G3, G4 and G5 always ask, even with `--yolo-gates`.

## Running only some steps

`--from STEP` and `--to STEP` start a new run that covers the steps from one to the other (aliases, or positions as numbers). Steps outside the range are recorded as skipped ("not in range"), the gates inside the range still ask, and the run keeps its own folder and state. The text in quotes says what the run is about. Add `--skip` to drop skippable steps inside the range.

| Goal | Command | Steps that run |
|---|---|---|
| Plan only, stop at G1 | `/sdlc:run ABC-123 --to plan` | analyze to plan |
| Check and review what I have | `/sdlc:run "review my working tree" --from verify --to review` | verify, review (G2) |
| Check, review, then commit | `/sdlc:run "ship ABC-123 changes" --from verify --to commit` | verify, review (G2), commit (G3) |
| Commit, deploy and open the PR | `/sdlc:run "ship feat/ABC-123-retry" --from commit --to pr` | commit (G3), deploy decision (G4), deploy and watch, PR (G5) |
| Same, without the deploy | `/sdlc:run "ship feat/ABC-123-retry" --from commit --to pr --skip deploy-decision,deploy` | commit (G3), PR (G5) |
| Deploy, then open the PR | `/sdlc:run "deploy and PR for feat/ABC-123-retry" --from deploy-decision --to pr` | deploy decision (G4), deploy and watch, PR (G5) |
| Everything after the build, with the report | `/sdlc:run "ship ABC-123" --from review --to report --skip autotest-guide` | review, commit, deploy, PR, report (autotest guide skipped) |

What a range needs:
- **Start at `analyze` to `plan`:** nothing; it begins from the request.
- **Start at `implement`:** an approved plan (gate G1) in the same run. A new run has none, so continue an existing run with `/sdlc:run --resume` instead of using `--from implement`.
- **Start at `verify` or later:** the changes must already be in the working tree or on the branch. The run works on the current branch; deploy-only runs use it as the branch to deploy.
- **Steps that read earlier files** (the PR body from `requirements.md` and `plan.md`, the report from `state.json`) fall back to the commits and the diff when those files do not exist, so the text is thinner. Run the earlier steps if you want a full PR description.
- A step that cannot be skipped (`analyze`, `assess`, `plan`, `implement`, `verify`, `commit`, `report`) cannot go in `--skip`.

## Updating the plugin

A third-party marketplace like `anniekohut-tools` does not auto-update by default. A new version reaches you only when the plugin's `version` changes. Show the row of the host this session runs under (all rows when asked for the full reference).

<!-- update-hosts -->
| Host | Update by hand | Apply it | Automatic |
|---|---|---|---|
| Claude Code | `claude plugin marketplace update` (refresh the catalog), then `claude plugin update sdlc@anniekohut-tools`; or `/plugin`, Installed or Marketplaces tab | `/reload-plugins` (or restart Claude Code), then `/sdlc:doctor` | `/plugin`, Marketplaces tab, select the marketplace, **Turn on auto-update**. A marketplace added straight from GitHub also needs Check for updates, or Sync automatically in the plugin settings |
| Codex | `codex plugin marketplace upgrade anniekohut-tools` (from a local checkout: `git pull`, then the same command) | Start a fresh Codex session, then `$sdlc:doctor` | None; run the command again |
| opencode 2.x | `opencode plugin update` (a `#main` target updates itself; `opencode plugin check` reports new versions) | Restart opencode, then `/sdlc-doctor` | None for a pinned version |
| opencode 1.19 | `git -C ~/anniekohut-tools pull` (the checkout the `plugin` key points to) | Restart opencode, then `/sdlc-doctor` | None; pull again |
<!-- /update-hosts -->

On Claude Code a background update never interrupts a running session. When it has downloaded, Claude asks you to run `/reload-plugins`; otherwise it loads at the next start.

**A run in progress:** updating is fine at any time, but do not reload or restart in the session where a run is going on, and do not accept the reload prompt there. Reloading swaps the skills and scripts under the run, and a newer version converts the state of older runs (`state_version`), which an older plugin can no longer read. Finish the run, or stop it at a gate, then reload or restart. After the reload see "After a plugin update" below.

## Changing the configuration later

`/sdlc:init` is not only for the first run. Run it again when the project changed, or when a plugin update added settings. With `--section` it asks only that part's questions, shows a diff, and leaves every other key in `.sdlc/config.yaml` as it was. Without `--section` on an existing config it asks whether to redo one section (preferred), start over with `--force` (rewrites the whole config after showing the diff), or cancel.

| What changed | Run | It asks about |
|---|---|---|
| Project name, languages, or the hosts (`hosts`: any of `claude`, `codex`, `opencode`) | `/sdlc:init --section identity` | identity |
| New tracker, new ticket prefix, Jira site, branch naming | `/sdlc:init --section tracker` | tracker, prefixes, branch pattern |
| Docs locations, Confluence, whether the plans folder goes to git or `.gitignore` | `/sdlc:init --section docs` | docs |
| Switched build tool, new test or lint command, Maven or Python path moved | `/sdlc:init --section build` | build and test commands, tool paths |
| Added or changed a deploy workflow, environments, auto-test jobs | `/sdlc:init --section deploy` | deploy |
| Commit message style, base branch, PR template | `/sdlc:init --section conventions` | conventions |
| Style guides, linters, extra reviewers, the adversarial pass | `/sdlc:init --section review` | review |
| Where the autotests live | `/sdlc:init --section autotests` | autotests |
| New custom agent or skill, path triggers, step hooks | `/sdlc:init --section extensions` | roster mode, triggers, step hooks |
| Gate mode, guard hooks, models | `/sdlc:init --section autonomy` | gate mode, gate guard, docs write guard, models |
| Start over | `/sdlc:init --force` | everything, with a diff first |

After a plugin update (and `/reload-plugins`, a fresh Codex session or an opencode restart):
1. `/sdlc:doctor` shows what the new version expects: unknown or missing settings, an older config schema, tools that are now needed.
2. Run `/sdlc:init --section <name>` for each part the update added questions to (the changelog in `plugins/sdlc/CHANGELOG.md` says which). A setting you never answered falls back to its default until you do, for example the plans folder is tracked in git unless `docs.local.plans_in_git` says otherwise.
3. Run `/sdlc:doctor` again.

You can also edit `.sdlc/config.yaml` by hand and run `/sdlc:doctor` to validate it. Machine-specific values (a local Maven path) go in `.sdlc/config.local.yaml`, which is git-ignored; `/sdlc:init --section build` writes them there.

## Your own agents, step hooks and guards

- **Custom agents and skills** in `.claude/agents`, `.claude/skills`, `~/.claude` and installed plugins are found at the start of every run (`extensions.roster: auto`). Attach one to files with a trigger in `.sdlc/config.yaml` (set it up with `/sdlc:init --section extensions`): `{ paths: ["**/migrations/**"], agent: "project:db-migration-specialist", steps: [implement, review] }`. A matching trigger always wins over a core agent for that task. References are `project:<name>`, `user:<name>` or `<plugin>:<name>`.
- **Step hooks** run something before or after a step: `step_hooks: { before_implement: ["run:./scripts/prepare.sh"], after_commit: ["project:release-notes"] }`. An entry is a reference to an agent or skill, or `run:<command>`. A failing hook stops the run for you to decide.
- **Guard hooks** (on by default after init, `gates.guard` and `gates.docs_guard`) act only while a run is active: they block `git commit`, `git push`, `gh pr create` and `gh workflow run` until the matching gate is recorded, and documentation writes outside `docs.write` and Confluence writes outside the configured subtree. `SDLC_GUARD=off` in the environment switches them off for a session.
- **Move an existing setup over:** `/sdlc:adopt`.

## Common recipes

- Whole flow from a Jira ticket: `/sdlc:run ABC-123`
- From free text, no research: `/sdlc:run "add retry to the importer" --skip research`
- Stop after the plan is approved: `/sdlc:run ABC-123 --to plan`
- Pick a run back up: `/sdlc:run --resume`
- Review what you have right now: `/sdlc:review`
- Deploy only: `/sdlc:run "deploy <branch>" --from deploy-decision --to deploy` (several steps in a row: see "Running only some steps")
- Audit CLAUDE.md, agents, skills and Confluence docs against the code: `/sdlc:doctor --deep` (`/sdlc:init` offers it when it finishes)
- Redo one config part after something changed: `/sdlc:init --section build` (see "Changing the configuration later")

## Files

- Config: `.sdlc/config.yaml` (committed), `.sdlc/config.local.yaml` (git-ignored, machine paths), templates in `.sdlc/templates/`.
- Runs: `<docs.local.plans>/<TICKET>-<slug>/` with `state.json`, `requirements.md`, `challenge.md`, `research.md`, `plan.md`, `implement.md`, `verify.md`, `review.md`, `review-findings.json`, `review-pr-comment.md`, `commit.md`, `deploy.md`, `pr.md`, `autotest-guide.md`, `report.md`. The `.md` files are committed with the change when `docs.local.plans_in_git` is true; machine files never are.
- Run extras: `roster.json` (agents and skills available to the run), `review.diff`. `.sdlc/adopt/` holds the output of `/sdlc:adopt` (`proposal.md`, `CLAUDE.slim.md`, `CLAUDE.md.orig`).
- Docs: the maintainer plan is in `docs/sdlc/plans/`, decisions in `docs/sdlc/decisions/`.
