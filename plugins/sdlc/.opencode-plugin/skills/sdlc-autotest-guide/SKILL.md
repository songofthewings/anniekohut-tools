---
name: sdlc-autotest-guide
description: The `autotest-guide` step of the SDLC flow. Has the autotest-analyst read the change, the requirements and the existing autotests (read-only) and writes autotest-guide.md for the person who writes the automated tests. The framework never writes the tests. Normally called by /sdlc-run, which then asks gate G6.
---

> *opencode port:* `$SDLC_PLUGIN_ROOT` (set in every Bash command) is the plugin's install directory. Read bundled files through Bash: `cat "$SDLC_PLUGIN_ROOT/<path>"`.

# Step `autotest-guide`

1. `state.py step --run <run> --step autotest-guide --status running`. Read `autotests.location` with `cfg.py get autotests.location autotests.read_only`.
2. If it is `none` or missing: mark the step skipped with "no autotests configured" and stop.
3. Work out the change: the commits in `state.json` (`git diff <base>..HEAD`, base from `baseline.json`) or the working-tree diff when nothing is committed.
4. Spawn `sdlc-autotest-analyst` with the run folder, the diff range, the location, and the output path `<run>/autotest-guide.md`. Read-only access to the location is a hard rule; never clone the autotest repo into the project.
5. Check that the guide has all six sections and cites acceptance criteria. Also check every run fact it states (verify attempts and results against `<run>/verify.md` and `verify_attempts` in `state.json`, commits against `state.json`, review outcome against `review.md`). If any is wrong, correct the guide yourself before going on; never leave a known error in the file or only mention it in chat. Mark the step done and show the user the "New tests needed" section and the path. The driver asks G6 (proceed or not).
