#!/usr/bin/env bash
# 38-intake.test.sh: the intake hint fires on document and quality asks, once per
# session, five times in all, and arms a heed check each time it fires.
# H=<path> points the suite at a mutated copy of the hinter.
set -uo pipefail
REAL="$HOME"
H="${H:-$REAL/.claude/hinters/38-intake.sh}"
pass=0; fail=0
ok(){ pass=$((pass+1)); echo "  ok    $1"; }; ko(){ fail=$((fail+1)); echo "  FAIL  $1"; }

T=$(mktemp -d); export HOME="$T"; export TMPDIR="$T/"
mkdir -p "$T/.claude"; ln -s "$REAL/.claude/scripts" "$T/.claude/scripts"
trap 'trash "$T" 2>/dev/null || true' EXIT

fire(){ printf '%s' "$2" | env CLAUDE_HINT_SID="$1" bash "$H"; }
has(){ printf '%s' "$1" | rg -q "intake-hint"; }
reset(){ trash "$T/.claude/.inject-once" "$T/.claude/.turn-state" 2>/dev/null; true; }

# Prompts in the owner's own register, taken from asks the audit traced.
has "$(fire sA000001 "write up the plan as a doc for the team")" && ok "a document ask fires" || ko "a document ask was silent"
has "$(fire sB000002 "this dashboard is hard to skim, improve it")" && ok "a quality ask fires" || ko "a quality ask was silent"
has "$(fire sC000003 "fix the failing test in router.ts")" && ko "a plain code ask fired" || ok "a plain code ask is silent"
has "$(fire sC000003 "What all have we done to improve completion so far?")" && ko "a question about improving fired" || ok "a question that mentions improve is silent"
has "$(fire sC000003 "/write-docs the api")" && ko "a slash command fired" || ok "a slash command is silent"
has "$(fire sA000001 "now draft the readme too")" && ko "fired twice in one session" || ok "silent on the second ask of a session"

rg -q '^check=skill-invoked$' "$T/claude-heed-intake-sA000001" 2>/dev/null && rg -q '^arg=intake$' "$T/claude-heed-intake-sA000001" \
  && ok "a fire arms the intake heed check" || ko "a fire armed no heed marker"
[ -f "$T/claude-heed-intake-sC000003" ] && ko "a silent turn armed a marker" || ok "a silent turn arms nothing"

reset
for i in 1 2 3 4 5; do fire "sD00000$i" "draft a report for the PM" >/dev/null; done
has "$(fire sE000006 "draft a report for the PM")" && ko "a sixth fire went out past the cap" || ok "quiet after five fires in all"

reset; touch "$T/.claude/.no-intake-hint"
has "$(fire sF000007 "write a doc for the team")" && ko "fired while muted" || ok "the mute is honoured"
trash "$T/.claude/.no-intake-hint"

has "$(printf 'write a doc for the team' | env -u CLAUDE_CODE_SESSION_ID CLAUDE_HINT_SID= bash "$H")" && ko "fired with no session id" || ok "no session id: quiet"

echo "---- pass=$pass fail=$fail"; [ $fail -eq 0 ]
