---
name: research
description: The `research` step of the SDLC flow. Gathers project docs, Confluence pages, the Jira epic and linked tickets, and the relevant code for a run, and writes research.md with sources. Read-only against all external systems. Skippable. Normally called by /sdlc:run.
argument-hint: "<run-folder>"
allowed-tools: Bash(python3 -I *), Read, Write, Grep, Glob, Agent
---

# Step `research`

Input: a run folder in `$ARGUMENTS` (if empty, the newest open run).

1. Read `<run>/requirements.md` and the config scopes: `python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/cfg.py" --project "$PWD" get docs.read docs.local tickets.trackers docs.confluence`.
2. Mark running: `state.py step --run <run> --step research --status running`.
3. Spawn the `sdlc:researcher` agent with the requirements path, the config path and the run folder. For a large codebase or several separate areas, spawn more than one researcher in parallel, one per area, and merge their reports.
4. Write `<run>/research.md` from the report: sources consulted, findings tied to sources, relevant code with `file:line`, constraints, unknowns. If a source could not be reached (connector missing, page not found), list it under unknowns; do not hide it.
5. Never write to Confluence, Jira or any file outside the run folder in this step.
6. Mark done: `state.py step --run <run> --step research --status done`. Summarise the constraints and unknowns in at most five lines.
