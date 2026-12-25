#!/usr/bin/env bash
# smoke.sh: open a terminal UI the way its owner will, and fail if the screen comes up empty.
#
# tui_smoke [--size COLSxROWS[,...]] [--keys "j j Enter"]... [--click TEXT]... [--until TEXT] [--expect TEXT]... [--image PREFIX] [--wait SECS] [--alive] [--by-path] [--may-exit] -- COMMAND [ARGS...]
#
# It starts COMMAND in a real terminal of the given size (a detached tmux), waits for the screen to
# settle, takes each --keys and --click step in the order given, then reads the screen back. It
# prints what it read and exits 1 when the screen is blank, shows a startup error, closed by itself,
# or lacks an --expect text.
#
#   --size 80x24,150x44   the whole check once per size; every size must pass
#   --click TEXT          press the mouse on the first place TEXT is on the screen
#   --until TEXT          do not start until TEXT shows (up to 15 s), for a list that loads slowly
#   --image /tmp/mytool   also write the last screen in colour: /tmp/mytool-dark.png and -light.png
#   --wait SECS           a fixed pause per step, for a screen that never holds still
#   --alive               also fail when nothing shows within a second, or the screen then stands still for
#                         over two while the tool works: until the --until text, or with --may-exit its end
#
# COMMAND must be the name typed at a prompt, found through PATH. A tool that works from its
# source folder and breaks once installed is the failure this exists to catch, so a path is
# refused unless --by-path says the path really is how it is run.
#
# Run it bare for this help. Guide: ~/.claude/conventions/tui-handbook.md §5.
set -u

usage() { sed -n '2,25p' "$0"; }
size=150x44 wait="" by_path=0 may_exit=0 alive=0 until="" image=""
steps=()
expects=()
while [ "$#" -gt 0 ]; do
  case "$1" in
    --size|--keys|--click|--until|--expect|--image|--wait)
      [ "$#" -ge 2 ] || { printf 'smoke: %s needs a value\n' "$1" >&2; exit 2; } ;;
  esac
  case "$1" in
    --size) size="$2"; shift 2 ;;
    --keys) steps+=("keys:$2"); shift 2 ;;
    --click) steps+=("click:$2"); shift 2 ;;
    --until) until="$2"; shift 2 ;;
    --image) image="${2%.png}"; shift 2 ;;
    --expect) expects+=("$2"); shift 2 ;;
    --wait) wait="$2"; shift 2 ;;
    --by-path) by_path=1; shift ;;
    --may-exit) may_exit=1; shift ;;
    --alive) alive=1; shift ;;
    --) shift; break ;;
    -h|--help) usage; exit 0 ;;
    *) printf 'smoke: unknown option %s (the command goes after --)\n' "$1" >&2; exit 2 ;;
  esac
