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
if printf '%s' "$out" | rg -q 'permissionDecision'; then echo "FAIL the brief must never block"; fails=$((fails + 1))
else echo "PASS the brief never blocks"; fi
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

# Boxed neutral buttons, in the shapes the owner sent back.
K=$(mktemp -d); git -C "$K" init -q; mkdir -p "$K/new" "$K/old" "$K/none"
printf '{"dependencies":{"@versable-git/ui":"0.8.6"}}' > "$K/new/package.json"
printf '{"dependencies":{"@versable-git/ui":"^0.2.2"}}' > "$K/old/package.json"
printf '{"dependencies":{}}' > "$K/none/package.json"
printf 'const a = (\n  <Button variant="outline" Icon="Edit" content="Edit" />\n);\n' > "$K/new/there.tsx"
printf 'const a = (\n  <Button\n  variant="outline"\n  Icon="Save"\n  tooltip="Keeps it"\n  content="Save"\n  />\n);\n' > "$K/new/cut.tsx"
F="ui-brief-test-f-$$"; SAYS="BARE NEUTRAL BUTTON"
bare() { piece "$1" "$2" "$SAYS" "$(write "$F" "$K/$3" "$4" "${5:-}" | "$HOOK")"; }
bare "an outline button with nothing" says new/a.tsx '<Button variant="outline" content="Save" />'
bare "the same file is told again" says new/a.tsx '<Button variant="solid" color="neutral" content="Open" />'
bare "an icon alone is not enough" says new/a.tsx '<Button variant="outline" Icon="Save" content="Save" />'
bare "Icon={null} is no way out" says new/a.tsx '<Button variant="outline" Icon={null} tooltip="Keeps it" content="Save" />'
bare "a box with both passes" silent new/a.tsx '<Button variant="outline" Icon="Save" tooltip="Keeps it for next time" content="Save" />'
bare "a reason that may be empty is no tooltip" says new/a.tsx '<Button variant="outline" Icon="Save" disabledReason={why} content="Save" />'
bare "a written-out reason is one" silent new/a.tsx '<Button variant="outline" Icon="Save" disabledReason="Name the file first" content="Save" />'
bare "an empty tooltip is none" says new/a.tsx '<Button variant="solid" Icon="Info" tooltip="" content="Save" />'
bare "a tooltip with only a side is none" says new/a.tsx '<Button variant="solid" Icon="Info" tooltipProps={{ placement: "right" }} content="Save" />'
bare "a colour that can be missing is none" says new/a.tsx '<Button variant="outline" color={danger ? "error" : undefined} content="Save" />'
bare "spaces round the equals sign" says new/a.tsx '<Button variant = "outline" content="Save" />'
bare "a colour spread in only sometimes" says new/a.tsx '<Button variant="outline" {...(danger && { color: "error" })} content="Remove" />'
bare "a tooltip in a comment is none" says new/a.tsx '<Button variant="outline" Icon="Save" /* tooltip="Keeps it" */ content="Save" />'
bare "an icon that comes and goes is none" says new/a.tsx '<Button variant="outline" Icon={saved ? "Check" : undefined} tooltip="Keeps it" content="Save" />'
bare "a preset with words loses its tooltip" says new/a.tsx '<Button variant="outline" presets="refresh" content="Try again" />'
bare "an empty tooltip on the first side" says new/a.tsx '<Button variant="outline" Icon="Save" tooltip={on ? "" : "Keeps it"} content="Save" />'
bare "a box written inside a spread" says new/a.tsx '<Button {...(send ? { variant: "outline" } : { variant: "solid", color: "primary" })} Icon="Save" content="Save" />'
bare "props spread from elsewhere are trusted" silent new/a.tsx '<Button variant="outline" {...rest} />'
bare "a preset that brings its own tooltip" silent new/a.tsx '<Button variant="outline" presets="refresh" />'
bare "a colour worked out elsewhere is one" silent new/a.tsx '<Button variant="outline" color={tone} content="Save" />'
bare "a button in a string is not drawn" silent new/a.tsx "const s = '<Button variant=\"outline\" />';"
bare "a button in a comment is not drawn" silent new/a.tsx '{/* <Button variant="outline" /> */}'
bare "a deleted tooltip is seen" says new/cut.tsx '' $'  tooltip="Keeps it"\n'
bare "the quiet look passes" silent new/a.tsx '<Button variant="text" shade Icon="Save" content="Save" />'
bare "a coloured box passes" silent new/a.tsx '<Button variant="outline" color="primary" content="Save" />'
bare "a plain Button is quiet on a new kit" silent new/a.tsx '<Button Icon="Save" content="Save" />'
bare "and a black box on an old one" says old/a.tsx '<Button Icon="Plus" content="New job" />'
bare "a button inside a Tooltip has its tip" silent new/a.tsx '<Tooltip content="What the colours mean"><Button variant="outline" Icon="Info" content="Legend" /></Tooltip>'
bare "with a condition between them too" silent new/a.tsx '<Tooltip content="What the colours mean">{on && <Button variant="outline" Icon="Info" content="Legend" />}</Tooltip>'
bare "one after a closed Tooltip has not" says new/a.tsx '<Tooltip content="Why">x</Tooltip><Button variant="outline" Icon="Info" content="Legend" />'
bare "a toggle that is primary or plain text" silent new/a.tsx '<Button variant={on ? "solid" : "text"} color={on ? "primary" : undefined} content="Board" />'
bare "a toggle with one bare side" says new/a.tsx '<Button variant={on ? "outline" : "text"} color={on ? undefined : "primary"} content="Board" />'
bare "a handler body inside a spread" silent new/a.tsx '<Button variant="outline" content="Sync" {...(busy ? { onClick: () => { stop(); }, Icon: "Close", tooltip: "Stops it" } : { onClick: start, Icon: "Play", tooltip: "Starts it" })} />'
bare "a backtick in a regex hides nothing" says new/a.tsx 'const s = t.replace(/`/g, ""); const b = <Button variant="outline" content="Save" />;'
bare "an edit inside an old tag sees the whole tag" says new/there.tsx 'content="Edit part"' 'content="Edit"'
bare "an edit elsewhere in the file is not blamed for it" silent new/there.tsx 'const b = (' 'const a = ('
bare "a project without the kit is left alone" silent none/a.tsx '<Button variant="outline">Save</Button>'
bare "a test file is left alone" silent new/a.test.tsx '<Button variant="outline" content="Save" />'

