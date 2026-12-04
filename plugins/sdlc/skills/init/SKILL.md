---
name: init
description: Configure the SDLC framework for the current project. An interview wizard that detects languages, build tool, ticket prefixes and commit style, proposes defaults, and writes .sdlc/config.yaml, templates and a small managed CLAUDE.md block after showing a diff. Use once per project, or with --section to redo one part.
argument-hint: "[--section identity|tracker|docs|build|deploy|conventions|review|autotests|extensions|autonomy] [--force]"
allowed-tools: Bash(python3 -I *), Bash(git *), Bash(gh *), Bash(jq *), Read, AskUserQuestion, Skill
---

# /sdlc:init

Interview the user, then let the script write the files. You never hand-write `.sdlc/config.yaml`: the script merges detected defaults and the answers, validates against the schema, and writes.

Rules:
- Detect first, propose, then ask the user to confirm. Ask in small groups (at most 4 questions per `AskUserQuestion` call). If `AskUserQuestion` is not available in this context, ask the same questions as a numbered list in plain text.
- Put the recommended option first and mark it "(Recommended)".
- Change nothing outside `.sdlc/`, the docs directories named in the config, `.gitignore` and the managed block in `CLAUDE.md` and `AGENTS.md`, and only after the user has seen the diff.
- Secrets never go in the config. Machine-specific values (a local tool path such as the Maven location) go under `_local.tools` in the answers, which writes `.sdlc/config.local.yaml`.
- If `$ARGUMENTS` contains `--section NAME`, run only the matching step below and pass `--section NAME` to the script. Mapping: identity=step 1, tracker=step 2, docs=step 3, build=step 4, conventions=step 6, deploy=step 5, review=step 7, autotests=step 8, extensions=step 9, autonomy=step 10.

## Step 0. Preflight

Run `python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/doctor.py" --project "$PWD" --json --skip-tools` only if a config exists. Always run the tool check:

```
python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/doctor.py" --project "$PWD" --json
```

If `python3` itself cannot be run, stop: tell the user to install Python 3.8 or newer (`brew install python`) and rerun. The framework scripts need it.

Ignore the "config not found" error at this point. For each missing tool, show the `fix` command and run it only if the user approves. For the Atlassian/Confluence connector, point to `/mcp`; do not try to install it. If this is not a git repository, stop and say so.

If `.sdlc/config.yaml` already exists and there is no `--section`, ask whether to redo one section (preferred), start over with `--force`, or cancel.

## Detection

Run once and keep the JSON:

```
python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/detect.py" --project "$PWD"
```

## Step 1. Identity

First ask which AI hosts the project uses, as a multi-select question (checkmarks): the user ticks one to three of the options below, at least one. Preselect the host this session runs in.
1. **Claude Code**: `claude`. Instructions go to `CLAUDE.md`.
2. **Codex** (experimental): `codex`. Instructions go to `AGENTS.md`. Codex support has not been tested end to end yet; say so.
3. **opencode** (experimental): `opencode`. Instructions go to `AGENTS.md`, and the flow is driven by the opencode commands (`/sdlc-run`, ...).

`AGENTS.md` is shared by Codex and opencode and is written once. A project's own agents and skills live in each host's own folder; `/sdlc:doctor` reports the ones a ticked host cannot see.

When more than one host is ticked, ask a single-choice question: **which host's agents and skills are the source of truth?** The options are the ticked hosts (put the one whose folder already holds agents or skills first; do not preselect when none does). The other hosts get generated copies of that host's agents and skills. Answers key: `source_host`. With one host, do not ask.

Answers key: `hosts`, a list such as `["claude", "opencode"]`. When Codex or opencode is ticked, tell the user that model names for Codex are set later in `models_codex` (free-form ids per role) and for opencode in `models_opencode` (provider-prefixed ids), and that the permissions allowlist snippet in step 11 is shown for Claude Code only.

Then show the detected name, languages and build files. Ask the user to confirm or correct the project name and languages (`java`, `python`, `php`). If nothing was detected, ask for them.
Answers keys: `project.name`, `project.languages`, optional `project.description`.

## Step 2. Tracker

