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
if [ "$(printf '%s\n' "$PR" | wc -l | tr -d ' ')" -eq 2 ] && printf '%s' "$PR" | grep -q "/a" && printf '%s' "$PR" | grep -q "/b" && ! printf '%s' "$PR" | grep -q "/c"; then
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
  if [ "$rc" = 2 ] && ! printf '%s' "$out" | grep -q 'unbound'; then ok "$args: exit 2 with a sentence"; else bad "$args: rc=$rc" "$out"; fi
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
[ "$rc" = 0 ] && [ "$(packs)" = 0 ] && printf '%s' "$out" | grep -q "$(cd "$GC" && pwd -P)" && ok "gc --dry-run lists the repo and changes nothing" || bad "gc --dry-run (rc=$rc packs=$(packs))" "$out"
bash "$ZR" gc -y "$GC" </dev/null >/dev/null 2>&1; rc=$?
[ "$rc" = 0 ] && [ "$(packs)" -ge 1 ] && ok "gc -y runs (the guards above are not just a broken gc)" || bad "gc -y (rc=$rc packs=$(packs))"

# ── 19. clean with no terminal and no -y refuses; its temp folder is gone ────
CL="$TMP/cleanme"; mkdir -p "$CL/node_modules"; dd if=/dev/zero of="$CL/node_modules/a" bs=1m count=2 >/dev/null 2>&1
mkdir -p "$TMP/tmpd"
TMPDIR="$TMP/tmpd" bash "$ZR" clean "$CL" </dev/null >/dev/null 2>&1; rc=$?
[ "$rc" = 1 ] && [ -d "$CL/node_modules" ] && ok "clean with no terminal and no -y deletes nothing (exit 1)" || bad "clean headless (rc=$rc)"
[ -z "$(ls -A "$TMP/tmpd")" ] && ok "no temp files are left behind" || bad "temp files left behind" "$(ls -A "$TMP/tmpd")"
if command -v zreclaim >/dev/null 2>&1; then
  out="$(zreclaim -V 2>&1)"; [ "$out" = "zreclaim 1.2.0" ] && ok "the installed name zreclaim starts this script" || bad "installed name" "$out"
fi

# ── 20. refusals as JSON, the abort says what to type, the picker shows folder names ──
out="$(bash "$ZR" nope --json 2>/dev/null)"; rc=$?
[ "$rc" = 2 ] && printf '%s' "$out" | python3 -c 'import json,sys; sys.exit(0 if json.load(sys.stdin)["ok"] is False else 1)' 2>/dev/null && ok "a refusal under --json is JSON" || bad "json refusal (rc=$rc)" "$out"
out="$(bash "$ZR" scan --json "$TMP/nowhere" 2>/dev/null)"; rc=$?
[ "$rc" = 1 ] && printf '%s' "$out" | grep -q '"ok": false' && ok "a refusal from inside the root check is JSON too" || bad "json root refusal (rc=$rc)" "$out"
out="$(bash "$ZR" clean "$CL" </dev/null 2>&1 >/dev/null)"
case "$out" in *"add -y"*) ok "an abort with no terminal says to add -y" ;; *) bad "abort hint" "$out" ;; esac
SMOKE="$HOME/.claude/scripts/tui/smoke.sh"
if command -v tmux >/dev/null 2>&1 && command -v fzf >/dev/null 2>&1 && [ -f "$SMOKE" ]; then
  DEEP="$TMP/pick/$(printf 'a-rather-long-folder-name/%.0s' 1 2 3 4)zz-owner"; mkdir -p "$DEEP/node_modules"
  dd if=/dev/zero of="$DEEP/node_modules/a" bs=1m count=2 >/dev/null 2>&1
  out="$(bash "$SMOKE" --by-path --size 100x30 -- "$ZR" clean --pick --dry-run "$TMP/pick" 2>&1)"
  printf '%s\n' "$out" | grep -q 'zz-owner/node_modules' && ok "the picker shows the folder's own name on a long path" || bad "picker path cut" "$(printf '%s\n' "$out" | grep node)"
  out="$(bash "$SMOKE" --by-path --size 100x30 --keys "Tab" --keys "Enter" --expect "about to delete 1 dir" --may-exit -- "$ZR" clean --pick --dry-run "$TMP/pick" 2>&1)"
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
  typed() { bash "$SMOKE" --by-path --may-exit --until "Type linked/dist" --keys "$1 Enter" --expect "$2" -- env IN_USE_HOME="$H" "$ZR" clean --in-use "$U/linked/dist" 2>&1; }
  out="$(typed dist "Not the name")"; case "$out" in *PASS*) [ -d "$U/linked/dist" ] && ok "a wrong name deletes nothing" || bad "a wrong name deleted it" ;; *) bad "wrong name" "$out" ;; esac
  out="$(typed linked/dist "deleted")"; case "$out" in *PASS*) [ ! -d "$U/linked/dist" ] && ok "its name, typed, deletes it" || bad "typed name left it" ;; *) bad "typed name" "$out" ;; esac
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

echo
printf 'total: %d passed, %d failed\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
