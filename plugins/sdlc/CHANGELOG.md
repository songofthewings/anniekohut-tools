# Changelog

## Unreleased

### opencode: a command for every step
- The opencode plugin registers every ported skill as a command, not only the six entry ones: `/sdlc-analyze`, `/sdlc-plan`, `/sdlc-verify`, `/sdlc-review`, `/sdlc-commit`, `/sdlc-pr` and so on run a single step alone, like `/sdlc:verify` in Claude Code. The `ENTRY_COMMANDS` filter is gone; `test_every_skill_is_a_command` checks that each Claude skill has a ported one.

## 0.1.1

### npm package
- Published as `@anniekohut/sdlc` (scoped, public, with provenance) by `.github/workflows/publish.yml` on a `v*` tag. `.githooks/pre-commit` keeps `package.json`'s version equal to `plugin.json`'s.

### Update commands for every host
- The root and plugin READMEs and `/sdlc:help --update` have an update table per host: Claude Code (`claude plugin update`, `/reload-plugins`), Codex (`codex plugin marketplace upgrade anniekohut-tools`, fresh session), opencode 2.x (`opencode plugin update`, restart) and opencode 1.19 (`git pull` the checkout, restart). Help shows the row of the host the session runs under; the opencode port has its own version of the table (`port_opencode.py`).

