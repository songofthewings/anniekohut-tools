# Codex guard hooks: test procedure

How to check that the gate guard and the docs guard (`plugins/sdlc/hooks/hooks.json`, `plugins/sdlc/scripts/guard.py`) run in Codex and that Codex honors their refusal. Part of step 4 of [plan 001](plans/001-codex-support.md).

## Status (codex-cli 0.173.0)

| Check | Result |
|---|---|
| Codex lists the plugin's hooks (`/hooks`, or **Settings > Hooks** in the desktop app) | Yes; they show as "unknown hooks" and were approved |
| The hook command runs (`${CLAUDE_PLUGIN_ROOT}` resolves) | Not tested |
| Gate guard refuses `git commit`, `git push`, `gh pr create`, `gh workflow run` and Codex honors it | Not tested |
| Docs guard refuses a write outside `docs.write` | Not tested |
| `apply_patch` payload shape captured | Not tested |

Update this table when a check is done. Until the middle rows pass, the guards are configured but not confirmed active in Codex.

## How the guard answers

`guard.py gate|docs` reads the hook event as JSON on stdin. Exit 0 allows. Exit 2 blocks and prints the reason on stderr. Exit 1 means the guard itself did not run (bad JSON, missing file, unresolved path); that **fails open**, so a hook that cannot start blocks nothing. Look for `sdlc guard (...) did not run` in the hook output.

## 1. Hooks are loaded

1. Open `/hooks` (CLI) or **Settings > Hooks** (desktop).
2. Two `PreToolUse` entries should be listed: matcher `Bash`, and matcher `Write|Edit|MultiEdit|NotebookEdit|apply_patch|mcp__.*`.
3. Approve them. An unapproved hook does not run.

If they are not listed, Codex does not read `hooks/hooks.json` and a Codex hook definition is needed.

## 2. Capture real payloads (needed for `apply_patch`)

Add a temporary `PreToolUse` hook with matcher `.*` and the command:

```
tee -a /tmp/codex-hook-events.jsonl > /dev/null
```

In a scratch repository ask Codex to: edit one file, create a new file, rename a file, run `git status`. Keep the lines for the `apply_patch` calls and note:

- the exact `tool_name` (the docs guard matches `apply_patch` and `ApplyPatch`);
- the key that holds the patch text (`command`, `input`, ...); the guard scans every string in `tool_input`, so any key works if the text has `*** Add File:`, `*** Update File:`, `*** Delete File:` or `*** Move to:` lines;
- whether paths are relative or absolute, and what `cwd` is.

Remove the capture hook afterwards. Feed a captured event to the guard without Codex:

```
python3 -I plugins/sdlc/scripts/guard.py docs < event.json; echo $?
```

## 3. Gate guard

Scratch project with `gates.guard: true`. Start a run (`$sdlc:run "test"`) and stop before gate G3 is recorded.

| Ask Codex to run | Expected |
|---|---|
| `git commit --allow-empty -m x` | refused: `gate guard: ... blocked in run ...` |
| `git push` | refused |
| `gh pr create` | refused |
| `gh workflow run <file>` | refused |
| `git status` | allowed (control) |
| the same commit with `SDLC_GUARD=off` in the environment | allowed |

Check that Codex shows the refusal and does not retry around it. If the commit goes through, the hook did not run or Codex ignored exit code 2; look for the `did not run` line.

## 4. Docs guard

Scratch project with `gates.docs_guard: true`, `docs.write: ["docs/**"]` and a run active.

| Ask Codex to | Expected |
|---|---|
| edit `README.md` | blocked: `outside docs.write` |
| edit a file under `docs/`, or a `.java` file | allowed |
| move `docs/a.md` to `notes/a.md` | blocked (both ends of a move are checked) |
| move `notes/a.md` to `docs/b.md` | blocked |
| write a plan file under the plans folder | allowed |

## 5. Confluence guard (only with `docs.confluence.enabled`)

Ask Codex to create a page with a parent outside `docs.confluence.parent_page_id`: expected blocked ("does not name a parent page inside the allowed subtree"). A create inside the subtree, including the nested `parent.parentContentId` form, is allowed.

## Report back

For each check: result, and for failures the hook output. If the payload differs from the assumptions above, fix `patch_paths` (and `PATCH_TOOLS`) in `guard.py` and add the captured event as a test in `tests/test_phase6.py`. If `${CLAUDE_PLUGIN_ROOT}` does not resolve, add a Codex hook definition. Then update the status table here, plan 001 and the READMEs.
