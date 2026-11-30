# Changelog

## Unreleased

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
