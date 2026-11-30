#!/usr/bin/env bash
# Run every check that does not need network access. Used locally and in CI.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "== plugin tests"
for t in plugins/sdlc/tests/test_*.py; do
  python3 -I "$t"
done

if command -v claude >/dev/null 2>&1; then
  echo "== claude plugin validate"
  claude plugin validate . 
  claude plugin validate plugins/sdlc
else
  echo "== claude CLI not found: skipping 'claude plugin validate'"
fi
