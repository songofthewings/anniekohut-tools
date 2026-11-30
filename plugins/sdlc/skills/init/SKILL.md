---
name: init
description: Configure the SDLC framework for the current project. An interview wizard that detects languages, build tool, ticket prefixes and commit style, proposes defaults, and writes .sdlc/config.yaml, templates and a small managed CLAUDE.md block after showing a diff. Use once per project, or with --section to redo one part.
argument-hint: "[--section identity|tracker|docs|build|deploy|conventions]"
allowed-tools: Bash(python3 -I *), Bash(git *), Bash(gh *), Bash(jq *), Read, AskUserQuestion
---

# /sdlc:init

Interview the user, then let the script write the files. You never hand-write `.sdlc/config.yaml`: the script merges detected defaults and the answers, validates against the schema, and writes.

Rules:
- Detect first, propose, then ask the user to confirm. Ask in small groups (at most 4 questions per `AskUserQuestion` call). If `AskUserQuestion` is not available in this context, ask the same questions as a numbered list in plain text.
- Put the recommended option first and mark it "(Recommended)".
- Change nothing outside `.sdlc/`, the docs directories named in the config, `.gitignore` and the managed block in `CLAUDE.md` (and `AGENTS.md` for Codex), and only after the user has seen the diff.
- Secrets never go in the config. Machine-specific values (a local tool path such as the Maven location) go under `_local.tools` in the answers, which writes `.sdlc/config.local.yaml`.
- If `$ARGUMENTS` contains `--section NAME`, run only the matching step below and pass `--section NAME` to the script. Mapping: identity=step 1, tracker=step 2, docs=step 3, build=step 4, conventions=step 6, deploy=defaults only (see "Not yet interactive").

## Step 0. Preflight

Run `python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/doctor.py" --project "$PWD" --json --skip-tools` only if a config exists. Always run the tool check:

```
python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/doctor.py" --project "$PWD" --json
```

Ignore the "config not found" error at this point. For each missing tool, show the `fix` command and run it only if the user approves. For the Atlassian/Confluence connector, point to `/mcp`; do not try to install it. If this is not a git repository, stop and say so.

If `.sdlc/config.yaml` already exists and there is no `--section`, ask whether to redo one section (preferred), start over with `--force`, or cancel.

## Detection

Run once and keep the JSON:

```
python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/detect.py" --project "$PWD"
```

## Step 1. Identity

First ask which agent host the project uses, as a single-choice question:
1. **Claude Code (Recommended)**: `host: claude`. Instructions go to `CLAUDE.md`.
2. Codex (experimental): `host: codex`. Instructions go to `AGENTS.md`. Codex support has not been tested end to end yet; say so.
3. Both: `host: both`. The managed block goes to both files.

Answers key: `host`. For Codex or both, tell the user that model names for Codex are set later in `models_codex` (free-form ids per role) and that the permissions allowlist snippet in step 11 is shown for Claude Code only.

Then show the detected name, languages and build files. Ask the user to confirm or correct the project name and languages (`java`, `python`, `php`). If nothing was detected, ask for them.
Answers keys: `project.name`, `project.languages`, optional `project.description`.

## Step 2. Tracker

Propose from detection: `git.ticket_prefixes`, a tracker, and the branch pattern. Ask:
1. Which trackers: Jira (Recommended, matches the recommended `PROJ-123:` commit style), GitHub Issues, both, or none.
2. Which is primary (where new tickets are created), when more than one.
3. Ticket prefixes (offer the detected ones). GitHub Issues keys are `#123` and need no prefix.
4. Jira site (for example `example.atlassian.net`) and default project, when Jira is used.
5. Branch pattern (default `{type}/{key}-{slug}`).

Answers keys: `tickets.trackers`, `tickets.primary`, `tickets.prefixes`, `tickets.jira.site`, `tickets.jira.default_project`, `tickets.branch_pattern`.

## Step 3. Docs

Ask "Where may the framework read and write docs?" with these options, in this order:
1. **Local + Confluence (Recommended)**: local directory (default `docs`, plans in `docs/plans`, decisions in `docs/decisions`) plus Confluence. Then ask for the site, the space key and the parent page ID. Writes are limited to that page's subtree (`write_scope: subtree`). Set `docs.confluence.enabled: true` and add `confluence:<SPACE>` to `docs.read`.
2. Local only.
3. Confluence only.

Also offer extra read sources, for example `jira:epic-links`.

Answers keys: `docs.local`, `docs.read`, `docs.write`, `docs.confluence`.
`docs.write` is the allowlist the docs write guard hook will enforce in a later phase, so keep it narrow.

