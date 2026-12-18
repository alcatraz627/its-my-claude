#!/usr/bin/env bash
# install.sh: wire the gcc into Codex. Idempotent; re-run after any change.
#
# What it does, in order:
#   1. skills   ~/.agents/skills/<name> -> ~/.claude/skills/<name> for each line of
#               skills.list, plus core-dump -> adapters/codex/skills/core-dump.
#               Stale links that point into ~/.claude but are no longer listed are
#               removed; foreign links are left alone.
#   2. hooks    ~/.codex/hooks.json -> adapters/codex/hooks.json (a regular file
#               already there is backed up beside it first).
#   3. rules    ~/.codex/rules/gcc.rules -> adapters/codex/rules/gcc.rules, then
#               proven with `codex execpolicy check` (rm must come back forbidden).
#   4. AGENTS   rules/00-index.md regenerated, then $CODEX_HOME/AGENTS.md rebuilt
#               from preamble.md + the index (scripts/export-agents-md.sh).
#   5. verify   syntax checks, shell and patch canaries, turn-guard behavior
#               tests, and an empty outbox drain.
#
# Symlink where Codex follows one (skills, hooks.json, rules); generate where it
# cannot (AGENTS.md is assembled from two sources and byte-capped). Sync model:
# symlinked surfaces are live; AGENTS.md needs this script after a rule or
# preamble edit. Nothing here is automated on a timer, by design.
#
# After install: hooks are TRUSTED per hash. Open `codex`, run /hooks, trust the
# gcc entries once (again after any edit to hooks.json), or launch through
# bin/codex-gcc, which passes --dangerously-bypass-hook-trust for exec runs.
set -uo pipefail

ROOT="$HOME/.claude"
ADAPTER="$ROOT/adapters/codex"
CODEX_HOME="${CODEX_HOME:-$HOME/.codex}"
AGENTS_SKILLS="${AGENTS_SKILLS:-$HOME/.agents/skills}"
ok=0; bad=0
pass() { printf '  ok   %s\n' "$1"; ok=$((ok+1)); }
fail() { printf '  FAIL %s\n' "$1" >&2; bad=$((bad+1)); }
# check <label> <command...>: pass when it exits 0; on failure print what it said.
check() {
  local label="$1" out; shift
  if out=$("$@" 2>&1); then pass "$label"; else
    fail "$label (exit $?)"
    [ -z "$out" ] || printf '%s\n' "$out" | tail -n 15 | sed 's/^/         /' >&2
  fi
}

[ -d "$CODEX_HOME" ] || { fail "CODEX_HOME missing: $CODEX_HOME (is codex installed?)"; exit 1; }
command -v codex >/dev/null 2>&1 || fail "codex not on PATH; steps that call it will be skipped"
command -v jq >/dev/null 2>&1 || { fail "jq is required"; exit 1; }

link() { # link <target> <linkpath>
  local target="$1" path="$2"
  if [ -L "$path" ] && [ "$(readlink "$path")" = "$target" ]; then pass "link $path"; return; fi
  if [ -e "$path" ] && [ ! -L "$path" ]; then
    local bak="$path.bak-$(date +%Y%m%d-%H%M%S)"
    mv -f "$path" "$bak" && printf '  note backed up %s -> %s\n' "$path" "$bak"
  fi
  ln -sfn "$target" "$path" && pass "link $path -> $target" || fail "link $path"
}

printf '== 1. skills -> %s\n' "$AGENTS_SKILLS"
mkdir -p "$AGENTS_SKILLS"
wanted=()
while IFS= read -r name; do
  case "$name" in ''|'#'*) continue;; esac
  wanted+=("$name")
  if [ -f "$ADAPTER/skills/$name/SKILL.md" ]; then
    link "$ADAPTER/skills/$name" "$AGENTS_SKILLS/$name"
  elif [ -d "$ROOT/skills/$name" ]; then
    link "$ROOT/skills/$name" "$AGENTS_SKILLS/$name"
  else fail "skills.list names $name but no Codex adapter or gcc skill exists"; fi
