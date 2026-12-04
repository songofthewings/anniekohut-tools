---
name: sdlc-status
description: Show the state of SDLC runs in this project: which steps are done, the next action or pending gate, size, and plan revision. Use to see where an interrupted run stands, or to list open runs. Read-only.
---

> *opencode port:* `$SDLC_PLUGIN_ROOT` (set in every Bash command) is the plugin's install directory. Read bundled files through Bash: `cat "$SDLC_PLUGIN_ROOT/<path>"`.

# /sdlc-status

Read-only. Do not change state.

1. Get the plans directory: `python3 -I "${SDLC_PLUGIN_ROOT}/scripts/cfg.py" --project "$PWD" get docs.local.plans`. If there is no config, say to run `/sdlc-init`.
2. With no argument: `python3 -I "${SDLC_PLUGIN_ROOT}/scripts/state.py" list --plans-dir <plans>` (add `--all` if the user asks for finished runs). Show one line per run: folder, size, next action.
3. With an argument that is a run folder or a ticket key: find the folder, run `state.py show --run <dir>` and `state.py next --run <dir>`, and show a table of the 13 steps with their status, then the gate decisions with times, then the exact next action and the command that continues it (`/sdlc-run --resume`).
4. If no runs exist, say so and show `/sdlc-run <ticket|text>`.
