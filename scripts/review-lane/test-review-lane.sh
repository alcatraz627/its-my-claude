#!/usr/bin/env bash
# Tests review-lane.py's telemetry and lane order without calling any model:
# a primed probe cache stands in for the outside lanes.
#   bash ~/.claude/scripts/review-lane/test-review-lane.sh
set -uo pipefail
RL="$HOME/.claude/scripts/review-lane/review-lane.py"
T=$(mktemp -d); REAL_HOME="$HOME"; export HOME="$T"
pass=0; fail=0
eq() { if [ "$2" = "$3" ]; then pass=$((pass+1)); printf 'ok   %s\n' "$1"; else fail=$((fail+1)); printf 'FAIL %s\n     want %s, got %s\n' "$1" "$3" "$2"; fi; }
has() { case "$2" in *"$3"*) pass=$((pass+1)); printf 'ok   %s\n' "$1" ;; *) fail=$((fail+1)); printf 'FAIL %s\n     missing %s in %s\n' "$1" "$3" "$2" ;; esac; }

cp /tmp/review-lane-probe.json "$T/probe.keep" 2>/dev/null
now=$(date +%s)
printf '{"codex":{"ok":true,"detail":"m","at":%s},"gemini-4-hydrogen":{"ok":true,"detail":"g","at":%s}}' "$now" "$now" > /tmp/review-lane-probe.json
has "codex leads when it is up" "$(python3 "$RL" pick)" "lane: codex"
printf '{"codex":{"ok":false,"detail":"capped","at":%s},"gemini-4-hydrogen":{"ok":true,"detail":"g","at":%s}}' "$now" "$now" > /tmp/review-lane-probe.json
out=$(python3 "$RL" pick)
has "a down codex falls through to gemini" "$out" "lane: gemini-4-hydrogen"
has "and says why codex was skipped" "$out" "skipped: codex (capped)"
printf '{"codex":{"ok":false,"detail":"x","at":%s},"gemini-4-hydrogen":{"ok":false,"detail":"y","at":%s}}' "$now" "$now" > /tmp/review-lane-probe.json
has "both outside lanes down falls to sonnet" "$(python3 "$RL" pick)" "lane: sonnet"
has "ab offers two lanes" "$(python3 "$RL" ab)" "B: opus"

printf '{"codex":{"ok":true,"detail":"m","at":%s},"gemini-4-hydrogen":{"ok":true,"detail":"g","at":%s}}' "$now" "$now" > /tmp/review-lane-probe.json
python3 "$RL" lead gemini-4-hydrogen >/dev/null
out=$(python3 "$RL" pick)
has "a set lead goes first even when codex is up" "$out" "lane: gemini-4-hydrogen"
has "and pick says codex is back" "$out" "codex is answering again"
python3 "$RL" lead --reset >/dev/null
has "reset restores codex first" "$(python3 "$RL" pick)" "lane: codex"
has "lead with no lane reports the default" "$(python3 "$RL" lead)" "no lead set"

python3 "$RL" record --lane sonnet --change repo#1 --found 4 --confirmed 3 --false-positive 1 >/dev/null
python3 "$RL" record --lane sonnet --change repo#2 --found 6 --confirmed 3 --false-positive 3 >/dev/null
has "report sums a lane's reviews and precision" "$(python3 "$RL" report)" "sonnet                 2     10          6       4        60%"
python3 "$RL" record --lane nobody --change x --found 1 --confirmed 1 --false-positive 0 >/dev/null 2>&1
eq "an unknown lane is refused" "$?" "2"

# A stand-in codex that answers into its -o file, so a paid review's answer can be followed.
mkdir -p "$T/bin" "$T/out"
printf '#!/usr/bin/env bash\nwhile [ $# -gt 0 ]; do [ "$1" = -o ] && { echo "high, app.py:3, FINDING: the answer" > "$2"; shift; }; shift; done\n' > "$T/bin/codex"
chmod +x "$T/bin/codex"
PATH="$T/bin:$PATH" python3 "$RL" review --lane codex --repo "$T" --range HEAD~1..HEAD --out "$T/out" >/dev/null 2>&1
has "a folder as --out gets the review inside it" "$(cat "$T"/out/review-*.md 2>/dev/null)" "FINDING: the answer"
PATH="$T/bin:$PATH" python3 "$RL" review --lane codex --repo "$T" --range HEAD~1..HEAD --out /dev/null/x.md >/dev/null 2>&1
has "an unwritable --out still keeps the answer" "$(cat "$T"/.claude/review-lane/runs/*.md)" "FINDING: the answer"

# A stand-in codex that answers with only a path, the shape a lost review takes. It also prints
# whether the link check was switched off for its run.
printf '#!/usr/bin/env bash\necho "guard=${CODEX_GCC_DISABLE_LOCAL_LINK_GUARD:-unset}"\nwhile [ $# -gt 0 ]; do [ "$1" = -o ] && { echo "/x/_handback.claude.md" > "$2"; shift; }; shift; done\n' > "$T/bin/codex"
out=$(PATH="$T/bin:$PATH" python3 "$RL" review --lane codex --repo "$T" --range HEAD~1..HEAD --out "$T/lost.md" 2>/dev/null)
eq "an answer that is only a path fails the run" "$?" "1"
has "and is marked pointer, not ok" "$out" "pointer codex"
has "with its full log kept, link check off" "$(cat "$T"/.claude/review-lane/runs/*.log 2>/dev/null)" "guard=1"
rows=$(python3 - "$RL" <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location("rl", sys.argv[1])
rl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rl)
answers = ["", "no findings", "No findings.", "| Severity | Line | Defect |\n|---|---:|---|\n| high | 297 | x |",
           "- **Low** [a.py](/r/a.py:4) x", "**18 findings: 3 high, 15 low.** See the report.",
           "high risk: see http://localhost:5106/x", "/r/_handback.md"]
print("".join("y" if rl.is_whole_review(t) else "n" for t in answers))
PY
)
eq "the rule on empty and odd answers" "$rows" "nyyyynnn"

if [ -f "$T/probe.keep" ]; then cp "$T/probe.keep" /tmp/review-lane-probe.json; else trash /tmp/review-lane-probe.json >/dev/null 2>&1; fi
export HOME="$REAL_HOME"; trash "$T" >/dev/null 2>&1
printf '\n%d passed, %d failed\n' "$pass" "$fail"
[ "$fail" -eq 0 ]
