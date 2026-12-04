---
name: sdlc-verify
description: The `verify` step of the SDLC flow. Runs the configured build, tests and lint, writes verify.md, and on failure fixes the code and retries up to 3 attempts, then stops and asks the user. Never weakens or skips tests to make them pass. Normally called by /sdlc-run after implementation; can also run alone to check the current working tree.
---

> *opencode port:* `$SDLC_PLUGIN_ROOT` (set in every Bash command) is the plugin's install directory. Read bundled files through Bash: `cat "$SDLC_PLUGIN_ROOT/<path>"`.

# Step `verify`

Input: a run folder in `$ARGUMENTS`. With no run, run the checks once for the working tree and report; do not loop or edit.

The retry limit is **3 attempts**.

## Loop

1. Mark running: `state.py step --run <run> --step verify --status running`.
2. Count the attempt: `state.py attempt --run <run>` gives `verify_attempts` (call it N).
3. Run the checks:
   ```
   python3 -I "${SDLC_PLUGIN_ROOT}/scripts/run_checks.py" --project "$PWD" --run <run> --attempt N
   ```
   This runs build, then test (skipped if the build fails), then lint (advisory). It appends the attempt to `<run>/verify.md`.
4. Read the JSON result:
   - **`ok: true`**: mark done (`state.py step --run <run> --step verify --status done`). Report any lint findings as advisory. Show the user: build and test result, attempts used, lint summary. Stop.
   - **A required check failed with `kind: environment`** (command not found or not executable): fixing code cannot help, so do not loop and do not fix anything. Tell the user which command failed, and ask how to proceed: fix the tool path (offer to record it under `tools:` in `.sdlc/config.local.yaml`), change the command in `.sdlc/config.yaml`, or stop. Mark the step failed with the note if they stop.
   - **`kind: timeout`**: treat as a failure that needs the user: report the command and timeout, and ask whether to retry with a longer timeout (`--timeout`), investigate, or stop.
   - **`kind: failure`** and N < 3: go to "Fix", then repeat from step `research`.
   - **`kind: failure`** and N = 3: go to "Out of attempts".

## Fix

1. Read `failures` and `tail` from the result and the newest section of `verify.md`. Identify the cause: a defect in the implementation, a defect in a new test, or a pre-existing failure that is not related to this run (check with `git stash`-free methods: read the failing test and the diff; do not stash or reset).
2. Decide who is wrong by the **requirements and acceptance criteria in `plan.md`**, not by which side is easier to change:
   - Code wrong: fix the code.
   - Test wrong (it asserts something the acceptance criteria do not say): fix the test and say why in `verify.md`.
   - Failure unrelated to this run: do not fix it. Record it in `verify.md` as pre-existing and continue; if it still blocks the required checks, it counts as the attempt and goes to the user at the limit.
3. Never delete a failing test, mark it skipped or ignored, loosen an assertion without an acceptance-criteria reason, or change a build command to hide a failure.
4. For size M and L, delegate a larger fix to `sdlc-implementer` with the failure output and the plan path; for S, fix it yourself.
5. Add a short note to `verify.md` under the attempt: cause and change made.

## Out of attempts

After the third failed attempt, mark the step failed (`state.py step --run <run> --step verify --status failed --note "3 attempts used: <one line>"`) and ask the user with the `question` tool:
- **Fix it myself, then re-run verify (Recommended)**: stop here and give the resume command.
- Give it 3 more attempts: `state.py step ... --status pending` and `state.py attempt --run <run> --reset`, then continue the loop.
- Revise the plan: `state.py revise-plan --run <run>` and continue at step `plan`.
- Stop.

Show the user the failing checks, the likely cause after three attempts, and what was tried, in at most ten lines.
