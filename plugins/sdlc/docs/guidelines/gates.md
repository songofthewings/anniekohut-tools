# Gate protocol

A gate is a point where the flow stops and a person decides. Every skill that reaches a gate follows this protocol, so gates behave the same everywhere.

## Asking

Ask with `AskUserQuestion`: one question, 2 to 4 options, the recommended option first and marked "(Recommended)". If the tool is not available (for example in a non-interactive run, or on a host without it), ask the same question as a numbered list in plain text and wait for the reply. Never continue past a gate on a guess.

### Two places, two jobs

The dialog shows the question in bold, as one block, with no formatting, so long text there is hard to read. The chat above it renders markdown. Use each for what it does well:

1. **In the chat, before the question: the details, formatted.** Print a short markdown block: a heading, bullets or a small table, the key facts in bold, file paths in backticks, and the **absolute path** of the file with the full details on its own last line ("Full plan: `/abs/path/plan.md`"). Keep it to what the person needs to decide: for a plan, what changes, the approach, the tasks, the main risk; for a commit, the files and the message; for a PR, title, base and head; for review findings, a table of ID, severity, location, title and fix.
   Print the block as plain markdown in your reply, never inside a code fence, and print it in the same turn immediately before calling `AskUserQuestion`, even when an earlier step already showed it. If the block is missing when you are about to ask, stop and print it first; a question without the details above it is a defect.
2. **In the dialog: a short question that still stands alone**, because the dialog can cover or hide what was printed before. At most three short lines, each on its own line:
   - line 1: the decision as a clear question ("Approve this plan?", "How should this change reach review?");
   - line 2: the one or two facts that matter, in plain words ("Size S, 2 tasks. Output goes to stderr only; stdout and exit codes stay as they are.");
   - line 3: where the details are ("Full plan: /abs/path/plan.md").
   No paragraphs, no lists, no markdown in the question. The question text must not repeat the chat block.

Option labels are one to four words. Each description is one sentence that says what happens next ("Continue to implementation", "Push the new commits and refresh the PR description"). When a choice needs more explaining, put the explanation in the chat block, not in the option text.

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
| G5 | 11 pull request | `create-pr`, `update-pr`, `new-branch-pr`, `no`, `stop` | `create-pr`, `update-pr`, `new-branch-pr`, `no` |
| G6 | 12 autotest guide | `proceed`, `no`, `stop` | `proceed`, `no` |

- G5 depends on the branch: with no open PR the options are `create-pr`, `no`, `stop`; when the branch already has an open PR they are `update-pr` (push the new commits, refresh the PR title and description, previous text saved in the run folder), `new-branch-pr` (new branch with the new commits, stacked PR into the existing PR branch; only when commits exist that are not on that branch yet), and `stop`. `create-pr` is never offered when a PR exists.
- `adjust` reopens the gated step. Redo it with the user's note, then ask again.
- `stop` ends the run for now. The run folder keeps everything, and `/sdlc:run --resume` continues at the same gate.
- `loop-to-plan` (G2) runs `state.py revise-plan`, which appends a revision to `plan.md` and reruns steps `plan` to `review`. Never overwrite earlier plan text.

## Autonomy

`gates.mode: relaxed` in the config, or `--yolo-gates=<list>`, may skip G1, G2 and G6 only when the user asked for it for this run. G3, G4 and G5 (commit, deploy, pull request) always ask. Each skipped gate is still recorded, with the note "auto-approved by mode".

## Rules for step skills

- Do the step, write its output file, and set the step `done` with `state.py step`. The driver, not the step skill, asks the gate.
- A step run alone (`/sdlc:review`) with no active run works on the current diff and does not create state.
- G2 triage decisions per finding: fix, accept, pr-comment, ticket, dismiss. `pr-comment` writes `<run>/review-pr-comment.md`, labelled as an AI review comment; the PR step posts it only after G5 and the user's confirmation of the text.

## Guard hooks

Two hooks ship with the plugin and back the gates up. They act only in a project whose config turns them on (`gates.guard`, `gates.docs_guard`, set by `/sdlc:init --section autonomy`, on by default) and only while a run is active: its folder is under `docs.local.plans`, it is not finished or stopped, and `state.json` changed in the last 24 hours.

- **Gate guard** (Bash): refuses `git commit` unless G3 is `commit-for-me`, `git push` unless G5 is `create-pr`, `update-pr` or `new-branch-pr` or G4 is `deploy`, `gh pr create` unless G5 is `create-pr` or `new-branch-pr`, and `gh workflow run` unless G4 is `deploy`. `--dry-run` forms and commands for another repository pass. The step scripts do these actions themselves after the gate, so they are not blocked.
- **Docs write guard** (Write, Edit, NotebookEdit, Confluence tools): refuses documentation files (`.md`, `.mdx`, `.rst`, `.adoc`) that match no pattern in `docs.write`, with these exceptions: the run folders, `.sdlc/`, `.claude/`, `.github/`, `CLAUDE.md` and `AGENTS.md`, and anything outside the project. Code and data files are never touched. A Confluence write is refused unless the page it names is `docs.confluence.parent_page_id` or a page recorded for the run (`state.py add --run <run> --field confluence_pages --value <id>`, only after checking that the page is inside the subtree), and always when `docs.confluence.enabled` is false.

A block is a decision to ask or to choose another path, not something to work around: do not rewrite the command, and do not edit `state.json` to satisfy the guard. The guards read the text of the call; they do not follow scripts, aliases or shell expansion, and a shell write to a docs file is not seen. They are a guard against accidents, not a security boundary. A guard that fails internally never blocks. `SDLC_GUARD=off` in the environment before starting Claude switches both off for that session.

### Known limits of the guards

- **Reads text only.** The gate guard sees the command string. A commit or push hidden in a script, an alias, a function or shell expansion is not seen. The command line is split the way a shell would: quoted text, comments and heredoc bodies are data (a commit message that mentions `git push` is not a push), while `$(...)`, backticks, `bash -c '...'`, `eval` and commands after `sudo`/`env` are looked at, on a best-effort basis.
- **Shell writes are not seen.** The docs guard covers Write, Edit, NotebookEdit and Confluence tools. `echo > docs/x.md` through Bash passes.
- **Active run means:** not finished, not stopped, and `state.json` updated in the last 24 hours. A run left open for longer stops being guarded; a run stopped with `stop` is never guarded.
- **Docs only.** Files other than `.md`, `.mdx`, `.rst` and `.adoc` are never checked. `README.md` is a documentation file: it is blocked unless `docs.write` lists it.
- **`git commit` needs `commit-for-me`.** With G3 = `user-commits` the guard blocks a commit made through Claude; you commit in your own terminal.
- **Confluence subtree is not verified by the hook.** It cannot look up a page's ancestors. It checks the page ID against `parent_page_id` and the IDs recorded in `state.json`; recording an ID is a manual step after checking, and nothing stops a run from recording a wrong one.
- **Only the enabled guards act.** A config without `gates.guard` or `gates.docs_guard` (anything written before this version) has both off.