### `hosts` replaces `host`
- `.sdlc/config.yaml` has `hosts`, a list of one to three of `claude`, `codex`, `opencode`, instead of the single `host`. `/sdlc:init` asks with checkmarks (one to three, the session's own host preselected). The old `host` (including `both`, which means claude, codex and opencode) still loads; `/sdlc:doctor` warns and `/sdlc:init --section identity` rewrites it. Setting both keys is an error.
- `AGENTS.md` is shared by Codex and opencode and gets one managed block (Codex command style when both are ticked); `CLAUDE.md` is written when `claude` is ticked. The Claude `models` defaults are proposed only when `claude` is ticked. `doctor` checks the CLI of every ticked host; `adopt` and the audit read the instruction files of all of them.
- The host a session runs under is `SDLC_HOST` (set by the opencode plugin for shell commands and guards) when it is one of `hosts`, else the first entry; it picks the `task`/`skill` or `Agent`/`Skill` invocation names. One helper, `sdlclib.hosts_of`, reads the key.
- `source_host` (one of `hosts`) names the host whose agents and skills are the source of truth for the others. `/sdlc:init` asks for it when more than one host is ticked; `check_config` errors when it is not in `hosts` and `doctor` warns when several hosts are set without it. Nothing syncs yet; this is the setting the cross-host sync will read.
- Plan for the project's own agents and skills across hosts: `docs/sdlc/plans/003-multi-host-agents.md`.

### Own agents and skills across hosts
- `scripts/hostsync.py` mirrors the agents and skills of `source_host` to the other configured hosts: Claude `.md` to opencode `.md` (`mode: subagent`, `tools` map) and Codex `.toml` (`sandbox_mode`, `developer_instructions`), and back; any host can be the source. Copies carry `generated-by: sdlc-sync` and the source hash; hand-written files are never overwritten; skills are copied (or linked with `--symlink`) only where no configured host already reads them. `--dry-run` and `--check` (exit 3 on drift). Models map only through `models_<host>`; anything without an equivalent is reported, never guessed.
- `roster.py` discovers `.codex/agents/*.toml` and `.agents/skills` and gives every entry `readers`, `generated` and `hosts_visible`; `resolve` prefers a copy the active host reads.
- `/sdlc:adopt --sync-hosts [--apply]` previews and writes the copies; the full proposal has an "Other hosts" section. `/sdlc:doctor` warns about assets a host cannot see, stale or hand-edited copies and unmapped fields, and errors when a trigger or step hook names an agent a configured host cannot see.
- When no copy exists for the running host, `invoke.fallback` tells `run`, `implement` and `review` to spawn a generic subagent with the source file's body and to log it. Tests: `test_hostvisibility.py`, `test_hostsync.py`, `test_hostsync_cli.py`, `test_multihost_smoke.py`.

### Codex (tested on codex-cli 0.173.0)
- Checked in a live session: the skills appear and take arguments, bundled scripts are found when the working directory is another repository, a free-text run reaches gate G1, and the run resumes from a fresh session. The commit, push, deploy and PR paths were tested too. Not tested yet: resuming a Claude run in Codex and the guard hooks.

### Codex guards (partial)
- The docs write guard reads Codex's `apply_patch` payload (`*** Add/Update/Delete File:` and `*** Move to:`, so both ends of a move are checked) and `hooks/hooks.json` matches `apply_patch`. The Confluence guard accepts the create tool's nested `parent.parentContentId`. Whether Codex runs the hooks and honours a refusal is not verified yet (plan 001, step 4).

### opencode host (experimental)
- The plugin now runs in opencode as a third host: `opencode plugin add 'github:songofthewings/anniekohut-tools#main::path:plugins/sdlc'`, or `"./plugins/sdlc"` under `plugins` in `opencode.json` from a local checkout. A TypeScript plugin part (`.opencode-plugin/`, the opencode counterpart of `.claude-plugin/`; `package.json` at the plugin root is its entry point manifest) registers the subagents (`sdlc-implementer`, `sdlc-reviewer`, ...), the commands (`/sdlc-run`, `/sdlc-init`, `/sdlc-status`, `/sdlc-help`, `/sdlc-doctor`, `/sdlc-adopt`) and the ported step skills, injects `SDLC_PLUGIN_ROOT` into every Bash command, and runs both guard hooks on tool calls (V1 and V2 plugin APIs from one entrypoint).
- New `host: opencode` in the config (schema-validated) with `models_opencode` (provider-prefixed model ids per role, alongside `models_codex`). The managed block goes to `AGENTS.md` with opencode command names; `/sdlc:init` in opencode offers the host and an `opencode.json` permission snippet instead of the `.claude/settings.json` one.
- `/sdlc:init` no longer proposes Claude's `models` defaults (planner `opus`, implementer `sonnet`, reviewer `sonnet`, verifier `opus`) when the host is `codex` or `opencode`: the `models` block (opus/sonnet/haiku/inherit tiers) is written only for `host: claude` or `both`, and the interview instead asks about `models_codex` / `models_opencode` per role (no defaults — every role uses the session model unless pinned).
- The plugin also loads on opencode 1.19 (the `opencode-ai` npm line): the V1 `server()` hook now pushes the correct skills directory (`.opencode-plugin/skills` — the path was wrong before, so the step skills were not discoverable), and agents, commands and skills all register. Install on 1.19 goes through the `plugin` key (singular) in `opencode.json` — `"plugin": ["./plugins/sdlc/.opencode-plugin/index.ts"]` — because `opencode plugin add` and the `plugins` key are opencode 2.x only.
- `.claude-plugin/plugin.json` and `package.json` now carry the same version and change together; `validate-all.sh` fails when they differ.
- `roster.py` also discovers `.opencode/agent(s)`, `.opencode/skill(s)`, `~/.config/opencode` and opencode plugin packages, and for `host: opencode` emits `task`/`skill` invocations with `sdlc-` names. `adopt.py` analyses the instruction file(s) of the configured host (`AGENTS.md` for opencode, both `CLAUDE.md` and `AGENTS.md` for `host: both`) and writes a slim version plus backup of each; `doctor.py` checks the opencode CLI and reads MCP servers from `opencode.json`; `audit.py` audits `AGENTS.md` for the opencode host.
- The ported skills are generated from the Claude skills by `scripts/port_opencode.py` (`--check` verifies they are current; `validate-all.sh` runs it). Tests: `tests/test_opencode.py`. Blocking of guarded tool calls, MCP tool naming and `models_opencode` application to subagents still need verification in a live opencode session; see `docs/sdlc/plans/002-opencode-support.md`.

### Help shows the running host's command names
- `/sdlc:help` has a "Command names by host" section and prints every command, example and update step with the names of the host the session runs under: `/sdlc:run` in Claude Code, `$sdlc:run` in Codex, `/sdlc-run` in opencode (which also finds `/sdlc:run`). The opencode port gets its own version of the section.

### Help: short by default
- `/sdlc:help` now prints only Start here, a one-line-per-command table and a Help block that says how to get more. `/sdlc:help --verbose` prints the full reference as before; a section flag prints one section: `--commands`, `--flow`, `--gates`, `--steps`, `--update`, `--config`, `--extend`, `--recipes`, `--files`. `/sdlc:help <command>` still shows one command; bare `flow`, `gates` and `files` still work.

### Help and README: how to update
- `/sdlc:help` has an "Updating the plugin" section and a row in "Start here": manual update (`claude plugin update`, `/plugin`), turning on marketplace auto-update, `/reload-plugins`, and the rule for a run in progress (update any time, reload only when no run is in progress in that session). The root and plugin READMEs have an Update section; the plugin README's "update often" note points to it.

### Branch step before any code change
- New step `sdlc:branch` (alias `branch`, between `plan` and `implement`, not skippable). It asks whether to create a new branch from the current one or stay, creates and switches to it, saves the baseline of unrelated uncommitted files and records the branch in state, all before any code, test or config file is touched. A resumed run checks that the recorded branch is the checked-out one and stops on a mismatch. `implement` no longer asks about the branch: it checks the recorded branch before its first edit and runs `branch` itself when none is recorded (a run started at `implement`, or a run created before this step existed, which has the step recorded as skipped). Positions after `plan` shift by one; use aliases.

### Plan: choose an implementation option first
- Before it writes `plan.md`, the `plan` step prints 2 to 5 implementation options as formatted markdown (what, files, pros, cons, effort; the recommended one first) and asks which to plan: one of the options, or the user's own text. The count follows the size from `assess`: S exactly 2, M 2 or 3, L 3 or 4, XL up to 5; options must differ in design and are never padded. Decisions from `challenge.md` bind every option, and unresolved ones are not assumed. A user-written option is checked against the requirements and the challenge decisions, then planned as written. The choice and the rejected options are recorded under `## Approach`. A replan asks again only when its cause changes the design. G1 then approves the plan for the chosen option. The dialog holds four entries at most, so with five options the fifth is chosen by typing its letter.

### G1 shows the plan summary above the question
- The plan summary is now a markdown block (heading, bold labels, bullets, a "More details" line with the absolute path of `plan.md`) that the driver prints as normal text, not in a code fence, immediately before the G1 question, and never again after it. The step no longer prints it itself, so it is not shown twice or lost above the dialog. The question stays three short lines. The "Type something" and "Chat about this" entries are added by the dialog and cannot be removed from the plugin. `gates.md` says a question without the details above it is a defect. Also fixed a wrong cross-reference in the plan skill ("see step review").

### Steps are named by alias (state format 2)

> **Do not update the plugin while a run is in progress.** Finish the run (or stop it at a gate) first, then update. Runs started with an older version are converted when a newer version opens them (`state_version` 1 to 2), and after that an older plugin can no longer read them. Run folders and their `.md` files are not changed.

- Steps are identified by an **alias**, not a number: `analyze`, `challenge`, `research`, `assess`, `plan`, `implement`, `verify`, `review`, `commit`, `deploy-decision`, `deploy` (the watch step), `pr`, `autotest-guide`, `report`. The aliases are the enum `Step` in `scripts/state.py` and are never reused for another step; the run order is the separate list `FLOW` there, so adding or splitting a step means a new enum member and one line in `FLOW`.
- `state.json` keys steps and the run range by alias. `state.py` converts a version 1 file (numeric keys) when it loads it; a step the old run lacked (such as `challenge`) is recorded as skipped.
- `--from`, `--to`, `--skip`, `state.py --step`, `roster.py --step`, `extensions.step_hooks` keys (`before_<alias>`, `after_<alias>`) and `extensions.triggers[].steps` take aliases. A number is still accepted and means the **position in the current flow** (1 is the first step); it shifts when steps change, so the doctor warns about numeric hook keys and trigger steps. Rename `before_5` to `before_implement` and so on.
- Output of `state.py next` has `step` (the alias) and `position` instead of a number and `name`; `after_step` of a gate is an alias.
- The help table, run skill and every step skill refer to steps by alias. The `Check my setup` row of the help's start table, which had the adopt command spliced into it, is fixed.

### Requirements challenge step
- New step `sdlc:challenge` (alias `challenge`, runs right after `analyze`). The new agent `sdlc:requirements-challenger` reads the requirements and the repo (read-only) and lists what the acceptance criteria leave undecided; the skill asks you to decide each point with `AskUserQuestion` and never fills a gap with an assumption. Unanswered points go to `Unresolved` and the plan must not assume them. For a database role it always asks: is a migration needed, does the role exist, does it already have grants, which role may create roles and grant, and where the credential lives.
- With Jira connected and a database change in play it asks whether a ticket is needed for the review of the change and which project prefix it gets (never guessed), drafts it from the ticket template and creates it only after you confirm the draft.
- Writes `challenge.md` (`templates/challenge.md`); `plan` reads it. Skippable with `--skip challenge`.

### Short commit format (default)
- New `vcs.commit_format`: `short` (default when unset) or `full`. Short means a subject (72 characters max) plus at most one short sentence of body (100 characters max, optional); footer lines such as `Refs:` do not count. `full` keeps the free body. `/sdlc:init` asks for it in the conventions step (short recommended) and renders `templates/commit.md` (short) or `templates/commit-full.md`. `commit.py check --format short|full` enforces it and `/sdlc:commit` passes it.

### Doctor: Claude-usage audit
- `/sdlc:doctor` now also checks how the project uses Claude (`scripts/audit.py`). Always on: CLAUDE.md exists, is not over 200 lines, has no absolute paths or secrets, and no agent or skill is defined twice. New finding level `info` (a fact or proposal); these findings never change the exit code.
- `/sdlc:doctor --deep` adds: project complexity tier with advice; CLAUDE.md drift (paths and npm/make/script commands that no longer exist, source folders it never mentions, commits since it was last changed); agent drift (dead paths, files they name changed a lot since); near-duplicate and core-overlapping agents with a recommended action; coverage of frontend, database, infra, security, API, mobile and data areas by agents, with proposed agents and skills and a hint when a covering agent has no trigger; Confluence facts. The doctor skill then compares the Confluence pages with the code through the Atlassian connector (read only).
- `/sdlc:init` ends by offering `/sdlc:doctor --deep` (yes, later, no) and waits for the answer. Documented in `/sdlc:help` and the README.
- `doctor.py --home DIR` replaces `~` for user agents (tests). Tests: `tests/test_audit.py`.

### doc-writer agent, install line
- New core agent `sdlc:doc-writer` for plan tasks whose files are documentation. It writes only under `docs.write` (and Confluence under `parent_page_id`), reports page IDs for `confluence_pages`, and never touches code, tests or git history. `plan` can assign it, `implement` runs it in the same wave as implementers.
- Plugin README has the marketplace install line.

### Phase 6: extensions, guard hooks, adopt
- **Roster** (`scripts/roster.py`): finds custom agents and skills in `.claude/` of the project, `~/.claude/` and installed plugins, next to the core `sdlc:` agents. `/sdlc:run` builds `<run>/roster.json` at the start of a run (and on resume). References are `project:<name>`, `user:<name>` or `<plugin>:<name>`. `extensions.roster: manual` limits it to the core agents and what the config names.
- **Triggers**: `extensions.triggers` (`paths` globs with `**`, `agent`, optional `steps`). `roster.py select` lists the triggered agents for a step and files; `implement` uses it so the trigger's agent does that task instead of a core agent, `review` adds it as a reviewer, `plan` names it in the task. Description matches (`suggested`) are a hint for the planner only.
- **Step hooks**: `extensions.step_hooks` keys `before_N` / `after_N` (N 1 to 13) with entries that are an agent or skill reference or `run:<command>`. `/sdlc:run` runs them around each step and stops for you when one fails; hooks never approve a gate.
- **Guard hooks** (`hooks/hooks.json`, `scripts/guard.py`): a gate guard (Bash) that blocks `git commit`, `git push`, `gh pr create` and `gh workflow run` unless the matching gate is recorded, and a docs write guard (Write, Edit, NotebookEdit, Confluence tools) that blocks documentation files outside `docs.write` and Confluence writes outside `docs.confluence.parent_page_id` plus the pages recorded in `state.json` (`confluence_pages`). Opt in per project with `gates.guard` and `gates.docs_guard` (both written as `true` by new inits); they act only while a run is active (not finished or stopped, updated in the last 24 hours). `SDLC_GUARD=off` disables them for a session. A guard that fails internally never blocks.
- **Init sections 7 to 10**: `/sdlc:init --section review|autotests|extensions|autonomy`. Answers for deploy, review, autotests, extensions, gates and models replace the whole block instead of merging into detected defaults.
- **`/sdlc:adopt`** (`scripts/adopt.py`): reads `CLAUDE.md` and the project agents; classifies each section (keep, move to a config area, covered by the framework), finds build commands, ticket prefixes, workflow files and the Confluence space in the text, marks agents that overlap a core agent and proposes triggers for specialists. Writes `.sdlc/adopt/proposal.md`, `CLAUDE.slim.md` and the backup `CLAUDE.md.orig`; never deletes or edits anything itself.
- **Schema and doctor**: references must look like `<scope>:<name>`, step hook keys are validated, `gates.guard` and `gates.docs_guard` are new keys, and `/sdlc:doctor` warns about references that do not resolve and reports which guards are on. Existing configs need no migration: a missing `gates.guard` means off.
- `state.py add` accepts `confluence_pages`.
- Gate guard splits the command line like a shell (quotes, comments, heredoc bodies, `$( )` and backticks, `2>&1`), so a commit message that mentions `git push` is no longer mistaken for a push.
- Tests: `tests/test_phase6.py` (roster, triggers, hooks, both guards, init sections, adopt, and a custom agent attached by trigger and exercised through init, roster build, select and the guards). `/sdlc:help` documents all of it.

### Fixes from the first full ship run
- `deploy_run_id` is saved by `deploy.py locate --run` instead of relying on the model (it was left empty in the run).
- Step 11 records an existing open PR as `pr_url` straight away, so the report knows the PR even when G5 is `no` and the commit still went to it.
- The report shows step 13 as done (it was written while the step was still "running").

### Readable gate questions
- The dialog shows the question in bold as one unformatted block, so long text there was hard to read. Gates now print the details as a formatted markdown block in the chat first (headings, bullets, a findings table, a code block for a commit message, the absolute path on the last line), and ask a short question: at most three short lines, no markdown, ending with the path of the details file. Option labels are one to four words and descriptions one sentence. The rule is in `docs/guidelines/gates.md`; the run, review, commit and PR skills follow it.

### G5 when the branch already has a PR
- Step 11 checks for an open PR from the branch (`pr.py existing`). When there is one, G5 no longer offers a doomed "create PR": the options are `update-pr` (recommended; pushes the new commits and rewrites the title and description to cover the whole PR, saving the old text in `pr-previous-body.md`) and `new-branch-pr` (new branch with the new commits, PR into the existing PR branch; offered only if some commits are not on that branch yet), plus `stop`. Without an open PR the options stay `create-pr`, `no`, `stop`.
- State accepts the two new G5 decisions; `pr.py` guards, comment and push accept them. Tests in `tests/test_phase5.py`.

### Help: changing the configuration later
- `/sdlc:help` has a "Changing the configuration later" section: which `/sdlc:init --section <name>` to run for each kind of change, `--force` to start over, and the steps after a plugin update (doctor, then the sections the changelog names, then doctor again). Sections without questions yet (review, autotests, extensions, gates) are edited by hand and validated by doctor.

### Help: running a range of steps
- `/sdlc:help` has a "Running only some steps" section: a table of `--from`, `--to` and `--skip` examples (verify to commit, commit to PR, deploy then PR, everything after the build) with the steps each one runs, and what a range needs (a range starting at step 5 needs an existing approved plan, so use `--resume`). Checked against `state.py` range handling.

### Plan summary at G1
- Step 4 writes a `## Summary` block at the top of `plan.md` (what, approach, tasks with files, requirements covered, risks) and prints it with the absolute path of the file. The G1 question now carries that summary and "Full plan: <absolute path>" instead of only a relative path. `gates.md` makes this the rule for every gate: a summary plus the absolute path to the details. Template `plan.md` has the new block.

### Help
- `/sdlc:help [command|flow|gates|files]`: every command with options and an example, the 13-step flow with gates, common recipes, and where files live. `tests/test_help.py` fails when a skill or a declared flag is missing from it.

### Deploy only
- `/sdlc:deploy` documents the deploy-only path (`/sdlc:run "<text>" --from 9 --to 10`) and falls back to the current branch when the run has none.

### Plans directory: track in git or ignore
- `/sdlc:init` step 3 asks whether the run folders (`docs.local.plans`) are tracked in git (recommended) or kept local. New key `docs.local.plans_in_git` (default true). Choosing local adds `<plans>/` to `.gitignore` under a marker comment; switching back with `--section docs` removes only that marked entry and never a line the user wrote. An ignored plans folder gets no `.gitkeep`.
- Commit (step 8): when plans are tracked, the run's `.md` files (requirements, plan, review, report...) are in the commit list, shown separately as `run_docs_included`; `state.json`, `baseline.json`, `review.diff` and other machine files never are. `--exclude-run-docs` leaves them out for one commit. (Replaces `--include-run-docs`.)
- Doctor warns when `plans_in_git` is false and the `.gitignore` entry is missing.
- Tests: `tests/test_plans_git.py`.

### Interactive deploy in init
- `/sdlc:init` step 5 (and `--section deploy`) now interviews for deploy: provider (GitHub Actions, custom commands, none), the workflow picked from detected files, environments and default, which workflow input receives the environment, watch timeout, and which jobs are auto-tests (regex, or a separate repo). Custom providers get start and status commands. It never creates or edits workflow files.
- `detect.py` reports `workflow_details` per workflow: name, `workflow_dispatch` and `push` triggers, declared dispatch inputs, and jobs.
- A `deploy` answer now replaces the whole block instead of merging into detected defaults.
- Config checks (init and doctor): invalid `auto_tests.job_pattern` is an error; a workflow file that is missing, has no `workflow_dispatch`, does not declare a configured input, or has no job matching the pattern is a warning.
- Tests: `tests/test_deploy_init.py`.

### Wording of PR status
- The PR, run and report skills now state a PR as open, draft or not created, and never as "merged" unless `gh` says `MERGED`; the framework never merges. First live run said "open and merged in" for an open PR.

### Doctor checks what the config needs
- `doctor.py` now reads the config and checks the tools the flow will use: the programs behind build, test and lint (and the module for `python3 -m pytest`, so a missing pytest is found before verify stops), language runtimes (python3, java, php, composer), review tools (ruff, checkstyle, phpcs), `gh` installed and logged in plus write access to the origin repo (a READ-only account is a warning, since PRs, comments and deploys fail), and the Atlassian connector via `claude mcp list` when Jira or Confluence is configured. Each warning carries a fix command.
- `/sdlc:init` stops with an install hint when `python3` is missing, and lists the tools the chosen setup needs before writing; step 11 runs the full check.
- Tests: `tests/test_tools.py`.

### Phase 5: ship (steps 8-13)
- `/sdlc:commit` (step 8, G3): lists exactly the files this run changed (leaves out pre-existing changes, the run folder, and likely secrets), drafts and validates the message against the commit template, and after G3 commits those files only or records the user's own commits. Never pushes, never bypasses hooks.
- `/sdlc:deploy` (steps 9-10, G4): provider interface for `github-actions` (gh), `custom` (start and status commands) and `none` (both steps skipped). Triggers, locates the run by branch and SHA, watches with a timeout, and reports per-job results with auto-test jobs separate. Failures and timeouts go to the user and are never retried.
- `/sdlc:pr` (step 11, G5): drafts title and body from the PR template and run files; after G5 pushes, opens the PR, and posts `review-pr-comment.md` (after the user confirms its text) as a comment that opens with the "AI review comment" label. The script refuses a comment file without that label.
- `/sdlc:autotest-guide` (step 12, G6) with the read-only `autotest-analyst` agent, and `/sdlc:report` (step 13): `report.md` with steps, gates, commits, deploy and PR links, and open items.
- Hard guards: `commit.py`, `deploy.py trigger` and `pr.py` refuse the outward action unless the matching gate is recorded in `state.json`. Every outward action supports `--dry-run`.
- `/sdlc:run` now drives steps 1 to 13 with all six gates.
- Fix: `review_scope.py` listed a new untracked directory as one entry (`src/`) instead of its files, so reviews of new code got no per-file scope and language detection. It now lists every file.
- Scripts: `shiplib.py`, `commit.py`, `deploy.py`, `pr.py`, `report.py`. Tests: `tests/test_phase5.py` (fake `gh`, dry-run scenario). A live run on a throwaway repo is still to do.

### Phase 4: code review (step 7)
- `/sdlc:review`: scope from the run baseline (leaves out files that were dirty before the run), build and lint first, then four parallel lenses (correctness, security, style, tests) plus configured extra and trigger agents, an adversarial pass that tries to disprove each finding, and `review.md`. Works alone on the current diff, a branch or a PR. `--triage` walks G2 per finding (fix, accept, ticket, dismiss), applies fixes, reruns verify, and creates tickets from the ticket template after confirmation.
- `/sdlc:run` now drives steps 1 to 7 and asks G2 (`done`, `loop-to-plan`, `stop`); `loop-to-plan` runs `revise-plan`.
- Triage option `pr-comment`: findings are written to `<run>/review-pr-comment.md`, opening with an explicit "AI review comment" label, for the PR step to post as a comment after G5 and confirmation.
- Agents: `reviewer` (one lens), `review-verifier` (adversarial).
- Bundled style guides with rule IDs: Java (`JV-`), Python (`PY-`), PHP (`PH-`).
- Scripts: `review_scope.py` (scope, languages, style guide resolution), `review_report.py` (check, render, tally, decide, score against seeded defects).
- Fixture `tests/fixtures/seeded` (9 planted defects, 3 clean traps) and tests `tests/test_phase4.py`. Recall and false-positive rate from a live run are still to be recorded.

### Local Maven path in init
- `/sdlc:init` step 4 now detects when Maven is neither wrapped (`./mvnw`) nor on PATH, and offers "Specify the Maven location" as the recommended option, listing Maven installs it finds (MAVEN_HOME, Homebrew, SDKMAN, IntelliJ bundled). The path is validated with `detect.py --check-tool` (runs `--version`, flags JAVA_HOME problems) and saved to `.sdlc/config.local.yaml` under `tools:`, not the committed config. The dry run uses it.
- `/sdlc:doctor` warns when the build tool cannot be found and no local path is set, and checks that a configured local path is executable.

### Phase 3: build and delegation (steps 5-6)
- `/sdlc:implement`: asks whether to create a new branch from the current one or stay (new branch is the recommended option), saves a baseline of pre-existing uncommitted files, then delegates by size: S inline, M implementer plus test-writer in parallel, L parallel worktree slices plus an integration pass, XL refuses and recommends splitting.
- `/sdlc:verify`: runs build, test and lint via `scripts/run_checks.py`, up to 3 fix attempts, then asks the user. Environment failures (command not found) and timeouts go to the user without burning attempts. Never weakens or skips tests.
- Agents: `implementer`, `test-writer` (works from acceptance criteria, not from the new implementation).
- Scripts: `run_checks.py` (build/test/lint with Maven and pytest failure extraction, local tool paths, `verify.md` per attempt), `branch.py` (branch name from pattern, git info, baseline snapshot); `state.py attempt`.
- Tests: `tests/test_phase3.py`.
- Phase 2 verified interactively on a real project (requirements to plan gate).

### Phase 2: flow engine (steps 1-4)
- `scripts/state.py`: run state in `<plans_dir>/<TICKET>-<slug>/state.json` (atomic writes), step statuses, gate decisions with history, `next` (step, gate, stopped, failed, done), `resume`, `revise-plan`, `list`.
- `scripts/cfg.py`: read config values (with `config.local.yaml` overlay).
- Skills: `/sdlc:run` (driver, new or resume), `/sdlc:status`, `/sdlc:analyze`, `/sdlc:research`, `/sdlc:assess`, `/sdlc:plan`.
- Agents: `requirements-analyst`, `researcher`.
- Gate protocol in `docs/guidelines/gates.md`; only G1 is active in this version.
- Tests: `tests/test_phase2.py`, including the exit scenario (reach G1, stop, resume).
- Host setting (`host: claude|codex|both`, Codex experimental) and `models_codex`.

### Phase 1: skeleton and config
- Config schema (`schema/config.schema.json`), schema version 1.
- Build presets (Maven, Python) and deploy presets (GitHub Actions, none).
- Templates: commit, PR, review, ticket, plan, requirements, ADR.
- `/sdlc:doctor`: tool preflight and config validation (schema plus semantic checks).
- `/sdlc:init`: interview wizard for identity, tracker, docs, build and test, conventions. Backend script detects, merges, validates, shows a diff and writes.
- Stdlib-only helpers (`scripts/sdlclib.py`): YAML subset reader and writer, schema validator.
- Fixtures (`tests/fixtures/maven-app`, `python-app`) and tests (`tests/test_phase1.py`).
