# Changelog

## Unreleased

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
