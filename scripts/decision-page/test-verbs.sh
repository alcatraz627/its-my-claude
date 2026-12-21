#!/usr/bin/env bash
# Smoke test for the decision-page verbs (compose, parse, reach, submit, seen)
# and the server routes that use the same composer. Builds a scratch page with
# no origin, so a submit's wake fails without sending any ipc mail, and removes
# the page at the end. Needs the kanban server on :5106.
#   bash ~/.claude/scripts/decision-page/test-verbs.sh
set -uo pipefail

DP="$HOME/.claude/scripts/decision-page/decision-page.sh"
WZ="$HOME/.claude/scripts/decision-page/wizard.sh"
REG="$HOME/.claude/assets/decision-pages"
S="http://127.0.0.1:5106"
SLUG="zz-verbs-smoke"
PAGE="$REG/$SLUG"
pass=0; fail=0
ok() { pass=$((pass+1)); printf 'ok   %s\n' "$1"; }
no() { fail=$((fail+1)); printf 'FAIL %s\n     %s\n' "$1" "$2"; }
eq() { if [ "$2" = "$3" ]; then ok "$1"; else no "$1" "want: $(printf '%q' "$3")  got: $(printf '%q' "$2")"; fi; }
has() { case "$2" in *"$3"*) ok "$1" ;; *) no "$1" "missing '$3' in: $2" ;; esac; }

cleanup() {
  [ -d "$PAGE" ] && trash "$PAGE" >/dev/null 2>&1
  bash "$DP" pending clear "$SLUG" >/dev/null 2>&1
}
trap cleanup EXIT
[ -e "$PAGE" ] && { echo "refusing: $PAGE exists and this run did not make it" >&2; exit 2; }
mkdir -p "$PAGE"
cat > "$PAGE/config.json" <<'JSON'
{ "title": "Verbs smoke", "decisions": [
    { "id": "D1", "note": "seed", "options": [ { "code": "a", "rec": true }, { "code": "b" } ] },
    { "id": "D2", "none": true, "options": [ { "code": "a", "rec": true } ] } ],
  "sections": [ { "id": "S1" } ] }
JSON
FRESH=$'Verbs smoke:\nD1a D2a\nD1 note: seed'
FLIPPED=$'Verbs smoke:\nD1b D2z\nS1: DISAGREE: no\nnotes:\nend'
STATE='{"d":{"D1":"b","D2":"z"},"dnotes":{"D1":""},"screens":{"S1":{"agree":false,"note":"no"}},"endnotes":"end"}'

# archive, in a scratch home: only an old page nobody answered moves, and it stays on disk
H=$(mktemp -d); R2="$H/.claude/assets/decision-pages"
for x in old new answered; do mkdir -p "$R2/$x"; echo '{}' > "$R2/$x/config.json"; done
echo '{}' > "$R2/answered/.answer.json"; printf 'old\nnew\n' > "$R2/.pending.txt"
touch -t "$(date -v-6d +%Y%m%d%H%M)" "$R2/old/config.json" "$R2/answered/config.json"
HOME="$H" bash "$DP" archive --older-than 5 --dry-run >/dev/null
eq "archive: a dry run moves nothing" "$(ls "$R2"/*/.cleared 2>/dev/null)" ""
eq "archive: names the one old unanswered page" "$(HOME="$H" bash "$DP" archive --older-than 5)" $'old\narchived 1 page(s)'
eq "archive: the newer page still waits" "$(cat "$R2/.pending.txt")" "new"
eq "archive: the page is marked, not deleted" "$(ls -A "$R2/old" | sort | tr '\n' ' ')" ".cleared config.json "
trash "$H" >/dev/null 2>&1

eq "compose: the page as drawn" "$(bash "$DP" compose "$SLUG" </dev/null)" "$FRESH"
eq "compose: picks, a cleared seed, a section note and end notes" "$(printf '%s' "$STATE" | bash "$DP" compose "$SLUG")" "$FLIPPED"
eq "compose: from an empty environment" "$(env -i /bin/bash "$DP" compose "$SLUG" </dev/null)" "$FRESH"
eq "parse then compose returns the same answer" \
  "$(printf '%s' "$FLIPPED" | bash "$DP" parse "$SLUG" | bash "$DP" compose "$SLUG")" "$FLIPPED"

eq "route: dp-compose matches the command" \
  "$(curl -s -X POST "$S/api/dp-compose/$SLUG" -H 'content-type: application/json' -d "{\"state\":$STATE}" | python3 -c 'import json,sys;print(json.load(sys.stdin)["answer"])')" "$FLIPPED"
