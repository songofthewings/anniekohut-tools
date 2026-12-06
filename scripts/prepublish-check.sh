#!/usr/bin/env bash
# Publish gate for a public repo. Scans tracked files and git history for things that must not be public:
# secrets, absolute local paths, internal hostnames, real ticket keys, and a private denylist of names.
# Private denylist: one extended-regex per line in .prepublish-denylist (git-ignored) or the file named by PREPUBLISH_DENYLIST.
# Allow a known false positive by adding "prepublish-ok" on the same line. Exit 1 when anything is found.
set -uo pipefail
cd "$(dirname "$0")/.."
self="scripts/prepublish-check.sh"
fail=0

patterns=(
  'secret|AKIA[0-9A-Z]{16}'
  'secret|-----BEGIN [A-Z ]*PRIVATE KEY-----'
  'secret|gh[pousr]_[A-Za-z0-9]{30,}'
  'secret|github_pat_[A-Za-z0-9_]{30,}'
  'secret|xox[baprs]-[A-Za-z0-9-]{10,}'
  'secret|sk-[A-Za-z0-9_-]{32,}'
  'secret|(api[_-]?key|token|password|passwd|secret)["'"'"']?[[:space:]]*[:=][[:space:]]*["'"'"'][A-Za-z0-9/+_=.-]{16,}["'"'"']'
  'local path|/Users/[A-Za-z0-9._-]+/'
  'local path|/home/[a-z][A-Za-z0-9._-]+/'
  'local path|C:\\Users\\[A-Za-z0-9._-]+'
  'internal host|[A-Za-z0-9-]+\.(internal|corp|intra|lan)\b([^.A-Za-z0-9_]|$)'
  'internal host|https?://(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)[0-9.]+'
  'internal host|\b(([A-Za-z0-9-]*[A-Za-z0-9])\.)atlassian\.net'
)
denylist="${PREPUBLISH_DENYLIST:-.prepublish-denylist}"
if [ -f "$denylist" ]; then
  while IFS= read -r line; do
    case "$line" in ''|'#'*) continue ;; esac
    patterns+=("denylist|$line")
  done < "$denylist"
else
  echo "note: no private denylist ($denylist); client and project names are not checked."
fi

report() { echo "  [$1] $2"; fail=1; }

echo "== tracked files"
files=$(git ls-files | grep -vxF "$self" | grep -vxF .gitignore)
for entry in "${patterns[@]}"; do
  kind=${entry%%|*}; re=${entry#*|}
  while IFS= read -r hit; do
    [ -z "$hit" ] && continue
    case "$hit" in *prepublish-ok*|*/Users/x/*|*/Users/example/*|*/Users/you/*|*/Users/user/*|*/home/you/*|*example.atlassian.net*|*your-site.atlassian.net*) continue ;; esac
    report "$kind" "$(printf %s "$hit" | cut -c1-200)"
  done < <(echo "$files" | tr '\n' '\0' | xargs -0 grep -InE -e "$re" 2>/dev/null)
done

# Real ticket keys: only the configured prefixes in PREPUBLISH_TICKET_PREFIXES (e.g. "ACME|CORE"); examples like ABC-123 stay allowed.
if [ -n "${PREPUBLISH_TICKET_PREFIXES:-}" ]; then
  while IFS= read -r hit; do
    [ -z "$hit" ] && continue
    case "$hit" in *prepublish-ok*) continue ;; esac
    report "ticket key" "$hit"
  done < <(echo "$files" | tr '\n' '\0' | xargs -0 grep -InE -e "\b(${PREPUBLISH_TICKET_PREFIXES})-[0-9]+\b" 2>/dev/null | cut -c1-200)
fi

echo "== forbidden files"
while IFS= read -r f; do report "file" "$f"; done < <(git ls-files | grep -E '(^|/)(\.env(\..*)?|.*\.pem|.*\.p12|id_rsa|\.sdlc/.*)$' | grep -v '\.env\.example$' | grep -v '/tests/fixtures/')

echo "== git history"
for entry in "${patterns[@]}"; do
  kind=${entry%%|*}; re=${entry#*|}
  [ "$kind" = "local path" ] && continue   # paths in old commits are reported once, below
  n=$(git log --all -p --no-color -G"$re" --format='%h' 2>/dev/null | grep -E -e "^\+.*($re)" | grep -vcE 'prepublish-ok|(example|x)\.atlassian\.net' || true)
  [ "${n:-0}" -gt 0 ] && report "history/$kind" "pattern '$re' added in $n line(s); inspect: git log --all -p -G'$re'"
done
n=$(git log --all -p --no-color -G'/Users/[A-Za-z0-9._-]+/' --format='%h' 2>/dev/null | grep -E '^\+.*/Users/[A-Za-z0-9._-]+/' | grep -vcE 'prepublish-ok|/Users/(x|example|you|user|bob)/' || true)
[ "${n:-0}" -gt 0 ] && report "history/local path" "$n added line(s) with /Users/<name>/ (rewrite history or accept knowingly)"

if [ "$fail" -eq 0 ]; then echo "prepublish check: clean"; else echo "prepublish check: FAILED"; fi
exit "$fail"
