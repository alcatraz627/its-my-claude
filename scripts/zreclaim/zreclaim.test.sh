#!/usr/bin/env bash
# zreclaim.test.sh: proves zreclaim never deletes anything you could need.
#
# Self-contained: builds a fixture tree in a temp dir, asserts against the
# hidden verbs and the real commands, tears down. PASS/FAIL per case; exits
# non-zero if any case fails. Touches only its own temp tree, never real repos.
set -uo pipefail

ZR="$(cd "$(dirname "$0")" && pwd)/zreclaim.sh"
PASS=0; FAIL=0

ok()   { PASS=$((PASS+1)); printf '  \033[32mPASS\033[0m %s\n' "$1"; }
bad()  { FAIL=$((FAIL+1)); printf '  \033[31mFAIL\033[0m %s\n' "$1"; [ -n "${2:-}" ] && printf '        %s\n' "$2"; }
have() { grep -qF "$1" "$2"; }
# answer PROMPT KEYS WANT CMD...: run CMD in a terminal, type KEYS once PROMPT shows, and wait for CMD
# to end. It waits for what happens, never for a time: asking what is in use takes seconds on a busy
# Mac, with the screen standing still. Prints the screen; 0 when WANT is on it.
answer() {
  local prompt=$1 keys=$2 want=$3 sock="zr-test-$$" seen='' cmd='' w n; shift 3
  for w in "$@"; do cmd="$cmd $(printf '%q' "$w")"; done
  tmux -L "$sock" -f /dev/null new-session -d -x 200 -y 50 "sh -c $(printf '%q' "$cmd; echo '[ended]'; sleep 90")" || return 1
  n=0; while [ "$n" -lt 600 ]; do seen="$(tmux -L "$sock" capture-pane -p -J)"; case "$seen" in *"$prompt"*|*'[ended]'*) break ;; esac; sleep 0.1; n=$((n+1)); done
  # shellcheck disable=SC2086
  tmux -L "$sock" send-keys $keys
  n=0; while [ "$n" -lt 600 ]; do seen="$(tmux -L "$sock" capture-pane -p -J)"; case "$seen" in *'[ended]'*) break ;; esac; sleep 0.1; n=$((n+1)); done
  tmux -L "$sock" kill-server >/dev/null 2>&1
  printf '%s\n' "$seen"
  case "$seen" in *"$want"*'[ended]'*) return 0 ;; *) return 1 ;; esac
}

TMP="$(mktemp -d "${TMPDIR:-/tmp}/zreclaim-test.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT
# What counts as installed or scheduled is read from this home, never from the real one.
export TUI_SCAN_DIR="$TMP/scans" IN_USE_HOME="$TMP/home"; mkdir -p "$IN_USE_HOME/.local/bin"

# ── build fixtures ───────────────────────────────────────────────────────────
# plain project (no git): mix of caches + real source that must survive
P="$TMP/proj"
mkdir -p "$P/src" "$P/data" "$P/node_modules/pkg/node_modules" "$P/.venv/lib" \
         "$P/__pycache__" "$P/dist" "$P/.next/cache"
echo "app" > "$P/src/app.js"
echo "secret" > "$P/.env"
echo "readme" > "$P/README.md"
echo "important" > "$P/data/important.csv"
echo "junk" > "$P/node_modules/pkg/index.js"
echo "junk" > "$P/node_modules/pkg/node_modules/nested.js"
echo "junk" > "$P/.venv/lib/x.py"
echo "junk" > "$P/__pycache__/x.pyc"
echo "junk" > "$P/dist/bundle.js"
echo "junk" > "$P/.next/cache/c"

# plain project with an untracked build/ (should be a candidate)
mkdir -p "$TMP/plain/build"; echo x > "$TMP/plain/build/out"

# rust: target only a candidate when Cargo.toml sits beside it
mkdir -p "$TMP/rustproj/target"; echo x > "$TMP/rustproj/target/o"; echo "[package]" > "$TMP/rustproj/Cargo.toml"
mkdir -p "$TMP/nottrust/target"; echo x > "$TMP/nottrust/target/o"

# git repo: build/ committed (tracked → must be EXCLUDED); node_modules untracked
G="$TMP/repo"
mkdir -p "$G/build" "$G/node_modules"
( cd "$G" && git init -q && git config user.email t@t && git config user.name t \
  && echo out > build/out.txt && echo nm > node_modules/x.js \
  && echo "node_modules/" > .gitignore \
  && git add build .gitignore && git commit -qm init ) >/dev/null 2>&1

# git repo with a large tracked file for the git-large report
BIG="$TMP/bigrepo"
mkdir -p "$BIG"
( cd "$BIG" && git init -q && git config user.email t@t && git config user.name t \
  && mkfile 6m huge.bin 2>/dev/null || dd if=/dev/zero of=huge.bin bs=1m count=6 >/dev/null 2>&1
  git add huge.bin && git commit -qm big ) >/dev/null 2>&1

echo "zreclaim tests"

# ── 1. detection: caches are candidates, source is not ───────────────────────
C="$TMP/cands.txt"
bash "$ZR" --__candidates "$P" > "$C" 2>/dev/null
if have "/node_modules" "$C" && have "/.venv" "$C" && have "/__pycache__" "$C" \
   && have "/dist" "$C" && have "/.next" "$C"; then ok "detects all cache categories"; else bad "detection: missing a category" "$(cat "$C")"; fi
if grep -q "/src" "$C" || grep -q "/data" "$C" || grep -q "README" "$C" || grep -q "\.env" "$C"; then
  bad "detection: a source/keep path leaked into candidates" "$(cat "$C")"; else ok "never lists src/data/.env/README"; fi

# ── 2. no descent into a matched dir ─────────────────────────────────────────
if [ "$(grep -c "/node_modules" "$C")" -eq 1 ]; then ok "prunes nested node_modules (no descent)"; else bad "descent: nested node_modules listed" "$(grep '/node_modules' "$C")"; fi

# ── 3. git-tracked exclusion + its mutation (build tracked vs untracked) ─────
RC="$TMP/repo_cands.txt"; RT="$TMP/repo_tracked.txt"
bash "$ZR" --__candidates "$G" > "$RC" 2>/dev/null
bash "$ZR" --__tracked    "$G" > "$RT" 2>/dev/null
if have "/node_modules" "$RC"; then ok "untracked node_modules IS a candidate (in repo)"; else bad "guard: node_modules missing" "$(cat "$RC")"; fi
if grep -q "/build" "$RC"; then bad "guard: TRACKED build/ leaked into deletable candidates" "$(cat "$RC")"; else ok "tracked build/ EXCLUDED from candidates"; fi
if have "/build" "$RT"; then ok "tracked build/ flagged in excluded list"; else bad "guard: tracked build/ not flagged" "$(cat "$RT")"; fi
# mutation: same-named build/ in a NON-tracked context IS a candidate → proves exclusion is caused by tracking
PC="$TMP/plain_cands.txt"; bash "$ZR" --__candidates "$TMP/plain" > "$PC" 2>/dev/null
if have "/build" "$PC"; then ok "untracked build/ IS a candidate (mutation: exclusion is caused by tracking)"; else bad "mutation: untracked build/ not detected" "$(cat "$PC")"; fi

