---
name: pr
description: Step 11 of the SDLC flow. Drafts the pull request (title and body from the project's PR template) for gate G5, then after "create PR" pushes the branch, opens the PR, and posts the AI review comment file if the review produced one, labelled as an AI review. Never pushes or opens a PR before G5. Normally called by /sdlc:run.
argument-hint: "<run-folder> [--execute]"
allowed-tools: Bash(python3 -I *), Bash(git *), Bash(gh *), Read, Write, Edit, Grep, Glob, AskUserQuestion
---

# Step 11: pull request

Helpers: `pr.py` under `${CLAUDE_PLUGIN_ROOT}/scripts/`, run with `python3 -I`. Add `--dry-run` to see commands without running them.

## 11.1 Prepare (no `--execute`)

1. `state.py step --run <run> --step 11 --status running`. If the project has no GitHub remote (`git remote -v`) or `gh` is not installed, mark the step skipped with the reason and stop.
2. Write `<run>/pr.md`: line 1 is the title (include the ticket key when the project uses prefixes; check with `pr.py check --title "<t>" --key <key>`), then a blank line, then the body from `vcs.pr_template` (the repo's own `.github/pull_request_template.md` if the config points there, else `${CLAUDE_PLUGIN_ROOT}/templates/pr.md`). Fill every section from the run files: summary from `requirements.md`, changes from `plan.md` and the commits, testing from `verify.md` (real results), review notes from `review.md` (accepted findings, tickets created). Do not leave placeholders.
3. If `<run>/review-pr-comment.md` exists, note in `pr.md` below the body (outside the PR text, under a line `---- driver notes ----`) that it will be posted as a separate comment, and show the user its first lines.
4. Mark step 11 done and show title, base and head branch, and the body. The driver asks G5.

## 11.2 Execute (`--execute`, after G5)

If G5 is `no`, mark nothing more; the report lists "no PR". If `create-pr`:
1. Push: `pr.py push --project "$PWD" --run <run> --branch <branch>` (skip if the branch is already on the remote at HEAD).
2. Create: write the body (without driver notes) to `<run>/pr-body.md`, then `pr.py create --project "$PWD" --run <run> --title "<title>" --body-file <run>/pr-body.md --base <vcs.base_branch> --head <branch>` (add `--draft` if the user asked). It refuses unless G5 is `create-pr` and saves the URL in `state.json`.
3. AI review comment: if `<run>/review-pr-comment.md` exists, show its full text once and ask for confirmation to post it. Post with `pr.py comment --project "$PWD" --run <run> --file <run>/review-pr-comment.md`. The script refuses a file that does not open with the "AI review comment" label. If the user declines, leave the file and say where it is.
4. Print the PR URL and its state in plain words: "PR #N is open and not merged; it waits for review and merge by you or your team." Never write "merged", "merged in" or "landed" about a PR. The framework never merges. When you mean that the branch has the changes, say "pushed to <branch>". Use "open" only for a PR you created and confirmed with `gh pr view <url> --json state -q .state`, and report that state as it is.
