---
name: sdlc-branch
description: The `branch` step of the SDLC flow, after the plan is approved (G1) and before any code is changed. Asks whether to create a new branch from the current one or stay on it, creates and switches to the branch, saves the baseline of unrelated uncommitted files and records the branch in state. Normally called by /sdlc-run; implement refuses to start without it.
---

> *opencode port:* `$SDLC_PLUGIN_ROOT` (set in every Bash command) is the plugin's install directory. Read bundled files through Bash: `cat "$SDLC_PLUGIN_ROOT/<path>"`.

# Step `branch`

Input: a run folder in `$ARGUMENTS` (if empty, the newest open run). Precondition: gate G1 is `approve` (check with `state.py show --run <run>`; if it is not, say so and stop). This step runs before `implement`: **no code, test or config file may be changed before the branch exists and is checked out.** The run's own documents (`requirements.md`, `plan.md`, ...) are not code; they move with the switch.

1. Mark running: `state.py step --run <run> --step branch --status running`. If `state.json` already has a `branch` (resumed run), check that `git branch --show-current` equals it. If it does, mark the step done and stop. If not, tell the user which branch the run expects and which one is checked out, and ask whether to switch back or to record the current one; never continue on a mismatch.
2. `python3 -I "${SDLC_PLUGIN_ROOT}/scripts/branch.py" info --project "$PWD"` gives the current branch and the uncommitted files.
3. Ask with the `question` tool: "Where should the changes go?" with options:
   - **Create a new branch from `<current>` (Recommended)**
   - Stay on `<current>`
   If the current branch is the base branch (`vcs.base_branch`) and the user chooses to stay, say that commits will land directly on it and ask once more to confirm.
4. If a new branch: choose a type (`fix` if the requirements describe a defect, otherwise `feat`; `chore`, `docs`, `refactor` or `test` when clearly so), then
   `python3 -I "${SDLC_PLUGIN_ROOT}/scripts/branch.py" name --pattern "<tickets.branch_pattern>" --type <type> --key <ticket or run key> --title "<title>"` and `git switch -c <name>`. Uncommitted changes move with you; that is fine. If the name already exists, show it and ask for another name or to switch to the existing one; never reset or overwrite a branch.
5. If there are uncommitted files already, tell the user they are unrelated to this run and will be kept out of the commit later. Save the baseline: `python3 -I "${SDLC_PLUGIN_ROOT}/scripts/branch.py" snapshot --project "$PWD" --run <run>`.
6. Record the branch: `state.py set --run <run> branch=<name>` (the current branch name when staying).
7. Verify: `git branch --show-current` prints the recorded name. If not, stop and report. Mark done: `state.py step --run <run> --step branch --status done`. Tell the user in one line which branch the work is on.