# ── 4. target requires a Cargo.toml sibling ──────────────────────────────────
bash "$ZR" --__candidates "$TMP/rustproj" > "$TMP/rc.txt" 2>/dev/null
bash "$ZR" --__candidates "$TMP/nottrust" > "$TMP/nc.txt" 2>/dev/null
if have "/target" "$TMP/rc.txt"; then ok "target/ with Cargo.toml IS a candidate"; else bad "target: not detected with Cargo.toml" "$(cat "$TMP/rc.txt")"; fi
if grep -q "/target" "$TMP/nc.txt"; then bad "target: bare target/ (no Cargo.toml) wrongly a candidate" "$(cat "$TMP/nc.txt")"; else ok "bare target/ (no Cargo.toml) is NOT a candidate"; fi

# ── 5. delete removes only candidates; keeps survive ─────────────────────────
bash "$ZR" --__delete "$P/node_modules" "$P/.venv" "$P/__pycache__" >/dev/null 2>&1
[ ! -d "$P/node_modules" ] && [ ! -d "$P/.venv" ] && [ ! -d "$P/__pycache__" ] && ok "delete removed the named cache dirs" || bad "delete: a cache dir survived"
[ -f "$P/src/app.js" ] && [ -f "$P/.env" ] && [ -f "$P/README.md" ] && [ -f "$P/data/important.csv" ] && ok "delete left src/.env/README/data intact" || bad "delete: a keep-file was removed"

# ── 6. delete REFUSES a non-candidate path (defense in depth) ────────────────
if bash "$ZR" --__delete "$P/src" >/dev/null 2>&1; then bad "delete: accepted a non-candidate (src)"; else ok "delete refuses a non-candidate path"; fi
[ -f "$P/src/app.js" ] && ok "refused delete left src intact" || bad "refused delete still removed src"
# tracked dir is refused too
if bash "$ZR" --__delete "$G/build" >/dev/null 2>&1; then bad "delete: accepted a tracked dir"; else ok "delete refuses a git-tracked dir"; fi
[ -f "$G/build/out.txt" ] && ok "refused tracked delete left build/ intact" || bad "tracked build/ was removed"

# ── 7. protected-root refusal ────────────────────────────────────────────────
if bash "$ZR" scan / >/dev/null 2>&1; then bad "did not refuse root /"; else ok "refuses to scan /"; fi
if bash "$ZR" clean "$HOME" --dry-run >/dev/null 2>&1; then bad "did not refuse \$HOME"; else ok "refuses to clean \$HOME"; fi

# ── 8. git-large is report-only ──────────────────────────────────────────────
GL="$TMP/gl.txt"; bash "$ZR" git-large "$BIG" > "$GL" 2>/dev/null
if have "huge.bin" "$GL"; then ok "git-large reports the large tracked file"; else bad "git-large: did not report huge.bin" "$(cat "$GL")"; fi
[ -f "$BIG/huge.bin" ] && ok "git-large left the file on disk (report only)" || bad "git-large removed a file"

# ── 9. pareto: [100,50,10,1] @90% → {100,50} only ────────────────────────────
PF="$TMP/pareto.txt"
printf '100\ta\t/a\n50\tb\t/b\n10\tc\t/c\n1\td\t/d\n' > "$PF"
PR="$(bash "$ZR" --__pareto "$PF" 90 2>/dev/null)"
if [ "$(printf '%s\n' "$PR" | wc -l | tr -d ' ')" -eq 2 ] && grep -q "/a" <<<"$PR" && grep -q "/b" <<<"$PR" && ! grep -q "/c" <<<"$PR"; then
  ok "pareto selects fewest-biggest to reach coverage"; else bad "pareto: wrong selection" "$PR"; fi

# ── 10. empty tree → nothing to reclaim, exit 0 ──────────────────────────────
mkdir -p "$TMP/emptyproj/src"; echo x > "$TMP/emptyproj/src/a.js"
if bash "$ZR" scan "$TMP/emptyproj" >/dev/null 2>&1; then ok "empty tree scans cleanly (exit 0)"; else bad "empty tree scan errored"; fi

# ── 11. --json parses ────────────────────────────────────────────────────────
bash "$ZR" scan --json "$TMP/plain" > "$TMP/out.json" 2>/dev/null
if python3 -c 'import json,sys; json.load(open(sys.argv[1]))' "$TMP/out.json" 2>/dev/null; then ok "scan --json emits valid JSON"; else bad "json: invalid" "$(cat "$TMP/out.json")"; fi

# ── 12. ephemeral test/playwright residue is a candidate ─────────────────────
EPH="$TMP/eph"; mkdir -p "$EPH/test-results" "$EPH/playwright-report" "$EPH/.playwright-mcp"
echo x > "$EPH/test-results/a"; echo x > "$EPH/playwright-report/b"; echo x > "$EPH/.playwright-mcp/c"
bash "$ZR" --__candidates "$EPH" > "$TMP/eph.txt" 2>/dev/null
if have "/test-results" "$TMP/eph.txt" && have "/playwright-report" "$TMP/eph.txt" && have "/.playwright-mcp" "$TMP/eph.txt"; then
  ok "playwright/test residue detected as candidates"; else bad "ephemeral: not all detected" "$(cat "$TMP/eph.txt")"; fi

# ── 13. large loose file (outside scope) is FLAGGED but never deletable ───────
LO="$TMP/loose"; mkdir -p "$LO/node_modules"
dd if=/dev/zero of="$LO/video.bin" bs=1m count=2 >/dev/null 2>&1
dd if=/dev/zero of="$LO/node_modules/inside.bin" bs=1m count=2 >/dev/null 2>&1
SC="$TMP/scan_loose.txt"; bash "$ZR" scan --big 1 "$LO" > "$SC" 2>/dev/null
if have "video.bin" "$SC"; then ok "large loose file flagged in scan"; else bad "loose: video.bin not flagged" "$(cat "$SC")"; fi
if grep -q "inside.bin" "$SC"; then bad "loose: flagged a file INSIDE node_modules (should be pruned)"; else ok "loose finder ignores files inside cache dirs"; fi
if bash "$ZR" --__delete "$LO/video.bin" >/dev/null 2>&1; then bad "delete: accepted a loose file"; else ok "delete refuses a loose (non-dir) file"; fi
[ -f "$LO/video.bin" ] && ok "flagged loose file left on disk (report only)" || bad "loose file was deleted"

