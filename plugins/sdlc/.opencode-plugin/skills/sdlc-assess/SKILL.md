---
name: sdlc-assess
description: The `assess` step of the SDLC flow. Scores the complexity of a run with the framework rubric and assigns size S, M, L or XL with a rationale, which determines how implementation is delegated. The result is stored in state and shown at the plan gate. Normally called by /sdlc-run.
---

> *opencode port:* `$SDLC_PLUGIN_ROOT` (set in every Bash command) is the plugin's install directory. Read bundled files through Bash: `cat "$SDLC_PLUGIN_ROOT/<path>"`.

# Step `assess`

Input: a run folder in `$ARGUMENTS`.

1. Read `requirements.md` and `research.md` (if it exists). Mark running: `state.py step --run <run> --step assess --status running`.
2. Score each factor 0 (none), 1 (some) or 2 (significant), with one line of evidence each:
   - modules or layers touched
   - schema or data change
   - public contract change (API, events, file formats)
   - security surface (auth, input handling, secrets, permissions)
   - unknowns (open questions, unfamiliar code)
   - test impact (new test infrastructure, slow or flaky areas)
   - cross-repo impact
3. Total the score and choose the size:

   | Total | Size | Handling later |
   |---|---|---|
   | 0 to 3 | S | main session implements, tests inline |
   | 4 to 6 | M | one implementer and one test-writer subagent |
   | 7 to 10 | L | independent slices, parallel implementers in isolated worktrees, integration pass |
   | 11 to 14 | XL | recommend splitting into tickets; decide at the plan gate |

   Override by one size only with a stated reason (for example, any factor scored 2 for security raises the size by one).
4. Store it: `state.py set --run <run> size=<S|M|L|XL>`. Keep the table and rationale in your reply for step `plan`; the plan skill writes them into `plan.md`.
5. Mark done: `state.py step --run <run> --step assess --status done`.
