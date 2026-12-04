---
name: sdlc-plan
description: The `plan` step of the SDLC flow. Writes the implementation plan (plan.md) for a run from the requirements, research and complexity assessment: approach, tasks with agent, files, dependencies and acceptance criteria. Before writing it, offers the user 2 to 5 implementation options (2 for low complexity) and plans the one they choose or write. Normally called by /sdlc-run, which then asks gate G1 (approve, adjust, stop). Appends a revision instead of overwriting when replanning.
---

> *opencode port:* `$SDLC_PLUGIN_ROOT` (set in every Bash command) is the plugin's install directory. Read bundled files through Bash: `cat "$SDLC_PLUGIN_ROOT/<path>"`.

# Step `plan`

Input: a run folder in `$ARGUMENTS`. The plan file is the contract for every later step and every subagent, so write it so that someone with no chat history could execute it.

1. Read `requirements.md`, `challenge.md` (if any: its decisions are fixed inputs, its added work becomes tasks, and anything under Unresolved goes to open questions, never assumed), `research.md` (if any), `state.json` (size, plan revision, and any `adjust` note on the G1 gate). Mark running: `state.py step --run <run> --step plan --status running`.
2. Read `<run>/roster.json` if it exists (the agents and skills available to this run; `/sdlc-run` builds it at the start, otherwise run `roster.py build --project "$PWD" --run <run>`). Read the project's `AGENTS.md`, and the style and build facts you need from the config (`build.commands`, `review.styleguides`).
3. **Implementation options** (first plan, and a replan whose cause changes the design: a `loop-to-plan` from review, or an adjust note that asks for another approach; an adjust that only changes scope or tasks keeps the chosen option). The user chooses the approach before any plan is written; do not write `plan.md` first and ask afterwards.
   - **How many.** From the size set by `assess`: **S: exactly 2** (low complexity, do not invent more); **M: 2 or 3**; **L: 3 or 4**; **XL: up to 5** (and one of them may be splitting the work). Options must differ in the design, not in wording (where the change lives, build versus reuse, schema versus code, sync versus async, big-bang versus staged). Never pad to reach a number. If only one sensible way exists, show it and the closest real alternative and say why that one is weaker.
   - **Inputs.** Decisions in `challenge.md` are fixed: no option may contradict one, and anything under Unresolved is not assumed by any option (say "needs your answer first" in the options that depend on it). Use `research.md` and the code for facts, with `file:line` where it helps.
   - **Print them as markdown before the question**, as normal text (not in a code block, not in the question), in this shape, with letters A, B, C... and the recommended one first and marked:

     ```
     ## Implementation options: <ticket> <title>
     Size M. I recommend **A**.

     ### A. <short name> (Recommended)
     - **What:** <one or two sentences>
     - **Touches:** `<files or modules>`
     - **Pros:** <short>
     - **Cons / risk:** <short>
     - **Effort:** <S/M/L, tasks roughly>

     ### B. <short name>
     ...

     **Reply with a letter, or describe your own option.**
     ```

   - **Then ask** with the `question` tool (the dialog never holds the details): question text of at most three short lines, no markdown: line 1 "Which implementation option?"; line 2 the one fact that decides ("A reuses the existing client; B adds a queue."); line 3 "Details are printed above." Dialog entries: one per option, label "A. <short name>" (recommended first, marked "(Recommended)"), description one sentence. The dialog holds at most 4 entries; with 5 options list the recommended and the next three and say in line 3 "type E for the fifth". The dialog also offers a free-text entry: the user can write their own option instead. Never pick for the user, and never continue on a guess.
   - **Own option.** If the user writes their own, restate it in two lines, check it against `challenge.md` and the requirements, and say plainly if it conflicts with either or leaves a requirement uncovered; ask once to confirm or change it. Then plan it as given; do not swap it for one of yours.
   - **Record.** The chosen option (or the user's own text) goes into the plan's `## Approach` section as "Chosen: <letter and name>", followed by the other options as "Considered and not chosen" with one line each on why not. On a replan, add the new choice in the revision section.
   - If the `question` tool is not available, ask the same question as a numbered list in plain text and wait.
4. **First plan** (`plan_revision` is 1 and no `plan.md`): create `<run>/plan.md` from `.sdlc/templates/plan.md` if it exists, otherwise `${SDLC_PLUGIN_ROOT}/templates/plan.md`. Fill:
   - the `## Summary` block at the top (see item 8 below), written last, once the rest is final;
   - the complexity table and size from step `assess` (do not rescore here);
   - the approach: the option the user chose (or wrote), then the other options as considered and not chosen, each with why;
   - tasks `T1..Tn`. Each has: an `agent` (`implementer`, `test-writer`, `doc-writer` for tasks whose files are documentation, or a custom agent from the roster: when a task's files match an `extensions.triggers` entry (check with `roster.py select --project "$PWD" --step implement --files <task files>`), name that trigger's agent for the task; it is always preferred over a core agent. Otherwise, for tasks in a specialist's area, call `roster.py select ... --text "<task title and acceptance>"` and use a `suggested` agent only when its description really fits, and say why in the plan. Never invent an agent that is not in the roster), the `files` it touches, `depends_on`, and `acceptance` criteria that can be checked. Tests are planned from the acceptance criteria, not from the code;
   - risks and open questions.
5. **Replan** (an adjust note exists, or `plan_revision` > 1): do not overwrite. Append a new section `## Revision N` under "Revisions" with what changed and why (the adjust note or the review findings that caused it), and the updated task list. Mark superseded tasks as such.
6. For size XL, say at the top of the plan that splitting into tickets is recommended and list the proposed split. Do not plan the whole epic.
7. Check the plan against the requirements: every requirement R and every acceptance criterion maps to at least one task. List any that do not as open questions.
8. Write the summary. The user approves the plan at gate G1 and must be able to decide without opening the file, but must also know where the details are. Fill the `## Summary` block of `plan.md` (for a replan, add a new summary under the revision) in exactly this markdown shape; the driver prints it above the G1 question, rendered, so it must read well as markdown:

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
9. Mark done: `state.py step --run <run> --step plan --status done`. The driver asks gate G1; do not ask it here.
