# SDLC Lightweight: Implementation Plan

Status: DRAFT, awaiting approval · Owner: framework maintainer · Version target: 0.1.0

## 1. Goal

A generic, installable, AI-native SDLC framework for Claude Code. Install it once and use it in every project. Each project keeps only a small config file. The framework drives a gated, resumable flow from requirement to done report.

Non-goals: no project-, client-, or company-specific content in this repo. No heavy runtime; scripts use `bash` and the Python standard library only.

## 2. Design principles (from what worked and what hurt in existing multi-repo usage)

1. **One source of truth.** Generic behaviour lives in the framework. Project facts live in `.sdlc/config.yaml` plus the project's own docs. Never copy agent files between repos.
2. **Config, not prose.** Build, deploy, ticket, and doc settings are structured config that skills read. They are not paragraphs inside `CLAUDE.md` or agent files.
3. **Small `CLAUDE.md`.** The framework adds a managed block of 15 lines or fewer and links to `docs/`.
4. **Gates are explicit and recorded.** Every irreversible or outward-facing action (commit, push, deploy, PR, ticket creation, Confluence write) goes through a gate. Hooks can enforce this.
5. **Deterministic first, LLM second.** Run build, tests, and linters, and let their results shape the review. Don't spend tokens on what a tool can check.
6. **Plan file is the contract.** Subagents get a brief that points at the plan file, not a retyped conversation. State lives on disk, so any run can be resumed.
7. **Every step is runnable alone** (`/sdlc:review`, `/sdlc:verify`, and so on) and skippable.
8. **Lightweight.** Target about 12 skills and 8 agents. Reference material is loaded on demand (progressive disclosure).

## 3. The flow

| # | Step | Skill | Gate | Skippable | Output |
|---|------|-------|------|-----------|--------|
| 1 | Requirements analysis | `analyze` | ask clarifying questions only if blocking | no | `requirements.md` |
| 2 | Research (docs, epic, linked tickets, code) | `research` | none | yes | `research.md` |
| 3 | Complexity assessment | `assess` | none (shown at step 4) | no | S/M/L/XL plus rationale, inside `plan.md` |
| 4 | Implementation plan | `plan` | **G1: approve / adjust / stop** | no | `plan.md` |
| 5 | Delegated implementation and unit tests | `implement` | none | no | code + tests |
| 6 | Build and run tests | `verify` | stop on failure (retry loop, max N) | no | `verify.md` |
| 7 | Code review | `review` | **G2: triage findings** (fix / accept / ticket / dismiss); may loop to 4 | yes | `review.md`, new tickets |
| 8 | Commit | `commit` | **G3: show files and message; "commit for me" or "I'll commit" then wait for go** | no | commit(s) |
| 9 | Deploy decision | `deploy` | **G4: deploy?** | yes (no provider, or "no") | none |
| 10 | Deploy watch and report | `deploy` | none | only if 9 = no | deployment and auto-test status |
| 11 | Pull request | `pr` | **G5: create PR?** | yes | PR link |
| 12 | Autotest guide | `autotest-guide` | **G6: proceed?** | yes | `autotest-guide.md` |
| 13 | Done report | `report` | none | no | summary, links, open items |

Driver: `/sdlc:run <ticket|text> [--from N] [--to N] [--skip 2,9,10] [--yolo-gates=none]`. The driver is a main-session skill and not a subagent. Gates need the user, and subagents can't spawn subagents.

### Run state

Each run gets a folder, `<plans_dir>/<TICKET>-<slug>/`:
```
requirements.md  research.md  plan.md  verify.md  review.md  autotest-guide.md  state.json
```
`state.json` holds step statuses, gate decisions with timestamps, branch, commit SHAs, the deploy run ID, and the PR URL. `/sdlc:run --resume` and `/sdlc:status` read it. Review loops from 7 back to 4 append a revision to `plan.md` and do not overwrite it.

## 4. Per-project configuration

`.sdlc/config.yaml` is committed. `.sdlc/config.local.yaml` is git-ignored and holds machine-specific values such as a local tool path. Templates live in `.sdlc/templates/` and override the framework defaults.

