#!/usr/bin/env bash
# Tests for guard-owner-keys.sh: writes to the owner keys folder ask, reads and other paths pass.
set -uo pipefail

HOOK="$HOME/.claude/scripts/hooks/guard-owner-keys.sh"
export HOOK_TEST=1   # keep test asks out of the live warn ledger
tmp=$(mktemp -d)
mkdir -p "$tmp/owner-keys" "$tmp/elsewhere"
ln -s "$tmp/owner-keys" "$tmp/link-to-keys"
export FRONTDESK_OWNER_KEYS_DIR="$tmp/owner-keys"
fail=0

run() {  # name, expect (ask|pass), json
  out=$(printf '%s' "$3" | bash "$HOOK")
  if printf '%s' "$out" | grep -q '"permissionDecision":"ask"'; then got=ask; else got=pass; fi
  if [ "$got" = "$2" ]; then echo "ok   $1"; else echo "FAIL $1 (expected $2, got $got)"; fail=1; fi
}

j() { jq -cn --arg t "$1" --arg k "$2" --arg v "$3" --arg c "${4:-/}" '{tool_name:$t, cwd:$c, tool_input:{($k):$v}}'; }

run "Write into the folder asks"          ask  "$(j Write file_path "$tmp/owner-keys/strict.pem")"
run "Edit through a symlink asks"         ask  "$(j Edit file_path "$tmp/link-to-keys/day.pem")"
run "Write with .. into the folder asks"  ask  "$(j Write file_path "$tmp/elsewhere/../owner-keys/x.pem")"
run "Relative Write from inside asks"     ask  "$(j Write file_path "strict.pem" "$tmp/owner-keys")"
run "Write elsewhere passes"              pass "$(j Write file_path "$tmp/elsewhere/strict.pem")"
run "cp into the folder asks"             ask  "$(j Bash command "cp new.pem $tmp/owner-keys/strict.pem")"
run "trash in the folder asks"            ask  "$(j Bash command "trash $tmp/owner-keys/day.pem")"
run "redirect into the folder asks"       ask  "$(j Bash command "cat new.pem > $tmp/owner-keys/strict.pem")"
run "sed -i in the folder asks"           ask  "$(j Bash command "sed -i '' s/a/b/ $tmp/owner-keys/strict.pem")"
run "cp from inside the folder asks"      ask  "$(j Bash command "cp /x/new.pem strict.pem" "$tmp/owner-keys")"
run "ls of the folder passes"             pass "$(j Bash command "ls -la $tmp/owner-keys")"
run "cat of a key passes"                 pass "$(j Bash command "cat $tmp/owner-keys/strict.pem")"
run "unrelated command passes"            pass "$(j Bash command "git status")"
run "commit message naming it passes"     pass "$(j Bash command "git -C /x commit -m \"Ask before any write to ~/.frontdesk/owner-keys\"")"
run "ipc message naming it passes"        pass "$(j Bash command "claude-ipc send --to a \"check $tmp/owner-keys/strict.pem please\"")"
run "gh body naming it passes"            pass "$(j Bash command "gh pr create --title t --body \"guards $tmp/owner-keys\"")"
run "quoted path write still asks"        ask  "$(j Bash command "cp new.pem \"$tmp/owner-keys/strict.pem\"")"
run "chained write after a read asks"     ask  "$(j Bash command "ls $tmp/owner-keys && trash $tmp/owner-keys/day.pem")"
run "python -c naming it asks"            ask  "$(j Bash command "python3 -c \"open('$tmp/owner-keys/a.pem','w')\"")"
run "bash -c write asks"                  ask  "$(j Bash command "bash -c \"cp x $tmp/owner-keys/a.pem\"")"
run "python heredoc naming it asks"       ask  "$(j Bash command "python3 - <<'EOF'
open('$tmp/owner-keys/a.pem','w')
EOF")"
run "echo redirect into it asks"          ask  "$(j Bash command "echo \"key\" > \"$tmp/owner-keys/a.pem\"")"
run "running a file named owner-keys passes" pass "$(j Bash command "bash $tmp/elsewhere/guard-owner-keys.test.sh")"
run "sed on a file named owner-keys passes"  pass "$(j Bash command "sed -i '' s/a/b/ $tmp/elsewhere/owner-keys-bash.py")"
run "rg for the word passes"              pass "$(j Bash command "rg -c guard-owner-keys $tmp/elsewhere/log.jsonl")"

trash "$tmp" >/dev/null 2>&1 || true
exit $fail
