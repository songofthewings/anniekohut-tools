# sdlc

A gated, resumable SDLC flow for Claude Code, from requirement to done report, configured per project through a small `.sdlc/config.yaml`.

Install the plugin once; each project keeps only its config, templates and a short managed block in `CLAUDE.md`. Every irreversible or outward-facing action (commit, push, deploy, PR, ticket creation) goes through an explicit gate.

**Status: beta (initial version).** Codex setup is in progress: `host: codex | both` exists in the config but is experimental, and Claude Code is the supported host today.

## Quick start

```
/sdlc:init                      # once per project
/sdlc:doctor                    # checks config and tools
/sdlc:run ABC-123               # or: /sdlc:run "add retry to the importer"
/sdlc:run --resume              # continue an interrupted run
/sdlc:help                      # all commands with examples (/sdlc:help review for one)
```

## Available now

- `/sdlc:init`: interview wizard that detects languages, build tool, ticket prefixes and commit style, then writes `.sdlc/config.yaml` after showing a diff.
- `/sdlc:run <ticket|text>`: drives steps 1 to 13: requirements, research, complexity, plan (gate G1), implementation by size, build and test with up to 3 automatic fix attempts, code review with an adversarial pass (G2), commit (G3), deploy (G4), pull request (G5), autotest guide (G6) and a done report. `--resume` continues an interrupted run. Commit, deploy and PR only happen after their gate.
- `/sdlc:status`, and each step alone: `/sdlc:analyze`, `/sdlc:research`, `/sdlc:assess`, `/sdlc:plan`, `/sdlc:implement`, `/sdlc:verify`, `/sdlc:review`, `/sdlc:commit`, `/sdlc:deploy`, `/sdlc:pr`, `/sdlc:autotest-guide`, `/sdlc:report`. `/sdlc:help` lists everything with examples.
- `/sdlc:doctor`: checks the tools the configured flow needs (python3, git, gh with login and write access, build, test and lint programs, language runtimes, review tools, the Atlassian connector for Jira and Confluence) and validates the config against `schema/config.schema.json`.

Scripts use bash and the Python standard library only.

Plan: `docs/sdlc/plans/000-framework-implementation-plan.md` in the marketplace repo. Test locally with `claude --plugin-dir plugins/sdlc`.

Author: Anna Kohut, [anniekohut.com](https://anniekohut.com). MIT licence.