Propose from detection: `git.ticket_prefixes`, a tracker, and the branch pattern. Ask:
1. Which trackers: Jira (Recommended, matches the recommended `PROJ-123:` commit style), GitHub Issues, both, or none.
2. Which is primary (where new tickets are created), when more than one.
3. Ticket prefixes (offer the detected ones). GitHub Issues keys are `#123` and need no prefix.
4. Jira site (for example `example.atlassian.net`) and default project, when Jira is used.
5. Branch naming, with these options in this order: **`{type}/{key}-{slug}` (Recommended)**, for example `feat/DB-123-add-retry`; **`{key}-{slug}`**, for example `DB-123-add-retry`; **`{key}` only**, for example `DB-123`; **custom**, any pattern that contains `{key}` and may use `{type}` and `{slug}`. Show an example rendered with the detected prefix. Ticket-only names suit teams whose tracker already links branches by key.

Answers keys: `tickets.trackers`, `tickets.primary`, `tickets.prefixes`, `tickets.jira.site`, `tickets.jira.default_project`, `tickets.branch_pattern`.

## Step 3. Docs

Ask "Where may the framework read and write docs?" with these options, in this order:
1. **Local + Confluence (Recommended)**: local directory (default `docs`, plans in `docs/plans`, decisions in `docs/decisions`) plus Confluence. Then ask for the site, the space key and the parent page ID. Writes are limited to that page's subtree (`write_scope: subtree`). Set `docs.confluence.enabled: true` and add `confluence:<SPACE>` to `docs.read`.
2. Local only.
3. Confluence only.

Also offer extra read sources, for example `jira:epic-links`.

Then ask about the plans directory (`docs.local.plans`, the run folders with requirements, plan, review and report): "Should the run folders be tracked in git?" with options:
1. **Track in git (Recommended)**: the readable `.md` files of each run are committed with the change (the `commit` step lists them for you to confirm), so reviewers and later runs can see the plan and review. State and machine files are never committed. Sets `docs.local.plans_in_git: true`.
2. **Keep local, add to .gitignore**: the folder stays on this machine only. The script adds `<plans>/` to `.gitignore` (under a marker comment) and sets `docs.local.plans_in_git: false`. Choose this when the repo should not carry process files, or the plans contain internal details.
Offer to switch later with `/sdlc:init --section docs`; switching back removes only the entry this tool added.

Answers keys: `docs.local` (including `docs.local.plans_in_git`), `docs.read`, `docs.write`, `docs.confluence`.
`docs.write` is the allowlist the docs write guard hook enforces during a run (documentation files outside it are blocked, code files are not), so keep it narrow. Add `README.md` or other doc paths here when runs should be allowed to edit them.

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

## Step 5. Deploy

Detection gives `github_workflows` (file names) and `workflow_details`: for each workflow file its `name`, whether it has a `workflow_dispatch` trigger (`dispatch`), a `push` trigger, the dispatch `inputs` it declares, and its `jobs`. Show them as a short table. Deploy is optional; when it is off, steps 9 and 10 are skipped. Ask with `AskUserQuestion`: "How is this project deployed from the SDLC flow?"
1. **GitHub Actions (Recommended when a workflow with `dispatch: true` exists)**
2. **Custom commands**: your own start and status commands.
3. **No deploy**: steps 9 and 10 are skipped.
Put "No deploy (Recommended)" first when no workflow exists and the user has no custom commands.

**GitHub Actions.** Ask which workflow (prefer one whose name contains `deploy`; list only files from `workflow_details`). Then:
- No `dispatch`: tell the user that `gh workflow run` can only start workflows with a `workflow_dispatch` trigger, and that the framework never edits their workflow files. Offer: choose another workflow, use custom commands, or keep this workflow anyway (the doctor will warn). A workflow that is only push-triggered deploys when the branch is pushed, which the framework cannot watch reliably.
- No workflows at all: say so, and offer "No deploy" or "Configure anyway and add the workflow later" (ask for the file name; doctor warns while it is missing). Never create a workflow file.
- Environments: ask for the names (default `dev, qa`) and which one is the default (`default_env`, must be in the list). Production-like names (`prod`, `production`) are allowed; G4 always confirms the environment before anything runs.
- Environment input: if the workflow declares inputs, ask which one receives the environment (offer each declared input, "none", and "other") and set `inputs: { <input>: "{env}" }`. Ask for further fixed inputs only if the user names them (`{branch}` is also available). If the workflow declares no inputs, set `inputs: {}`.
- Watch timeout in minutes (default 30).
- Auto-tests: ask whether some jobs of the workflow are automated tests to report separately. Offer jobs whose names contain `test`, `e2e`, `smoke` or `integration` as a regular expression for `auto_tests.job_pattern` (for example `^test`), "none", or "tests live in another repo" (then ask `owner/name` for `auto_tests.repo`; that run is reported separately).

