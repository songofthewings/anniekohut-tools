---
name: sdlc-implement
description: The `implement` step of the SDLC flow. Implements the approved plan.md and writes unit tests, delegating by size: S in the main session, M to an implementer and a test-writer subagent, L as parallel slices in isolated worktrees followed by an integration pass, XL not at all (recommends splitting). Requires the branch created by the `branch` step (runs it first if missing). Normally called by /sdlc-run after plan approval.
---

> *opencode port:* `$SDLC_PLUGIN_ROOT` (set in every Bash command) is the plugin's install directory. Read bundled files through Bash: `cat "$SDLC_PLUGIN_ROOT/<path>"`.

# Step `implement`

Input: a run folder in `$ARGUMENTS` (if empty, the newest open run). Precondition: gate G1 is `approve`. Check with `state.py show --run <run>`; if it is not, say so and stop.

## 5.1 Read the contract

Read `plan.md` (every revision; later revisions supersede earlier tasks), `requirements.md`, and `state.json` (size, branch). Mark running: `state.py step --run <run> --step implement --status running`.

If size is **XL**: do not implement. Mark the step failed with the note "XL: split into tickets", tell the user why, and stop. (The plan should already recommend the split; offer `/sdlc-plan` to revise it into a first slice.)

## 5.2 Branch check (before any change)

The `branch` step has already created the branch and recorded it in `state.json`. Before the first edit, check `state.py show --run <run>` has a `branch` and that `git branch --show-current` equals it.
- No branch recorded (the run started at `implement`, or an older run): run `skill(name: "sdlc-branch", args: "<run>")` first, and continue only when it finishes.
- A different branch is checked out: stop and ask the user (switch back, or record the current one); do not edit anything.
- Do not change any code, test or config file, in the main session or in a subagent, until this check passes. Subagents and worktree slices start from the branch's HEAD.

## 5.3 Build the task graph

From the plan, list tasks with `agent`, `files`, `depends_on`, `acceptance`. Resolve each task's agent: `implementer`, `test-writer` and `doc-writer` are `sdlc-implementer`, `sdlc-test-writer` and `sdlc-doc-writer`; a `project:<name>` or `user:<name>` agent is used as `<name>`. Before delegating, check the triggers for each task: `python3 -I "${SDLC_PLUGIN_ROOT}/scripts/roster.py" select --project "$PWD" --step implement --files <the task's files, comma separated>`. For every entry in `triggered` the trigger's agent does that task instead of the core agent, even if the plan named another one (say so in `implement.md`), and `invoke.subagent_type` is the value to pass to the task tool. When `invoke.fallback` is true the agent has no copy for this host: spawn a generic subagent with the body of `invoke.prompt_file` as its instructions and write `invoke.log` in `implement.md`. If `found` is false, stop and tell the user which reference is missing (`/sdlc-init --section extensions`). A skill-type reference is called with the skill tool instead.

Implementation tasks and test tasks are separate. Never give the test-writer the implementer's output to copy from.

## 5.4 Delegate by size

- **S**: do the implementation tasks yourself in the main session, in dependency order, then write the tests from the acceptance criteria (not by mirroring your code).
- **M**: spawn one `sdlc-implementer` for all implementation tasks and one `sdlc-test-writer` for all test tasks, **in parallel** (one message, two Agent calls). Each gets the plan path, its task IDs, and the instruction to read the plan itself rather than rely on your summary.
- **L**: group tasks into independent slices: tasks that share no files and no `depends_on` edge between slices. If two slices would touch the same file, merge them into one slice. For each slice spawn an implementer with `isolation: "worktree"`, all in one message so they run in parallel; spawn the test-writers the same way (they work from the plan, so they do not wait for implementers). Then do the **integration pass** yourself: merge each worktree's changes into the working branch one at a time, resolve conflicts keeping both intents, and note every conflict in `implement.md`. Tasks with `depends_on` across slices run in a second wave after the first wave is merged.
- **Documentation tasks** (agent `doc-writer`) run like implementation tasks in the same wave: one `sdlc-doc-writer` for all of them, given the plan path and its task IDs. Record the Confluence pages it reports with `state.py add --run <run> --field confluence_pages --value <page id>` so the docs guard allows later edits to them.
- Custom agents named in the plan or selected by a trigger run like implementers, with the same brief, in the same wave as their size requires (a custom agent never runs in the main session).

Brief for every subagent: the absolute path of `plan.md`, its task IDs, and the project root. Do not paste conversation history.

## 5.5 Record and finish

1. After each wave, check the reports. A task whose agent reported it could not finish is not done: retry once with the agent's reported blocker added to the brief; if it fails again, mark the step failed with a note and stop for the user.
2. Write `<run>/implement.md`: per task, status, files changed, tests added, deviations from the plan, and the integration conflicts if any.
3. Run `git status --short` and compare to the baseline: list files changed by this run. Files outside the plan's `files` are deviations; list them.
4. Mark done: `state.py step --run <run> --step implement --status done`. Do not run the build or tests here; step `verify` does. Do not commit.