has "route: dp-parse returns the picks" \
  "$(curl -s -X POST "$S/api/dp-parse/$SLUG" -H 'content-type: application/json' -d "$(python3 -c 'import json,sys;print(json.dumps({"answer":sys.argv[1]}))' "$FLIPPED")")" '"D2":"z"'
eq "route: dp-compose on an unknown page is 404" \
  "$(curl -s -o /dev/null -w '%{http_code}' -X POST "$S/api/dp-compose/zz-no-such-page" -d '{}')" "404"

bash "$DP" pending add "$SLUG" >/dev/null
has "reach: one call covers every pending page" "$(bash "$DP" reach)" "\"$SLUG\":\"unknown\""

eq "wizard --dry-run without a tty composes the recommended answer" "$(bash "$WZ" "$SLUG" --dry-run </dev/null 2>/dev/null)" "$FRESH"

out=$(printf '%s' "$FLIPPED" | bash "$DP" submit "$SLUG"); rc=$?
eq "submit: exit 0" "$rc" "0"
has "submit: reports the failed wake" "$out" '"state":"no-origin"'
eq "submit: wrote the answer" "$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["answer"])' "$PAGE/.answer.json")" "$FLIPPED"
eq "submit: records how it arrived (cli by default)" "$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["via"])' "$PAGE/.answer.json")" "cli"
has "submit: a failed wake leaves the page pending" "$(bash "$DP" pending list)" "$SLUG"
printf '%s' "$FRESH" | bash "$DP" submit "$SLUG" >/dev/null; rc=$?
eq "submit again without --replace: exit 3, nothing replaced" "$rc" "3"
printf '%s' "$FRESH" | bash "$DP" submit "$SLUG" --replace --via chat >/dev/null; rc=$?
eq "submit --replace: exit 0" "$rc" "0"
eq "submit --via chat is recorded" "$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["via"])' "$PAGE/.answer.json")" "chat"

before=$(wc -l < "$REG/answers.jsonl" 2>/dev/null || echo 0)
bash "$DP" answer "$SLUG" >/dev/null
case "$(bash "$DP" pending list)" in *"$SLUG"*) no "answer: clears the pending page" "still pending" ;; *) ok "answer: clears the pending page" ;; esac
eq "answer: appends one line to answers.jsonl" "$(( $(wc -l < "$REG/answers.jsonl") - before ))" "1"

has "seen: first open is recorded" "$(bash "$DP" seen "$SLUG")" '"already":false'
has "seen: a second open keeps the first time" "$(bash "$DP" seen "$SLUG")" '"already":true'

printf '<p>tile</p>' > "$PAGE/tile.html"
cp "$PAGE/config.json" "$PAGE/config.keep"
python3 -c 'import json,sys;c=json.load(open(sys.argv[1]));c["sections"][0]["images"]=["tile.html"];json.dump(c,open(sys.argv[1],"w"))' "$PAGE/config.json"
bash "$DP" check "$SLUG" >/dev/null 2>&1; eq "check: an .html entry inside the folder passes" "$?" "0"
for bad in ../x.png /abs.png "~/y.png" sub/../../z.png; do
  python3 -c 'import json,sys;c=json.load(open(sys.argv[1]));c["sections"][0]["images"]=[sys.argv[2]];json.dump(c,open(sys.argv[1],"w"))' "$PAGE/config.json" "$bad"
  out=$(bash "$DP" check "$SLUG" 2>&1); rc=$?
  eq "check: '$bad' is refused" "$rc" "1"
  has "check: '$bad' gets a fix line" "$out" "fix: copy the file into"