# What is refused, what is only said, and the reason that lets a button through.
mkdir -p "$K/next"; printf '{"dependencies":{"@versable-git/ui":"^0.8.8"}}' > "$K/next/package.json"
said() { piece "$1" "$2" "$3" "$(write "$F" "$K/$4" "$5" "${6:-}" | "$HOOK")"; }
DENY='"permissionDecision":"deny"'
said "a bare box is refused" says "$DENY" next/a.tsx '<Button variant="outline" content="Save" />'
said "and told the reason prop" says 'bareReason=' next/a.tsx '<Button variant="outline" content="Save" />'
said "an older kit is told the comment" says 'canon:' new/a.tsx '<Button variant="outline" content="Save" />'
said "a neutral solid is refused with an icon and a tooltip too" says "$DENY" next/a.tsx '<Button variant="solid" color="neutral" Icon="Right" tooltip="Opens the job" content="Open" />'
said "a menu button counts" says "$DENY" next/a.tsx '<MenuButton variant="outline" content="More" items={items} />'
said "a reason in words lets it through" silent BUTTON next/a.tsx '<Button variant="solid" bareReason="Sits on a picture" Icon="Close" />'
said "so does the comment" silent BUTTON new/a.tsx '<Button variant="outline" /* canon: matches the pager beside it */ content="Save" />'
said "a reason inside a spread too" silent BUTTON next/a.tsx '<Button variant="solid" {...{ bareReason: "Sits on a picture" }} Icon="Close" />'
said "an app's own menu button is left alone" silent BUTTON next/own.tsx 'import { MenuButton } from "./menu"; const a = <MenuButton variant="outline" content="More" />;'
said "a placeholder is left alone" silent BUTTON next/a.tsx '<Button variant="outline" skeleton content="Save" />'
said "one word is not a reason" says "$DENY" next/a.tsx '<Button variant="outline" bareReason="needed" content="Save" />'
said "an unpicked icon and look are only said" says 'has no icon picked and no look picked' next/a.tsx '<Button content="Save" />'
said "and never refused" silent "$DENY" next/a.tsx '<Button content="Save" />'
said "an older kit is asked for the icon only" silent 'look picked' new/a.tsx '<Button content="Save" />'
said "the app's own Button is only said" silent "$DENY" next/own.tsx 'import { Button } from "@/components/button"; const a = <Button variant="outline" content="Save" />;'
said "a second copy of an old bare button is new" says "$DENY" new/there.tsx '<Button variant="outline" Icon="Edit" content="Edit" /> <Button variant="outline" Icon="Edit" content="Edit" />' '<Button variant="outline" Icon="Edit" content="Edit" />'

