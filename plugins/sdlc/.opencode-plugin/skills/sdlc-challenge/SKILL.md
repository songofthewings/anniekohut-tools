---
name: sdlc-challenge
description: The `challenge` step of the SDLC flow, runs right after `analyze`. Challenges the requirements and acceptance criteria: finds what they leave undecided (for example a new database role needs a migration, may already exist, may already have grants, needs a role that may create it) and asks the user to decide each point, never assuming. With Jira connected it also asks whether a ticket is needed to review a database change and which project prefix it gets. Writes challenge.md. Skippable. Normally called by /sdlc-run.
---

> *opencode port:* `$SDLC_PLUGIN_ROOT` (set in every Bash command) is the plugin's install directory. Read bundled files through Bash: `cat "$SDLC_PLUGIN_ROOT/<path>"`.

# Step `challenge`

Runs after `analyze` and before `research` and `plan`. Requirements say what outcome is wanted, not everything that has to be done to get it. This step finds the gap and the user closes it. **The framework does not fill a gap with an assumption.**

Input: a run folder in `$ARGUMENTS` (if empty, the newest open run).

1. Read `<run>/requirements.md` and `<run>/request.md`. `state.py step --run <run> --step challenge --status running`. Read the config: `cfg.py --project "$PWD" get tickets.trackers tickets.prefixes tickets.primary`.
2. Spawn `sdlc-requirements-challenger` with the run folder, the config path and the project root. Without agents, do the same analysis yourself following `${SDLC_PLUGIN_ROOT}/agents/requirements-challenger.md`.
3. Ask the user. Use the `question` tool, at most 4 questions per round, most important first, as many rounds as there are questions. Each question: one sentence, the options from the challenger (plus Other), and the repo fact in the question text when there is one ("`db/migrations` uses Flyway; no role `app_rw` found."). Rules:
   - Never pick an answer for the user, and never mark a question answered because the repo suggests it. A repo fact is shown, the user still chooses.
   - Do not ask what the repo already settles beyond doubt (for example which migration tool exists); state it in `challenge.md` under facts.
   - A question the user declines or answers "don't know" goes to **Unresolved** with what the plan must not assume. Do not drop it.
   - For database roles the questions must cover, unless the answer is already in the requirements: is a migration needed; does the role already exist; does it already have grants (which); which role has the privilege to create the role and grant permissions, and is it available in every environment; where the credential lives and how the old role is retired.
4. **Jira.** If `tickets.trackers` includes Jira and the answers add or change a database change (a migration, a role, a grant, a schema change), ask: is a ticket needed for the review of the database change (options: yes / no / the change is already covered by ticket <ask for key>). If yes, ask which project prefix the ticket gets: options are the configured `tickets.prefixes` plus Other. Never guess the prefix. Draft the ticket with `${SDLC_PLUGIN_ROOT}/templates/ticket.md` (context: run folder and the decisions), show it, and create it with the Atlassian tools only after the user confirms the draft; offer "create later" (the draft is saved to `<run>/tickets/db-change-review.md`). If creation fails, say so and save the draft there. When no Jira is connected, skip this step silently.
5. Write `<run>/challenge.md` from `${SDLC_PLUGIN_ROOT}/templates/challenge.md`: every decision with who chose it (always `user`), facts with sources, the work the answers added or ruled out, tickets, unresolved items. If the answers change a requirement or an acceptance criterion, update `requirements.md` accordingly and list the change under "Work added or ruled out". Do not change anything else.
6. Mark done: `state.py step --run <run> --step challenge --status done --note "<n> decisions, <m> unresolved"`. Show a five-line summary and the path. Later steps read `challenge.md`: the plan must include the work it adds and must not assume anything listed as unresolved (it lists those as open questions).

If there is nothing to challenge (a trivial change), say so in one line, write `challenge.md` with "No open decisions" and the reason, and mark the step done. Do not invent questions to look thorough.
