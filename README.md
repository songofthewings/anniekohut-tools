# anniekohut-tools

A plugin marketplace for Claude Code, Codex and opencode.

| Plugin | Status | Description |
|---|---|---|
| [`sdlc`](plugins/sdlc/README.md) | beta (initial version) | Lightweight, gated, resumable SDLC flow (requirements to done report) with per-project configuration |

## sdlc

A lightweight plugin that drives a piece of work from a ticket or a free-text request to a done report, stopping at gates (plan, review, commit, deploy, pull request) for your decision. Install it once; each project keeps only a small `.sdlc/config.yaml`. It runs on Claude Code, Codex and opencode.

### Install sdlc for Claude
```
claude plugin marketplace add songofthewings/anniekohut-tools --scope user
claude plugin install sdlc@anniekohut-tools --scope user
```

Install and update for every host, command names, quick start and the list of steps: **[plugins/sdlc/README.md](plugins/sdlc/README.md)**. Changes: [`plugins/sdlc/CHANGELOG.md`](plugins/sdlc/CHANGELOG.md).

## Contributing

After cloning, run `scripts/install-hooks.sh` once. It enables `.githooks/pre-commit`, which reminds you to bump a plugin's `version` in `plugin.json` when you commit changes users receive (skills, agents, hooks, scripts, presets, schema, templates, style guides). Users only get an update when that number changes. At the prompt you can bump patch or minor, commit anyway, or abort; `SKIP_VERSION_CHECK=1 git commit ...` skips it once. A bump is always staged so it is part of the same commit; a version you changed by hand but did not stage is staged for you. The hook also copies the `plugin.json` version into `package.json` (the npm manifest) and stages it. Without a terminal (for example a commit made by Claude) it prints the reminder and does not block. For `git commit <paths>` it cannot stage anything, so it refuses (exit 1) when a bump is missing or not included; add the manifest to the paths or use `SKIP_VERSION_CHECK=1`.

Publishing to npm: [`docs/sdlc/npm-publishing.md`](docs/sdlc/npm-publishing.md). More in [`CONTRIBUTING.md`](CONTRIBUTING.md).

## Author

Anna Kohut · [anniekohut.com](https://anniekohut.com) · [GitHub](https://github.com/songofthewings)

## License

MIT, see [LICENSE](LICENSE).
