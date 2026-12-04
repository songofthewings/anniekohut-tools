---
name: review
description: The `review` step of the SDLC flow. Reviews the changes of a run (or the current diff, a branch, or a PR number when run alone) with parallel lenses (correctness, security, style, tests), checks every finding with an adversarial pass, and writes review.md. With --triage it walks the user through each finding (fix, accept, ticket, dismiss), applies fixes and creates tickets. Normally called by /sdlc:run, which then asks gate G2.
argument-hint: "[run-folder] [--triage] [--target diff|branch:<name>|pr:<n>] [--post]"
allowed-tools: Bash(python3 -I *), Bash(git *), Bash(gh *), Read, Write, Edit, Grep, Glob, AskUserQuestion, Agent
---

# Step `review`

Input in `$ARGUMENTS`: a run folder, or nothing. With no run, review the current diff and do not create state; write `review.md` and `review-findings.json` to a temp dir and print the path. `--target branch:<name>` reviews that branch against the base branch, `pr:<n>` reviews the PR diff (`gh pr diff <n>`); post to the PR only with `--post` and only after the user confirms the text.

Helpers: `review_scope.py` (scope, style guide paths) and `review_report.py` (render, check, tally, decide), both under `${CLAUDE_PLUGIN_ROOT}/scripts/`, run with `python3 -I`.

## 7.1 Scope

1. With a run: `state.py step --run <run> --step review --status running`.
2. `review_scope.py scope --project "$PWD" [--run <run>]`. This lists files changed by this work, leaves out files that were dirty before the run (`baseline.json`), groups them by language, and writes `<run>/review.diff`.
3. If `empty` is true: write a one-line `review.md` ("Nothing to review"), mark the step done, and stop.
4. Read `.sdlc/config.yaml` values `review.adversarial_pass` (default true), `review.extra_reviewers`, `review.tools`.

## 7.2 Tools first

Run the build and lint so reviewers see facts, not guesses: `run_checks.py --project "$PWD" --only build,lint` (add `--run` only if you do not want to append to `verify.md`; do not pass it here). Also run any `review.tools.<language>` commands for the languages found. Keep the output short; put the failing lines in the `tool_results` text of the findings file. A failing build is itself a finding (critical, correctness) unless verify just passed.

## 7.3 Style guides

