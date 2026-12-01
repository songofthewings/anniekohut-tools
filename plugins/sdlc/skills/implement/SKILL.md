---
name: implement
description: The `implement` step of the SDLC flow. Implements the approved plan.md and writes unit tests, delegating by size: S in the main session, M to an implementer and a test-writer subagent, L as parallel slices in isolated worktrees followed by an integration pass, XL not at all (recommends splitting). First asks whether to create a new branch from the current one or stay on it. Normally called by /sdlc:run after plan approval.
argument-hint: "<run-folder>"
allowed-tools: Bash(python3 -I *), Bash(git *), Read, Write, Edit, Grep, Glob, AskUserQuestion, Agent
---

# Step `implement`

Input: a run folder in `$ARGUMENTS` (if empty, the newest open run). Precondition: gate G1 is `approve`. Check with `state.py show --run <run>`; if it is not, say so and stop.

## 5.1 Read the contract

Read `plan.md` (every revision; later revisions supersede earlier tasks), `requirements.md`, and `state.json` (size, branch). Mark running: `state.py step --run <run> --step implement --status running`.

If size is **XL**: do not implement. Mark the step failed with the note "XL: split into tickets", tell the user why, and stop. (The plan should already recommend the split; offer `/sdlc:plan` to revise it into a first slice.)

## 5.2 Branch (ask the user)

Skip this section if `state.json` already has a `branch` (resumed run).

1. `python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/branch.py" info --project "$PWD"` gives the current branch and uncommitted files.
2. Ask with `AskUserQuestion`: "Where should the changes go?" with options:
   - **Create a new branch from `<current>` (Recommended)**
   - Stay on `<current>`
   If the current branch is the base branch (`vcs.base_branch`) and the user chooses to stay, say that commits will land directly on it and ask once more to confirm.
3. If a new branch: choose a type (`fix` if the requirements describe a defect, otherwise `feat`; `chore`, `docs`, `refactor` or `test` when clearly so), then
   `python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/branch.py" name --pattern "<tickets.branch_pattern>" --type <type> --key <ticket or run key> --title "<title>"` and `git switch -c <name>`. Uncommitted changes move with you; that is fine.
4. If there are uncommitted files already, tell the user they are unrelated to this run and will be kept out of the commit later. Save the baseline: `python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/branch.py" snapshot --project "$PWD" --run <run>`.
5. Record the branch: `state.py set --run <run> branch=<name>` (the current branch name when staying).

## 5.3 Build the task graph

From the plan, list tasks with `agent`, `files`, `depends_on`, `acceptance`. Resolve each task's agent: `implementer`, `test-writer` and `doc-writer` are `sdlc:implementer`, `sdlc:test-writer` and `sdlc:doc-writer`; a `project:<name>` or `user:<name>` agent is used as `<name>`. Before delegating, check the triggers for each task: `python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/roster.py" select --project "$PWD" --step implement --files <the task's files, comma separated>`. For every entry in `triggered` the trigger's agent does that task instead of the core agent, even if the plan named another one (say so in `implement.md`), and `invoke.subagent_type` is the value to pass to the Agent tool. If `found` is false, stop and tell the user which reference is missing (`/sdlc:init --section extensions`). A skill-type reference is called with the Skill tool instead.

Implementation tasks and test tasks are separate. Never give the test-writer the implementer's output to copy from.

## 5.4 Delegate by size

- **S**: do the implementation tasks yourself in the main session, in dependency order, then write the tests from the acceptance criteria (not by mirroring your code).
- **M**: spawn one `sdlc:implementer` for all implementation tasks and one `sdlc:test-writer` for all test tasks, **in parallel** (one message, two Agent calls). Each gets the plan path, its task IDs, and the instruction to read the plan itself rather than rely on your summary.
- **L**: group tasks into independent slices: tasks that share no files and no `depends_on` edge between slices. If two slices would touch the same file, merge them into one slice. For each slice spawn an implementer with `isolation: "worktree"`, all in one message so they run in parallel; spawn the test-writers the same way (they work from the plan, so they do not wait for implementers). Then do the **integration pass** yourself: merge each worktree's changes into the working branch one at a time, resolve conflicts keeping both intents, and note every conflict in `implement.md`. Tasks with `depends_on` across slices run in a second wave after the first wave is merged.
- **Documentation tasks** (agent `doc-writer`) run like implementation tasks in the same wave: one `sdlc:doc-writer` for all of them, given the plan path and its task IDs. Record the Confluence pages it reports with `state.py add --run <run> --field confluence_pages --value <page id>` so the docs guard allows later edits to them.
- Custom agents named in the plan or selected by a trigger run like implementers, with the same brief, in the same wave as their size requires (a custom agent never runs in the main session).

Brief for every subagent: the absolute path of `plan.md`, its task IDs, and the project root. Do not paste conversation history.

## 5.5 Record and finish

1. After each wave, check the reports. A task whose agent reported it could not finish is not done: retry once with the agent's reported blocker added to the brief; if it fails again, mark the step failed with a note and stop for the user.
2. Write `<run>/implement.md`: per task, status, files changed, tests added, deviations from the plan, and the integration conflicts if any.
3. Run `git status --short` and compare to the baseline: list files changed by this run. Files outside the plan's `files` are deviations; list them.
4. Mark done: `state.py step --run <run> --step implement --status done`. Do not run the build or tests here; step `verify` does. Do not commit.