**Custom commands.** Ask for `start_command` (shell command; `{env}` and `{branch}` are replaced) and `status_command` (prints the state, or exits non-zero on failure; the deploy step polls it), the environments and default as above, and the timeout. Both commands are required.

**No deploy.** Set `provider: none`.

Show the resulting `deploy` block before moving on and let the user correct it. Answers keys: `deploy.provider`, `deploy.workflow`, `deploy.default_env`, `deploy.envs`, `deploy.inputs`, `deploy.watch.timeout_min`, `deploy.auto_tests.job_pattern`, `deploy.auto_tests.repo`, `deploy.start_command`, `deploy.status_command`. With `--section deploy` the script replaces the whole `deploy` block with these answers (it does not merge into the old one), so send every key you want to keep.

## Step 6. Conventions

Show `git.commit_samples` and the detected `git.commit_style` for information, then ask three questions. The recommended option is fixed and does not depend on detection:

1. **Commit message style**: options in this order:
   - **ticket-prefix (Recommended)**: `PROJ-123: message` (use the first configured ticket prefix in the example, `PROJ` if none).
   - conventional: `feat(scope): message`.
   - plain: `Message`.
   Set `_commit_style` to the choice.
2. **Commit message format**: options **short (Recommended)** (subject plus at most one short sentence of body) and full (free body). Set `vcs.commit_format`. Short matches the one-line commits most projects already use.
3. **Base branch**: options **main (Recommended)**, then the detected branch if it differs from `main`, then "Other". Set `vcs.base_branch`.

