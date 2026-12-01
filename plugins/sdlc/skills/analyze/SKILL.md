---
name: analyze
description: The `analyze` step of the SDLC flow. Turns the ticket or request of a run into requirements.md (problem, numbered requirements, out of scope, open questions, acceptance criteria). Asks the user clarifying questions only when an open question blocks the plan. Normally called by /sdlc:run; can also run alone on a pasted request.
argument-hint: "<run-folder>"
allowed-tools: Bash(python3 -I *), Read, Write, Grep, Glob, AskUserQuestion, Agent
---

# Step `analyze`

Input: a run folder in `$ARGUMENTS` (if empty, use the newest open run from `state.py list`). If there is no run at all, treat the user's text as the request and write the result to the current directory as `requirements.md` without touching state.

1. Read `<run>/request.md` and `<run>/state.json`. Mark the step running: `state.py step --run <run> --step analyze --status running`.
2. Spawn the `sdlc:requirements-analyst` agent with the request text and the path of `.sdlc/config.yaml`. If agents are unavailable, do the analysis yourself with the same rules.
3. Render the result into `<run>/requirements.md` using the project template `.sdlc/templates/requirements.md` if it exists, otherwise `${CLAUDE_PLUGIN_ROOT}/templates/requirements.md`. Fill `{key}`, `{title}`, `{source}`.
4. **Clarify only if blocking.** For each open question marked **Blocking: yes**, ask the user with `AskUserQuestion` (options from the analyst's suggested answers, plus Other). Write the answers back into the requirements and remove the question from the open list. Non-blocking questions stay listed with their assumption. Never ask more than 4 questions in one round, and never ask about something the analyst already resolved.
5. Mark done: `state.py step --run <run> --step analyze --status done`. Show the user a five-line summary of the requirements and the path of the file.
