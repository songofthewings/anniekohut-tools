---
name: sdlc-deploy
description: Steps `deploy-decision` and `deploy` of the SDLC flow. Step `deploy-decision` prepares the deploy decision (provider, environment, workflow) for gate G4, or skips both steps when there is no provider. Step `deploy`, after G4 = deploy, pushes the branch if needed, triggers the workflow, finds the run, watches it, and reports per-job results with auto-test jobs separate. Failures and timeouts are reported, never retried silently. Normally called by /sdlc-run.
---

> *opencode port:* `$SDLC_PLUGIN_ROOT` (set in every Bash command) is the plugin's install directory. Read bundled files through Bash: `cat "$SDLC_PLUGIN_ROOT/<path>"`.

# Steps `deploy-decision` and `deploy`: deploy

Helpers: `deploy.py`, `pr.py` (for the push) under `${SDLC_PLUGIN_ROOT}/scripts/`. Add `--dry-run` to `trigger` and `push` to only print the commands.

## Deploy only

To deploy without the rest of the flow, start a run that covers just these steps: `/sdlc-run "deploy <branch or description>" --from deploy-decision --to deploy`. Steps `analyze` to `commit` are recorded as skipped ("not in range"), and G4 still asks. When the run has no `branch` in `state.json` (it was not created by step `implement`), use the current branch: `git rev-parse --abbrev-ref HEAD`, then `state.py set --run <run> branch=<name>`. Commits to deploy are whatever the branch has on the remote; say which SHA (`git rev-parse HEAD`) will be used and warn when the working tree is dirty or HEAD is not pushed.

## Step `deploy-decision`: deploy decision (no `--watch`)

1. `state.py step --run <run> --step deploy-decision --status running`, then `deploy.py plan --project "$PWD"`.
2. If `provider` is `none` (or not configured): mark steps `deploy-decision` and `deploy` skipped with the note "no deploy provider" and stop.
3. Otherwise write `<run>/deploy.md`: provider, workflow, environments (default first), inputs, the command that would run, the branch (from `state.json`, or the current branch as described above) and the commits that would be deployed, and a reminder that the branch must be pushed. Mark step `deploy-decision` done. The driver asks G4 (the environment is confirmed there; ask which one if the user did not say, the default first).

If G4 is `no`, the driver marks step `deploy` skipped with the note "deploy declined".

## Step `deploy`: trigger and watch (`--watch`, after G4 = deploy)

1. `state.py step --run <run> --step deploy --status running`.
2. Make sure the commits are on the remote: `git status -sb` and `git rev-parse HEAD`. If the branch is not pushed or is behind, ask to push, then `pr.py push --project "$PWD" --run <run> --branch <branch>` (allowed by G4 = deploy).
3. `deploy.py trigger --project "$PWD" --run <run> --env <env> --ref <branch>`. It refuses unless G4 is `deploy`.
4. Find the run: `deploy.py locate --project "$PWD" --run <run> --ref <branch> --sha <HEAD sha>` (with `--run` the script saves the id as `deploy_run_id` in `state.json` itself; check `saved_to_state` in the output); if not found, wait a few seconds and retry up to 6 times. If it is never found, report that and stop; do not trigger again.
5. `deploy.py watch --run-id <id> --timeout-min <deploy.watch.timeout_min>`. For `custom` providers, poll `deploy.status_command` yourself on the same interval.
6. `deploy.py report --run-id <id> --job-pattern <deploy.auto_tests.job_pattern>`; for tests in another repo, add `--repo <deploy.auto_tests.repo>` and report that run separately.
7. Append the result to `<run>/deploy.md`: conclusion, per-job table, auto-test jobs separately, failing job names, the run URL.
   - Success: mark step `deploy` done.
   - Failure or timeout: mark step `deploy` **failed** with a one-line note, show the failing jobs, and ask the user what to do (investigate, rerun by hand, stop). Never rerun or retry on your own.