# Files written through the shell, at the end of the turn.
BB="$(dirname "$HOOK")/bare-button.py"
git -C "$K" add -A; git -C "$K" -c user.name=t -c user.email=t@t -c commit.gpgsign=false commit -qm base --date "2026-01-01T00:00:00Z"
sleep 1.1; NOW=$(python3 -c 'import datetime;print(datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"))'); sleep 0.1
T="$K/turn.jsonl"
jq -cn --arg t "$NOW" '{type:"system", subtype:"stop_hook_summary", timestamp:$t}, {type:"user", timestamp:$t, message:{content:"go"}}' > "$T"
stop() { jq -cn --arg t "$T" --arg c "$K" --argjson a "${1:-false}" '{session_id:"ui-brief-test-stop", transcript_path:$t, cwd:$c, stop_hook_active:$a}' | python3 "$BB" stop; }
piece "a turn that wrote nothing ends" silent block "$(stop)"
printf 'const b = <Button variant="outline" content="New" />;\n' >> "$K/new/there.tsx"
ran() { jq -cn --arg t "$NOW" --arg c "$1" '{type:"assistant", timestamp:$t, message:{content:[{type:"tool_use", name:"Bash", input:{command:$c}}]}}' >> "$T"; }
ran "git -C $K status --short"; ran "rg -n Button $K/new"
piece "a turn that only read files is not blamed for what another session wrote" silent block "$(stop)"
ran "python3 make.py"
piece "one that ran a script is told it may be somebody else's" says "none of your commands names this file" "$(stop)"
ran "sed -i '' s/a/b/ new/there.tsx"
piece "and not when a command names the file" silent "none of your commands" "$(stop)"
piece "a bare button written through the shell sends the turn back" says '"decision": "block"' "$(stop)"
piece "and names only the new one" silent '"Edit\"' "$(stop)"
piece "only once" silent block "$(stop true)"
jq -cn '{type:"user", timestamp:"2099-01-01T00:00:00Z", message:{content:"<task-notification>"}}' >> "$T"
piece "a notice in the middle of the turn does not hide it" says '"decision": "block"' "$(stop)"
sleep 1; git -C "$K" -c user.name=t -c user.email=t@t -c commit.gpgsign=false commit -qam later
piece "a commit does not hide it" says '"decision": "block"' "$(stop)"
printf 'const b = <Button variant="outline" bareReason="Matches the pager beside it" content="New" />;\n' > "$K/new/there.tsx"
piece "a reason ends the turn" silent block "$(stop)"
printf 'const b = <Button variant="outline" content="New" />;\n' > "$K/new/fresh.tsx"
piece "a file git does not know yet is read" says 'fresh.tsx' "$(stop)"
trash "$K" 2>/dev/null

# Remove only the marks this run added.
for m in "$MARKS"/*; do
  [ -e "$m" ] || continue
  rg -qxF "$(basename "$m")" "$BEFORE" || trash "$m" 2>/dev/null
done
trash "$BEFORE" 2>/dev/null
echo; echo "$((total - fails))/$total passed"
[ "$fails" = 0 ]