## Step 4. Build and test

Show the preset commands that detection chose (maven or python; anything else is `custom` and the user supplies the commands). Let the user confirm or edit `build`, `test`, `test_single` (must contain `{test}`), `lint` and `coverage`. Use `null` for a command that does not exist.

### 4a. Is the build tool available?

Detection reports `builds[].available` (the Maven wrapper `./mvnw`, or `mvn` on PATH). If it is `true`, go to 4b.

If it is `false` (for Maven: no wrapper and `mvn` not on PATH), tell the user plainly that Maven was not found, and ask with `AskUserQuestion`:
1. **Specify the Maven location (Recommended)**: if `builds[].candidates` is not empty, list them as options in this question (each as its own option, path as the label) plus "Type a path"; otherwise ask for a path. Accept the Maven home, its `bin` directory, or the `mvn` file itself.
2. Skip the check for now: continue without a dry run. Warn that `/sdlc:verify` will stop at the first run until a path is set.
3. Maven is installed, but under a name or alias I will explain: take their explanation and set the command accordingly.

For option 1, validate the path before using it:

```
python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/detect.py" --check-tool "<path>"
```

- On `ok: true`, show the version line. Record it as `_local: { tools: { mvn: "<resolved path from the result>" } }` in the answers. It goes to `.sdlc/config.local.yaml`, never to the committed config. The command strings in `build.commands` stay as `mvn ...`; the framework swaps in the local path when it runs them.
- On `ok: false`, show the error (if there is a `hint` about `JAVA_HOME`, say so and ask the user to fix it or point to a different Maven), then ask again. Allow at most three tries before falling back to option 2.

Offer the same flow for any other build command whose first word is not found (`which <word>` fails), recording `_local: { tools: { <word>: <path> } }`.

### 4b. Dry run

Run the confirmed `build` command and then the `test` command with the Bash tool (timeout 10 minutes each). If a local tool path was recorded, replace the leading executable in the command with that path for this run (`mvn -B test` becomes `<path> -B test`). Report pass or fail and the last lines of output. On failure, ask whether to fix the command, keep it anyway, or skip.

Answers keys: `build.tool`, `build.commands.*`, and `_local.tools.*` when a local path was given.

## Step 6. Conventions

Show `git.commit_samples` and the detected `git.commit_style` for information, then ask two questions. The recommended option is fixed and does not depend on detection:

1. **Commit message style**: options in this order:
   - **ticket-prefix (Recommended)**: `PROJ-123: message` (use the first configured ticket prefix in the example, `PROJ` if none).
   - conventional: `feat(scope): message`.
   - plain: `Message`.
   Set `_commit_style` to the choice.
2. **Base branch**: options **main (Recommended)**, then the detected branch if it differs from `main`, then "Other". Set `vcs.base_branch`.

If the user picks `ticket-prefix` and step 2 left no tracker or prefixes, ask for a tracker and prefixes now (go back to step 2's questions), because the template uses `{key}`. Do not leave the combination "ticket-prefix, no tracker" without telling the user.

If `pr_template` was detected (`.github/pull_request_template.md`), say it will be reused; otherwise the framework PR template is copied to `.sdlc/templates/pr.md`. Review and ticket templates are copied to `.sdlc/templates/`; existing files are never overwritten.

## Not yet interactive

Deploy (step 5), review (7), autotests (8), extensions (9) and autonomy (10) are not part of this version of the wizard. The script writes safe defaults: deploy is `github-actions` only when `.github/workflows/` exists (a workflow named like `deploy` is preferred) and `none` otherwise; gates are `strict`; no extensions. Tell the user these can be edited in `.sdlc/config.yaml` and that `/sdlc:doctor` validates the result.

## Step 11. Write and verify

1. Write the answers as JSON to a temporary file outside the project (for example under `$TMPDIR`), with the keys named above.
2. Show what will change:
   ```
   python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/init_config.py" --project "$PWD" --answers <file> --dry-run [--section NAME]
   ```
   If it exits with errors, explain them, fix the answers and repeat. Show the diff to the user and ask for approval.
3. After approval, run the same command without `--dry-run`.
4. Run `/sdlc:doctor` (the `doctor.py` command above, project check only) and show the result.
5. Offer an allowlist snippet for `.claude/settings.json` so build and test commands do not prompt each time:
   ```json
   { "permissions": { "allow": ["Bash(<test command prefix>:*)"] } }
   ```
   Show it only; do not write it.
6. Remind the user to commit `.sdlc/config.yaml`, `.sdlc/templates/` and the `CLAUDE.md` block, and not `.sdlc/config.local.yaml`.
