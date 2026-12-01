---
name: plan
description: The `plan` step of the SDLC flow. Writes the implementation plan (plan.md) for a run from the requirements, research and complexity assessment: approach, tasks with agent, files, dependencies and acceptance criteria. Normally called by /sdlc:run, which then asks gate G1 (approve, adjust, stop). Appends a revision instead of overwriting when replanning.
argument-hint: "<run-folder>"
allowed-tools: Bash(python3 -I *), Read, Write, Edit, Grep, Glob, Agent
---

# Step `plan`

Input: a run folder in `$ARGUMENTS`. The plan file is the contract for every later step and every subagent, so write it so that someone with no chat history could execute it.

1. Read `requirements.md`, `challenge.md` (if any: its decisions are fixed inputs, its added work becomes tasks, and anything under Unresolved goes to open questions, never assumed), `research.md` (if any), `state.json` (size, plan revision, and any `adjust` note on the G1 gate). Mark running: `state.py step --run <run> --step plan --status running`.
2. Read `<run>/roster.json` if it exists (the agents and skills available to this run; `/sdlc:run` builds it at the start, otherwise run `roster.py build --project "$PWD" --run <run>`). Read the project's `CLAUDE.md`, and the style and build facts you need from the config (`build.commands`, `review.styleguides`).
3. **First plan** (`plan_revision` is 1 and no `plan.md`): create `<run>/plan.md` from `.sdlc/templates/plan.md` if it exists, otherwise `${CLAUDE_PLUGIN_ROOT}/templates/plan.md`. Fill:
   - the `## Summary` block at the top (see item 7 below), written last, once the rest is final;
   - the complexity table and size from step `assess` (do not rescore here);
   - the approach, with the alternatives you rejected and why;
   - tasks `T1..Tn`. Each has: an `agent` (`implementer`, `test-writer`, `doc-writer` for tasks whose files are documentation, or a custom agent from the roster: when a task's files match an `extensions.triggers` entry (check with `roster.py select --project "$PWD" --step implement --files <task files>`), name that trigger's agent for the task; it is always preferred over a core agent. Otherwise, for tasks in a specialist's area, call `roster.py select ... --text "<task title and acceptance>"` and use a `suggested` agent only when its description really fits, and say why in the plan. Never invent an agent that is not in the roster), the `files` it touches, `depends_on`, and `acceptance` criteria that can be checked. Tests are planned from the acceptance criteria, not from the code;
   - risks and open questions.
4. **Replan** (an adjust note exists, or `plan_revision` > 1): do not overwrite. Append a new section `## Revision N` under "Revisions" with what changed and why (the adjust note or the review findings that caused it), and the updated task list. Mark superseded tasks as such.
5. For size XL, say at the top of the plan that splitting into tickets is recommended and list the proposed split. Do not plan the whole epic.
6. Check the plan against the requirements: every requirement R and every acceptance criterion maps to at least one task. List any that do not as open questions.
7. Write the summary. The user approves the plan at gate G1 and must be able to decide without opening the file, but must also know where the details are. Fill the `## Summary` block of `plan.md` (for a replan, add a new summary under the revision) in exactly this markdown shape; the driver prints it above the G1 question, rendered, so it must read well as markdown:

   ```
   ## Plan summary: <ticket> <title>
   **Size S · revision 1 · 2 tasks**

   - **What:** <one or two sentences: what changes and why>
   - **Approach:** <one sentence; the alternative rejected, if any>
   - **Tasks:** T1 <title> (`implementer`: `<files>`); T2 <title> (`test-writer`: `<files>`)
   - **Covers:** <requirement and acceptance criteria IDs covered, and any not covered>
   - **Decisions from the challenge:** <the ones that shape the plan, or "none">
   - **Risks and open questions:** <the main one or two, or "none">

   **More details:** full plan with acceptance criteria per task in `<absolute path of plan.md>`
   ```

   Resolve the absolute path (for example `cd <run> && pwd`). A relative path is not enough: the approval dialog can cut it off. Do not paste the whole plan. Do not print the summary here: the driver prints it right before it asks G1 (printing it in this step and again at the gate would show it twice, and the one printed earlier is the one that scrolls away).
8. Mark done: `state.py step --run <run> --step plan --status done`. The driver asks gate G1; do not ask it here.