# ── 14. --min threshold filters what clean considers ─────────────────────────
# (capture to a file first: `| grep -q` under pipefail flags the producer's SIGPIPE)
bash "$ZR" clean --dry-run --min 999999 "$LO" > "$TMP/min_hi.txt" 2>/dev/null
if grep -q "Nothing to reclaim" "$TMP/min_hi.txt"; then ok "clean --min above all sizes selects nothing"; else bad "min: high --min still selected something" "$(cat "$TMP/min_hi.txt")"; fi
bash "$ZR" clean --dry-run --min 0 "$LO" > "$TMP/min_lo.txt" 2>/dev/null
if grep -q "node_modules" "$TMP/min_lo.txt"; then ok "clean --min 0 considers the node_modules candidate"; else bad "min: --min 0 missed a candidate" "$(cat "$TMP/min_lo.txt")"; fi

# ── 15. a clone that happens to be named like a cache dir is never a candidate ─
NG="$TMP/nested"; mkdir -p "$NG/build/.git" "$NG/node_modules"
echo keep > "$NG/build/precious.txt"; echo x > "$NG/node_modules/a"
bash "$ZR" --__candidates "$NG" > "$TMP/ng_c.txt" 2>/dev/null
bash "$ZR" --__tracked "$NG" > "$TMP/ng_t.txt" 2>/dev/null
if grep -q "/build" "$TMP/ng_c.txt"; then bad "nested repo: build/ with its own .git listed as deletable" "$(cat "$TMP/ng_c.txt")"; else ok "a build/ holding its own .git is not a candidate"; fi
if have "/build" "$TMP/ng_t.txt"; then ok "a build/ holding its own .git is flagged as excluded"; else bad "nested repo: not flagged" "$(cat "$TMP/ng_t.txt")"; fi
if bash "$ZR" --__delete "$NG/build" >/dev/null 2>&1; then bad "delete: accepted a dir holding a git repo"; else ok "delete refuses a dir holding its own .git"; fi
[ -f "$NG/build/precious.txt" ] && ok "refused delete left the nested repo intact" || bad "nested repo was removed"

# ── 16. --json is valid when a path has a space or a quote ───────────────────
JS="$TMP/js one"; mkdir -p "$JS/node_modules" "$TMP/js\"q/node_modules"
dd if=/dev/zero of="$JS/node_modules/a" bs=1m count=2 >/dev/null 2>&1
dd if=/dev/zero of="$TMP/js\"q/node_modules/a" bs=1m count=2 >/dev/null 2>&1
bash "$ZR" scan --json "$JS" "$TMP/js\"q" > "$TMP/js.json" 2>/dev/null
if python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); assert len(d["roots"])==2 and len(d["reclaimable"])==2' "$TMP/js.json" 2>/dev/null; then ok "scan --json is valid with a space and a quote in the paths"; else bad "json: spaces or quotes break it" "$(cat "$TMP/js.json")"; fi

# ── 17. a value flag with no value, or a bad one, is a usage error ───────────
for args in "scan --min" "scan --min abc" "scan --big" "clean --pareto 0" "clean --pareto abc" "clean --min -1" "git-large --min"; do
  out="$(bash "$ZR" $args "$TMP/plain" 2>&1 >/dev/null)"; rc=$?
  if [ "$rc" = 2 ] && ! grep -q 'unbound' <<<"$out"; then ok "$args: exit 2 with a sentence"; else bad "$args: rc=$rc" "$out"; fi
done
out="$(bash "$ZR" clean --in-use 2>&1)"; rc=$?
[ "$rc" = 2 ] && [ "$out" = "zreclaim: --in-use needs a folder" ] && ok "clean --in-use: exit 2 with a sentence" || bad "clean --in-use: rc=$rc" "$out"
bash "$ZR" scan --help >/dev/null 2>&1 && ok "scan --help exits 0" || bad "scan --help"

# ── 18. gc asks first, can be rehearsed, and refuses with no terminal ────────
GC="$TMP/gcrepo"; mkdir -p "$GC"
( cd "$GC" && git init -q && git config user.email t@t && git config user.name t && echo a > f && git add f && git commit -qm one ) >/dev/null 2>&1
packs() { ls "$GC/.git/objects/pack" 2>/dev/null | grep -c '\.pack$'; }
bash "$ZR" gc "$GC" </dev/null >/dev/null 2>&1; rc=$?
[ "$rc" = 1 ] && [ "$(packs)" = 0 ] && ok "gc with no terminal and no -y refuses and changes nothing" || bad "gc headless (rc=$rc packs=$(packs))"
out="$(bash "$ZR" gc --dry-run "$GC" 2>&1)"; rc=$?
[ "$rc" = 0 ] && [ "$(packs)" = 0 ] && grep -q "$(cd "$GC" && pwd -P)" <<<"$out" && ok "gc --dry-run lists the repo and changes nothing" || bad "gc --dry-run (rc=$rc packs=$(packs))" "$out"
bash "$ZR" gc -y "$GC" </dev/null >/dev/null 2>&1; rc=$?
[ "$rc" = 0 ] && [ "$(packs)" -ge 1 ] && ok "gc -y runs (the guards above are not just a broken gc)" || bad "gc -y (rc=$rc packs=$(packs))"

# ── 19. clean with no terminal and no -y refuses; its temp folder is gone ────
CL="$TMP/cleanme"; mkdir -p "$CL/node_modules"; dd if=/dev/zero of="$CL/node_modules/a" bs=1m count=2 >/dev/null 2>&1
mkdir -p "$TMP/tmpd"
TMPDIR="$TMP/tmpd" bash "$ZR" clean "$CL" </dev/null >/dev/null 2>&1; rc=$?
[ "$rc" = 1 ] && [ -d "$CL/node_modules" ] && ok "clean with no terminal and no -y deletes nothing (exit 1)" || bad "clean headless (rc=$rc)"
[ -z "$(ls -A "$TMP/tmpd")" ] && ok "no temp files are left behind" || bad "temp files left behind" "$(ls -A "$TMP/tmpd")"
if command -v zreclaim >/dev/null 2>&1; then
  out="$(zreclaim -V 2>&1)"; [ "$out" = "zreclaim 1.3.0" ] && ok "the installed name zreclaim starts this script" || bad "installed name" "$out"
fi

