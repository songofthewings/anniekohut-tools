---
name: sdlc-commit
description: The `commit` step of the SDLC flow. Prepares the commit (the exact files and a message from the project's commit template) for gate G3, then, after the user chooses "commit for me" or "I'll commit", commits exactly those files or records the user's commits. Never commits before G3, never stages unrelated or pre-existing changes, never pushes. Normally called by /sdlc-run.
---

> *opencode port:* `$SDLC_PLUGIN_ROOT` (set in every Bash command) is the plugin's install directory. Read bundled files through Bash: `cat "$SDLC_PLUGIN_ROOT/<path>"`.

# Step `commit`

Helpers: `commit.py` under `${SDLC_PLUGIN_ROOT}/scripts/`, run with `python3 -I`. Add `--dry-run` to see commands without running them.

## 8.1 Prepare (no `--execute`)

1. `state.py step --run <run> --step commit --status running`.
2. `commit.py plan --project "$PWD" --run <run>`. It lists the files this run changed and leaves out files that were dirty before the run, machine files of the run folder, and likely secrets. If `empty`, mark the step failed with "nothing to commit" and stop. If `on_base_branch` is true, warn the user prominently: the commit would land on the base branch.
3. Draft the message from `vcs.commit_template` (or `${SDLC_PLUGIN_ROOT}/templates/commit.md`): subject at most 72 characters in the imperative, no trailing period, the ticket key as the template says, a body on why from `requirements.md`, not a file list: with `vcs.commit_format` `short` (the default when unset) the body is one short sentence of at most 100 characters, or none when the subject says it all; with `full` it is a few wrapped lines. Write it to `<run>/commit-message.txt`. Validate: `commit.py check --message-file <run>/commit-message.txt --key <ticket> --style <ticket-prefix|conventional|plain> --format <short|full>` and fix problems. Use the style that matches the template's subject line.
4. Write `<run>/commit.md`: branch, the files to include (each with one line on what changed), what was left out and why, the message. Mark step `commit` done. Show the user the files and the message in the reply. The driver asks G3: first the files and the message as a formatted block in the chat (files as a list in backticks, the message in a code block, left-out files with the reason, the branch, a warning if it is the base branch), then a short question ("Commit these 3 files to feat/x?") ending with the absolute path of `commit.md`.

Run folder files: when `docs.local.plans_in_git` is true (the default) the run's `.md` files (requirements, plan, review, report...) are in the list as `run_docs_included`, so the history of the change travels with it; `state.json`, `baseline.json`, `review.diff` and other machine files are never included. Say so in `commit.md`. When it is false the folder is git-ignored and does not appear. If the user wants them left out for this commit, pass `--exclude-run-docs`; if the user wants other files included or left out, adjust the list.

## 8.2 Execute (`--execute`, after G3)

Read the G3 decision with `state.py show --run <run>`.
- **commit-for-me**: `commit.py commit --project "$PWD" --run <run> --files <list from commit.md> --message-file <run>/commit-message.txt`. The script refuses unless G3 allows it, and stages only the listed files. Report the SHA. If a git hook rejects the commit, show the error and fix the cause (for example a formatter); do not bypass hooks (`--no-verify`) and do not amend. Create a new commit attempt after fixing.
- **user-commits**: show the exact commands (`git add -- <files>` and `git commit -F <run>/commit-message.txt`), then wait. When the user says they are done, run `commit.py record --project "$PWD" --run <run>` and report the SHAs.

Never push. Pushing is part of deploy (G4) or the pull request (G5).
