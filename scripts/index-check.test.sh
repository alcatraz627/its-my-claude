#!/usr/bin/env bash
# Checks index-check.py on a throwaway root: a missing table entry is reported,
# real ones, patterns, command names and census rows are not.
set -uo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
fails=0
check() { if eval "$2"; then echo "ok   $1"; else echo "FAIL $1"; fails=$((fails + 1)); fi; }

T=$(mktemp -d)
mkdir -p "$T/features" "$T/scripts"
touch "$T/features/real.md"
cat > "$T/LOOKUP.md" <<'EOF'
| Path | Purpose |
|---|---|
| `features/real.md` | exists |
| `features/gone.md` | was deleted |
| `assets/reports/X` | a placeholder |
| `assets/magi/<slug>/` | a pattern |
| `zconvert` | a command on PATH |
EOF
cat > "$T/FOLDERS.md" <<'EOF'
| `scripts/` | exists |
<!-- AUTO-GENERATED BELOW -->
| `vanished/` | census row |
EOF

out=$(INDEX_CHECK_ROOT="$T" python3 "$HERE/index-check.py" --report "$T/report.txt")
check "a deleted entry is reported" 'rg -qx "LOOKUP.md: features/gone.md" "$T/report.txt"'
check "and only that one" '[ "$(wc -l < "$T/report.txt" | tr -d " ")" = "1" ]'
check "the summary counts it" '[[ "$out" == "index-check: 1 dead index entry"* ]]'
touch "$T/features/gone.md"
INDEX_CHECK_ROOT="$T" python3 "$HERE/index-check.py" --report "$T/report.txt" > /dev/null
check "once it exists the report is empty" '[ ! -s "$T/report.txt" ]'

rm -rf "$T"
echo
[ "$fails" -eq 0 ] && echo "all passed" || echo "$fails failed"
exit "$fails"
