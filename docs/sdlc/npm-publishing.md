# Publishing the sdlc plugin to npm

The opencode part of the plugin (`package.json` at `plugins/sdlc/`) can be published to npm as
`opencode-sdlc`. Publishing is optional — the GitHub install works without it — but it adds version
pinning and faster installs (plan `002-opencode-support.md`, open item "npm publication").

State (2026-12-04): the package is publish-ready. `npm publish --dry-run` packs 74 files, ~130 kB
(agents, `.opencode-plugin/` with the ported skills, `scripts/`, `templates/`, `styleguides/`,
`presets/`, `schema/`, `docs/`, README), has zero dependencies, and no publish warnings.

## One time

1. Create an account at npmjs.com.
2. `npm login` (browser flow; enable 2FA).
3. The name `opencode-sdlc` is unscoped and public — no `--access public` needed. Check
   availability with `npm view opencode-sdlc` (404 = free).

## Every release

1. Run the gates:

   ```
   bash scripts/validate-all.sh        # plugin tests, port check, claude plugin validate
   bash scripts/prepublish-check.sh    # secrets, local paths, internal hosts, git history
   ```

2. Bump `version` in `plugins/sdlc/.claude-plugin/plugin.json` and in `plugins/sdlc/package.json`
   together — they must be equal, and `scripts/validate-all.sh` fails when they differ. The Claude
   marketplace reads the first, npm reads the second.

3. Preview exactly what ships:

   ```
   cd plugins/sdlc && npm publish --dry-run
   ```

4. Publish:

   ```
   npm publish
   ```

   With 2FA npm asks for an OTP or a browser confirm.

## What users get

- opencode 2.x: `opencode plugin add opencode-sdlc` (pinnable as `opencode-sdlc@<version>`);
  `opencode plugin update` updates.
- opencode 1.19.x (the `opencode-ai` npm line): `opencode plugin opencode-sdlc` (`-g` for the
  global config); update with `opencode plugin opencode-sdlc -f` (force-replaces the installed
  version). The Git and local-path installs described in the plugin README keep working.

## Notes

- **Entry resolution**: `exports["."]` points at `./.opencode-plugin/index.ts`; opencode (Bun)
  loads TypeScript directly. Both the 1.x and 2.x installers resolve the same entry.
- **Version sync**: `.claude-plugin/plugin.json` and `package.json` carry the same version and
  change together (`validate-all.sh` enforces it). The Claude marketplace reads the former,
  npm reads the latter.
- **No install step**: the package is dependency-free (node built-ins plus bundled Python), so
  nothing runs `npm install` on it. The `files` list ships everything `SDLC_PLUGIN_ROOT` needs;
  keep it in sync when adding runtime directories.
- **Provenance** (optional): `npm publish --provenance` only works when publishing from GitHub
  Actions with the OIDC token, not from a laptop. A small workflow with `NPM_TOKEN` would enable
  it; the `repository` field in `package.json` is already in the form npm wants.
