---
name: run
description: Drive the SDLC flow for a ticket or a free-text requirement, from requirements through plan approval to implementation, verification, code review, commit, deploy, pull request, autotest guide and the done report (steps 1 to 13; later steps are added in later versions). Creates or resumes a run folder, runs each step in order, stops at gates for a decision, and records everything in state.json. Use to start new work or to continue an interrupted run.
argument-hint: "<ticket|text> [--resume] [--from N] [--to N] [--skip 2,9] [--yolo-gates=G1,G2]"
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
2. Parse `$ARGUMENTS`: the request (a ticket key like `ABC-123`, `#123`, or free text), and the flags `--resume`, `--from N`, `--to N`, `--skip LIST`, `--yolo-gates=LIST`.

## 1. New run or resume

- With `--resume`, or when the request matches an existing run folder, list open runs:
  `python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/state.py" list --plans-dir <plans>`.
  Pick the one matching the request, or the newest if none was given; if several plausible runs exist, ask the user which. If the run was stopped, run `state.py resume --run <dir>` and tell the user which gate will ask again.
- Otherwise create a run. If the request is a ticket key, fetch the ticket (title and body) with the Atlassian tools for Jira, or `gh issue view` for GitHub; if the fetch fails, say so and ask the user to paste the text. Choose a short title (at most 8 words), then:
  ```
  python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/state.py" new --plans-dir <plans> --ticket <KEY|omit> --title "<title>" --source "<request or ticket body>" [--from N --to N --skip LIST]
  ```
  If the ticket key does not match `tickets.prefixes` (or `#N` for GitHub), warn and ask whether to continue.
- Save the original request text into `<run>/request.md` (ticket body or the user's words), so later steps and later sessions can read it.

## 2. The loop

Repeat:

1. `python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/state.py" next --run <run>`
2. By `action`:
   - `step`: run the step (below). Mark it `running` before, and the step skill marks it `done` at the end. If it fails, mark it `failed` with a note and stop.
   - `gate`: ask the gate following `gates.md` (all six gates G1 to G6 are active; step 6 asks the user itself when it runs out of attempts). Record the decision, then act on it. Every gate question follows the "Asking" rules in `gates.md`: a short summary and the absolute path of the file with the details. For G1 take the summary from the `## Summary` block of `plan.md` (what, approach, tasks, risks) and end the question with "Full plan: <absolute path of plan.md>". G1: `approve` continues, `adjust` reruns the step with the user's note, `stop` ends the session with a one-paragraph status and the resume command. G2: first run the triage (it prints the absolute path of `review.md` and a table of the findings before it asks anything; if it did not, print them yourself) (`Skill(skill: "sdlc:review", args: "<run> --triage")`), then ask G2: `done` continues, `loop-to-plan` runs `state.py revise-plan --run <run>` and goes back to step 4, `stop` ends the session. Offer `loop-to-plan` as the recommended option when a fix changes the design. G3 (after step 8, which shows the files and the message): `commit-for-me` runs `Skill(skill: "sdlc:commit", args: "<run> --execute")`, `user-commits` shows the commands, waits for the user and records the commits, `stop` ends the session. G4 (after step 9): ask `deploy` or `no` and, for `deploy`, which environment; `no` marks step 10 skipped with the note "deploy declined". Then run step 10 with `Skill(skill: "sdlc:deploy", args: "<run> --watch")`. G5 (after step 11): `create-pr` runs `Skill(skill: "sdlc:pr", args: "<run> --execute")`; `no` continues without a PR. G6 (after step 12): `proceed` or `no` both continue to step 13; `no` records that the guide was declined. The commit, deploy and PR gates always ask; the scripts also refuse the outward action when the gate is not recorded.
   - `done`: print the closing summary (below) and finish.
   - `stopped` / `failed`: report why and what the user can do.

### Steps

| Step | Skill | Notes |
|---|---|---|
| 1 | `sdlc:analyze` | Always. |
| 2 | `sdlc:research` | Skippable. Skip it by default for size S requests only if the user passed `--skip 2`. |
| 3 | `sdlc:assess` | Always. |
| 4 | `sdlc:plan` | Always. Ends at gate G1. |
| 5 | `sdlc:implement` | Always. Asks about the branch first. Delegates by size. |
| 6 | `sdlc:verify` | Always. Up to 3 fix attempts, then asks the user. |
| 7 | `sdlc:review` | Skippable (`--skip 7`). Ends at gate G2. Fixes accepted at G2 are rebuilt and retested by step 6. |
| 8 | `sdlc:commit` | Always. Ends at gate G3. |
| 9 | `sdlc:deploy` | Skippable. Skipped with 10 when there is no deploy provider. Ends at gate G4. |
| 10 | `sdlc:deploy --watch` | Runs only after G4 = `deploy`. A failure or timeout stops for the user; never retried silently. |
| 11 | `sdlc:pr` | Skippable (`--skip 11`, no remote, no `gh`). Ends at gate G5. |
| 12 | `sdlc:autotest-guide` | Skippable; skipped when `autotests.location` is `none`. Ends at gate G6. |
| 13 | `sdlc:report` | Always. Writes `report.md` and lists open items. |

Invoke a step with the Skill tool, passing the run folder as the argument, for example `Skill(skill: "sdlc:analyze", args: "<run>")`. If the Skill tool is not available, read the step's `SKILL.md` and follow it yourself.

## 3. Autonomy

`--yolo-gates` and `gates.mode: relaxed` may auto-approve G1, G2 and G6 only (never G3, G4 or G5) if the user asked for it for this run. Record it with the note "auto-approved by mode". Auto-approving G2 means no triage: every finding stays `pending` and is listed as open in the summary. Never skip a gate silently.

## 4. Closing summary

Wording: a pull request is "open", "draft", or "not created". Never say a PR is "merged" or "merged in" unless `gh pr view --json state` says `MERGED` (the framework never merges, so this only happens if someone else did). Say "pushed" for commits on the remote and "committed" for local commits.

Show: ticket and title, size, plan revision, where `requirements.md`, `research.md`, `plan.md`, `implement.md`, `verify.md`, `review.md`, `commit.md`, `deploy.md`, `pr.md`, `autotest-guide.md` and `report.md` are, the branch, the commit SHAs, the deploy result, the PR link, the open items from `report.md`, the decision at G1, the review counts (kept, dropped, fixed, ticketed) and the decision at G2, the verify result and attempts used, and the resume command (`/sdlc:run --resume`).
