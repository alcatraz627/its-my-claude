#!/usr/bin/env bash
# Stops Codex plugin brokers that nothing uses any more.
#
# The Codex plugin starts an app-server broker per task and does not always stop
# it: brokers outlive their session (parent becomes launchd, pid 1) and keep
# their `codex app-server` child and its folder pinned for days. A broker is
# reaped when it is orphaned AND older than the age limit; its child goes with
# it, because each broker leads its own process group.
#
# Usage: reap-brokers.sh [--dry-run] [--min-age-h N]   (default 6 hours)
# Prints one line per broker reaped (or that would be) and a count.
set -uo pipefail

dry=0 min_h=6
while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) dry=1; shift ;;
    --min-age-h) min_h="$2"; shift 2 ;;
    -h|--help) sed -n '2,13p' "$0"; exit 0 ;;
    *) echo "reap-brokers: unknown flag $1" >&2; exit 2 ;;
  esac
done

# etime is [[dd-]hh:]mm:ss; turn it into seconds.
to_secs() {
  local t="$1" d=0 h=0 m=0 s=0
  case "$t" in *-*) d="${t%%-*}"; t="${t#*-}" ;; esac
  IFS=: read -r a b c <<<"$t"
  if [ -n "$c" ]; then h=$a; m=$b; s=$c; else m=$a; s=$b; fi
  echo $(( 10#$d * 86400 + 10#$h * 3600 + 10#$m * 60 + 10#$s ))
}

n=0
while read -r pid ppid pgid etime cmd; do
  case "$cmd" in *app-server-broker.mjs*serve*) ;; *) continue ;; esac
  [ "$ppid" = 1 ] || continue
  [ "$(to_secs "$etime")" -ge $(( min_h * 3600 )) ] || continue
  n=$((n + 1))
  if [ "$dry" = 1 ]; then
    echo "would reap $pid (age $etime)"
    continue
  fi
  # Signal the group only when the broker leads it, so a shared group is never hit.
  if [ "$pgid" = "$pid" ]; then kill -TERM -- "-$pid" 2>/dev/null; else kill -TERM "$pid" 2>/dev/null; fi
  echo "reaped $pid (age $etime)"
done < <(ps -axo pid=,ppid=,pgid=,etime=,command=)
echo "brokers: $n $([ "$dry" = 1 ] && echo 'to reap' || echo reaped)"
