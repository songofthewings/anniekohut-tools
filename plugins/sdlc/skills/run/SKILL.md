---
name: run
description: Drive the SDLC flow for a ticket or a free-text requirement, from requirements through plan approval to implementation, verification, code review, commit, deploy, pull request, autotest guide and the done report (the steps are named by alias, see the table in the skill). Creates or resumes a run folder, runs each step in order, stops at gates for a decision, and records everything in state.json. Use to start new work or to continue an interrupted run.
argument-hint: "<ticket|text> [--resume] [--from STEP] [--to STEP] [--skip research,deploy-decision] [--yolo-gates=G1,G2]"
allowed-tools: Bash(python3 -I *), Read, Write, Edit, Grep, Glob, AskUserQuestion, Agent, Skill
---

# /sdlc:run

You are the driver. You run in the main session because gates need the user, and subagents cannot ask the user. State lives on disk, so any run can be resumed. Read `${CLAUDE_PLUGIN_ROOT}/docs/guidelines/gates.md` before the first gate.

## 0. Setup

1. Read the config values you need:
   ```
   python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/cfg.py" --project "$PWD" get docs.local.plans tickets.prefixes tickets.trackers tickets.primary vcs.base_branch gates.mode
   ```
   If this fails because there is no config, tell the user to run `/sdlc:init` and stop.
2. Parse `$ARGUMENTS`: the request (a ticket key like `ABC-123`, `#123`, or free text), and the flags `--resume`, `--from STEP`, `--to STEP`, `--skip LIST`, `--yolo-gates=LIST`.

## 1. New run or resume

- With `--resume`, or when the request matches an existing run folder, list open runs:
  `python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/state.py" list --plans-dir <plans>`.
  Pick the one matching the request, or the newest if none was given; if several plausible runs exist, ask the user which. If the run was stopped, run `state.py resume --run <dir>` and tell the user which gate will ask again.
- Otherwise create a run. If the request is a ticket key, fetch the ticket (title and body) with the Atlassian tools for Jira, or `gh issue view` for GitHub; if the fetch fails, say so and ask the user to paste the text. Choose a short title (at most 8 words), then:
  ```
  python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/state.py" new --plans-dir <plans> --ticket <KEY|omit> --title "<title>" --source "<request or ticket body>" [--from STEP --to STEP --skip LIST]
  ```
  If the ticket key does not match `tickets.prefixes` (or `#N` for GitHub), warn and ask whether to continue.