# ── 20. refusals as JSON, the abort says what to type, the picker shows folder names ──
out="$(bash "$ZR" nope --json 2>/dev/null)"; rc=$?
[ "$rc" = 2 ] && printf '%s' "$out" | python3 -c 'import json,sys; sys.exit(0 if json.load(sys.stdin)["ok"] is False else 1)' 2>/dev/null && ok "a refusal under --json is JSON" || bad "json refusal (rc=$rc)" "$out"
out="$(bash "$ZR" scan --json "$TMP/nowhere" 2>/dev/null)"; rc=$?
[ "$rc" = 1 ] && grep -q '"ok": false' <<<"$out" && ok "a refusal from inside the root check is JSON too" || bad "json root refusal (rc=$rc)" "$out"
out="$(bash "$ZR" clean "$CL" </dev/null 2>&1 >/dev/null)"
case "$out" in *"add -y"*) ok "an abort with no terminal says to add -y" ;; *) bad "abort hint" "$out" ;; esac
SMOKE="$HOME/.claude/scripts/tui/smoke.sh"
if command -v tmux >/dev/null 2>&1 && command -v fzf >/dev/null 2>&1 && [ -f "$SMOKE" ]; then
  DEEP="$TMP/pick/$(printf 'a-rather-long-folder-name/%.0s' 1 2 3 4)zz-owner"; mkdir -p "$DEEP/node_modules"
  dd if=/dev/zero of="$DEEP/node_modules/a" bs=1m count=2 >/dev/null 2>&1
  # --until: the screen stands still while what is in use is asked, and the list is not up yet.
  out="$(bash "$SMOKE" --by-path --size 100x30 --until "enter deletes" -- "$ZR" clean --pick --dry-run "$TMP/pick" 2>&1)"
  grep -q 'zz-owner/node_modules' <<<"$out" && ok "the picker shows the folder's own name on a long path" || bad "picker path cut" "$(printf '%s\n' "$out" | grep node)"
  out="$(bash "$SMOKE" --by-path --size 100x30 --until "enter deletes" --keys "Tab" --keys "Enter" --expect "about to delete 1 dir" --may-exit -- "$ZR" clean --pick --dry-run "$TMP/pick" 2>&1)"
  case "$out" in *PASS*) ok "a picked row is read back to its full path" ;; *) bad "pick read-back" "$out" ;; esac
fi

# ── 21. a folder in use is listed apart with the reason, and no flag takes it ─
U="$TMP/used"; H="$IN_USE_HOME"; mkdir -p "$H/Library/LaunchAgents" "$H/.pm2" "$H/.claude/scripts/daily-run"
for d in linked agent pm2 hook mcp job open script free "sp ace"; do
  mkdir -p "$U/$d/dist"; dd if=/dev/zero of="$U/$d/dist/prog" bs=1m count=2 >/dev/null 2>&1
done
mkdir -p "$U/script/.venv/bin" "$U/script/bin"
dd if=/dev/zero of="$U/script/.venv/bin/python" bs=1m count=2 >/dev/null 2>&1
U="$(cd "$U" && pwd -P)"
ln -s "$U/linked/dist/prog" "$H/.local/bin/linked"
printf '#!/bin/sh\nexec "%s/script/bin/run" "$@"\n' "$U" > "$H/.local/bin/script"
printf '#!/bin/sh\nexec "$DIR/.venv/bin/python" x.py\n' > "$U/script/bin/run"
printf '<?xml version="1.0"?><plist version="1.0"><dict><key>ProgramArguments</key><array><string>%s/agent/dist/prog</string><string>%s/sp ace/dist/prog</string></array></dict></plist>' "$U" "$U" > "$H/Library/LaunchAgents/test.agent.plist"
printf '<plist><dict><string>cut off' > "$H/Library/LaunchAgents/test.damaged.plist"
printf '[{"name":"svc","pm_exec_path":"%s/pm2/dist/prog","args":["--key","hunter2"],"env":{"TOKEN":"hunter2"}},{"name":null}]' "$U" > "$H/.pm2/dump.pm2"
printf '{"hooks":{"Stop":[{"hooks":[{"type":"command","command":"\\"%s/hook/dist/prog\\" stop"}]}]}}' "$U" > "$H/.claude/settings.json"
printf '{"projects":{"/p":{"mcpServers":{"m":{"command":"node","args":["%s/mcp/dist/prog"]}}}}}' "$U" > "$H/.claude.json"
printf '[{"name":"j","run":"bash %s/job/dist/prog"}]' "$U" > "$H/.claude/scripts/daily-run/jobs.json"
tail -f "$U/open/dist/prog" >/dev/null 2>&1 & HOLD=$!
bash "$ZR" scan --json "$U" > "$TMP/used.json" 2>/dev/null
why() { python3 -c 'import json,sys; print(next((r["why"] for r in json.load(open(sys.argv[1]))["in_use"] if r["path"]==sys.argv[2]), "not listed"))' "$TMP/used.json" "$U/$1"; }
while IFS='|' read -r dir want; do
  got="$(why "$dir")"; case "$got" in *"$want"*) ok "in use: $dir ($want)" ;; *) bad "in use: $dir, wanted $want" "$got" ;; esac
done <<'EOF'
linked/dist|command ~/.local/bin/linked
script/.venv|needed by command ~/.local/bin/script
agent/dist|LaunchAgent test.agent
sp ace/dist|LaunchAgent test.agent
pm2/dist|pm2 svc
hook/dist|hook in settings.json
mcp/dist|MCP server
job/dist|daily job
open/dist|running tail
free/dist|not listed
script/dist|not listed
EOF
grep -q hunter2 "$TMP/used.json" && bad "a secret from the pm2 list was printed" || ok "nothing secret from the pm2 list is printed"
bash "$ZR" --__delete "$U/linked/dist" >/dev/null 2>&1 && bad "delete: accepted a folder in use" || ok "delete refuses a folder in use, whatever the list said"
printf '#!/usr/bin/python3\nraise SystemExit(3)\n' > "$TMP/blind.py"
ZRECLAIM_IN_USE="$TMP/blind.py" bash "$ZR" clean --all -y "$U" >/dev/null 2>&1; rc=$?
[ "$rc" = 1 ] && [ -d "$U/free/dist" ] && ok "nothing is deleted when the in-use check fails" || bad "blind clean (rc=$rc)"
bash "$ZR" clean --all --pareto 100 -y "$U" > "$TMP/used.txt" 2>&1
left="$(ls -d "$U"/*/dist "$U/script/.venv" 2>/dev/null | sed "s|$U/||" | sort | tr '\n' ' ')"
[ "$left" = "agent/dist hook/dist job/dist linked/dist mcp/dist open/dist pm2/dist script/.venv sp ace/dist " ] \
  && ok "clean --all -y takes the unused folders and leaves every one in use" || bad "clean --all -y" "$left"
