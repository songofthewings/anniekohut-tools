# anniekohut-tools

A Claude Code plugin marketplace.

| Plugin | Status | Description |
|---|---|---|
| `sdlc` | beta (initial version) | Gated, resumable SDLC flow with per-project configuration |

## Install

**Claude:**
```
claude plugin marketplace add songofthewings/anniekohut-tools --scope user
claude plugin install sdlc@anniekohut-tools --scope user
```

> **Status: beta.** An initial version of `sdlc` is available: the full flow from requirements to a done report runs on Claude Code. Expect rough edges and changes between versions; please report what breaks.
>
> **Codex:** works. Install: `codex plugin marketplace add songofthewings/anniekohut-tools`, then `codex plugin add sdlc@anniekohut-tools`; commands are written `$sdlc:run`. The project's own agents and skills are discovered and synced across hosts.
>
> **OpenCode:** works (the guards are not verified in a live session yet). `opencode plugin add 'github:songofthewings/anniekohut-tools#main::path:plugins/sdlc'`, then `/sdlc-init` and `/sdlc-run` (commands use a dash; `/sdlc:run` is found too).

## Update

Plugins from a third-party marketplace such as this one do not update on their own unless you turn auto-update on (Claude Code only). Users only get a new version when the plugin's `version` in `plugin.json` changes.

| Host | Update | Then |
|---|---|---|
| Claude Code | `claude plugin marketplace update`, then `claude plugin update sdlc@anniekohut-tools` (or `/plugin`, Installed or Marketplaces tab) | `/reload-plugins` or restart, then `/sdlc:doctor` |
| Codex | `codex plugin marketplace upgrade anniekohut-tools` (from a local checkout: `git pull` first) | Start a fresh Codex session, then `$sdlc:doctor` |
| opencode 2.x | `opencode plugin update` (`opencode plugin check` reports new versions; a `#main` target updates itself) | Restart opencode, then `/sdlc-doctor` |
| opencode 1.19 | `git -C ~/anniekohut-tools pull` in the checkout the `plugin` key points to | Restart opencode, then `/sdlc-doctor` |

The changelog says whether a config section must be redone after the update.

To update automatically on Claude Code: `/plugin`, Marketplaces tab, select `anniekohut-tools`, choose **Turn on auto-update**. For a marketplace added straight from GitHub, also use Check for updates or turn on Sync automatically in the plugin settings. A background update never interrupts a running session: when it has downloaded, Claude asks you to run `/reload-plugins`, otherwise it loads at the next start.

**A run in progress:** updating is fine at any time, but do not reload or restart (and do not accept the reload prompt) in the session where a run is going on. Finish the run, or stop it at a gate, then reload or restart. A newer version converts the state of older runs when it opens them, and an older plugin cannot read them afterwards.

## Quick start

In the project you want to work on:

```
cd my-project
claude
```

Then, inside Claude Code:

```
/sdlc:init                     # one-time interview; writes .sdlc/config.yaml
/sdlc:doctor                   # checks the config and the tools it needs
/sdlc:run ABC-123              # a ticket key, or free text:
/sdlc:run "add retry to the importer"
```

The flow stops at gates (plan approval, review triage, commit, deploy, pull request) and waits for your decision. Nothing is committed, pushed, deployed or opened without one. If a run is interrupted:

```
/sdlc:status                   # where is it?
/sdlc:run --resume             # continue at the same gate
```

Run only some steps, for example verify, review and commit what you already have. Steps are named by alias (`analyze`, `challenge`, `research`, `assess`, `plan`, `implement`, `verify`, `review`, `commit`, `deploy-decision`, `deploy`, `pr`, `autotest-guide`, `report`); a number also works but is a position that shifts when steps change:

```
/sdlc:run "add retry to the importer" --from verify --to commit
/sdlc:run ABC-123 --to plan                      # stop at the plan gate
/sdlc:run "add retry" --skip research,challenge  # drop skippable steps
```

To try it from a local checkout without installing: `claude --plugin-dir <path_to_base_dir>/plugins/sdlc`.

## Help

```
/sdlc:help                     # short list: start here, one line per command
/sdlc:help --verbose           # the full reference
/sdlc:help run                 # one command (also: review, deploy)
/sdlc:help --update            # one section (--commands --flow --gates --steps --update --config --extend --recipes --files)
```

More: [`plugins/sdlc/README.md`](plugins/sdlc/README.md) describes the plugin, and each skill's `SKILL.md` has the details of its step.

## Contributing

After cloning, run `scripts/install-hooks.sh` once. It enables `.githooks/pre-commit`, which reminds you to bump a plugin's `version` in `plugin.json` when you commit changes users receive (skills, agents, hooks, scripts, presets, schema, templates, style guides). Users only get an update when that number changes. At the prompt you can bump patch or minor, commit anyway, or abort; `SKIP_VERSION_CHECK=1 git commit ...` skips it once. A bump is always staged so it is part of the same commit; a version you changed by hand but did not stage is staged for you. Without a terminal (for example a commit made by Claude) it prints the reminder and does not block. For `git commit <paths>` it cannot stage anything, so it refuses (exit 1) when a bump is missing or not included; add the manifest to the paths or use `SKIP_VERSION_CHECK=1`.

## Author

Anna Kohut · [anniekohut.com](https://anniekohut.com) · [GitHub](https://github.com/songofthewings)

## License

MIT, see `LICENSE`.