If the user picks `ticket-prefix` and step 2 left no tracker or prefixes, ask for a tracker and prefixes now (go back to step 2's questions), because the template uses `{key}`. Do not leave the combination "ticket-prefix, no tracker" without telling the user.

If `pr_template` was detected (`.github/pull_request_template.md`), say it will be reused; otherwise the framework PR template is copied to `.sdlc/templates/pr.md`. Review and ticket templates are copied to `.sdlc/templates/`; existing files are never overwritten.

## Step 7. Review

Detection gives the languages. For each language in `project.languages`, ask which style guide to use, options in this order: **bundled (Recommended)** (the framework's rule-ID checklist, which points to the official standard), `project:<path>` (the project's own file; ask for the path and check it exists), `external:<name>` (a vetted third-party skill or plugin; say it falls back to bundled when not installed).

Then optional linters that run before the reviewers, from what is installed or configured: Java `checkstyle`, Python `ruff`, PHP `phpcs`. Offer the ones matching `build.commands.lint` first; "none" is allowed. Ask whether to keep the adversarial pass (`review.adversarial_pass`, default yes: a second agent tries to disprove each finding). Ask for extra reviewers: a roster agent that should review every diff, such as a security auditor. List the candidates from `roster.py discover` (only `project` and `user` agents and plugin agents; they are written as `<scope>:<name>`), or "none".

Answers key: `review` (the whole block: `styleguides`, `tools`, `adversarial_pass`, `extra_reviewers`). The answer replaces the existing block, so send every key you want to keep.

## Step 8. Autotests

Ask where the automated tests of the deployed product live, options in this order: **none (Recommended when unsure)**, in this repository (`path:<dir>`, check that the directory exists), in another repository (`repo:<owner/name>`). The `autotest-guide` step writes a guide for the autotest developer from this location; the framework only reads it. Ask whether access is read-only (default yes, keep it).

Answers key: `autotests` (`location`, `read_only`).

## Step 9. Extensions

Find the custom agents and skills of the project, the user and installed plugins:

```
python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/roster.py" discover --project "$PWD"
```

Show them as a short table (reference, kind, one-line description); the core `sdlc:` agents are always there and need no setup. If none were found, say so, set `roster: auto` and skip the rest of this step.

Ask:
1. **Roster mode**: **auto (Recommended)** (every discovered agent and skill may be used by the planner, chosen by its description) or manual (only the core agents and the ones named in this config).
2. **Triggers**, for each custom agent the user wants attached: which paths it owns (globs such as `**/migrations/**`; `**` crosses folders, `*` stays in one), and at which steps: **5 and 7 (Recommended)** (implementation and review), only 5, only 7, or other step numbers. A trigger agent is always preferred over a core agent for tasks that touch its paths. Suggest paths from the agent's description or file when it names some; never invent them.
3. **Step hooks**, optional: something to run before or after a step. Offer examples ("run my `release-notes` skill after `commit`", "run a script before `implement`") and keys `before_<step>` / `after_<step>`, where `<step>` is a step alias (`analyze`, `challenge`, `research`, `assess`, `plan`, `implement`, `verify`, `review`, `commit`, `deploy-decision`, `deploy`, `pr`, `autotest-guide`, `report`). Do not offer numbers: they shift when steps change. Each entry is either a roster reference (`project:<name>`, `user:<name>`, `<plugin>:<name>`) or `run:<shell command>`. Warn that `run:` commands execute in the user's shell and are committed with the config, so reviewers of the config see them. Skip when the user has none.

Answers key: `extensions` (`roster`, `triggers`, `step_hooks`; the whole block). `tickets` and `review.extra_reviewers` are other sections. Every reference must exist: validate with `roster.py check --project "$PWD"` after writing, and fix or drop unresolved ones.

## Step 10. Autonomy

Ask:
1. **Gate mode**: **strict (Recommended)** (every gate asks) or relaxed (G1, G2 and G6 may be auto-approved for a run when the user passes `--yolo-gates`; G3, G4 and G5 always ask). Set `gates.mode`.
2. **Gate guard hook**, **on (Recommended)**: while a run is active, a hook blocks `git commit`, `git push`, `gh pr create` and `gh workflow run` unless the matching gate is recorded as approved in `state.json`. It is a guard against accidents (it reads the command text); it does not replace the gates. Sets `gates.guard`.
3. **Docs write guard hook**, **on (Recommended)**: while a run is active, a hook blocks writing documentation files (`.md`, `.mdx`, `.rst`, `.adoc`) outside `docs.write`, and Confluence writes outside `docs.confluence.parent_page_id` and the pages recorded for the run. Code files are never affected. Sets `gates.docs_guard`. If `docs.write` is empty, say that nothing is enforced.
4. **Models** (only when `claude` is in `hosts`): ask only if the user wants to change them; defaults are planner `opus`, implementer `sonnet`, reviewer `sonnet`, verifier `opus` (`inherit` means the session model). These are Claude Code model tiers, written to `models`. For `codex` and `opencode` do not offer them: those hosts have no fixed model defaults — every role uses the session model unless the user sets `models_codex` (free-form ids per role) or `models_opencode` (provider-prefixed ids per role); ask only whether they want to pin models, and put the answer in the matching block.

Tell the user the hooks ship with the plugin and act only in projects whose config enables them, only while a run is active (not finished or stopped, and updated in the last 24 hours), and that setting `SDLC_GUARD=off` in the environment before starting Claude switches them off for that session.

Answers keys: `gates` (`mode`, `disabled`, `guard`, `docs_guard`) and `models` — for `codex` or `opencode`, answer with `models_codex` or `models_opencode` instead. `gates` and `models` replace their whole block.

## Tools the answers need

The base check in step 0 knows nothing about the project. After the answers are collected and before writing, tell the user what the chosen setup will need, and check it once the config is written (step 11 runs the full doctor, which reads the config): `gh` logged in with write access to the origin repo (GitHub Issues, GitHub Actions deploy, or a GitHub remote for PRs), the language runtime and the test and lint programs (for Python, `pytest` and `ruff`; for Java, `java` and Maven; for PHP, `php` and `composer`), the review tools chosen, every agent and skill the extensions name (`roster.py check`), and the Atlassian connector when Jira or Confluence is used. Offer each `fix` command from the doctor output and run it only after approval; for the connector, point to `/mcp`.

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
7. Offer the deep Claude-usage analysis. Ask once with AskUserQuestion: "Run /sdlc:doctor --deep now?" with options **yes (Recommended for a project that already has a CLAUDE.md, agents or Confluence docs)** (checks CLAUDE.md and agents against the code, duplicates, coverage, proposals and Confluence freshness; read-only, takes a minute on a large repository), **later** (tell them the command is `/sdlc:doctor --deep` and that it can be run any time) and **no**. Wait for the answer; never start it without one. On yes, run `doctor.py --project "$PWD" --deep --json` and follow step 4 of the doctor skill (`Skill` tool, `sdlc:doctor`, args `--deep`) to report it. It proposes changes only; apply none without the user's approval. Skip this offer when `--section` was used for a single small part and the user has already been offered it in this session.
