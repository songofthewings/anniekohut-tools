---
name: run
description: Drive the SDLC flow for a ticket or a free-text requirement, from requirements through plan approval to implementation and verification (steps 1 to 6; later steps are added in later versions). Creates or resumes a run folder, runs each step in order, stops at gates for a decision, and records everything in state.json. Use to start new work or to continue an interrupted run.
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
   - `gate`: ask the gate following `gates.md` (G1 is the only gate in this version; step 6 asks the user itself when it runs out of attempts). Record the decision, then act on it: `approve` continues, `adjust` reruns the step with the user's note, `stop` ends the session with a one-paragraph status and the resume command.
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
| 7 to 13 | not available yet | After step 6 is done, tell the user the code is built and tested, and that review, commit, deploy, PR and report arrive in later versions. Print the run folder, the branch, and `git status --short`. Do not commit. Stop. |

Invoke a step with the Skill tool, passing the run folder as the argument, for example `Skill(skill: "sdlc:analyze", args: "<run>")`. If the Skill tool is not available, read the step's `SKILL.md` and follow it yourself.

## 3. Autonomy

`--yolo-gates` and `gates.mode: relaxed` may auto-approve G1 only if the user asked for it for this run. Record it with the note "auto-approved by mode". Never skip a gate silently.

## 4. Closing summary

Show: ticket and title, size, plan revision, where `requirements.md`, `research.md`, `plan.md`, `implement.md` and `verify.md` are, the branch, the decision at G1, the verify result and attempts used, and the resume command (`/sdlc:run --resume`).