kill "$HOLD" 2>/dev/null
bash "$ZR" clean --in-use "$U/linked/dist" -y </dev/null >/dev/null 2>&1; rc=$?
[ "$rc" = 1 ] && [ -d "$U/linked/dist" ] && ok "--in-use needs the name typed, -y or not" || bad "--in-use headless (rc=$rc)"
if command -v tmux >/dev/null 2>&1 && [ -f "$SMOKE" ]; then
  typed() { answer "Type linked/dist" "$1 Enter" "$2" env IN_USE_HOME="$H" "$ZR" clean --in-use "$U/linked/dist"; }
  if out="$(typed dist "Not the name")"; then [ -d "$U/linked/dist" ] && ok "a wrong name deletes nothing" || bad "a wrong name deleted it"; else bad "wrong name" "$out"; fi
  if out="$(typed linked/dist "deleted /")"; then [ ! -d "$U/linked/dist" ] && ok "its name, typed, deletes it" || bad "typed name left it"; else bad "typed name" "$out"; fi
fi

# ── 22. the last result is shown with its age, and a delete never relies on it ─
K="$TMP/kept"; mkdir -p "$K/a/dist" "$K/b/dist"
dd if=/dev/zero of="$K/a/dist/x" bs=1m count=2 >/dev/null 2>&1; dd if=/dev/zero of="$K/b/dist/x" bs=1m count=2 >/dev/null 2>&1
bash "$ZR" scan "$K" > "$TMP/k1.txt" 2>/dev/null; bash "$ZR" scan "$K" > "$TMP/k2.txt" 2>/dev/null; bash "$ZR" scan --fresh "$K" > "$TMP/k3.txt" 2>/dev/null
! grep -q '^scanned' "$TMP/k1.txt" && grep -q '^scanned .*[ow]$' "$TMP/k2.txt" && ! grep -q '^scanned' "$TMP/k3.txt" \
  && ok "a second scan shows the last result with its age, --fresh scans again" || bad "kept scan" "$(head -3 "$TMP/k2.txt")"
ln -s "$K/a/dist/x" "$H/.local/bin/late"
out="$(bash "$ZR" clean --all -y "$K" 2>/dev/null)"
[[ "$out" == *"scanned "* ]] && [ -d "$K/a/dist" ] && [ ! -d "$K/b/dist" ] && ok "a folder that came into use after the scan is kept" || bad "clean from a kept scan" "$out"
bash "$ZR" scan "$K" > "$TMP/k4.txt" 2>/dev/null
grep -q '^scanned' "$TMP/k4.txt" && bad "a result from before the delete was shown" || ok "a delete drops the last result"

# ── 23. home and clear, on a home folder made here, with stand-in tools ───────
FH="$TMP/fh"; FB="$TMP/fb"; mkdir -p "$FH" "$FB"; FH="$(cd "$FH" && pwd -P)"
cat > "$FB/npm" <<EOF
#!/bin/sh
[ "\$1 \$2 \$3" = "config get cache" ] && { echo "$FH/.npm"; exit 0; }
[ -e "$FB/slow" ] && { touch "$FB/running"; sleep 6; }
echo "npm \$*" >> "$FB/calls"; find "$FH/.npm/_cacache" -type f -delete
EOF
cat > "$FB/ollama" <<EOF
#!/bin/sh
case "\$1" in
  list) [ -e "$FB/hang" ] && { sleep 37 & echo \$! > "$FB/hang.pid"; wait; }
        printf 'NAME ID SIZE MODIFIED\nbig:7b    abc    4.2 GB    3 months ago\nwarm:1b    def    274 MB    2 days ago\nodd row\n' ;;
  ps) printf 'NAME ID\n'; cat "$FB/loaded" 2>/dev/null ;;
  rm) echo "ollama rm \$2" >> "$FB/calls" ;;
esac
EOF
cat > "$FB/ztrash" <<'EOF'
#!/bin/sh
case "$1" in
  --dry-run) echo "Trash  2 items, 2.0M" ;;
  -y) find "$ZTRASH_DIR" -mindepth 1 -delete ;;