`review_scope.py styleguide --project "$PWD" --languages <found>` gives the guide per language: `bundled` (our rule-ID checklist, which points to the official standard), `project:<path>` (the project's own), or `external:<name>` (a vetted third-party skill; use it only if it is installed, otherwise fall back to bundled and say so). Pass the paths to the style reviewer. If a language has no guide, the style lens skips it.

## 7.4 Lenses in parallel

Spawn one `sdlc:reviewer` per lens in a single message so they run concurrently: `correctness`, `security`, `style`, `tests`. Give each: the lens, `<run>/review.diff`, the file list, `requirements.md` and `plan.md` paths (if a run), the style guide paths (style lens), and the tool output. Add one agent per name in `review.extra_reviewers` (a `<scope>:<name>` reference; `roster.py resolve --project "$PWD" --ref <ref>` gives the `subagent_type`) and per trigger that matches the changed files: `python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/roster.py" select --project "$PWD" --step review --files <changed files, comma separated>` lists them in `triggered`, each with `invoke.subagent_type` for the Agent tool (when `invoke.fallback` is true, spawn a generic subagent with the body of `invoke.prompt_file` as its instructions and put `invoke.log` in the review summary); if an agent is not found, say so in the summary and continue without it. Give each the same inputs and the instruction to return findings in the same JSON shape.

Skip the `tests` lens only when the diff contains no code. Merge the arrays; if two findings share a location and a root cause, keep the one with more evidence. Number them `F1..Fn`. Give each `verification: "unverified"` and `decision: "pending"`. If any reviewer returned something that is not valid JSON, re-ask that reviewer once, then continue without it and say so in the summary.

## 7.5 Adversarial pass

If `review.adversarial_pass` is true and there are findings: split them into groups of at most 8 and spawn one `sdlc:review-verifier` per group in parallel, with the diff path. Apply each result: `confirmed` keeps the finding, `downgraded` sets the new severity, `dropped` sets `verification: "dropped"`; copy the `note` to `verify_note`. Show `extra` hints to the user only if they are clearly worth a look. When the pass is off, leave `verification` as `unverified`.

## 7.6 Write review.md

Write the findings file to `<run>/review-findings.json` with `title`, `scope` (base and file count), `languages`, `tool_results`, `summary` (two or three sentences), and `findings`. Validate and render:

```
python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/review_report.py" check  --findings <run>/review-findings.json
python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/review_report.py" render --findings <run>/review-findings.json --out <run>/review.md
```

If a review already exists (loop from G2), keep the old one as `review.<n>.md` first. Mark the step done. Show the user: counts by severity, how many findings the adversarial pass dropped or downgraded, and the **absolute path** of `review.md` (resolve it, for example with `cd <run> && pwd`), plus a one-line table of every kept finding: ID, severity, `file:line`, title. The user decides on findings they can read, so never show only a count. The driver asks G2 next.

## 7.7 Triage (`--triage`)

Run this when the driver is at G2. Read `review-findings.json`. Start by printing, in the chat and not inside a question: the absolute path of `review.md` ("Full details are in <path>; open it to read the evidence for each finding") and the table of kept findings (ID, severity, `file:line`, title, suggested fix in a few words). The question dialog can hide earlier output and has no room for long text, so every question must stand on its own.

Go through the kept findings, most severe first, one finding at a time or a group of similar findings together (same rule ID, same file). For each ask, print a formatted block in the chat first, then ask a short question.

The chat block, per finding:

```
### F2 · nit · `tests/test_check_modules.py:131`
**What:** <title>
**Evidence:** <one or two sentences>
**Suggested fix:** <one or two sentences>
```

The `AskUserQuestion` text is at most three short lines, no markdown: line 1 names the findings and the place ("F2 and F3, both nits in tests/test_check_modules.py. What should happen?"), line 2 says in a few words what the fixes are ("Add the missing test cases; assert the full CLI stdout."), line 3 gives the path ("Details: <absolute path of review.md>, sections F2 and F3"). Never ask about "the code findings" or "F3 and F4" without naming the place. Options: **Fix now (Recommended for critical and major)**, **Accept**, **Add to PR comment**, **Create a ticket**, **Dismiss**. When a group has mixed answers, the user can pick "Other" and say, for example, "F3 fix, F4 ticket"; record each finding separately.
- **Fix now**: collect them. When all are decided, apply the fixes: S yourself, M and L through `sdlc:implementer` with the finding text and the plan path. If a fix changes the design (new interface, different approach, touches files outside the plan), stop and tell the user: recommend `loop-to-plan` and let the driver run `state.py revise-plan`. Otherwise, after fixes, rerun step `verify` (`/sdlc:verify`) so the fixes are built and tested, then re-render `review.md`.
- **Ticket**: render `${CLAUDE_PLUGIN_ROOT}/templates/ticket.md` with context "review finding Fn of run <folder>", the evidence, and the fix as the proposed change. Show the draft and ask for confirmation, then create it with the configured tracker (`tickets.primary`): Jira through the Atlassian tools, GitHub with `gh issue create`. Record the key with `--ticket`. If creation fails, say so, keep the decision as `ticket` with a note, and put the draft in `<run>/tickets/Fn.md`.
- **Add to PR comment**: record `--decision pr-comment`. Nothing is posted now. When triage is finished, write the file with `review_report.py pr-comment --findings <file> --out <run>/review-pr-comment.md` (re-run it after any later change). It starts with a line saying it is an AI review comment, so a reader cannot take it for a human review. The PR step (11) reads this file, shows it to the user, and posts it with `gh pr comment` only after G5 is `create-pr` and the user confirms the text; if there is no PR step in this version, tell the user the file is ready to paste.
- **Accept** and **Dismiss**: ask for a one-line reason only for critical and major findings and store it with `--note`.

When no finding is `pending`, re-render `review.md` and report the decision counts. The driver records G2.