```yaml
schema: 1
project: { name, languages: [java|python|php], description }
tickets:
  trackers: [jira, github]        # any subset; empty = none
  primary: jira                   # where new tickets are created
  prefixes: [ABC, XYZ]            # used for branch, commit, and PR validation
  branch_pattern: "{type}/{key}-{slug}"
  jira: { site, default_project }
docs:
  local: { root: docs, plans: docs/plans, decisions: docs/decisions }
  read:  [ docs/**, "confluence:SPACE", "jira:epic-links" ]
  write: [ docs/** ]               # hook-enforced allowlist
  confluence: { enabled: false, site, space, parent_page_id, write_scope: subtree }
build:
  tool: maven | python | custom
  commands: { build, test, test_single, lint, coverage }   # preset by tool, overridable
deploy:
  provider: github-actions | none | custom
  workflow: build-and-deploy.yml
  default_env: dev
  envs: [dev, qa]
  inputs: { environment: "{env}" }
  watch: { timeout_min: 30 }
  auto_tests: { job_pattern: "test", repo: null }          # optional
vcs:
  base_branch: main
  commit_template: .sdlc/templates/commit.md
  pr_template: .sdlc/templates/pr.md
review:
  styleguides: { java: bundled, python: bundled, php: bundled }   # bundled | project:<path> | external:<name>
  tools: { java: [checkstyle], python: [ruff], php: [phpcs] }     # optional deterministic linters
  adversarial_pass: true
  extra_reviewers: [ project:security-auditor ]
autotests: { location: "path:./autotests | repo:org/name | none", read_only: true }
extensions:
  roster: auto                    # discover project, user, and plugin agents and skills
  triggers:                       # path-based auto-delegation
    - { paths: ["**/migrations/**"], agent: project:db-migration-specialist, steps: [5, 7] }
  step_hooks: { before_5: [], after_6: [] }
gates: { mode: strict | relaxed, disabled: [] }
models: { planner: opus, implementer: sonnet, reviewer: sonnet, verifier: opus }
```

The config is validated by `/sdlc:doctor`. Config carries a `schema` version, and migrations are provided on upgrade.

## 5. `/sdlc:init`: the configure agent

An interview wizard. It auto-detects first, proposes defaults, and then asks to confirm. It uses `AskUserQuestion` in small groups. It never changes anything outside `.sdlc/`, the managed `CLAUDE.md` block, and `.gitignore` without showing a diff first.

0. **Preflight.** Checks git, `gh` installed and authenticated, `python3`, `jq`, and the Atlassian/Confluence connector status. For anything missing it offers the install command (for example `brew install gh`) and runs it only on approval. It points to `/mcp` for connectors.
1. **Identity.** Detects languages and build files (`pom.xml`, `pyproject.toml`, `composer.json`, and others).
2. **Tracker.** Ticket prefixes (suggested from `git log` and branch names), tracker type, Jira site, branch pattern, ticket template.
3. **Docs.** Read scopes and write scopes. Confluence, a local directory, or both. Confluence space and parent page, with writes limited to that page's subtree. Creates `docs/plans`, `docs/`, and `docs/decisions` as configured.
4. **Build and test.** Maven or Python preset (or custom), with commands confirmed and then **dry-run once**. Local tool paths go to `config.local.yaml`.
5. **Deploy.** Whether GitHub Actions is used, which workflow file, the environment list and the default environment, how inputs are passed, whether there is an auto-test stage, or "no deployment".
6. **Conventions.** Commit message template (inferred from history and shown for confirmation), PR template (reuses `.github/pull_request_template.md` if it exists), review template, new-ticket template.
7. **Review.** Style guide choice per language and optional linters.
8. **Autotests.** Where they live (same repo, separate repo, or none) and whether access is read-only.
9. **Extensions.** Scans `.claude/agents`, `.claude/skills`, user-level items, and installed plugins. Proposes which to attach to which step or trigger.
10. **Autonomy.** Gate mode, and optional hooks (gate guard, Confluence write guard).
11. **Write and verify.** Writes the config, scaffolds templates, adds the managed `CLAUDE.md` block, offers a permissions allowlist snippet for `settings.json`, then runs `/sdlc:doctor`.

`/sdlc:init --section deploy` re-runs one section. `/sdlc:adopt` (Phase 6) reads an existing `CLAUDE.md` and agents and proposes a slimmed setup. It never deletes anything automatically.

## 6. Delegation and complexity

**Rubric (step 3).** Score these: modules or layers touched, schema or data change, public contract change, security surface, number of unknowns, test impact, and cross-repo impact.

