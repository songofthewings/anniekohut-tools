---
name: help
description: List every SDLC command with its options, a short example, the flow steps and gates, and where things are stored. Use when the user asks what the framework can do, how to run one step, how to resume, skip or stop a run, or types /sdlc:help. Optionally takes a topic (a command name such as run, review or deploy, or "flow", "gates", "files"). Read-only.
argument-hint: "[command|flow|gates|files]"
allowed-tools: Read
---

# /sdlc:help

Read-only. Print the reference below. With a topic in `$ARGUMENTS` (a command name without the slash, or `flow`, `gates`, `files`), print only that part. Keep the examples as written; do not invent options that are not listed here. If the user asks about something not covered, say so and point to the skill's own `SKILL.md`.

## Start here

| I want to | Run |
|---|---|
| Set up a project once | `/sdlc:init` |
| Check my setup | `/sdlc:adopt` | For a project with a long CLAUDE.md and its own agents. Proposes what moves into the config, what the framework already covers, which agents overlap the core ones and which specialists to attach by trigger, and a slimmer CLAUDE.md. Writes only a proposal under `.sdlc/adopt/` until you approve; never deletes. | `--include-user` also reads `~/.claude/agents` | `/sdlc:adopt` |
| `/sdlc:doctor` |
| Change the setup after the project or the plugin changed | `/sdlc:init --section <name>` |
| Do a whole piece of work, ticket to done report | `/sdlc:run ABC-123` |
| See where a run stands | `/sdlc:status` |
| Continue an interrupted run | `/sdlc:run --resume` |

## Commands

| Command | What it does | Options | Example |
|---|---|---|---|
| `/sdlc:init` | Interview that detects the project and writes `.sdlc/config.yaml`, templates and a CLAUDE.md block. Tracker, docs (and whether plans go to git), build, deploy, conventions, review, autotests, extensions (your own agents, triggers, step hooks), autonomy (gate mode, guard hooks). At the end it offers `/sdlc:doctor --deep` and waits for your answer. | `--section identity\|tracker\|docs\|build\|deploy\|conventions\|review\|autotests\|extensions\|autonomy` redoes one part; `--force` starts over | `/sdlc:init --section deploy` |
| `/sdlc:doctor` | Checks the config and the tools it needs: python3, git, gh (login and write access), build, test and lint programs, language runtimes, review tools, the Atlassian connector for Jira and Confluence. Also checks CLAUDE.md and agent/skill duplicates; `--deep` adds complexity, drift against the code, coverage, proposals and a Confluence freshness check. | `--deep` | `/sdlc:doctor --deep` |
| `/sdlc:run` | The driver. Runs steps 1 to 13 in order, stops at gates, keeps state on disk. | `<ticket\|text>` the work; `--resume` continue; `--from N` / `--to N` run a range; `--skip 2,9` skip skippable steps; `--yolo-gates=G1,G2` auto-approve G1, G2 or G6 (never G3, G4, G5) | `/sdlc:run ABC-123`<br>`/sdlc:run "list installed python modules" --skip 2`<br>`/sdlc:run "deploy feat/x" --from 9 --to 10` |
| `/sdlc:status` | Shows runs: steps done, next action or gate, size, plan revision. | `[run-folder\|ticket]` | `/sdlc:status ABC-123` |
| `/sdlc:analyze` | Step 1. Requirements into `requirements.md`; asks only blocking questions. | `<run-folder>` | `/sdlc:analyze docs/plans/ABC-123-retry` |
| `/sdlc:research` | Step 2. Docs, epic, linked tickets and code into `research.md`. | `<run-folder>` | `/sdlc:research docs/plans/ABC-123-retry` |
| `/sdlc:assess` | Step 3. Size S, M, L or XL with the reason. | `<run-folder>` | `/sdlc:assess docs/plans/ABC-123-retry` |
| `/sdlc:plan` | Step 4. `plan.md` with tasks, files, agents and acceptance criteria; a replan appends a revision. Then gate G1. | `<run-folder>` | `/sdlc:plan docs/plans/ABC-123-retry` |
| `/sdlc:implement` | Step 5. Asks about the branch, then builds and writes tests, delegated by size (S inline, M agents, L worktree slices, XL refused). | `<run-folder>` | `/sdlc:implement docs/plans/ABC-123-retry` |
| `/sdlc:verify` | Step 6. Build, tests and lint; up to 3 fix attempts, then asks you. Alone with no run: one check of the working tree. | `[run-folder]` | `/sdlc:verify` |
| `/sdlc:review` | Step 7. Four lenses plus an adversarial pass, `review.md`. Alone: reviews the current diff, a branch or a PR. | `[run-folder]`; `--triage` decide per finding (fix, accept, add to PR comment, ticket, dismiss); `--target diff\|branch:<name>\|pr:<n>`; `--post` post to the PR after you confirm | `/sdlc:review`<br>`/sdlc:review --target pr:12` |
| `/sdlc:commit` | Step 8. Lists exactly the files and message for gate G3, then commits them or records yours. Never pushes. | `<run-folder>`; `--execute` after G3 | `/sdlc:commit docs/plans/ABC-123-retry --execute` |
| `/sdlc:deploy` | Steps 9 and 10. Decision for gate G4, then trigger, watch and report the workflow. Skipped when no provider. | `<run-folder>`; `--watch` for step 10 | `/sdlc:deploy docs/plans/ABC-123-retry --watch` |
| `/sdlc:pr` | Step 11. Drafts the pull request for gate G5, then pushes, opens it and posts the AI review comment if you chose one. If the branch already has an open PR it offers to update that PR (new commits, refreshed description) or to open a stacked PR from a new branch. Never merges. | `<run-folder>`; `--execute` after G5 | `/sdlc:pr docs/plans/ABC-123-retry --execute` |
| `/sdlc:autotest-guide` | Step 12. Guide for the autotest developer from the change and the existing autotests (read-only). | `<run-folder>` | `/sdlc:autotest-guide docs/plans/ABC-123-retry` |
| `/sdlc:report` | Step 13. `report.md` with steps, gates, commits, links and open items. | `<run-folder>` | `/sdlc:report docs/plans/ABC-123-retry` |
| `/sdlc:help` | This list. | `[command\|flow\|gates\|files]` | `/sdlc:help review` |

