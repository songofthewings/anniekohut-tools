---
name: sdlc-pr
description: The `pr` step of the SDLC flow. Drafts the pull request (title and body from the project's PR template) for gate G5. When the branch already has an open PR, the choices are to update that PR (new commits plus a refreshed description) or to open a stacked PR from a new branch. After G5 it pushes, opens or updates the PR, and posts the AI review comment file if the review produced one, labelled as an AI review. Never pushes or opens a PR before G5. Normally called by /sdlc-run.
---

> *opencode port:* `$SDLC_PLUGIN_ROOT` (set in every Bash command) is the plugin's install directory. Read bundled files through Bash: `cat "$SDLC_PLUGIN_ROOT/<path>"`.

# Step `pr`

Helpers: `pr.py` under `${SDLC_PLUGIN_ROOT}/scripts/`, run with `python3 -I`. Add `--dry-run` to see commands without running them.

## 11.1 Prepare (no `--execute`)

1. `state.py step --run <run> --step pr --status running`. If the project has no GitHub remote (`git remote -v`) or `gh` is not installed, mark the step skipped with the reason and stop.
2. Write `<run>/pr.md`: line 1 is the title (include the ticket key when the project uses prefixes; check with `pr.py check --title "<t>" --key <key>`), then a blank line, then the body from `vcs.pr_template` (the repo's own `.github/pull_request_template.md` if the config points there, else `${SDLC_PLUGIN_ROOT}/templates/pr.md`). Fill every section from the run files: summary from `requirements.md`, changes from `plan.md` and the commits, testing from `verify.md` (real results), review notes from `review.md` (accepted findings, tickets created). Do not leave placeholders.
3. If `<run>/review-pr-comment.md` exists, note in `pr.md` below the body (outside the PR text, under a line `---- driver notes ----`) that it will be posted as a separate comment, and show the user its first lines.
4. Check for an open PR from this branch: `git fetch origin <branch>` (read only; ignore a failure), then `pr.py existing --project "$PWD" --branch <branch>`. If an open PR exists, record it right away so the report knows about it whatever G5 decides: `state.py set --run <run> pr_url=<url>`. Put the result in `pr.md` under the driver notes: `existing PR: #N <url> "<title>"` or `existing PR: none`, `unpushed commits: <n>`, and the `options` list it printed.
   - **No open PR:** the draft is for a new PR. G5 options: `create-pr`, `no`, `stop`.
   - **An open PR exists:** write the draft title and body so they describe the **whole** PR, not only this run: read the PR's current title and body from the `existing` output and merge this change into them (keep what is still true, add this change under its own lines in Changes and Testing, update the summary). Also keep a second, short draft that describes only this change, for a stacked PR. G5 options: `update-pr` (Recommended), `new-branch-pr` only if `new_branch_possible` is true (otherwise the `note` says why it cannot be offered), and `stop`. Do not offer `create-pr`: GitHub refuses a second PR from the same branch.
5. Mark step `pr` done and show title, base and head branch, and the body. The driver asks G5: first a formatted block in the chat (title, base and head, the body as markdown, the existing PR if any), then a short question that ends with the absolute path of `pr.md`.

## 11.2 Execute (`--execute`, after G5)

- **`no`**: mark nothing more; the report lists "no PR".
- **`create-pr`** (no PR existed):
  1. Push: `pr.py push --project "$PWD" --run <run> --branch <branch>` (skip if the branch is already on the remote at HEAD).
  2. Create: write the body (without driver notes) to `<run>/pr-body.md`, then `pr.py create --project "$PWD" --run <run> --title "<title>" --body-file <run>/pr-body.md --base <vcs.base_branch> --head <branch>` (add `--draft` if the user asked). It refuses unless G5 allows it and saves the URL in `state.json`.
- **`update-pr`** (keep PR #N and add this change to it):
  1. Push the new commits to the PR branch: `pr.py push ...` (skip if nothing is unpushed).
  2. Write the merged title and body (the whole-PR draft) to `<run>/pr-body.md`, then `pr.py update --project "$PWD" --run <run> --pr <N> --title "<title>" --body-file <run>/pr-body.md --previous-file <run>/pr-previous-body.md`. The script saves the old title and description to `pr-previous-body.md` before editing, so nothing is lost. Save the URL: `state.py set --run <run> pr_url=<url>`.
- **`new-branch-pr`** (stacked PR into the existing PR branch):
  1. Name a new branch from the pattern in `tickets.branch_pattern` (`branch.py name ...`) with this change's title, and make sure it differs from the PR branch and from any existing branch (`git rev-parse --verify` fails for a free name; add `-2` otherwise). `git switch -c <new>` from the current HEAD, and `state.py set --run <run> branch=<new>`. Do not touch or push the old branch.
  2. Push: `pr.py push ... --branch <new>`.
  3. Create: the body is the this-change-only draft. `pr.py create ... --base <old PR branch> --head <new>`. The PR shows only the commits that are not yet on the old branch, and it merges into that branch, not into `main`. Say so in the PR body's first line ("Stacked on #N").

- **AI review comment** (after any of the three): if `<run>/review-pr-comment.md` exists, show its full text once and ask for confirmation to post it. Post with `pr.py comment --project "$PWD" --run <run> --file <run>/review-pr-comment.md`. The script refuses a file that does not open with the "AI review comment" label. If the user declines, leave the file and say where it is.
4. Print the PR URL and its state in plain words: "PR #N is open and not merged; it waits for review and merge by you or your team." Never write "merged", "merged in" or "landed" about a PR. The framework never merges. When you mean that the branch has the changes, say "pushed to <branch>". Use "open" only for a PR you created and confirmed with `gh pr view <url> --json state -q .state`, and report that state as it is.
