#!/usr/bin/env bash
export HOOK_TEST=1  # keeps real hooks fired here out of the live ledger
# Feeds real shapes of command to the password-prompt guard and checks what it blocks.
# Run: bash ~/.claude/scripts/hooks/guard-password-prompt.test.sh
GUARD="$(cd "$(dirname "$0")" && pwd)/guard-password-prompt.sh"
fails=0; total=0
check() {
  local want="$1" got=allows; total=$((total + 1))
  jq -cn --arg c "$2" '{tool_name:"Bash", tool_input:{command:$c}}' | "$GUARD" | grep -q '"permissionDecision":"deny"' && got=blocks
  if [ "$got" = "$want" ]; then echo "PASS $want: $2"; else echo "FAIL should be $want: $2"; fails=$((fails + 1)); fi
}
check blocks "sfltool dumpbtm"
check blocks "/usr/bin/sfltool resetbtm"
check blocks "sudo sfltool dumpbtm"
check blocks "cd /tmp && sfltool dumpbtm | grep zrecover"
check allows "rg -l sfltool ~/.claude"
check allows "git commit -m 'doctor no longer runs sfltool dumpbtm'"
check allows "zrecover doctor"
echo "$((total - fails))/$total passed"; [ "$fails" = 0 ]
