#!/usr/bin/env bash
# scan.sh: a live progress line, and the last result kept five minutes, for a shell tool that scans.
#
# Source it. The drawing and the keeping are in scan.py, which Python tools import, so every tool
# shows the same line. All of it goes to stderr. TUI_QUIET=1 silences the progress. Call
# tui_progress_end in the tool's exit trap, so a stopped tool leaves no half-drawn line.
_TUI_SCAN="$HOME/.claude/scripts/tui/scan.py"
_TUI_P_FILE='' _TUI_P_PID='' _TUI_P_SINCE=0

# tui_progress LABEL: start the live line (with no terminal, print LABEL once instead)
tui_progress() {
  tui_progress_end
  _TUI_P_SINCE=$SECONDS
  [ "${TUI_QUIET:-0}" = 1 ] && return 0
  if [ ! -t 2 ] || [ "${TERM:-dumb}" = dumb ]; then printf '▸ %s\n' "$1" >&2; return 0; fi
  printf '\r\033[K%s▸%s %s' "${C:-}" "${R:-}" "$1" >&2    # on the screen before Python has started
  _TUI_P_FILE=$(mktemp "${TMPDIR:-/tmp}/tui-progress.XXXXXX") || return 0
  /usr/bin/python3 "$_TUI_SCAN" draw "$_TUI_P_FILE" "$1" $$ </dev/null >/dev/null &
  _TUI_P_PID=$!
}

# tui_progress_at DONE [TOTAL] [NOTE]: move the line on (TOTAL 0 when it is not known yet)
tui_progress_at() { [ -z "$_TUI_P_FILE" ] || printf '%s\t%s\t%s\n' "$1" "${2:-0}" "${3:-}" > "$_TUI_P_FILE"; }

# tui_progress_end [SUMMARY]: take the line away, and leave SUMMARY with the time it took
tui_progress_end() {
  local took=$((SECONDS - _TUI_P_SINCE))
  if [ -n "$_TUI_P_FILE" ]; then
    rm -f "$_TUI_P_FILE"; _TUI_P_FILE=''
    [ -z "$_TUI_P_PID" ] || { kill "$_TUI_P_PID"; wait "$_TUI_P_PID"; } 2>/dev/null
    _TUI_P_PID=''
    printf '\r\033[K' >&2
  fi
  [ -z "${1:-}" ] || [ "${TUI_QUIET:-0}" = 1 ] || printf '%s✓%s %s%s\n' "${G:-}" "${R:-}" "$1" "$([ "$took" -lt 1 ] || printf '  %s%ss%s' "${D:-}" "$took" "${R:-}")" >&2
  return 0
}

# tui_scan_load TOOL FILE KEY...: put the last result in FILE and print its age; 1 when there is none under 5 minutes
tui_scan_load() { /usr/bin/python3 "$_TUI_SCAN" load "$@"; }

# tui_scan_now: the time for SINCE below, to the millisecond (a delete and the next scan can share a second)
tui_scan_now() { perl -MTime::HiRes=time -e 'printf "%.3f", time'; }

# tui_scan_save TOOL FILE SINCE KEY...: keep FILE as the last result of a scan begun at SINCE (tui_scan_now)
tui_scan_save() { /usr/bin/python3 "$_TUI_SCAN" save "$@"; }

# tui_scan_drop TOOL: forget every result of TOOL; call it after the tool deletes something
tui_scan_drop() { /usr/bin/python3 "$_TUI_SCAN" drop "$1"; }

# tui_scan_changes OLD NEW: what differs between two printed results, one + or - line each
tui_scan_changes() { /usr/bin/python3 "$_TUI_SCAN" changes "$1" "$2"; }

# tui_scan_behind DIR PROMPT COMMAND: the fzf bind for a picker opened on an old result. It reads the list again
# once with COMMAND, behind the open list, then shows PROMPT. DIR is a temp folder of the caller's. Pass it
# with --multi --id-nth, so what is marked stays marked. COMMAND prints the old rows again if it fails.
tui_scan_behind() {
  printf 'load:transform:if [ -e %q/again ]; then echo "unbind(load)+change-prompt(%s)"; else : > %q/again; echo "reload-sync(%s)"; fi' "$1" "$2" "$1" "$3"
}