| Size | Handling |
|------|----------|
| S | Main session implements; tests written inline. |
| M | One implementer and one test-writer subagent. |
| L | Plan is split into independent slices. Parallel implementers run in isolated worktrees, followed by an integration pass. |
| XL | Recommend splitting into tickets or an epic, and stop at G1 for a decision. |

**Core agents** (generic, about 8): `requirements-analyst`, `researcher`, `implementer`, `test-writer`, `reviewer` (parameterised by lens: correctness, security, style, tests), `review-verifier` (adversarial pass), `autotest-analyst`, `doc-writer`.

**Plan tasks** carry `agent`, `files`, `depends_on`, and `acceptance`. The test-writer works from the acceptance criteria and the plan, not from reading the implementation, so tests are not just a restatement of the code. The roster is built at run start from the core agents plus the discovered custom agents. Selection is by `description` match and by config `triggers`. Custom agents are always preferred when a trigger matches.

## 7. Code review (step 7)

1. Detect languages from the diff. Run configured linters and the build first, and attach the output.
2. Load style guides for the languages found: **Java, Python, PHP**.
   - Bundled guides (short, rule-ID'd checklists written for this framework) point to the official standards: Google Java Style or Checkstyle, PEP 8 / PEP 257 with ruff, and PHP-FIG PER-CS / PSR-12 with PHPStan.
   - Third-party skills are optional. Before bundling any, vet it for license, content, and maintenance, pin a version, and record provenance in `styleguides/vendor/PROVENANCE.md`. Don't take unvetted code into the framework.
   - Projects can override with `project:<path>`.
3. Run reviewer lenses in parallel (correctness, security, style, tests, plus configured extras and triggered custom agents).
4. **Adversarial verification:** a separate agent tries to disprove each finding, and unconfirmed findings are dropped or downgraded.
5. Write `review.md` with findings F1..Fn, each with severity, file:line, evidence, and a suggested fix. Format comes from the review template.
6. **G2:** the user decides per finding or per group: fix now, accept, create a ticket (rendered from the ticket template, created through the tracker connector after confirmation), or dismiss. If any "fix now" items change the design, loop to step 4. Otherwise apply fixes and go to 6.

`/sdlc:review` can run alone on the current diff, a branch, or a PR number, and can post to the PR only on request.

## 8. Deploy (steps 9–10)

Provider interface: `trigger → locate run → watch → report`.
- `github-actions`: `gh workflow run` with configured inputs (or a plain push when the workflow is push-triggered), find the run by branch and SHA, then `gh run watch`. Report per-job status, and report the auto-test jobs separately when `auto_tests.job_pattern` matches, or when they are in a configured external repo.
- `none`: steps 9 and 10 are skipped automatically.
- `custom`: runs a configured command and polls a configured status command.

A timeout or a failure is reported, never silently retried. The deploy environment defaults to `default_env` and is confirmed at G4.

## 9. Autotest guide (step 12)

The `autotest-analyst` reads the diff and requirements, and reads the existing autotests at the configured location, read-only. It outputs `autotest-guide.md`: what changed, which existing tests are affected, which new tests are needed, scenarios, data and preconditions, and the endpoints or flows to cover. The guide is for the autotest developer to use. The framework does not write the tests.

## 10. Safety and enforcement

- Gate guard hook (optional, on during an active run): blocks `git commit`, `git push`, `gh pr create`, and `gh workflow run` unless the matching gate is recorded as approved in `state.json`.
- Docs write guard hook: blocks writes outside `docs.write`, and Confluence writes outside the configured subtree. This replaces the instruction-only rule.
- Secrets: the config holds no secrets. Anything sensitive goes to env vars and `config.local.yaml`.
- The framework and its logs contain no project-specific data.

## 11. Distribution and updates

**Primary: Claude Code plugin served from a git marketplace.**
- One-time user-scope install: every project gets the skills, agents, and hooks. There is no copying and no per-project updates.
- Updates come through the plugin update flow. Semver in `plugin.json`, and `/sdlc:doctor` warns when a project's config `schema` is newer or older than the installed framework.
- Team sharing: a committed project `.claude/settings.json` references the marketplace and enables the plugin, so teammates are prompted automatically.
- Per project only `.sdlc/` is added (and the small `CLAUDE.md` block).

**Fallback:** `install.sh` symlinks or copies into `~/.claude/`, for environments without plugin support.

**Phase 0 results:** see `docs/sdlc/decisions/001-plugin-mechanics.md`. Namespacing, hooks, versioning, and team sharing are confirmed from docs. Design changes that follow:
- The guard hook matches `Bash` and inspects the command inside the script (matchers cannot read command text).
- A plugin `CLAUDE.md` is not loaded, so `init` writes the managed block into the project, and a SessionStart hook injects a short status only.
- Set `version` in `plugin.json` only. Teammates must also run `claude plugin install ... --scope project`, and `autoUpdate` is opt-in.
- Plugin agents cannot declare hooks or `permissionMode`.
- Still to confirm by a local test: `AskUserQuestion` and Agent-tool access from a skill, and the `subagent_type` string for plugin agents. Gates are written against a small abstraction with a plain-text fallback.

## 12. Repository layout

```
sdlc-lightweight/
  .claude-plugin/plugin.json          # the plugin root is plugins/sdlc/ inside the marketplace repo (§17)
  skills/        init, run, analyze, research, assess, plan, implement, verify, review,
                 commit, deploy, pr, autotest-guide, report, status, doctor, adopt
  agents/        requirements-analyst, researcher, implementer, test-writer,
                 reviewer, review-verifier, autotest-analyst, doc-writer
  hooks/         hooks.json, gate-guard.sh, docs-write-guard.sh
  scripts/       state.py, detect.py, deploy_gha.sh   (stdlib only, run with python3 -I)
  presets/       build/{maven,python}.yaml, deploy/{github-actions,none}.yaml
  styleguides/   java.md, python.md, php.md, vendor/
  templates/     commit.md, pr.md, review.md, ticket.md, plan.md, requirements.md, adr.md
  schema/        config.schema.json
  docs/          plans/, decisions/, guidelines/ (working guidelines), architecture.md
  tests/         fixtures/{maven-app, python-app, php-app}, scenarios/
  install.sh  README.md  CHANGELOG.md
```

`docs/guidelines/` holds the working guidelines you asked for: how to write plans, when to delegate, definition of done, review etiquette, and how to extend the framework.

## 13. Phases

| Phase | Scope | Exit criteria |
|-------|-------|---------------|
| 0 Spike | Docs check done (ADR 001). Remaining: local `--plugin-dir` test of the 4 open items. | ADR 001 updated with the answers. |
| 1 Skeleton and config | Plugin scaffold, config schema, presets, templates, `doctor`, `init` wizard (sections 0–4, 6). | `init` produces a valid config on the Maven and Python fixtures. |
| 2 Flow engine | `run`, `status`, state file, gate protocol, steps 1–4, plans dir. | A run reaches G1, is stopped, and resumes. |
| 3 Build and delegation | Steps 5–6, complexity rubric, roster, worktree slices, build/test adapters. | Fixture feature implemented with tests across S, M, and L paths. |
| 4 Review | Step 7, style guides (Java, Python, PHP), adversarial pass, triage gate, ticket creation, loop to 4. | Seeded-defect fixtures: recall and false-positive rate recorded. |
| 5 Ship | Steps 8–13: commit gate, deploy provider and watcher, PR, autotest guide, report. | Dry-run mode passes. One real run on a throwaway repo. |
| 6 Extensibility, safety, adopt | Roster discovery, triggers, step hooks, guard hooks, init sections 7–10, `/sdlc:adopt`. | Custom agent attached via trigger and exercised end to end. |
| 7 Distribution and rollout | Marketplace, `install.sh`, README, guidelines. Pilot on one small project, then roll out. | Pilot completes a real ticket. Feedback captured. |

Testing approach: fixture repos plus scripted scenarios, a `--dry-run` mode that prints external actions without running them, and a CHANGELOG entry per change.

## 14. Risks

| Risk | Mitigation |
|------|-----------|
| Plugin mechanics differ from assumptions | Phase 0 spike; installer fallback. |
| Long runs lose context | State on disk, plan file as the brief, resume support. |
| Gate fatigue | `gates.mode: relaxed` and `--skip`; strict stays the default for commit, deploy, and PR. |
| Bundled style guides drift from the official standards | Link to the official sources and version-stamp the guides. |
| LLM review noise | Linters first, adversarial verification, and severity triage by the user. |
| Config sprawl | Presets and detection keep the interview short. Unknown keys are rejected by the schema. |

## 15. Decisions (resolved)

1. **Distribution:** plugin marketplace. Namespacing and hook support are verified in Phase 0 (`docs/sdlc/decisions/001-plugin-mechanics.md`).
2. **Config format:** YAML for now. Scripts that must read config use a stdlib-only reader for the flat keys they need, or read the JSON state file.
3. **Trackers in v1:** `jira`, `github`, or `both`. Config becomes `tickets.trackers: [jira, github]` (empty list means none), with a `primary` used for new tickets and for key validation. GitHub Issues keys look like `#123`, and Jira keys use the configured prefixes.
4. **Style guides:** bundled self-written guides that point to the official standards, referenced by default. Each language can be overridden with `external:<skill-or-plugin>` or `project:<path>`. No third-party content is vendored by default.
5. **Repo host:** a **public** GitHub repo owned by the maintainer, who commits it. Colleagues install it without credentials. The README uses a placeholder owner.
   Because it is public, Phase 7 adds a publish gate (see §16).
6. **`/sdlc:adopt`:** included in v1 (Phase 6, moved up from 7).

## 16. Public-repo requirements

- `LICENSE` (choose one before the first push; a permissive licence such as MIT or Apache-2.0 suits an internal-and-shared tool) and `SECURITY.md` with a reporting contact.
- `scripts/prepublish-check.sh`: scans the tree and the git history for secrets, absolute local paths, internal hostnames, ticket keys, and a configurable denylist of client and project names. It runs in CI and before every release tag.
- The repo contains no real project data. Examples and fixtures use invented names and placeholder owners.
- Config and run folders written into user projects (`.sdlc/`, `docs/plans/`) are the user's own data. The framework never uploads them anywhere.
- Contributions: `CONTRIBUTING.md` with the rule "no project- or client-specific content", plus a PR template that includes this checklist.
- Third-party style guide overrides are referenced by name only, never vendored (see §7), which also avoids licence issues.
- Anything pushed publicly is permanent, so nobody should commit a real `.sdlc/config.yaml` to this repo. `.gitignore` excludes `.sdlc/` at the repo root.

## 17. Marketplace repo (monorepo)

Decision: one public repo is the marketplace and holds several plugins. `sdlc` is the first, in `plugins/sdlc/`. This replaces the earlier two-repo idea.

```
<marketplace-repo>/
  .claude-plugin/marketplace.json
  plugins/
    sdlc/                              # this framework (plugin root)
      .claude-plugin/plugin.json       # version is set here only
      skills/ agents/ hooks/ scripts/ presets/ styleguides/ templates/ schema/
      docs/guidelines/                 # user-facing working guidelines (shipped)
      tests/fixtures/                  # kept small
    <other-plugin>/ ...
  docs/                                # maintainer docs, not part of any plugin
    sdlc/plans/  sdlc/decisions/       # this plan and the ADRs move here
    marketplace.md                     # how to add a plugin
  scripts/prepublish-check.sh  scripts/validate-all.sh
  LICENSE  SECURITY.md  CONTRIBUTING.md  README.md  .gitignore
```

```json
{
  "name": "<marketplace-name>",
  "owner": { "name": "<you>" },
  "plugins": [
    { "name": "sdlc", "source": "./plugins/sdlc",
      "description": "Gated, resumable SDLC flow with per-project config" },
    { "name": "<other-plugin>", "source": "./plugins/<other-plugin>",
      "description": "..." }
  ]
}
```

Install, for colleagues:
```
claude plugin marketplace add <you>/<marketplace-repo> --scope user
claude plugin install sdlc@<marketplace-name> --scope user
```
Project settings use `extraKnownMarketplaces` with the repo, and `enabledPlugins` with `sdlc@<marketplace-name>`.

Consequences:
- **Versioning:** each plugin has its own semver in its own `plugin.json`, never repeated in `marketplace.json`. Release notes are per plugin (`plugins/<name>/CHANGELOG.md`), and tags use the form `sdlc--v0.1.0`. Without a tag, the commit SHA is the version, so changes to other plugins can trigger updates. Setting `version` explicitly avoids that.
- **Local testing:** `claude --plugin-dir plugins/sdlc`.
- **CI:** `claude plugin validate` on the marketplace and on each plugin, plus the publish check on the whole repo.
- **Paths:** nothing inside a plugin may refer to files outside its own directory, because installs copy only the plugin folder.
- **Repo-level rules:** §16 applies to the whole repo.
- **Phase 1 first task:** create this structure and move the plan and ADR into `docs/sdlc/`.
- `/sdlc:doctor` checks that the plugin came from a known marketplace.