esac
EOF
cat > "$FB/trash" <<EOF
#!/bin/sh
mkdir -p "$FH/.Trash"; for f in "\$@"; do mv "\$f" "$FH/.Trash/"; done
EOF
chmod +x "$FB"/*
# put FILE [MB]: a file of that size in the made home, with its folders
put() { mkdir -p "$(dirname "$FH/$1")"; dd if=/dev/zero of="$FH/$1" bs=1m count="${2:-1}" >/dev/null 2>&1; }
# zh ARGS: zreclaim against the made home only. ZPATH picks which stand-ins exist.
zh() { env -u PYTHONPYCACHEPREFIX ZRECLAIM_HOME="$FH" ZRECLAIM_BIG=1048576 PATH="${ZPATH:-$FB}:/usr/bin:/bin:/usr/sbin:/sbin" bash "$ZR" "$@" </dev/null; }
# q FILE EXPR: a Python expression over the last JSON line of FILE (d), with kinds by id (k)
q() { python3 -c 'import json,sys; d=json.loads(open(sys.argv[1]).read().splitlines()[-1]); k={x["id"]:x for x in d.get("kinds",[])}; print(eval(sys.argv[2]))' "$1" "$2"; }

mkdir -p "$FH/src/live"
put ".cache/Python$FH/src/live/a.cpython-312.pyc"
put ".cache/Python$FH/src/gone/b.cpython-312.pyc"
put ".cache/Python$FH/src/mixed/c.cpython-312.pyc"; put ".cache/Python$FH/src/mixed/notes.txt"
put ".npm/_cacache/blob" 3
put ".ollama/models/blobs/x" 2
put ".claude/projects/-p/s.jsonl" 2
put "Library/Application Support/Steam/steamapps/common/A Game/data" 2
put "Videos/clip" 3
put "Downloads/Shown_App_1.2.dmg"; put "Downloads/Stranger-3.dmg"; mkdir -p "$FH/Applications/Shown App.app"
put "Library/Caches/ms-playwright/chromium-900/x" 2; put "Library/Caches/ms-playwright/chromium-1100/x" 2
put ".Trash/old" 2
hub=".cache/huggingface/hub"
put "$hub/blobs/aa/both" 2; put "$hub/blobs/aa/onlyone" 2
for m in one two; do mkdir -p "$FH/$hub/models--org--$m/snapshots/r"; ln -s ../../../blobs/aa/both "$FH/$hub/models--org--$m/snapshots/r/w"; done
ln -s ../../../blobs/aa/onlyone "$FH/$hub/models--org--one/snapshots/r/own"
put "Code/app/dist/x" 2; put "Code/app/node_modules/y" 2; put "Code/app/src/z"

J="$TMP/home.jsonl"; zh home --json > "$J" 2>"$TMP/home.err"
[ "$(q "$J" 'd["type"] + str(d["schema"])')" = result1 ] && [ "$(q "$J" 'd["errors"]')" = "[]" ] && ok "home --json ends in one result, with no rule failing" || bad "home --json" "$(tail -c 600 "$J"; cat "$TMP/home.err")"
python3 -c 'import json,sys; [json.loads(l) for l in open(sys.argv[1])]' "$J" 2>/dev/null && [ "$(grep -c '"type": "kind"' "$J")" -gt 5 ] && ok "each kind is its own JSON line before the result" || bad "stream"
want='["build-output", "claude-transcripts", "huggingface", "installers", "npm", "old-browsers", "ollama", "other", "project-packages", "python-cache", "steam", "trash"]'
got="$(q "$J" 'json.dumps(sorted(i for i in k if i != "pip"))')"
[ "$got" = "$want" ] && ok "home lists every kind the made home holds" || bad "kinds" "$got"
[ "$(q "$J" '[i["name"].rsplit("/",1)[1] for i in k["python-cache"]["items"]]')" = "['gone']" ] && ok "compiled Python is dead only when its source folder is gone and it holds nothing else" || bad "dead pycache" "$(q "$J" 'k["python-cache"]["items"]')"
[ "$(q "$J" '[i["id"] for i in k["installers"]["items"]], [i["id"] for i in k["old-browsers"]["items"]]')" = "(['Shown_App_1.2.dmg'], ['playwright/chromium-900'])" ] && ok "only an installed app's installer, and only the older browser" || bad "installers/browsers"
[ "$(q "$J" '[i["id"] for i in k["build-output"]["items"]], [i["id"] for i in k["project-packages"]["items"]]')" = "(['~/Code/app/dist'], ['~/Code/app/node_modules'])" ] && ok "project folders are split into build output and packages" || bad "projects" "$(q "$J" 'k.get("build-output")')"
[ "$(q "$J" '"~/Videos" in [i["id"] for i in k["other"]["items"]] and "~/.npm" not in [i["id"] for i in k["other"]["items"]]')" = True ] && ok "folders with no rule are listed, less what a rule counted" || bad "other" "$(q "$J" 'k["other"]["items"]')"
[ "$(q "$J" 'k["ollama"]["items"][0]["bytes"], k["trash"]["bytes"], k["claude-transcripts"]["clear"], k["steam"]["clear"], k["other"]["clear"]')" = "(4200000000, 2097152, None, None, None)" ] && ok "sizes from the tools; only copy, Steam and unknown have no clear" || bad "sizes/clear" "$(q "$J" 'k["ollama"]["items"], k["trash"]')"
[ "$(q "$J" '[g["id"] for g in d["groups"]]')" = "['dead', 'comes_back', 'download_again', 'only_copy', 'not_known']" ] && ok "groups come in cost order" || bad "group order"

# the written contract and what is printed name the same fields
contract() { python3 - "$(dirname "$ZR")/contract.md" "$1" "$2" <<'PY'
import json, re, sys
want = json.loads(re.search(r"```json\n(.*?)```", open(sys.argv[1]).read(), re.S).group(1))
d = json.loads(open(sys.argv[2]).read().splitlines()[-1])
if sys.argv[3] == "result":
    kinds = d["kinds"]
    seen = {"result": [set(d)], "group": [set(g) for g in d["groups"]], "kind": [set(k) for k in kinds],
            "item": [set(i) for k in kinds for i in k["items"]], "clear": [set(k["clear"]) for k in kinds if k["clear"]]}
elif sys.argv[3] == "start":
    d = json.loads(open(sys.argv[2]).read().splitlines()[0])
    seen = {"start": [set(d)], "start_group": [set(g) for g in d["groups"]]}
elif sys.argv[3] == "refusal":
    seen = {"refusal": [set(d)]}
else:
    seen = {"cleared": [set(d)]}
bad = [f"{name}: {sorted(keys ^ set(want[name]))}" for name, all_ in seen.items() for keys in all_ if keys != set(want[name])]
if d["schema"] != want["schema"]:
    bad.append("schema number")
print("; ".join(sorted(set(bad))))
PY
}
diff="$(contract "$J" result 2>&1)"; [ -z "$diff" ] && ok "home prints exactly the fields contract.md lists" || bad "contract: home" "$diff"
zh clear npm --dry-run --json > "$TMP/dry.json" 2>/dev/null
diff="$(contract "$TMP/dry.json" cleared 2>&1)"; [ -z "$diff" ] && ok "clear prints exactly the fields contract.md lists" || bad "contract: clear" "$diff"
[ -f "$FH/.npm/_cacache/blob" ] && [ ! -e "$FB/calls" ] && ok "clear --dry-run calls no tool and removes nothing" || bad "dry run"

diff="$(contract "$J" start 2>&1)"; [ -z "$diff" ] && ok "a scan's first line is the start line contract.md lists" || bad "contract: start" "$diff"
[ "$(q "$J" 'd["by"]')" = terminal ] && ZRECLAIM_BY=Space zh home --json --fresh 2>/dev/null >"$TMP/by.jsonl" && [ "$(q "$TMP/by.jsonl" 'd["by"]')" = Space ] && ok "the result says who scanned" || bad "by"

# guard 1: a kind with no clear verb refuses
for kd in claude-transcripts steam other; do
  zh clear "$kd" -y >/dev/null 2>"$TMP/e"; rc=$?
  [ "$rc" = 1 ] && grep -q "no clear here" "$TMP/e" && ok "clear $kd refuses" || bad "clear $kd (rc=$rc)" "$(cat "$TMP/e")"
done
[ -f "$FH/.claude/projects/-p/s.jsonl" ] && ok "the transcripts are still there" || bad "transcripts removed"

# guard 2: a tool that is missing drops its kind
mkdir -p "$TMP/fb2"; cp "$FB/npm" "$FB/trash" "$TMP/fb2/"
ZPATH="$TMP/fb2" zh home --json --fresh > "$TMP/less.jsonl" 2>/dev/null
[ "$(q "$TMP/less.jsonl" '"ollama" in k, "trash" in k, "npm" in k')" = "(False, False, True)" ] && ok "a kind whose tool is missing is absent" || bad "missing tool" "$(q "$TMP/less.jsonl" 'list(k)')"
[ "$(q "$TMP/less.jsonl" '"~/.ollama" in [i["id"] for i in k["other"]["items"]]')" = True ] && ok "and its folder is counted among those with no rule" || bad "missing tool: folder lost"

# guard 3: in use is refused, whatever the flags
tail -f "$FH/.npm/_cacache/blob" >/dev/null 2>&1 & HOLD=$!
echo "big:7b abc" > "$FB/loaded"
zh clear npm -y --json > "$TMP/use.json" 2>/dev/null; rc=$?
[ "$rc" = 1 ] && [ -s "$FH/.npm/_cacache/blob" ] && [ "$(q "$TMP/use.json" 'd["refused"][0]["why"].startswith("running tail"), d["done"]')" = "(True, [])" ] && ok "a cache in use is refused and left alone" || bad "in use: npm (rc=$rc)" "$(cat "$TMP/use.json")"
zh clear ollama big:7b -y >/dev/null 2>&1; rc=$?
[ "$rc" = 1 ] && ! grep -q "rm big" "$FB/calls" 2>/dev/null && ok "a loaded model is refused" || bad "loaded model (rc=$rc)"
kill "$HOLD" 2>/dev/null; wait "$HOLD" 2>/dev/null; : > "$FB/loaded"
printf '#!/usr/bin/python3\nraise SystemExit(3)\n' > "$TMP/blind.py"
ZRECLAIM_IN_USE="$TMP/blind.py" zh clear npm -y >/dev/null 2>&1; rc=$?
[ "$rc" = 1 ] && [ -s "$FH/.npm/_cacache/blob" ] && ok "when the in-use check fails, nothing is cleared" || bad "blind clear (rc=$rc)"

# guard 4: two clears at once do not overlap
touch "$FB/slow"; zh clear npm -y >/dev/null 2>&1 & FIRST=$!
for _ in $(seq 100); do [ -e "$FB/running" ] && break; sleep 0.1; done
zh clear python-cache -y >/dev/null 2>"$TMP/e"; rc=$?
[ "$rc" = 1 ] && grep -q "another clear is running" "$TMP/e" && [ -d "$FH/.cache/Python$FH/src/gone" ] && ok "a second clear is refused while the first runs" || bad "lock (rc=$rc)" "$(cat "$TMP/e")"
wait "$FIRST"; rm -f "$FB/slow" "$FB/running"
grep -q "npm cache clean --force" "$FB/calls" && ok "the first clear ran the owning tool's own command" || bad "npm command" "$(cat "$FB/calls")"

# what a clear takes and what it leaves
zh clear python-cache -y --json > "$TMP/c.json" 2>/dev/null; rc=$?
[ "$rc" = 0 ] && [ ! -e "$FH/.cache/Python$FH/src/gone" ] && [ -e "$FH/.cache/Python$FH/src/live/a.cpython-312.pyc" ] && [ -e "$FH/.cache/Python$FH/src/mixed/notes.txt" ] && ok "clear python-cache removes the dead folder and nothing else" || bad "python clear (rc=$rc)" "$(cat "$TMP/c.json")"
zh home --kept --json > "$TMP/kept.jsonl" 2>/dev/null
[ "$(q "$TMP/kept.jsonl" 'k.get("python-cache", {}).get("items", [])')" = "[]" ] && ok "the kept result no longer shows what was cleared" || bad "kept after clear"
zh clear old-browsers -y >/dev/null 2>&1; rc=$?; [ "$rc" = 2 ] && ok "a kind that wants items named refuses without them" || bad "pick kind (rc=$rc)"
zh clear installers Shown_App_1.2.dmg >/dev/null 2>"$TMP/e"; rc=$?
[ "$rc" = 1 ] && [ -f "$FH/Downloads/Shown_App_1.2.dmg" ] && grep -q "add -y" "$TMP/e" && ok "with no terminal and no -y nothing is cleared" || bad "headless clear (rc=$rc)" "$(cat "$TMP/e")"
zh clear installers nope.dmg -y >/dev/null 2>&1; rc=$?; [ "$rc" = 2 ] && ok "an item that is not listed is refused" || bad "unknown item (rc=$rc)"
zh clear installers --all -y >/dev/null 2>&1
[ -f "$FH/.Trash/Shown_App_1.2.dmg" ] && [ -f "$FH/Downloads/Stranger-3.dmg" ] && ok "installers go to the Trash, a stranger's stays" || bad "installers"
zh clear huggingface org/one -y >/dev/null 2>&1
[ -f "$FH/$hub/blobs/aa/both" ] && [ ! -e "$FH/$hub/blobs/aa/onlyone" ] && [ ! -d "$FH/$hub/models--org--one" ] && [ -d "$FH/$hub/models--org--two" ] && ok "a model takes its own files and leaves the shared one" || bad "shared blobs"
zh clear ollama warm:1b -y >/dev/null 2>&1; grep -qx "ollama rm warm:1b" "$FB/calls" && ok "a model is removed by ollama rm" || bad "ollama rm" "$(cat "$FB/calls")"
zh clear build-output --all -y >/dev/null 2>&1; rc=$?
[ "$rc" = 0 ] && [ ! -d "$FH/Code/app/dist" ] && [ -d "$FH/Code/app/node_modules" ] && [ -f "$FH/Code/app/src/z" ] && ok "clear build-output goes through zreclaim's own delete" || bad "build clear (rc=$rc)"
zh clear trash -y >/dev/null 2>&1; [ -z "$(ls -A "$FH/.Trash")" ] && ok "clear trash is ztrash" || bad "trash"

# at a terminal the confirm is asked, and only yes clears
if command -v tmux >/dev/null 2>&1 && [ -f "$SMOKE" ]; then
  asked() { put ".gradle/caches/8.1/x"; answer "Clear 1" "$1" "$2" env ZRECLAIM_HOME="$FH" PATH="$FB:/usr/bin:/bin:$(dirname "$(command -v gum || echo /usr/bin/gum)")" bash "$ZR" clear gradle; }
  if out="$(asked "n Enter" "nothing cleared")"; then [ -d "$FH/.gradle/caches" ] && ok "answering no clears nothing" || bad "no, and it cleared"; else bad "confirm: no" "$out"; fi
  if out="$(asked "y Enter" "cleared 1")"; then [ ! -d "$FH/.gradle/caches" ] && ok "answering yes clears it" || bad "yes left it"; else bad "confirm: yes" "$out"; fi
fi

# empty and odd input
mkdir -p "$TMP/bare"
ZRECLAIM_HOME="$TMP/bare" PATH="/usr/bin:/bin" bash "$ZR" home --json > "$TMP/bare.jsonl" 2>/dev/null; rc=$?
[ "$rc" = 0 ] && [ "$(q "$TMP/bare.jsonl" 'sum(g["bytes"] for g in d["groups"]), d["errors"]')" = "(0, [])" ] && ok "an empty home answers with nothing and no error" || bad "empty home (rc=$rc)" "$(cat "$TMP/bare.jsonl")"
echo '{"schema": 1, "hom' > "$FH/.local/state/zcmd/zreclaim/home.json"
zh home --kept >/dev/null 2>&1; rc=$?; zh home --json > "$TMP/again.jsonl" 2>"$TMP/again.err"; rc2=$?
[ "$rc" = 1 ] && [ "$rc2" = 0 ] && [ "$(q "$TMP/again.jsonl" 'd["type"]')" = result ] && ok "a cut-off kept result is scanned again" || bad "corrupt kept (--kept rc=$rc, scan rc=$rc2)" "$(tail -c 400 "$TMP/again.jsonl"; tail -n 8 "$TMP/again.err")"
zh clear nonsense >/dev/null 2>&1; a=$?; zh home --nope >/dev/null 2>&1; b=$?; [ "$a$b" = 22 ] && ok "an unknown kind or flag is a usage error" || bad "usage ($a $b)"

# what a screen over these commands relies on
refusal() { zh "$@" >"$TMP/ref.json" 2>/dev/null; q "$TMP/ref.json" 'd["code"]'; }
[ "$(refusal clear steam -y --json)" = no-clear ] && [ "$(refusal clear installers --json -y)" = needs-item ] && [ "$(refusal clear installers nope --json -y)" = unknown-item ] && ok "a refusal under --json carries a code" || bad "codes" "$(cat "$TMP/ref.json")"
diff="$(contract "$TMP/ref.json" refusal 2>&1)"; [ -z "$diff" ] && ok "a refusal has the fields contract.md lists" || bad "contract: refusal" "$diff"
rm -f "$FH/.local/state/zcmd/zreclaim/home.json"
[ "$(refusal home --kept --json)" = no-kept ] && ok "no kept result has its own code" || bad "no-kept code" "$(cat "$TMP/ref.json")"
touch "$FB/slow"; put ".npm/_cacache/blob" 3; zh clear npm -y >/dev/null 2>&1 & FIRST=$!
for _ in $(seq 100); do [ -e "$FB/running" ] && break; sleep 0.1; done
put ".cache/Python$FH/src/gone/b.cpython-312.pyc"
[ "$(refusal clear python-cache -y --json)" = locked ] && ok "a clear refused by the lock says locked" || bad "locked code" "$(cat "$TMP/ref.json")"
wait "$FIRST"; rm -f "$FB/slow" "$FB/running"
put "Downloads/-Shown_App.dmg"
zh clear installers -y --json -- -Shown_App.dmg >"$TMP/dash.json" 2>/dev/null; rc=$?
[ "$rc" = 0 ] && [ -f "$FH/.Trash/-Shown_App.dmg" ] && ok "an item that starts with a dash is cleared after --" || bad "dash item (rc=$rc)" "$(cat "$TMP/dash.json")"

# SIGTERM stops a scan and what it started
touch "$FB/hang"; rm -f "$FB/hang.pid"
env -u PYTHONPYCACHEPREFIX ZRECLAIM_HOME="$FH" PATH="$FB:/usr/bin:/bin:/usr/sbin:/sbin" bash "$ZR" home --json --fresh >/dev/null 2>&1 </dev/null & SCAN=$!
for _ in $(seq 150); do [ -s "$FB/hang.pid" ] && break; sleep 0.1; done
kill -TERM "$SCAN" 2>/dev/null; wait "$SCAN"; rc=$?
sleep 0.5; SLEEPER="$(cat "$FB/hang.pid" 2>/dev/null)"
[ "$rc" = 143 ] && [ -n "$SLEEPER" ] && ! kill -0 "$SLEEPER" 2>/dev/null && ok "SIGTERM ends a scan and every process it started" || bad "stop (rc=$rc sleeper=$SLEEPER)"
[ -n "$SLEEPER" ] && kill "$SLEEPER" 2>/dev/null
rm -f "$FB/hang" "$FB/hang.pid"

# sizes count 1000 to the unit, as Finder does: 3 MiB reads 3.1M, never 3.0M
zh home --fresh > "$TMP/words.txt" 2>/dev/null
grep -q '3\.1M  *~/Videos' "$TMP/words.txt" && ok "home prints sizes with 1000 to the unit" || bad "home units" "$(grep Videos "$TMP/words.txt")"
bash "$ZR" scan --fresh "$TMP/kept" > "$TMP/words.scan" 2> "$TMP/words.err"
grep -q '2\.1M' "$TMP/words.scan" && ! grep -q '2\.0M' "$TMP/words.scan" && ok "scan prints the same unit as home" || bad "scan units" "$(cat "$TMP/words.scan")"
grep -q 'checking what is in use' "$TMP/words.err" && ok "it says when it is asking what is in use" || bad "silent in-use check" "$(cat "$TMP/words.err")"
python3 - "$TMP/avd-free" "$FH" <<'PY'
import os, sys
s = os.statvfs(sys.argv[2]); open(sys.argv[1], "w").write(str(s.f_bavail * s.f_frsize))
PY
zh home --json --kept > "$TMP/free.jsonl" 2>/dev/null
[ "$(q "$TMP/free.jsonl" "d['free_bytes'] >= $(cat "$TMP/avd-free") - 200000000")" = True ] && ok "free room is never less than what is empty" || bad "free" "$(q "$TMP/free.jsonl" 'd["free_bytes"]')"

# emulators and browser profiles hold what no download brings back: to the Trash, and back again
for n in Pixel Other; do put ".android/avd/$n.avd/userdata" 2; echo made-up > "$FH/.android/avd/$n.ini"; done
put "Library/Caches/ms-playwright-mcp/mcp-chrome-1/Cookies"
zh home --json --fresh > "$TMP/avd.jsonl" 2>/dev/null
[ "$(q "$TMP/avd.jsonl" 'k["android-emulators"]["clear"]["to"], k["browser-profiles"]["clear"]["to"], k["python-cache"]["lost"]')" = "('trash', 'trash', 'Nothing lost')" ] && ok "emulators and profiles go to the Trash, and dead files say nothing is lost" || bad "to trash" "$(q "$TMP/avd.jsonl" '[(i, v["lost"], v["clear"]) for i, v in k.items()]')"
zh clear android-emulators Pixel -y --json > "$TMP/avd-clear.json" 2>/dev/null; rc=$?
[ "$rc" = 0 ] && [ -f "$FH/.Trash/Pixel.avd/userdata" ] && [ -f "$FH/.Trash/Pixel.ini" ] && [ ! -e "$FH/.android/avd/Pixel.ini" ] && [ -f "$FH/.android/avd/Other.ini" ] && [ -d "$FH/.android/avd/Other.avd" ] \
  && ok "an emulator goes to the Trash with its registration, and the other stays" || bad "emulator to trash (rc=$rc)" "$(cat "$TMP/avd-clear.json"; ls -a "$FH/.Trash" "$FH/.android/avd")"
mv "$FH/.Trash/Pixel.avd" "$FH/.Trash/Pixel.ini" "$FH/.android/avd/" 2>/dev/null
zh home --json --fresh > "$TMP/back.jsonl" 2>/dev/null
[ "$(q "$TMP/back.jsonl" 'sorted(i["id"] for i in k["android-emulators"]["items"])')" = "['Other', 'Pixel']" ] && [ -f "$FH/.android/avd/Pixel.ini" ] && ok "moved back from the Trash, it is listed again" || bad "put back"
zh clear browser-profiles mcp-chrome-1 -y >/dev/null 2>&1; rc=$?
[ "$rc" = 0 ] && [ -f "$FH/.Trash/mcp-chrome-1/Cookies" ] && ok "a browser profile goes to the Trash" || bad "profile to trash (rc=$rc)"

echo
printf 'total: %d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
