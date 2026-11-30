#!/usr/bin/env bash
# Run every check that does not need network access. Used locally and in CI.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "== plugin tests"
python3 -I plugins/sdlc/tests/test_phase1.py
python3 -I plugins/sdlc/tests/test_phase2.py
python3 -I plugins/sdlc/tests/test_phase3.py

if command -v claude >/dev/null 2>&1; then
  echo "== claude plugin validate"
  claude plugin validate . 
  claude plugin validate plugins/sdlc
else
  echo "== claude CLI not found: skipping 'claude plugin validate'"
fi