done
[ "$#" -ge 1 ] || { usage; exit 2; }
for one in ${size//,/ }; do
  [[ "$one" =~ ^[0-9]+x[0-9]+$ ]] || { printf 'smoke: a size is COLSxROWS, such as 80x24: %s\n' "$one" >&2; exit 2; }
done

command -v tmux >/dev/null 2>&1 || { printf 'smoke: needs tmux (brew install tmux)\n' >&2; exit 2; }
case "$1" in
  */*) [ "$by_path" -eq 1 ] || { printf 'smoke: %s is a path. Run the tool by the name its owner types, or pass --by-path.\n' "$1" >&2; exit 2; } ;;
  *) command -v "$1" >/dev/null 2>&1 || { printf 'smoke: %s is not on PATH, so its owner cannot run it either.\n' "$1" >&2; exit 1; } ;;
esac

here="$(cd -P "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
sock="tui-smoke-$$"
quoted=""
for word in "$@"; do quoted="$quoted $(printf '%q' "$word")"; done
command_line="$*"
trap 'tmux -L "$sock" kill-server >/dev/null 2>&1' EXIT

look() { tmux -L "$sock" capture-pane -p; }

# Wait until the screen has something on it and has stopped changing: at least a second, so a
# preview has time to follow its list, and at most eight.
settle() {
  local last="" now="" same=0 n=0
  [ -n "$wait" ] && { sleep "$wait"; return; }
  sleep 0.6
  while [ "$n" -lt 74 ]; do
    now=$(look)
    if [ "$now" = "$last" ] && [ -n "${now//[[:space:]]/}" ]; then same=$((same + 1)); else same=0; fi
    [ "$same" -ge 4 ] && return
    last="$now" n=$((n + 1))
    sleep 0.1
  done
}

# Press and let go of the left button on the first place the words are.
click() {
  local at
  at=$(look | python3 -c 'import sys
for y, line in enumerate(sys.stdin.read().split("\n"), 1):
    if sys.argv[1] in line:
        print("%d;%d" % (line.index(sys.argv[1]) + 1, y)); break' "$1")
  [ -n "$at" ] || { printf 'FAIL  nothing to click: %s\n' "$1"; return 1; }
  tmux -L "$sock" send-keys -l "$(printf '\033[<0;%sM' "$at")"
  tmux -L "$sock" send-keys -l "$(printf '\033[<0;%sm' "$at")"
}

# Watch the screen from the moment the command started ($1) and time its silences.
watch_alive() {
  python3 - "$sock" "$1" "$until" "$may_exit" <<'PY'
import subprocess, sys, time
sock, began, until, may_exit = sys.argv[1], float(sys.argv[2]), sys.argv[3], sys.argv[4] == "1"
first, last, shown, worst = None, began, "", 0.0
while True:
    seen = subprocess.run(["tmux", "-L", sock, "capture-pane", "-p"], capture_output=True, text=True).stdout.strip()
    now = time.time()
    if first and seen != shown:
        worst = max(worst, now - last)
    if seen != shown:
        first, last, shown = first or now, now, seen
    if "[smoke: the command ended" in seen or (until and until in seen) or now - began > 120:
        break
    if first and not until and not may_exit and now - last > 2:
        break
    time.sleep(0.05)
if until and until not in shown:
    worst = max(worst, now - last)
print("alive: first sign %.2fs, longest silence %.2fs" % ((first or now) - began, worst))
if (first or now) - began > 1:
    sys.exit("FAIL  nothing on the screen for the first %.1f seconds" % ((first or now) - began))
if worst > 2:
    sys.exit("FAIL  the screen stood still for %.1f seconds while the tool worked" % worst)
PY
}

# One run of the command at one size, on a dark or a light terminal. Leaves the last screen in $screen.
# tmux passes its own background to a tool that asks, so a tool that picks its colours by it picks right.
run() {
  local at="$1" ground="$2" fail=0 step n=0 name began paper='bg=#282c34,fg=#ffffff'
  [ "$ground" = light ] && paper='bg=#ffffff,fg=#1f2328'
  began=$(perl -MTime::HiRes=time -e 'print time')
  # The trailer keeps the terminal open after the command ends, so an early exit can be read and reported.
  tmux -L "$sock" -f /dev/null start-server ';' set -g default-terminal tmux-256color ';' set -g window-style "$paper" ';' new-session -d -x "${at%x*}" -y "${at#*x}" "sh -c $(printf '%q' "$quoted; printf '\n[smoke: the command ended with status %s]\n' \$?; sleep 60")" || { printf 'smoke: could not open a terminal\n' >&2; return 2; }
  if [ "$alive" -eq 1 ]; then watch_alive "$began" 2>&1 || fail=1; fi
  if [ -n "$until" ]; then
    while ! look | grep -F -q -- "$until"; do
      n=$((n + 1)); [ "$n" -ge 150 ] && { printf 'FAIL  not shown within 15 seconds: %s\n' "$until"; fail=1; break; }
      sleep 0.1
    done
  fi
  settle
  for step in ${steps[@]+"${steps[@]}"}; do
    case "$step" in
      # shellcheck disable=SC2086
      keys:*) tmux -L "$sock" send-keys ${step#keys:} ;;
      click:*) click "${step#click:}" || fail=1 ;;
    esac
    settle
  done
  screen=$(look)
  if [ -n "$image" ]; then
    name="$image"; case "$size" in *,*) name="$image-$at" ;; esac
    tmux -L "$sock" capture-pane -e -p | python3 "$here/picture.py" "$name" "$ground" || fail=1
  fi
  tmux -L "$sock" kill-server >/dev/null 2>&1
  return "$fail"
}

check() {
  local at="$1" fail=0 letters text
  screen=""
  [ -n "$image" ] && { run "$at" light || fail=1; }
  run "$at" dark || fail=1

  printf '%s\n' "$screen"
  printf -- '-- smoke: %s at %s --\n' "$command_line" "$at"

  # Letters and digits only: frame lines and spaces are what an empty screen is made of.
  letters=$(printf '%s' "$screen" | tr -cd '[:alnum:]' | wc -c | tr -d ' ')
  if [ "$letters" -lt 40 ]; then
    printf 'FAIL  the screen is blank: %s letters and digits on it\n' "$letters"; fail=1
  fi
  if printf '%s' "$screen" | grep -E -i -q "no such file or directory|command not found|can't open file|traceback \(most recent|permission denied|syntax error"; then
    printf 'FAIL  a startup error is on the screen\n'; fail=1
  fi
  if [ "$may_exit" -eq 0 ] && printf '%s' "$screen" | grep -q '\[smoke: the command ended'; then
    printf 'FAIL  the command ended early: no screen left\n'; fail=1
  fi
  for text in ${expects[@]+"${expects[@]}"}; do
    printf '%s' "$screen" | grep -F -q -- "$text" || { printf 'FAIL  the screen does not show: %s\n' "$text"; fail=1; }
  done
  [ "$fail" -eq 0 ] && printf 'PASS  %s letters and digits, no startup error, at %s\n' "$letters" "$at"
  return "$fail"
}

failed=0
for one in ${size//,/ }; do check "$one" || failed=1; done
exit "$failed"
