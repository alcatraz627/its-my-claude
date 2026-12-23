#!/usr/bin/env bash
# Hands an agent the UI brief the first time it edits a page, because the guidance only
# worked when someone remembered to open it. The service hub's builder read none of it
# until the owner had rejected the page (owner, 2026-11-01: "auto-fire best practices when
# building ui tools for any kind"). The brief is a nudge and never a block.
#
# Fires once per project for each agent, so a sub-agent building a page gets it too.
#
# It also speaks when an edit builds by hand an element the project already shares
# (shared-piece.py), once per file and agent. The written rule for that kept being missed
# (owner, week 52: "look for the existing shared piece"; confirming once is fine).
#
# One thing it does refuse: a boxed neutral button (bare-button.py), until the button says why it stays.
# Neither the brief nor a note stopped the owner's most repeated correction (owner, 2026-12-23: "every
# agent keeps repeating these defects and never is able to catch it", then yes to refusing).
# PreToolUse on Edit, Write and MultiEdit. Mute: touch ~/.claude/.no-ui-brief-nudge
[ -f "$HOME/.claude/.no-ui-brief-nudge" ] && exit 0
input=$(cat 2>/dev/null) || exit 0
command -v jq >/dev/null 2>&1 || exit 0

sid=$(printf '%s' "$input" | jq -r '.session_id // empty' 2>/dev/null)
file=$(printf '%s' "$input" | jq -r '.tool_input.file_path // empty' 2>/dev/null)
[ -n "$sid" ] && [ -n "$file" ] || exit 0

case "$file" in
  *.html|*.htm|*.css|*.scss|*.jsx|*.tsx|*.vue|*.svelte) ;;
  # Plain JS is mostly not UI, so it counts only inside a folder that holds pages.
  */page/*.js|*/pages/*.js|*/public/*.js|*/static/*.js|*/views/*.js|*/components/*.js|*/ui/*.js) ;;
  *) exit 0 ;;
esac
case "$file" in
  */node_modules/*|*/dist/*|*/build/*|*/.next/*|*/vendor/*|*/coverage/*|*.test.*|*.spec.*|*.min.*|*/tests/*|*/__tests__/*|*/fixtures/*|*/.claude/output/*|*/assets/reports/*|*/scratchpad/*) exit 0 ;;
esac

agent=$(printf '%s' "$input" | jq -r '.agent_id // "main"' 2>/dev/null)
dir=$(dirname "$file")
root=$(git -C "$dir" rev-parse --show-toplevel 2>/dev/null) || root="$dir"
marks="$HOME/.claude/state/ui-brief-nudged"
key=$(printf '%s|%s|%s' "$sid" "$agent" "$root" | shasum | cut -c1-16)
mkdir -p "$marks" 2>/dev/null
say() { jq -cn --arg c "$1" '{hookSpecificOutput:{hookEventName:"PreToolUse", additionalContext:$c}}'; }

# Asked first, on every edit that writes one: the second button is as wrong as the first, and a refused edit has not had the brief.
bare=$(printf '%s' "$input" | python3 "$(dirname "$0")/bare-button.py" 2>/dev/null); refused=$?
if [ -n "$bare" ]; then
  action=nudge; [ "$refused" = 3 ] && action=block
  bash "$HOME/.claude/scripts/hooks/warn-log.sh" --hook bare-button --action "$action" --heeded unknown --cwd "$root" --target "$file" >/dev/null 2>&1 || true
  if [ "$refused" = 3 ]; then
    jq -cn --arg c "$bare" '{hookSpecificOutput:{hookEventName:"PreToolUse", permissionDecision:"deny", permissionDecisionReason:$c}}'
    exit 0
  fi
fi

piece=$(printf '%s' "$input" | python3 "$(dirname "$0")/shared-piece.py" 2>/dev/null)
if [ -n "$piece" ]; then
  once=$(printf '%s|%s|%s' "$sid" "$agent" "$file" | shasum | cut -c1-16)
  if [ -f "$marks/$once" ]; then piece=""; else
    touch "$marks/$once" 2>/dev/null
    bash "$HOME/.claude/scripts/hooks/warn-log.sh" --hook shared-piece --action nudge --heeded unknown --cwd "$root" --target "$file" >/dev/null 2>&1 || true
  fi
fi
[ -n "$bare" ] && piece="$bare${piece:+ $piece}"
if [ -f "$marks/$key" ]; then
  [ -n "$piece" ] && say "$piece"
  exit 0
fi
touch "$marks/$key" 2>/dev/null

say "${piece:+$piece }UI edit: read ~/.claude/conventions/ui-brief.md before going further, small tools included. The page check proves a page works, not that it reads well. The most missed: a neutral button drawn as a box, so list every button in each picture before you judge anything else in it; look up what the owner already rejected on this surface; colour means state, so no brand fill down a list; say what each value is; render md and lg at full width and under OS light; induce crash, empty, busy and failed-read states with a stand-in API; read the render."
exit 0