- Save the original request text into `<run>/request.md` (ticket body or the user's words), so later steps and later sessions can read it.
- Build the roster for the run, also when resuming (agents may have been added since):
  ```
  python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/roster.py" build --project "$PWD" --run <run>
  ```
  It writes `<run>/roster.json` (core agents plus the custom agents and skills found in the project, the user's `~/.claude` and installed plugins; with `extensions.roster: manual` only the ones the config names). Tell the user in one line which custom agents are available and which triggers exist. If `problems` is not empty (an agent named in the config is missing), say which and ask whether to continue without it or stop so they can fix the config (`/sdlc:init --section extensions`).

## 2. The loop

Repeat:

1. `python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/state.py" next --run <run>`
2. By `action`:
   - `step`: run the step (below), with its step hooks (section "Step hooks"). Mark it `running` before, and the step skill marks it `done` at the end. If it fails, mark it `failed` with a note and stop.
   - `gate`: ask the gate following `gates.md` (all six gates G1 to G6 are active; step `verify` asks the user itself when it runs out of attempts). Record the decision, then act on it. Every gate follows the "Asking" rules in `gates.md`: first print the details as a formatted markdown block in the chat, then ask a short question (at most three short lines, no markdown) that ends with the absolute path of the file with the details. For G1, do this in order, as two separate things: (1) read the `## Summary` block of `plan.md` (the newest revision's, if there are several) and print it verbatim as normal markdown text in your reply, not inside a code block, not shortened, not folded into the question, ending with its "More details" line that holds the absolute path of `plan.md`; (2) only then call `AskUserQuestion` with the short three-line question ("Approve this plan?", size and task count with the one fact that matters, "Full plan: <absolute path of plan.md>"). The options are Approve, Adjust, Stop; the dialog adds its own "Type something" and "Chat about this" entries, which are not ours. Never call `AskUserQuestion` for G1 before the summary has been printed in the same turn, and never print it again after. G1: `approve` continues, `adjust` reruns the step with the user's note, `stop` ends the session with a one-paragraph status and the resume command. G2: first run the triage (it prints the absolute path of `review.md` and a table of the findings before it asks anything; if it did not, print them yourself) (`Skill(skill: "sdlc:review", args: "<run> --triage")`), then ask G2: `done` continues, `loop-to-plan` runs `state.py revise-plan --run <run>` and goes back to step `plan`, `stop` ends the session. Offer `loop-to-plan` as the recommended option when a fix changes the design. G3 (after step `commit`, which shows the files and the message): `commit-for-me` runs `Skill(skill: "sdlc:commit", args: "<run> --execute")`, `user-commits` shows the commands, waits for the user and records the commits, `stop` ends the session. G4 (after step `deploy-decision`): ask `deploy` or `no` and, for `deploy`, which environment; `no` marks step `deploy` skipped with the note "deploy declined". Then run step `deploy` with `Skill(skill: "sdlc:deploy", args: "<run> --watch")`. G5 (after step `pr`): the options come from the `options` list that step `pr` recorded in `pr.md`. With no open PR for the branch they are `create-pr`, `no`, `stop`. When the branch already has an open PR #N they are `update-pr` and, only if it is possible, `new-branch-pr`, then `stop`: print the existing PR (number, title, link) and what the new commits are as a short block, then ask "PR #N already exists for this branch. How should this change reach review?" with `update-pr` worded as "Keep PR #N: add the new commits and update its title and description (Recommended)" and `new-branch-pr` as "Create a new branch with the new commits and open a PR from it into <PR branch>". Never offer `create-pr` when a PR exists. `create-pr`, `update-pr` and `new-branch-pr` all run `Skill(skill: "sdlc:pr", args: "<run> --execute")`; `no` continues without a PR. G6 (after step `autotest-guide`): `proceed` or `no` both continue to step `report`; `no` records that the guide was declined. The commit, deploy and PR gates always ask; the scripts also refuse the outward action when the gate is not recorded.
   - `done`: print the closing summary (below) and finish.
   - `stopped` / `failed`: report why and what the user can do.

### Steps

Steps are identified by their **alias** (the enum `Step` in `scripts/state.py`); the order is the `FLOW` list there. The `#` column is only the current position, which shifts when steps are added or split: use aliases in `--from`, `--to`, `--skip`, state and config. Numbers are accepted as positions.

| # | Alias | Skill | Notes |
|---|---|---|---|
| 1 | `analyze` | `sdlc:analyze` | Always. |
| 2 | `challenge` | `sdlc:challenge` | Skippable (`--skip challenge`) for trivial changes. Asks the user to decide what the requirements leave open; never assumes. |
| 3 | `research` | `sdlc:research` | Skippable. |
| 4 | `assess` | `sdlc:assess` | Always. |
| 5 | `plan` | `sdlc:plan` | Always. First asks the user to choose among 2 to 5 implementation options (or write their own), then writes the plan. Ends at gate G1. |
| 6 | `branch` | `sdlc:branch` | Always. Asks where the changes go, creates and switches to the branch, before any code is touched. |
| 7 | `implement` | `sdlc:implement` | Always. Refuses to start without the branch. Delegates by size. |
| 8 | `verify` | `sdlc:verify` | Always. Up to 3 fix attempts, then asks the user. |
| 9 | `review` | `sdlc:review` | Skippable (`--skip review`). Ends at gate G2. Fixes accepted at G2 are rebuilt and retested by `verify`. |
| 10 | `commit` | `sdlc:commit` | Always. Ends at gate G3. |
| 11 | `deploy-decision` | `sdlc:deploy` | Skippable. Skipped with `deploy` when there is no deploy provider. Ends at gate G4. |
| 12 | `deploy` | `sdlc:deploy --watch` | Runs only after G4 = `deploy`. A failure or timeout stops for the user; never retried silently. |
| 13 | `pr` | `sdlc:pr` | Skippable (`--skip pr`, no remote, no `gh`). Ends at gate G5. |
| 14 | `autotest-guide` | `sdlc:autotest-guide` | Skippable; skipped when `autotests.location` is `none`. Ends at gate G6. |
| 15 | `report` | `sdlc:report` | Always. Writes `report.md` and lists open items. |

Invoke a step with the Skill tool, passing the run folder as the argument, for example `Skill(skill: "sdlc:analyze", args: "<run>")`. If the Skill tool is not available, read the step's `SKILL.md` and follow it yourself.

## Step hooks

`extensions.step_hooks` lets the project run something before or after a step: keys `before_<step>` and `after_<step>`, where `<step>` is a step alias (`plan`, `implement`, `deploy`, ...). Numbers are accepted but are positions that shift when steps change. Before running a step (when its status is `pending`, not when resuming a `running` one), ask for the hooks and run them in order:

```
python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/roster.py" hooks --project "$PWD" --step <step> --when before
```

Do the same with `--when after` once the step is `done`. For every hook in the output:
- `type: run`: run `command` with the Bash tool from the project root (the user's permission prompt applies). Show the command before you run it.
- `type: agent`: spawn it with `invoke.subagent_type` (when `invoke.fallback` is true the agent has no copy for this host: spawn a generic subagent with the body of `invoke.prompt_file` as its instructions and record `invoke.log` in the run log); the brief is the absolute path of the run folder and `plan.md`, the step number and whether it runs before or after, never the chat history.
- `type: skill`: call `Skill(skill: <invoke.skill>, args: "<run>")`; with `invoke.fallback` read `invoke.follow_file` and follow it in the main session, recording `invoke.log`.
- `type: missing`: report it, and ask whether to continue without it or stop.

A hook that fails (non-zero exit, a failed agent) stops the run for the user: say what failed and offer to retry, to continue without it, or to stop. Hooks never replace gates and never approve one. Note each hook that ran in the step's `note` (`state.py step ... --note "hooks: before 1, after 1"`) so the report can list them. Steps that are skipped or outside the range run no hooks.

## Guard hooks

If the config has `gates.guard` or `gates.docs_guard`, the plugin's hooks block `git commit`, `git push`, `gh pr create`, `gh workflow run`, documentation writes outside `docs.write` and Confluence writes outside the configured subtree while this run is active. A block is not an error in the run: read the reason, ask the gate the reason names or choose a permitted path, and carry on. Do not try another command to get around a block, and do not write to `state.json` yourself to satisfy it. The step scripts (`commit.py`, `pr.py`, `deploy.py`) perform these actions after the gate and are not affected.

## 3. Autonomy

`--yolo-gates` and `gates.mode: relaxed` may auto-approve G1, G2 and G6 only (never G3, G4 or G5) if the user asked for it for this run. Record it with the note "auto-approved by mode". Auto-approving G2 means no triage: every finding stays `pending` and is listed as open in the summary. Never skip a gate silently.

## 4. Closing summary

Wording: a pull request is "open", "draft", or "not created". Never say a PR is "merged" or "merged in" unless `gh pr view --json state` says `MERGED` (the framework never merges, so this only happens if someone else did). Say "pushed" for commits on the remote and "committed" for local commits.

Show: ticket and title, size, plan revision, where `requirements.md`, `challenge.md`, `research.md`, `plan.md`, `implement.md`, `verify.md`, `review.md`, `commit.md`, `deploy.md`, `pr.md`, `autotest-guide.md` and `report.md` are, the branch, the commit SHAs, the deploy result, the PR link, the open items from `report.md`, the decision at G1, the review counts (kept, dropped, fixed, ticketed) and the decision at G2, the verify result and attempts used, and the resume command (`/sdlc:run --resume`).
