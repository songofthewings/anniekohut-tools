#!/usr/bin/env bash
# One-time per clone: use the repo's git hooks (.githooks/), which remind you to bump plugin versions.
set -euo pipefail
cd "$(dirname "$0")/.."
git config core.hooksPath .githooks
echo "git hooks enabled (.githooks/pre-commit). Undo with: git config --unset core.hooksPath"