done
printf 'png' > "$PAGE/shot.png"
setimg() { python3 -c 'import json,sys;c=json.load(open(sys.argv[1]));c["sections"][0]["images"]=[json.loads(sys.argv[2])];json.dump(c,open(sys.argv[1],"w"))' "$PAGE/config.json" "$1"; }
setimg '{"src":"shot.png","marks":[{"x":0.1,"y":0.2,"w":0.3,"h":0.4,"label":"look here"}]}'
bash "$DP" check "$SLUG" >/dev/null 2>&1; eq "check: an image with marks passes" "$?" "0"
setimg '{"src":"shot.png","marks":[{"x":0.9,"y":0.2,"w":0.3,"h":0.4}]}'
has "check: a mark that runs off the picture is refused" "$(bash "$DP" check "$SLUG" 2>&1)" "runs off the picture"
setimg '{"src":"shot.png","marks":[{"x":12,"y":0,"w":0.1,"h":0.1}]}'
has "check: a mark in pixels, not fractions, is refused" "$(bash "$DP" check "$SLUG" 2>&1)" "fractions 0 to 1"
setimg '{"src":"../x.png","marks":[]}'
has "check: an object's src obeys the folder rule" "$(bash "$DP" check "$SLUG" 2>&1)" "outside the page folder"
setimg '{"marks":[]}'
has "check: an object with no src is refused" "$(bash "$DP" check "$SLUG" 2>&1)" "needs a 'src'"
setimg '{"src":"shot.png","caption":["not","text"]}'
has "check: a caption that is not text is refused" "$(bash "$DP" check "$SLUG" 2>&1)" "caption must be text"
cp "$PAGE/config.keep" "$PAGE/config.json"
pair() { touch "$PAGE/$1" "$PAGE/$2"; python3 -c 'import json,sys;c=json.load(open(sys.argv[1]));c["sections"][0]["images"]=sys.argv[2:];json.dump(c,open(sys.argv[1],"w"))' "$PAGE/config.json" "$1" "$2"; bash "$DP" check "$SLUG" 2>&1; }
has "check: a light and dark pair it cannot match is noted" "$(pair list-light.png rows-dark.png)" "no light or dark twin"
case "$(pair list-light.png list-dark.png)" in *twin*) no "check: a matching pair gets no note" "noted" ;; *READY*) ok "check: a matching pair gets no note" ;; *) no "check: a matching pair gets no note" "not ready" ;; esac
cp "$PAGE/config.keep" "$PAGE/config.json"

# captures: what a person records or types in a page's boxes, kept in the page's own folder
python3 -c 'import json,sys;c=json.load(open(sys.argv[1]));c["captures"]=[{"id":"lines"},{"id":"talk"}];json.dump(c,open(sys.argv[1],"w"))' "$PAGE/config.json"
cap() { curl -s -X POST "$S/api/dp-captures/$SLUG" -H "Origin: ${2-$S}" -H "Host: ${3-127.0.0.1:5106}" -d "$1"; }
capcode() { curl -s -o /dev/null -w '%{http_code}' -X POST "$S/api/dp-captures/$SLUG" -H "Origin: ${2-$S}" -H "Host: ${3-127.0.0.1:5106}" -d "$1"; }
has "captures: a page with nothing recorded lists nothing" "$(cap '{"do":"list"}')" '"takes":[]'
has "captures: a take is kept" "$(cap '{"do":"add","id":"lines","kind":"audio","mime":"audio/webm","base64":"dm9pY2U=","root":"/tmp"}')" '"file":"captures/lines/1.webm"'
eq "captures: the take is in the page's folder, whatever root was sent" "$(cat "$PAGE/captures/lines/1.webm")" "voice"
eq "captures: the take plays as audio" "$(curl -s -o /dev/null -w '%{http_code} %{content_type}' "$S/dp/$SLUG/captures/lines/1.webm")" "200 audio/webm"
eq "captures: a take asked for under another name is refused" "$(curl -s -o /dev/null -w '%{http_code}' -H 'Host: evil.example:5106' "$S/dp/$SLUG/captures/lines/1.webm")" "403"
cap '{"do":"add","id":"talk","kind":"file","name":"x.html","mime":"text/html","base64":"PGI+"}' >/dev/null
eq "captures: an attached web page is a download, never a page" "$(curl -s -o /dev/null -w '%{content_type}' "$S/dp/$SLUG/captures/talk/1.html")" "application/octet-stream"
has "captures: typed words are kept" "$(cap '{"do":"text","id":"talk","text":"Tea at four."}')" '"talk":"Tea at four."'
eq "captures: a box the page does not have is 400" "$(capcode '{"do":"text","id":"nope","text":"x"}')" "400"
eq "captures: another site's page is refused" "$(capcode '{"do":"list"}' http://evil.example)" "403"
eq "captures: another name for this Mac is refused" "$(capcode '{"do":"list"}' http://evil.example:5106 evil.example:5106)" "403"
eq "captures: a body that is not JSON is 400" "$(capcode 'nope')" "400"
eq "captures: a deleted take leaves the list" "$(cap '{"do":"drop","id":"lines","n":1}' | python3 -c 'import json,sys;print([t["id"] for t in json.load(sys.stdin)["takes"]])')" "['talk']"
has "compose: filled boxes reach the answer" "$(printf '%s' '{"captures":{"lines":{"takes":2,"files":1,"text":""}}}' | bash "$DP" compose "$SLUG")" "lines: 2 takes, 1 file"
cp "$PAGE/config.keep" "$PAGE/config.json"

printf '%s' "x" | bash "$DP" submit zz-no-such-page >/dev/null 2>&1; rc=$?
eq "submit to an unknown page: exit 1" "$rc" "1"

printf '\n%d passed, %d failed\n' "$pass" "$fail"
[ "$fail" -eq 0 ]
