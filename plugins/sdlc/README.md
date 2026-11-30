# sdlc

A gated, resumable SDLC flow for Claude Code, from requirement to done report, configured per project through a small `.sdlc/config.yaml`.

Install the plugin once; each project keeps only its config, templates and a short managed block in `CLAUDE.md`. Every irreversible or outward-facing action (commit, push, deploy, PR, ticket creation) goes through an explicit gate.

## Available now

- `/sdlc:init`: interview wizard that detects languages, build tool, ticket prefixes and commit style, then writes `.sdlc/config.yaml` after showing a diff.
- `/sdlc:run <ticket|text>`: drives steps 1 to 6: requirements, research, complexity, plan (gate G1), implementation by size, then build and test with up to 3 automatic fix attempts. `--resume` continues an interrupted run. Steps 7 to 13 (review, commit, deploy, PR, report) arrive in later versions.
- `/sdlc:status`, and each step alone: `/sdlc:analyze`, `/sdlc:research`, `/sdlc:assess`, `/sdlc:plan`, `/sdlc:implement`, `/sdlc:verify`.
- `/sdlc:doctor`: checks tools (python3, git, gh, jq) and validates the config against `schema/config.schema.json`.

Scripts use bash and the Python standard library only.

Plan: `docs/sdlc/plans/000-framework-implementation-plan.md` in the marketplace repo. Test locally with `claude --plugin-dir plugins/sdlc`.

Author: Anna Kohut, [anniekohut.com](https://anniekohut.com). MIT licence.