done < "$ADAPTER/skills.list"
link "$ADAPTER/skills/core-dump" "$AGENTS_SKILLS/core-dump"; wanted+=(core-dump)
mkdir -p "$CODEX_HOME/skills"
for skill in "$ADAPTER"/skills/*; do
  [ -f "$skill/SKILL.md" ] || continue
  name=$(basename "$skill")
  [ "$name" = core-dump ] && continue
  link "$skill" "$CODEX_HOME/skills/$name"
done
for l in "$AGENTS_SKILLS"/*; do
  [ -L "$l" ] || continue
  case "$(readlink "$l")" in "$ROOT"/*) ;; *) continue;; esac
  keep=0; for w in "${wanted[@]}"; do [ "$(basename "$l")" = "$w" ] && keep=1; done
  [ "$keep" -eq 1 ] || { rm -f "$l" && printf '  note pruned stale link %s\n' "$l"; }
done
if [ -d "$CODEX_HOME/skills/core-dump" ] && [ ! -L "$CODEX_HOME/skills/core-dump" ]; then
  fail "$CODEX_HOME/skills/core-dump is a stale copy; the source is $ADAPTER/skills/core-dump (trash the copy)"
fi

printf '== 2. hooks -> %s/hooks.json\n' "$CODEX_HOME"
for h in "$ADAPTER"/hooks/*.sh "$ADAPTER"/bin/*; do chmod +x "$h"; done
link "$ADAPTER/hooks.json" "$CODEX_HOME/hooks.json"
jq -e '.hooks | keys | length > 0' "$ADAPTER/hooks.json" >/dev/null 2>&1 && pass "hooks.json parses ($(jq -r '.hooks | keys | join(", ")' "$ADAPTER/hooks.json"))" || fail "hooks.json does not parse"

printf '== 3. rules -> %s/rules/gcc.rules\n' "$CODEX_HOME"
mkdir -p "$CODEX_HOME/rules"
link "$ADAPTER/rules/gcc.rules" "$CODEX_HOME/rules/gcc.rules"
if command -v codex >/dev/null 2>&1; then
  # `execpolicy` is absent from `codex --help` since 0.177 but still runs; keep the stderr so a
  # real removal (unrecognized subcommand) reads differently from a rejected rules file.
  pol_err=$(mktemp "${TMPDIR:-/tmp}/install-execpolicy.XXXXXX")
  pol_out=$(codex execpolicy check --rules "$CODEX_HOME/rules/gcc.rules" -- rm -rf build 2>"$pol_err"); pol_rc=$?
  if [ "$pol_rc" -ne 0 ]; then
    fail "execpolicy check exited $pol_rc: $(tail -n 5 "$pol_err")"
  else
    dec=$(printf '%s' "$pol_out" | jq -r '.decision // empty' 2>&1)
    [ "$dec" = forbidden ] && pass "execpolicy: rm -rf build -> forbidden" || fail "execpolicy: rm -rf build -> '${dec:-no decision}' (rules file rejected?): $(tail -n 5 "$pol_err")"
  fi
  rm -f "$pol_err"
fi

printf '== 4. AGENTS.md\n'
check "rules/00-index.md regenerated" bash "$ROOT/scripts/rules-index.sh"
if out=$(bash "$ROOT/scripts/export-agents-md.sh" 2>&1); then pass "$(printf '%s' "$out" | head -1)"; else fail "export-agents-md: $out"; fi

printf '== 5. verify\n'
for h in "$ADAPTER"/hooks/*.sh "$ADAPTER"/bin/gcc "$ADAPTER"/bin/codex-gcc; do
  check "syntax $(basename "$h")" bash -n "$h"
done
payload='{"session_id":"00000000-install-check","cwd":"/tmp","hook_event_name":"PreToolUse","tool_name":"Bash","tool_input":{"command":"rm -rf /tmp/never"}}'
dec=$(printf '%s' "$payload" | bash "$ADAPTER/hooks/pre-tool-bash.sh" 2>/dev/null | jq -r '.decision // empty')
[ "$dec" = block ] && pass "PreToolUse guard blocks rm" || fail "PreToolUse guard did not block rm (got '${dec:-nothing}')"
payload='{"session_id":"00000000-install-check","cwd":"/tmp","hook_event_name":"PreToolUse","tool_name":"Bash","tool_input":{"command":"ls -la"}}'
out=$(printf '%s' "$payload" | bash "$ADAPTER/hooks/pre-tool-bash.sh" 2>/dev/null)
[ -z "$out" ] || [ "$(printf '%s' "$out" | jq -r '.decision // empty')" != block ] && pass "PreToolUse guard passes ls" || fail "PreToolUse guard blocked ls"
check "outbox drain (empty) exits 0" bash "$ADAPTER/hooks/drain-outbox.sh" 00000000-install-check
check "codex-gcc status renders" python3 "$ADAPTER/bin/codex-status.py" --hours 1 --json
check "adapter map reports current" python3 "$ADAPTER/bin/codex-setup-map.py" --check --agents-skills "$AGENTS_SKILLS" --codex-home "$CODEX_HOME"
check "adapter tests (hook parity, canon, transcript search, launcher)" env PYTHONPYCACHEPREFIX="${TMPDIR:-/tmp}/codex-gcc-pycache" python3 -m unittest discover -s "$ADAPTER/tests" -q
patch_payload=$(jq -nc --arg cwd "$HOME" --arg command '*** Begin Patch
*** Update File: .claude/rules/00-index.md
*** End Patch' '{tool_name:"apply_patch",cwd:$cwd,tool_input:{command:$command}}')
patch_dec=$(printf '%s' "$patch_payload" | python3 "$ADAPTER/hooks/pre-tool-patch.py" | jq -r '.decision // empty')
[ "$patch_dec" = block ] && pass "patch guard blocks generated rule index" || fail "patch guard did not block generated rule index"
patch_payload=$(jq -nc --arg cwd "$HOME" --arg command '*** Begin Patch
*** Update File: .claude/adapters/codex/preamble.md
*** End Patch' '{tool_name:"apply_patch",cwd:$cwd,tool_input:{command:$command}}')
patch_dec=$(printf '%s' "$patch_payload" | python3 "$ADAPTER/hooks/pre-tool-patch.py" | jq -r '.decision // empty')
[ -z "$patch_dec" ] && pass "patch guard permits authored preamble" || fail "patch guard blocked authored preamble"

printf '\n%s ok, %s failed\n' "$ok" "$bad"
printf 'Trust the hooks once: open `codex`, run /hooks, trust the gcc entries (repeat after editing hooks.json).\n'
printf 'Headless runs: bash %s/bin/codex-gcc exec --no-brief "<task>"  (or --brief <committed file>; other flags go to codex exec as given; see features/codex-adapter.md)\n' "$ADAPTER"
[ "$bad" -eq 0 ]
