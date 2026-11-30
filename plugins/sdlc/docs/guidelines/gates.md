# Gate protocol

A gate is a point where the flow stops and a person decides. Every skill that reaches a gate follows this protocol, so gates behave the same everywhere.

## Asking

Ask with `AskUserQuestion`: one question, 2 to 4 options, the recommended option first and marked "(Recommended)". The question must stand on its own, because the dialog can hide what was printed before it and has no room for long text. Put in it: what is being decided, a summary of the content in a few lines (for a plan: what changes, the approach, the tasks, the main risk; for a commit: the files and the message; for a PR: title, base and head), and **the absolute path of the file with the full details** with the words "more details in <path>". Never use a relative path and never ask "approve the plan?" without the summary. If the tool is not available (for example in a non-interactive run, or on a host without it), ask the same question as a numbered list in plain text and wait for the reply. Never continue past a gate on a guess.

## Recording

Record every decision before acting on it:

```
python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/state.py" gate --run <run-dir> --gate <G> --decision <d> [--note "<why>"]
```

The state file keeps the full history of decisions with timestamps. A gate can only be recorded after the step before it is `done`.

## Gates

| Gate | After step | Decisions | Passes on |
|---|---|---|---|
| G1 | 4 plan | `approve`, `adjust`, `stop` | `approve` |
| G2 | 7 review | `done`, `loop-to-plan`, `stop` | `done` |
| G3 | 8 commit | `commit-for-me`, `user-commits`, `stop` | the first two |
| G4 | 9 deploy decision | `deploy`, `no`, `stop` | `deploy`, `no` |
| G5 | 11 pull request | `create-pr`, `no`, `stop` | `create-pr`, `no` |
| G6 | 12 autotest guide | `proceed`, `no`, `stop` | `proceed`, `no` |

- `adjust` reopens the gated step. Redo it with the user's note, then ask again.
- `stop` ends the run for now. The run folder keeps everything, and `/sdlc:run --resume` continues at the same gate.
- `loop-to-plan` (G2) runs `state.py revise-plan`, which appends a revision to `plan.md` and reruns steps 4 to 7. Never overwrite earlier plan text.

## Autonomy

`gates.mode: relaxed` in the config, or `--yolo-gates=<list>`, may skip G1, G2 and G6 only when the user asked for it for this run. G3, G4 and G5 (commit, deploy, pull request) always ask. Each skipped gate is still recorded, with the note "auto-approved by mode".

## Rules for step skills

- Do the step, write its output file, and set the step `done` with `state.py step`. The driver, not the step skill, asks the gate.
- A step run alone (`/sdlc:review`) with no active run works on the current diff and does not create state.
- G2 triage decisions per finding: fix, accept, pr-comment, ticket, dismiss. `pr-comment` writes `<run>/review-pr-comment.md`, labelled as an AI review comment; the PR step posts it only after G5 and the user's confirmation of the text.