Step commands take a run folder. Normally `/sdlc:run` calls them for you; call one directly to redo or run a single step.

## Flow

| # | Step | Command | Gate after | Skippable |
|---|---|---|---|---|
| 1 | Requirements | analyze | none | no |
| 2 | Research | research | none | yes |
| 3 | Complexity | assess | none | no |
| 4 | Plan | plan | **G1** approve / adjust / stop | no |
| 5 | Implement and unit tests | implement | none | no |
| 6 | Build and test | verify | none (3 attempts) | no |
| 7 | Code review | review | **G2** done / loop-to-plan / stop | yes |
| 8 | Commit | commit | **G3** commit-for-me / user-commits / stop | no |
| 9 | Deploy decision | deploy | **G4** deploy / no / stop | yes |
| 10 | Deploy and watch | deploy --watch | none | only if 9 is no |
| 11 | Pull request | pr | **G5** create-pr / no / stop; when the branch already has an open PR: update-pr / new-branch-pr / stop | yes |
| 12 | Autotest guide | autotest-guide | **G6** proceed / no / stop | yes |
| 13 | Done report | report | none | no |

## Gates

A gate is where the run stops and you decide. `adjust` redoes the step with your note. `stop` ends the session; `/sdlc:run --resume` asks the same gate again. `loop-to-plan` appends a plan revision and reruns steps 4 to 7. Commit, deploy and PR actions refuse to run unless their gate is recorded. G3, G4 and G5 always ask, even with `--yolo-gates`.

## Running only some steps

`--from N` and `--to M` start a new run that covers steps N to M. Steps outside the range are recorded as skipped ("not in range"), the gates inside the range still ask, and the run keeps its own folder and state. The text in quotes says what the run is about. Add `--skip` to drop skippable steps inside the range.

| Goal | Command | Steps that run |
|---|---|---|
| Plan only, stop at G1 | `/sdlc:run ABC-123 --to 4` | 1 to 4 |
| Check and review what I have | `/sdlc:run "review my working tree" --from 6 --to 7` | verify, review (G2) |
| Check, review, then commit | `/sdlc:run "ship ABC-123 changes" --from 6 --to 8` | verify, review (G2), commit (G3) |
| Commit, deploy and open the PR | `/sdlc:run "ship feat/ABC-123-retry" --from 8 --to 11` | commit (G3), deploy decision (G4), deploy and watch, PR (G5) |
| Same, without the deploy | `/sdlc:run "ship feat/ABC-123-retry" --from 8 --to 11 --skip 9,10` | commit (G3), PR (G5) |
| Deploy, then open the PR | `/sdlc:run "deploy and PR for feat/ABC-123-retry" --from 9 --to 11` | deploy decision (G4), deploy and watch, PR (G5) |
| Everything after the build, with the report | `/sdlc:run "ship ABC-123" --from 7 --to 13 --skip 12` | review, commit, deploy, PR, report (autotest guide skipped) |

