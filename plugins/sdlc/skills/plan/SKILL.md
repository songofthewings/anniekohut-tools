---
name: plan
description: Step 4 of the SDLC flow. Writes the implementation plan (plan.md) for a run from the requirements, research and complexity assessment: approach, tasks with agent, files, dependencies and acceptance criteria. Normally called by /sdlc:run, which then asks gate G1 (approve, adjust, stop). Appends a revision instead of overwriting when replanning.
argument-hint: "<run-folder>"
allowed-tools: Bash(python3 -I *), Read, Write, Edit, Grep, Glob, Agent
---

# Step 4: plan

Input: a run folder in `$ARGUMENTS`. The plan file is the contract for every later step and every subagent, so write it so that someone with no chat history could execute it.

1. Read `requirements.md`, `research.md` (if any), `state.json` (size, plan revision, and any `adjust` note on the G1 gate). Mark running: `state.py step --run <run> --step 4 --status running`.
2. Read the project's `CLAUDE.md`, and the style and build facts you need from the config (`build.commands`, `review.styleguides`).
3. **First plan** (`plan_revision` is 1 and no `plan.md`): create `<run>/plan.md` from `.sdlc/templates/plan.md` if it exists, otherwise `${CLAUDE_PLUGIN_ROOT}/templates/plan.md`. Fill:
   - the complexity table and size from step 3 (do not rescore here);
   - the approach, with the alternatives you rejected and why;
   - tasks `T1..Tn`. Each has: an `agent` (`implementer` or `test-writer`, or a custom agent from the config's `extensions.triggers` if a trigger path matches), the `files` it touches, `depends_on`, and `acceptance` criteria that can be checked. Tests are planned from the acceptance criteria, not from the code;
   - risks and open questions.
4. **Replan** (an adjust note exists, or `plan_revision` > 1): do not overwrite. Append a new section `## Revision N` under "Revisions" with what changed and why (the adjust note or the review findings that caused it), and the updated task list. Mark superseded tasks as such.
5. For size XL, say at the top of the plan that splitting into tickets is recommended and list the proposed split. Do not plan the whole epic.
6. Check the plan against the requirements: every requirement R and every acceptance criterion maps to at least one task. List any that do not as open questions.
7. Mark done: `state.py step --run <run> --step 4 --status done`. Then show the user a compact summary: size, number of tasks, the main risk, and the path of `plan.md`. The driver asks gate G1; do not ask it here.
