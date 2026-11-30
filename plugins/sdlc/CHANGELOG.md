# Changelog

## Unreleased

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