What a range needs:
- **Start at step 1 to 4:** nothing; it begins from the request.
- **Start at step 5:** an approved plan (gate G1) in the same run. A new run has none, so continue an existing run with `/sdlc:run --resume` instead of using `--from 5`.
- **Start at step 6 or later:** the changes must already be in the working tree or on the branch. The run works on the current branch; deploy-only runs use it as the branch to deploy.
- **Steps that read earlier files** (the PR body from `requirements.md` and `plan.md`, the report from `state.json`) fall back to the commits and the diff when those files do not exist, so the text is thinner. Run the earlier steps if you want a full PR description.
- A step that cannot be skipped (1, 3, 4, 5, 6, 8, 13) cannot go in `--skip`.

## Changing the configuration later

`/sdlc:init` is not only for the first run. Run it again when the project changed, or when a plugin update added settings. With `--section` it asks only that part's questions, shows a diff, and leaves every other key in `.sdlc/config.yaml` as it was. Without `--section` on an existing config it asks whether to redo one section (preferred), start over with `--force` (rewrites the whole config after showing the diff), or cancel.

| What changed | Run | It asks about |
|---|---|---|
| Project name, languages, or the host (`claude`, `codex`, `both`) | `/sdlc:init --section identity` | identity |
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

After a plugin update:
1. `/sdlc:doctor` shows what the new version expects: unknown or missing settings, an older config schema, tools that are now needed.
2. Run `/sdlc:init --section <name>` for each part the update added questions to (the changelog in `plugins/sdlc/CHANGELOG.md` says which). A setting you never answered falls back to its default until you do, for example the plans folder is tracked in git unless `docs.local.plans_in_git` says otherwise.
3. Run `/sdlc:doctor` again.

You can also edit `.sdlc/config.yaml` by hand and run `/sdlc:doctor` to validate it. Machine-specific values (a local Maven path) go in `.sdlc/config.local.yaml`, which is git-ignored; `/sdlc:init --section build` writes them there.

## Your own agents, step hooks and guards

- **Custom agents and skills** in `.claude/agents`, `.claude/skills`, `~/.claude` and installed plugins are found at the start of every run (`extensions.roster: auto`). Attach one to files with a trigger in `.sdlc/config.yaml` (set it up with `/sdlc:init --section extensions`): `{ paths: ["**/migrations/**"], agent: "project:db-migration-specialist", steps: [5, 7] }`. A matching trigger always wins over a core agent for that task. References are `project:<name>`, `user:<name>` or `<plugin>:<name>`.
- **Step hooks** run something before or after a step: `step_hooks: { before_5: ["run:./scripts/prepare.sh"], after_8: ["project:release-notes"] }`. An entry is a reference to an agent or skill, or `run:<command>`. A failing hook stops the run for you to decide.
- **Guard hooks** (on by default after init, `gates.guard` and `gates.docs_guard`) act only while a run is active: they block `git commit`, `git push`, `gh pr create` and `gh workflow run` until the matching gate is recorded, and documentation writes outside `docs.write` and Confluence writes outside the configured subtree. `SDLC_GUARD=off` in the environment switches them off for a session.
- **Move an existing setup over:** `/sdlc:adopt`.

## Common recipes

- Whole flow from a Jira ticket: `/sdlc:run ABC-123`
- From free text, no research: `/sdlc:run "add retry to the importer" --skip 2`
- Stop after the plan is approved: `/sdlc:run ABC-123 --to 4`
- Pick a run back up: `/sdlc:run --resume`
- Review what you have right now: `/sdlc:review`
- Deploy only: `/sdlc:run "deploy <branch>" --from 9 --to 10` (several steps in a row: see "Running only some steps")
- Audit CLAUDE.md, agents, skills and Confluence docs against the code: `/sdlc:doctor --deep` (`/sdlc:init` offers it when it finishes)
- Redo one config part after something changed: `/sdlc:init --section build` (see "Changing the configuration later")

## Files

- Config: `.sdlc/config.yaml` (committed), `.sdlc/config.local.yaml` (git-ignored, machine paths), templates in `.sdlc/templates/`.
- Runs: `<docs.local.plans>/<TICKET>-<slug>/` with `state.json`, `requirements.md`, `research.md`, `plan.md`, `implement.md`, `verify.md`, `review.md`, `review-findings.json`, `review-pr-comment.md`, `commit.md`, `deploy.md`, `pr.md`, `autotest-guide.md`, `report.md`. The `.md` files are committed with the change when `docs.local.plans_in_git` is true; machine files never are.
- Run extras: `roster.json` (agents and skills available to the run), `review.diff`. `.sdlc/adopt/` holds the output of `/sdlc:adopt` (`proposal.md`, `CLAUDE.slim.md`, `CLAUDE.md.orig`).
- Docs: the maintainer plan is in `docs/sdlc/plans/`, decisions in `docs/sdlc/decisions/`.
