---
name: sdlc-adopt
description: Bring a project that already has a long AGENTS.md and its own agents onto the SDLC framework. Reads the instruction file(s) of the configured hosts (AGENTS.md for opencode, AGENTS.md for Codex and opencode) and the project's agents, proposes what moves into .sdlc/config.yaml, what the framework already covers, which agents overlap the core agents and which specialists to attach with a trigger, and a slimmed version of each instruction file. Writes only a proposal under .sdlc/adopt/ until the user approves each change. Never deletes anything.
---

> *opencode port:* `$SDLC_PLUGIN_ROOT` (set in every Bash command) is the plugin's install directory. Read bundled files through Bash: `cat "$SDLC_PLUGIN_ROOT/<path>"`.

# /sdlc-adopt

For a project that has been using opencode on its own: a long `AGENTS.md` that holds build commands, process rules and ticket conventions, and agents copied from repo to repo. You propose a smaller setup. The user decides every change.

Rules:
- **Never delete.** You do not delete agent files, skills or sections. Retiring an agent is the user's own action; you only say which ones overlap. A slim instruction file replaces the original only after the user approves it, and the original is kept as a backup first.
- Ask in small groups with the `question` tool (at most 4 questions per call; plain numbered text if the tool is not available). Recommended option first, marked "(Recommended)".
- Config changes go through `init_config.py` (diff first, then write), never by editing `.sdlc/config.yaml` by hand.
- `$ARGUMENTS` may contain `--include-user`: also analyse the agents in `~/.config/opencode/agents`.
- `$ARGUMENTS` may contain `--sync-hosts`: run only section 5 (other hosts) and skip the rest.

## 1. Propose

```
python3 -I "${SDLC_PLUGIN_ROOT}/scripts/adopt.py" propose --project "$PWD" --write [--include-user]
```

If it exits 1 (no instruction file and no project agents), say there is nothing to adopt and point to `/sdlc-init`. The command writes `.sdlc/adopt/proposal.md` and, for each instruction file of the configured hosts, a slim version and a backup, and changes nothing else.

Print a short markdown summary in the chat, then the absolute path of `proposal.md` on the last line:
- **Instruction file(s)**: per file, line count now and after; a table of sections with what to do (keep, move to config area X, drop because the framework covers it) and why.
- **Facts found**: build commands, ticket prefixes, workflow files, the Confluence space. These are guesses from prose; say so.
- **Agents**: each one as "overlaps `sdlc-<core agent>`" or "specialist", with the advice and any facts embedded in it (commands, prefixes, absolute paths).

If `has_config` is false, say that the framework is not configured yet: finish with `/sdlc-init` (offer the facts above as the proposed answers), then run `/sdlc-adopt` again for the extensions and the slim file.

## 2. Decide with the user

Ask only about what applies.

1. **Attach specialists.** For each agent with `suggest_trigger`: "Run `<agent>` on `<paths>`?" Options: **attach as trigger (Recommended)** (steps `implement` and `review`), also add as an extra reviewer (when `suggest` offers it), different paths (ask for them), leave it alone. Agents without paths: ask which paths they own, or skip.
2. **Overlapping agents.** For each agent that overlaps a core agent: keep it as a project rule holder (then it can still be attached by trigger), or leave it as is. Do not offer to delete. If the user wants to retire one, tell them to remove the file themselves.
3. **Facts to config.** For each build command found, show the guess (`build`, `test`, `lint`) and ask to use it for `/sdlc-init --section build` (the dry run there checks it). Same for ticket prefixes and the workflow file. This only prepares answers; the sections run the usual interview.
4. **Slim the instruction file(s).** Offer to replace each instruction file with its slim version under `.sdlc/adopt/`: **review the diff first (Recommended)**, apply, or leave it. Show the diff of each (`diff <file> .sdlc/adopt/<file without .md>.slim.md`) and the list of removed sections. Apply only on an explicit yes, per file; when the config exists the slim file already contains the managed SDLC block. If sections were removed that the user wants to keep, edit them back into the slim file before applying.

## 3. Apply

1. Config answers (triggers, extra reviewers): write the JSON from `answers_hint`, changed by the user's choices, to a temporary file outside the project, and run `init_config.py --project "$PWD" --answers <file> --section extensions` (and `--section review` if extra reviewers were chosen) with `--dry-run` first. Show the diff, then run without `--dry-run` after approval. Because an answer replaces the whole block, first read the existing `extensions` and `review` blocks with `cfg.py get extensions review` and send them merged with the new entries.
2. Slim the instruction file(s): only after the explicit yes in step 2.4.
3. Run `/sdlc-doctor` (`doctor.py --project "$PWD" --skip-tools`) and show the result; unresolved agent references appear as warnings.

## 4. Other hosts

Only when `cross_host.hosts` has more than one host. If `cross_host.problem` is set (no `source_host`), say so and point to `/sdlc-init --section identity`. Otherwise list what each host cannot see (`invisible`), the files that would be written (`files`) and the fields with no mapping (`unmapped`). Ask: **write the generated copies (Recommended)**, link skills instead of copying (`--symlink`), or leave it. On yes run `adopt.py propose --project "$PWD" --sync-hosts --apply [--symlink]` and list `written`. Hand-written files are never overwritten; generated ones carry `generated-by: sdlc-sync` and should be committed. With `--sync-hosts` in `$ARGUMENTS` start here, using `--sync-hosts` without `--apply` first to preview.

## 5. Close

List what changed, what was left alone, and what the user may do by hand: agents that overlap core agents, sections still in `AGENTS.md`, the backup location. Remind the user to commit `.sdlc/config.yaml`, `AGENTS.md` and (optionally) `.sdlc/adopt/`.
