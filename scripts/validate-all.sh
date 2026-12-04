#!/usr/bin/env bash
# Run every check that does not need network access. Used locally and in CI.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "== plugin tests"
for t in plugins/sdlc/tests/test_*.py; do
  python3 -I "$t"
done

echo "== opencode port of the skills"
python3 -I plugins/sdlc/scripts/port_opencode.py --check

echo "== plugin version sync (plugin.json = package.json)"
for p in plugins/*/; do
  [ -f "$p.claude-plugin/plugin.json" ] || continue
  [ -f "$p/package.json" ] || continue
  v1=$(python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1]))["version"])' "$p.claude-plugin/plugin.json")
  v2=$(python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1]))["version"])' "$p/package.json")
  if [ "$v1" != "$v2" ]; then
    echo "  $p: plugin.json $v1 != package.json $v2" >&2
    exit 1
  fi
done

if command -v claude >/dev/null 2>&1; then
  echo "== claude plugin validate"
  claude plugin validate . 
  claude plugin validate plugins/sdlc
else
  echo "== claude CLI not found: skipping 'claude plugin validate'"
fi
