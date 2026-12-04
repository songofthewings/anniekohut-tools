---
name: sdlc-report
description: The `report` step of the SDLC flow. Writes report.md for the run (steps, gates, branch, commits, deploy run, PR link, review outcome, files) and lists the open items a person still has to handle. Normally called by /sdlc-run at the end; can be run alone on any run.
---

> *opencode port:* `$SDLC_PLUGIN_ROOT` (set in every Bash command) is the plugin's install directory. Read bundled files through Bash: `cat "$SDLC_PLUGIN_ROOT/<path>"`.

# Step `report`

1. `state.py step --run <run> --step report --status running` (skip when running alone on an unfinished run, and say so).
2. `python3 -I "${SDLC_PLUGIN_ROOT}/scripts/report.py" render --run <run>`. It writes `<run>/report.md` from `state.json`, `review-findings.json` and the files present, and prints the open items.
3. Read `report.md`. Add a short "Outcome" paragraph at its top (two or three sentences: what was delivered, where it is, what is left), in your words from the run files. Do not invent results; every claim must come from the files.
4. Wording: say "PR open, not merged" for an open PR and never "merged in". Only report `MERGED` when `gh pr view <url> --json state -q .state` says so; if `gh` cannot check, say the state is unknown. Mark step `report` done. Show the user: the outcome paragraph, the PR link and deploy result if any, and the open items. Do not change anything else.
