# Publishing the sdlc plugin to npm

The opencode part of the plugin (`package.json` at `plugins/sdlc/`) can be published to npm as
`@anniekohut/sdlc`. Publishing is optional — the GitHub install works without it — but it adds version
pinning and faster installs (plan `002-opencode-support.md`, open item "npm publication").

State (2026-12-04): the package is publish-ready. `npm publish --dry-run` packs 74 files, ~130 kB
(agents, `.opencode-plugin/` with the ported skills, `scripts/`, `templates/`, `styleguides/`,
`presets/`, `schema/`, `docs/`, README), has zero dependencies, and no publish warnings.

## One time

1. Create an account at npmjs.com.
2. `npm login` (browser flow; enable 2FA).
3. The name is scoped, so the scope `@anniekohut` must exist: it is the npm username, or create an
   organization with that name (free for public packages). `publishConfig.access` is `public`, so
   no `--access public` is needed. Check availability with `npm view @anniekohut/sdlc` (404 = free).
4. For the automated release (below) create an npm automation token and add it to the GitHub
   repository as the secret `NPM_TOKEN`.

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

4. Publish, either from CI (preferred, adds provenance):

   ```
   git tag v<version> && git push origin v<version>
   ```

   `.github/workflows/publish.yml` runs both gates, checks the tag equals the package version and
   publishes with `--provenance`. Or by hand: `cd plugins/sdlc && npm publish --provenance=false`
   (with 2FA npm asks for an OTP or a browser confirm).

## What users get

- opencode 2.x: `opencode plugin add @anniekohut/sdlc` (pinnable as `@anniekohut/sdlc@<version>`);
  `opencode plugin update` updates.
- opencode 1.19.x (the `opencode-ai` npm line): `opencode plugin @anniekohut/sdlc` (`-g` for the
  global config); update with `opencode plugin @anniekohut/sdlc -f` (force-replaces the installed
  version). The Git and local-path installs described in the plugin README keep working.

## Notes

- **Entry resolution**: `exports["."]` points at `./.opencode-plugin/index.ts`; opencode (Bun)
  loads TypeScript directly. Both the 1.x and 2.x installers resolve the same entry.
- **Version sync**: `.claude-plugin/plugin.json` and `package.json` carry the same version and
  change together (`validate-all.sh` enforces it; `.githooks/pre-commit` copies the plugin.json
  version into package.json and stages it, so a bump only needs editing in one place). The Claude marketplace reads the former,
  npm reads the latter.
- **No install step**: the package is dependency-free (node built-ins plus bundled Python), so
  nothing runs `npm install` on it. The `files` list ships everything `SDLC_PLUGIN_ROOT` needs;
  keep it in sync when adding runtime directories.
- **Provenance**: `publishConfig.provenance` only works from GitHub Actions (OIDC token), which is
  why a laptop publish needs `--provenance=false`. The `repository` field in `package.json` is in
  the form npm wants.
