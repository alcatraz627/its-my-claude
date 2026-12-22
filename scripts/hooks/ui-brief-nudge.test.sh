#!/usr/bin/env bash
export HOOK_TEST=1  # keeps real hooks fired here out of the live ledger
# Checks when the UI brief nudge speaks and when it stays quiet, on paths taken from real edits.
# Run: bash ~/.claude/scripts/hooks/ui-brief-nudge.test.sh
HOOK="$(cd "$(dirname "$0")" && pwd)/ui-brief-nudge.sh"
MARKS="$HOME/.claude/state/ui-brief-nudged"
BEFORE=$(mktemp)
ls "$MARKS" > "$BEFORE" 2>/dev/null
fails=0; total=0

edit() { # session, file, optional agent id
  jq -cn --arg s "$1" --arg f "$2" --arg a "${3:-}" '{session_id:$s, tool_name:"Edit", tool_input:{file_path:$f}} + (if $a == "" then {} else {agent_id:$a} end)'
}
check() { # name, expected (speaks|quiet), hook output
  total=$((total + 1))
  case "$2:$3" in
    speaks:*additionalContext*|quiet:) echo "PASS $1" ;;
    *) echo "FAIL $1: $3"; fails=$((fails + 1)) ;;
  esac
}

A="ui-brief-test-a-$$"; B="ui-brief-test-b-$$"; C="ui-brief-test-c-$$"; D="ui-brief-test-d-$$"
SYS="$HOME/Code/Claude/sys-pier"
OTHER="$HOME/.claude/scripts/pages"

out=$(edit "$A" "$SYS/hub/page/hub.css" | "$HOOK")
check "a stylesheet gets the brief" speaks "$out"
total=$((total + 1))
if printf '%s' "$out" | rg -q 'conventions/ui-brief.md'; then echo "PASS it names the brief"
else echo "FAIL it names the brief"; fails=$((fails + 1)); fi
total=$((total + 1))
if printf '%s' "$out" | rg -q 'permissionDecision'; then echo "FAIL it must never block"; fails=$((fails + 1))
else echo "PASS it never blocks"; fi
check "only once in a project" quiet "$(edit "$A" "$SYS/hub/page/hub.js" | "$HOOK")"
check "a sub-agent in that project gets its own" speaks "$(edit "$A" "$SYS/hub/page/hub.css" agent-1 | "$HOOK")"
check "and only once as well" quiet "$(edit "$A" "$SYS/hub/page/hub.css" agent-1 | "$HOOK")"
check "another project speaks again" speaks "$(edit "$A" "$OTHER/kit.css" | "$HOOK")"

check "JS in a page folder counts" speaks "$(edit "$B" "$SYS/hub/page/hub.js" | "$HOOK")"
check "a server script does not" quiet "$(edit "$C" "$SYS/hub/server.cjs" | "$HOOK")"
check "plain JS outside a page folder does not" quiet "$(edit "$C" "$SYS/adapters/pm2.js" | "$HOOK")"
check "a markdown doc does not" quiet "$(edit "$C" "$SYS/README.md" | "$HOOK")"
check "a Python script does not" quiet "$(edit "$C" "$SYS/.claude/ui/checks/services.py" | "$HOOK")"
check "a built bundle does not" quiet "$(edit "$C" "$SYS/dist/app.css" | "$HOOK")"
check "a dependency does not" quiet "$(edit "$C" "$SYS/node_modules/x/a.css" | "$HOOK")"
check "a test file does not" quiet "$(edit "$C" "$SYS/src/app.test.tsx" | "$HOOK")"
check "a report page does not" quiet "$(edit "$C" "$HOME/.claude/assets/reports/x/page.html" | "$HOOK")"
check "a React component does" speaks "$(edit "$D" "$HOME/Code/Versable/speedway/src/App.tsx" | "$HOOK")"
check "bad input stays quiet" quiet "$(printf 'not json' | "$HOOK")"
check "no file path stays quiet" quiet "$(jq -cn '{session_id:"x", tool_name:"Edit", tool_input:{}}' | "$HOOK")"

# A project that shares a select in six files and an empty state in six, taken from two recorded mistakes:
# a raw site picker beside SearchSelectV2, and a popover's hand-written empty line beside EmptyState.
P=$(mktemp -d); git -C "$P" init -q; mkdir -p "$P/app"
for i in 1 2 3 4 5 6; do printf 'export const P%s = () => <div><SearchSelectV2 a={1} /><EmptyState title="x" /><Button>go</Button></div>;\n' "$i" > "$P/app/page$i.tsx"; done
for i in 1 2 3; do printf 'export const R%s = () => <button>go</button>;\n' "$i" > "$P/app/raw$i.tsx"; done
write() { # session, file, text, optional old text
  jq -cn --arg s "$1" --arg f "$2" --arg n "$3" --arg o "${4:-}" '{session_id:$s, tool_name:"Edit", tool_input:{file_path:$f, new_string:$n, old_string:$o}}'
}
piece() { # name, says|silent, text to look for, hook output
  total=$((total + 1))
  if printf '%s' "$4" | rg -qF "$3"; then got=says; else got=silent; fi
  if [ "$got" = "$2" ]; then echo "PASS $1"; else echo "FAIL $1: $4"; fails=$((fails + 1)); fi
}
E="ui-brief-test-e-$$"
out=$(write "$E" "$P/app/picker.tsx" '<select className="select"><option/></select>' | "$HOOK")
piece "a raw select names the shared one and its count" says 'uses <SearchSelectV2> in 6 files (raw in 0)' "$out"
piece "and still carries the brief the first time" says 'conventions/ui-brief.md' "$out"
piece "the same file is not told twice" silent 'SearchSelectV2' "$(write "$E" "$P/app/picker.tsx" '<select id="b" />' | "$HOOK")"
piece "a hand-written empty line names the shared empty state" says '<EmptyState>' "$(write "$E" "$P/app/popover.tsx" '<p>No load sheets yet. <Link to="/new">Make one</Link></p>' | "$HOOK")"
piece "a project that mixes raw and shared buttons is left alone" silent '<Button>' "$(write "$E" "$P/app/bar.tsx" '<button onClick={go}>Go</button>' | "$HOOK")"
piece "a raw select that was already there is not this edit's" silent 'SearchSelectV2' "$(write "$E" "$P/app/old.tsx" $'<select id="a">\n<b/>' '<select id="a">' | "$HOOK")"
piece "the file that defines the shared piece may use the raw one" silent 'SearchSelectV2' "$(write "$E" "$P/app/kit.tsx" 'export function SearchSelectV2() { return <select/> }' | "$HOOK")"
trash "$P" 2>/dev/null

# Remove only the marks this run added.
for m in "$MARKS"/*; do
  [ -e "$m" ] || continue
  rg -qxF "$(basename "$m")" "$BEFORE" || trash "$m" 2>/dev/null
done
trash "$BEFORE" 2>/dev/null
echo; echo "$((total - fails))/$total passed"
[ "$fails" = 0 ]
