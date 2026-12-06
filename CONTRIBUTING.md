# Contributing

Thanks for helping. One rule above all: **no project- or client-specific content.** Examples, fixtures, tests and docs use invented names, placeholder owners and example hosts (`example.atlassian.net`, `ABC-123`). This repo is public and anything pushed is permanent.

## Before you open a pull request

```
scripts/install-hooks.sh        # once per clone: version reminder on commit
scripts/validate-all.sh         # plugin tests and `claude plugin validate`
scripts/prepublish-check.sh     # secrets, local paths, internal hosts, history
```

- Changes to shipped parts of a plugin (skills, agents, hooks, scripts, presets, schema, templates, styleguides) need a version bump in that plugin's `plugin.json` and a line in its `CHANGELOG.md`.
- A plugin with a `package.json` (the opencode part) bumps it to the same version in the same change; `validate-all.sh` fails when the two differ.
- Nothing inside a plugin may refer to files outside its own directory (installs copy only the plugin folder).
- Add or update tests next to the code (`plugins/<name>/tests/`).
- Keep a private list of names to block in `.prepublish-denylist` (one regex per line; git-ignored). Mark a known false positive with `prepublish-ok` on the same line.
- Publishing the opencode part to npm (`@anniekohut/sdlc`): see `docs/sdlc/npm-publishing.md`.

The pull request template has the checklist.
