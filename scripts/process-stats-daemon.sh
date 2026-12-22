#!/usr/bin/env bash
# Collects what the status line shows and is too slow to read while drawing it.
#
# One runs beside each Claude session, all day, so its first rule is to cost
# next to nothing. Every figure has its own pace: a tick only does what is due
# and prints the last answer for the rest. What is the same for every session
# (memory, network, pm2) is read once for all of them, through a shared file.
# A session where nothing happens is looked at less often.
#
# Usage: process-stats-daemon.sh <claude pid> <output file>
# Started by statusline.sh on its first draw. Ends with the session.
# Writes key=value lines; statusline.sh takes only [A-Za-z0-9_.,:/ -] in a value.
# Runs on bash 3.2. No `set -e`: (( expr )) returns 1 when it is false.
set -uo pipefail

TARGET_PID="${1:?Usage: process-stats-daemon.sh <pid> <output_file>}"
OUTPUT_FILE="${2:?Usage: process-stats-daemon.sh <pid> <output_file>}"
TICK=4          # seconds between looks while the session works
IDLE_TICK=12    # and when it has done nothing for a minute
IPC_HOME="${CLAUDE_IPC_HOME:-$HOME/.claude-ipc}"

kill -0 "$TARGET_PID" 2>/dev/null || exit 0

# ── One helper for each session ──
# Two draws at once can both start one. The first to write its pid here stays;
# a file left by one that was killed is taken over.
PID_FILE="/tmp/claude-statusd-${TARGET_PID}"
holder=""
if ! ( set -C; printf '%s\n' "$$" > "$PID_FILE" ) 2>/dev/null; then
  read -r holder < "$PID_FILE" 2>/dev/null || true
  if [[ "$holder" =~ ^[0-9]+$ && "$(ps -p "$holder" -o command= 2>/dev/null)" == *process-stats-daemon* ]]; then exit 0; fi
  printf '%s\n' "$$" > "$PID_FILE"
fi

# bash 3.2 cannot tell the time without starting a program; SECONDS can count.
_START=$(( $(date +%s) - SECONDS ))
_NOW=$_START
OUT_TMP="${OUTPUT_FILE}.$$"

cleanup() {
  local mine=""
  read -r mine < "$PID_FILE" 2>/dev/null || true
  [[ "$mine" == "$$" ]] || { rm -f "$OUT_TMP" 2>/dev/null; return; }
  rm -f "$OUTPUT_FILE" "$OUT_TMP" "$PID_FILE" \
    "/tmp/claude-session-start-${TARGET_PID}" "/tmp/claude-sidfwd-${TARGET_PID}" "/tmp/claude-idle-${TARGET_PID}" \
    "/tmp/claude-ext-enabled-${TARGET_PID}" "/tmp/claude-ctx-${TARGET_PID}" "/tmp/claude-sparkline-${TARGET_PID}" \
    "/tmp/claude-tokens-${TARGET_PID}" "/tmp/claude-cost-${TARGET_PID}" "/tmp/claude-tpath-${TARGET_PID}" \
    "/tmp/claude-statusline-orig-cksum-${TARGET_PID}" 2>/dev/null
}
trap 'cleanup; exit 0' TERM INT HUP

# ── Pacing ──

# due <name> <seconds>: true at most once in that many seconds. A time still to
# come means the clock was set back, so it counts as due.
due() {
  local v="_at_$1"
  (( _NOW - ${!v:-0} >= $2 || _NOW < ${!v:-0} )) || return 1
  printf -v "$v" '%s' "$_NOW"
}

# keep <name> <seconds> <function>: prints what the function last printed,
# asking it again only when due.
keep() {
  local o="_out_$1"
  if due "$1" "$2"; then printf -v "$o" '%s' "$("$3")"; fi
  [[ -n "${!o:-}" ]] && printf '%s\n' "${!o}"
}

# shared <name> <seconds> <function>: as `keep`, with one answer for every
# session. The file's first line is when it was written.
shared() {
  local f="/tmp/claude-shared-$1" o="_out_$1" at=0 body=""
  if due "$1" 4; then
    if [[ -f "$f" ]]; then { read -r at; IFS= read -r -d '' body; } < "$f" 2>/dev/null || true; fi
    [[ "$at" =~ ^[0-9]+$ ]] || at=0
    if (( _NOW - at >= $2 || at > _NOW )) && claim "$f.lock"; then
      body="$("$3")"
      printf '%s\n%s' "$_NOW" "$body" > "$f.$$" 2>/dev/null && mv -f "$f.$$" "$f" 2>/dev/null
      rm -f "$f.lock"
    fi
    printf -v "$o" '%s' "${body%$'\n'}"
  fi
  [[ -n "${!o:-}" ]] && printf '%s\n' "${!o}"
}

# claim <file>: true for the one that may write. A claim older than a minute was
# left by a helper that was killed.
claim() {
  local at=0
  ( set -C; printf '%s\n' "$_NOW" > "$1" ) 2>/dev/null && return 0
  read -r at < "$1" 2>/dev/null || true
  [[ "$at" =~ ^[0-9]+$ ]] && (( _NOW - at < 60 )) && return 1
  printf '%s\n' "$_NOW" > "$1" 2>/dev/null
}

# first <file>: its first word in REPLY, or nothing. Starts no program.
first() { REPLY=""; [[ -f "$1" ]] && { read -r REPLY _ < "$1" 2>/dev/null || true; }; }

# ── The same for every session ──

machine_memory() {
  if [[ "$(uname -s)" == "Darwin" ]]; then
    vm_stat 2>/dev/null | awk -v total="$(sysctl -n hw.memsize 2>/dev/null || echo 0)" '
      /page size of/ { page = $8 }
      /Pages free/ { gsub(/\./, "", $3); free = $3 }
      /Pages inactive/ { gsub(/\./, "", $3); inactive = $3 }
      END { printf "sys_free_mb=%d\nsys_total_mb=%d\n", (free + inactive) * page / 1048576, total / 1048576 }'
  else
    awk '/MemAvailable/ { a = $2 } /MemTotal/ { t = $2 } END { printf "sys_free_mb=%d\nsys_total_mb=%d\n", a / 1024, t / 1024 }' /proc/meminfo 2>/dev/null
  fi
}

# KB/s over the wired and wireless ports since the last look by anyone.
machine_traffic() {
  local now_rx now_tx was_rx=0 was_tx=0 was_at=0 dt
  read -r now_rx now_tx < <(netstat -ib 2>/dev/null | awk '/^en[0-9]+[[:space:]]/ { rx += $7; tx += $10 } END { printf "%.0f %.0f\n", rx, tx }')
  [[ -f /tmp/claude-net-bytes ]] && read -r was_rx was_tx was_at < /tmp/claude-net-bytes 2>/dev/null
  printf '%s %s %s\n' "${now_rx:-0}" "${now_tx:-0}" "$_NOW" > "/tmp/claude-net-bytes.$$" && mv -f "/tmp/claude-net-bytes.$$" /tmp/claude-net-bytes
  dt=$(( _NOW - ${was_at:-0} ))
  # A gap of minutes would call an old burst a present one.
  if (( dt > 0 && dt < 120 && now_rx >= was_rx && now_tx >= was_tx )); then
    printf 'net_rx_kbps=%s\nnet_tx_kbps=%s\n' "$(( (now_rx - was_rx) / dt / 1024 ))" "$(( (now_tx - was_tx) / dt / 1024 ))"
  fi
}

machine_latency() {
  local t frac
  t=$(curl -so /dev/null -w '%{time_total}' --connect-timeout 2 --max-time 3 https://api.anthropic.com 2>/dev/null) || t="offline"
  # curl reports seconds ("0.312451"); the status line compares milliseconds.
  if [[ "$t" =~ ^([0-9]+)\.([0-9]{0,3}) ]]; then
    frac="${BASH_REMATCH[2]}000"; t=$(( 10#${BASH_REMATCH[1]} * 1000 + 10#${frac:0:3} ))
  fi
  printf 'net_latency=%s\n' "${t:-unknown}"
}

machine_pm2() {
  command -v pm2 &>/dev/null || return 0
  pm2 jlist 2>/dev/null </dev/null | jq -r 'select(length > 0)
    | "pm2_online=\([.[] | select(.pm2_env.status == "online")] | length)\npm2_errored=\([.[] | select(.pm2_env.status == "errored")] | length)"' 2>/dev/null
}

machine_sudo() { if sudo -n true 2>/dev/null </dev/null; then echo 'sudo_active=1'; else echo 'sudo_active=0'; fi; }

machine_tmux() {
  command -v tmux &>/dev/null || return 0
  tmux ls 2>/dev/null | awk 'END { print "tmux_sessions=" NR }'
}

# Frontdesk replies waiting on the owner. Empty with no desk, "unknown" when it
# has a port file and does not answer; only cards in state "answered" count.
machine_desk() {
  local port="" body n val=""
  read -r port < "${FRONTDESK_HOME:-$HOME/.frontdesk}/port" 2>/dev/null || true
  if [[ "$port" =~ ^[0-9]+$ ]]; then
    val="unknown"
    body=$(curl -s --noproxy '*' -m 1.5 "http://127.0.0.1:${port}/api/waiting" 2>/dev/null </dev/null) || body=""
    n=$(jq -r '[.replies[]? | select(.card.state == "answered")] | length' <<< "$body" 2>/dev/null) || n=""
    [[ "$n" =~ ^[0-9]+$ ]] && val="$n"
  fi
  printf 'desk_count=%s\n' "$val"
}

# ── This session's folder ──

cwd="$PWD"
find_cwd() {
  local d
  if [[ -L "/proc/$TARGET_PID/cwd" ]]; then d=$(readlink -f "/proc/$TARGET_PID/cwd" 2>/dev/null)
  else d=$(lsof -a -d cwd -p "$TARGET_PID" -Fn 2>/dev/null); d="${d##*$'\n'n}"; fi
  [[ "$d" == /* ]] && cwd="$d"
}

# One git command answers the branch, what is changed, ahead and behind, and
# the stash. It takes no lock, so it never gets in the way of a commit.
branch=""; is_repo=0; GIT_LINES=""; git_skip=0
read_git() {
  (( git_skip > 0 )) && { git_skip=$(( git_skip - 1 )); return; }
  local line changed=0 ahead="" behind="" stash=0 out code=0 was="$branch"
  out=$(cd "$cwd" 2>/dev/null && timeout 3 git --no-optional-locks status --porcelain=v2 --branch --show-stash --untracked-files=no 2>/dev/null) || code=$?
  # Too slow is not clean: what was last known stands, and the next look waits a minute.
  (( code == 124 )) && { git_skip=$(( 60 / git_every )); return; }
  branch=""; GIT_LINES=""
  (( code == 0 )) || { is_repo=0; return; }
  is_repo=1
  while IFS= read -r line; do
    case "$line" in
      '# branch.head '*) branch="${line#\# branch.head }"; [[ "$branch" == "(detached)" ]] && branch="" ;;
      '# branch.ab '*)   line="${line#\# branch.ab +}"; ahead="${line%% *}"; behind="${line##*-}" ;;
      '# stash '*)       stash="${line#\# stash }" ;;
      [12]' '*)          [[ "${line:2:1}" != "." ]] && changed=$(( changed + 1 )); [[ "${line:3:1}" != "." ]] && changed=$(( changed + 1 )) ;;
      'u '*)             changed=$(( changed + 1 )) ;;
    esac
  done <<< "$out"
  GIT_LINES="git_uncommitted=${changed}"$'\n'"git_stash=${stash}"
  [[ -n "$ahead" ]] && GIT_LINES+=$'\n'"git_ahead=${ahead}"$'\n'"git_behind=${behind}"
  # Another branch has another pull request and another age.
  [[ "$branch" == "$was" ]] || { _at_pr=0; _at_age=0; }
}

on_side_branch() { [[ -n "$branch" && "$branch" != "main" && "$branch" != "master" ]]; }

folder_pr() {
  local n
  on_side_branch || return 0
  n=$(cd "$cwd" 2>/dev/null && gh pr list --head "$branch" --json number --jq '.[0].number // empty' 2>/dev/null </dev/null) || n=""
  [[ "$n" =~ ^[0-9]+$ ]] && printf 'git_pr=%s\n' "$n"
}

# Days since the branch left the main one, and how far behind it is.
folder_branch_age() {
  on_side_branch || return 0
  cd "$cwd" 2>/dev/null || return 0
  local main base at behind
  main=$(git symbolic-ref refs/remotes/origin/HEAD 2>/dev/null); main="${main#refs/remotes/origin/}"; main="${main:-main}"
  base=$(git merge-base HEAD "$main" 2>/dev/null) || return 0
  at=$(git log -1 --format=%ct "$base" 2>/dev/null)
  [[ -n "$at" ]] && printf 'branch_age_days=%s\n' "$(( (_NOW - at) / 86400 ))"
  behind=$(git rev-list --count "HEAD..${main}" 2>/dev/null) || true
  printf 'branch_behind=%s\n' "${behind:-0}"
}

folder_disk() {
  if [[ "$(uname -s)" == "Darwin" ]]; then df -g "$cwd" 2>/dev/null | awk 'NR == 2 { print "disk_free_gb=" $4 }'
  else df --block-size=1G "$cwd" 2>/dev/null | awk 'NR == 2 { gsub(/G/, "", $4); print "disk_free_gb=" $4 }'; fi
}

folder_notes() {
  local d n=0
  for d in "$cwd/.claude/scratchpad" "$HOME/.claude/scratchpad"; do
    [[ -d "$d" ]] || continue
    n=$(find "$d" -maxdepth 2 -name "*.md" -not -name "README.md" 2>/dev/null | awk 'END { print NR }')
    break
  done
  printf 'scratchpad_count=%s\n' "$n"
}

# Rows of the write-ahead log since its last checkpoint, and when that was.
folder_wal() {
  local f n iso at
  for f in "$cwd/.claude/wal.jsonl" "$HOME/.claude/wal.jsonl"; do
    [[ -f "$f" ]] || continue
    read -r n iso < <(tail -n 5000 "$f" | awk '
      /"kind":"checkpoint"/ { n = 0; if (match($0, /"ts":"[^"]*"/)) at = substr($0, RSTART + 6, RLENGTH - 7); next } { n++ } END { print n + 0, at }')
    printf 'wal_since_checkpoint=%s\n' "${n:-0}"
    # Rows are stamped in UTC; the status line shows the local clock.
    [[ -n "$iso" ]] && at=$(date -j -u -f '%Y-%m-%dT%H:%M:%SZ' "$iso" +%s 2>/dev/null) && printf 'wal_last_checkpoint=%s\n' "$(date -r "$at" +%H:%M)"
    break
  done
}

# Ports claimed for this folder in the port ledger that something listens on.
folder_ports() {
  local events="$HOME/.claude/dev-servers/port-events.jsonl" port dir up=""
  if [[ -f "$events" ]]; then
    while IFS=$'\t' read -r port dir; do
      [[ "$port" =~ ^[0-9]{4,5}$ && -n "$dir" ]] || continue
      [[ "$cwd" == "$dir" || "$cwd" == "$dir/"* ]] || continue
      nc -z localhost "$port" 2>/dev/null && up="${up:+$up,}${port}"
    done < <(jq -R -s -r '[split("\n")[] | fromjson? | select(.port != null)]
        | reduce .[] as $e ({}; ($e.port|tostring) as $p
            | if ($e.op|IN("pin","claim","revive")) then .[$p] = {cwd: ($e.cwd // .[$p].cwd // ""), live: true}
              elif $e.op == "free" then del(.[$p])
              elif $e.op == "reap" and has($p) then .[$p].live = false
              else . end)
        | to_entries[] | select(.value.live) | "\(.key)\t\(.value.cwd)"' "$events" 2>/dev/null)
  fi
  printf 'ports_up=%s\n' "$up"
}

# Servers started by npx or uvx belong to Claude Code and come and go, so they
# count as fine while it lives. The others are looked for by name.
folder_mcp() {
  local conf name cmd arg pat ok="" managed="" down=""
  for conf in "$cwd/.mcp.json" "$HOME/.claude/.mcp.json"; do
    [[ -f "$conf" ]] || continue
    while IFS='|' read -r name cmd arg; do
      [[ -z "$name" || "$name" == "null" ]] && continue
      case "$cmd" in
        npx|uvx) managed="${managed:+$managed,}$name"; continue ;;
        node)    pat="$arg" ;;
        *)       pat="$cmd" ;;
      esac
      [[ -z "$pat" ]] && continue
      if pgrep -f "$pat" &>/dev/null; then ok="${ok:+$ok,}$name"; else down="${down:+$down,}$name"; fi
    done < <(jq -r '.mcpServers | to_entries[]
        | [.key, .value.command, (.value.args | map(select(startswith("-") | not)) | first // "")] | join("|")' "$conf" 2>/dev/null)
    break
  done
  [[ -n "$managed" ]] && ok="${ok:+$ok,}$managed"
  printf 'mcp_healthy=%s\nmcp_down=%s\n' "$ok" "$down"
}

# Files changed by something else since the session began. Off unless asked for.
folder_changes() {
  local marker="/tmp/claude-session-start-${TARGET_PID}" n=0
  [[ -f "$marker" ]] || : > "$marker"
  if [[ -f "/tmp/claude-ext-enabled-${TARGET_PID}" ]] && cd "$cwd" 2>/dev/null; then
    n=$(find . -maxdepth 3 -newer "$marker" -not -path './.git/*' -not -path './node_modules/*' -not -path './.next/*' -type f 2>/dev/null | awk 'END { print NR }')
  fi
  printf 'ext_changes=%s\n' "$n"
}

# ── This session ──

sid=""; alias=""
who_am_i() {
  first "/tmp/claude-sidfwd-${TARGET_PID}"; sid="$REPLY"
  alias=""; [[ -n "$sid" ]] && { first "$IPC_HOME/alias-by-sid/$sid"; alias="$REPLY"; }
}

# Mail this session's alias has not seen. Empty reads as "unknown".
session_mail() {
  local n=""
  if [[ -n "$alias" ]] && command -v claude-ipc &>/dev/null; then
    n=$(timeout 3 claude-ipc count "$alias" --unseen 2>/dev/null </dev/null) || n=""
    [[ "$n" =~ ^[0-9]+$ ]] || n=""
  fi
  printf 'ipc_unseen=%s\nipc_unseen_for=%s\n' "$n" "$alias"
}

# Decision pages waiting on the owner that were filed for this folder or by
# this session, and not dismissed from the bar (owner, 2026-10-19).
session_decisions() {
  local reg="$HOME/.claude/assets/decision-pages" slug proj sess n=0
  if [[ -f "$reg/.pending.txt" ]]; then
    while IFS= read -r slug || [[ -n "$slug" ]]; do
      slug="${slug//[[:space:]]/}"
      [[ -z "$slug" || -f "$reg/$slug/.answer.json" || ! -f "$reg/$slug/config.json" ]] && continue
      [[ -f "$reg/.band-dismissed.txt" ]] && grep -qxF "$slug" "$reg/.band-dismissed.txt" 2>/dev/null && continue
      IFS=$'\t' read -r proj sess < <(jq -r '[.origin.project // "", .origin.session // ""] | @tsv' "$reg/$slug/config.json" 2>/dev/null)
      proj="${proj#\~}"
      if [[ -n "$proj" && "$cwd" == *"$proj" ]] || [[ -n "$alias" && -n "$sess" && "$sess" == "$alias"* ]]; then n=$(( n + 1 )); fi
    done < "$reg/.pending.txt"
  fi
  printf 'dec_count=%s\n' "$n"
}

# The checkpoint the last session here left.
session_checkpoint() {
  local p
  p=$(timeout 5 bash "$HOME/.claude/scripts/checkpoint/offer.sh" --cwd "$cwd" 2>/dev/null </dev/null) || p=""
  printf 'catchup_path=%s\n' "${p%%$'\n'*}"
}

# The file edited most, from the end of the transcript.
session_focus() {
  local t
  first "/tmp/claude-tpath-${TARGET_PID}"; t="$REPLY"
  [[ -n "$t" && -f "$t" ]] || return 0
  tail -n 2000 "$t" 2>/dev/null | grep -o '"file_path":"[^"]*"' | awk -F'"' '
    { n[$4]++ } END { for (f in n) if (n[f] > most) { most = n[f]; file = f } if (most) printf "focus_count=%d\nfocus_file=%s\n", most, file }'
}

SCRIPT_PATH="$HOME/.claude/scripts/statusline/statusline.sh"
SUM_FILE="/tmp/claude-statusline-orig-cksum-${TARGET_PID}"
checksum() { if command -v sha256sum &>/dev/null; then sha256sum "$1" 2>/dev/null; else shasum -a 256 "$1" 2>/dev/null; fi; }
[[ -f "$SUM_FILE" ]] || { s=$(checksum "$SCRIPT_PATH"); printf '%s\n' "${s%% *}" > "$SUM_FILE" 2>/dev/null; }
# Was the status line edited since this session began?
session_script() {
  local now
  first "$SUM_FILE"; now=$(checksum "$SCRIPT_PATH"); now="${now%% *}"
  if [[ -n "$now" && -n "$REPLY" && "$now" != "$REPLY" ]]; then echo 'script_changed=1'; else echo 'script_changed=0'; fi
}

# Tokens a second since the last look.
tokens_was=""; tokens_at=0
token_speed() {
  first "/tmp/claude-tokens-${TARGET_PID}"
  [[ "$REPLY" =~ ^[0-9]+$ ]] || return 0
  local d=0 dt=$(( _NOW - tokens_at ))
  [[ -n "$tokens_was" ]] && (( dt > 0 && REPLY > tokens_was )) && d=$(( (REPLY - tokens_was) / dt ))
  tokens_was="$REPLY"; tokens_at=$_NOW
  printf 'tok_speed=%s\n' "$d"
}

# Cents a minute over the last minute. Money is kept in ten-thousandths.
cost_t=(); cost_v=()
cost_speed() {
  first "/tmp/claude-cost-${TARGET_PID}"
  [[ "$REPLY" =~ ^([0-9]+)(\.([0-9]*))?$ ]] || return 0
  local frac="${BASH_REMATCH[3]:-}0000" v dt dc
  v=$(( 10#${BASH_REMATCH[1]} * 10000 + 10#${frac:0:4} ))
  cost_t+=("$_NOW"); cost_v+=("$v")
  while (( ${#cost_t[@]} > 2 && _NOW - cost_t[0] > 60 )); do cost_t=("${cost_t[@]:1}"); cost_v=("${cost_v[@]:1}"); done
  dt=$(( _NOW - cost_t[0] )); dc=$(( v - cost_v[0] ))
  (( dt > 0 )) || return 0
  (( dc < 0 )) && dc=0
  printf 'cost_vel_cpm=%s\n' "$(( (dc * 60 / dt + 50) / 100 ))"
}

# The context gauge's last 20 readings, half a minute apart, for the sparkline.
context_history() {
  local f="/tmp/claude-sparkline-${TARGET_PID}" line rows=()
  first "/tmp/claude-ctx-${TARGET_PID}"
  [[ "$REPLY" =~ ^[0-9]+$ ]] || return 0
  if [[ -f "$f" ]]; then while IFS= read -r line; do rows+=("$line"); done < "$f"; fi
  rows+=("$REPLY")
  (( ${#rows[@]} > 20 )) && rows=("${rows[@]:$(( ${#rows[@]} - 20 ))}")
  printf '%s\n' "${rows[@]}" > "$f.$$" && mv -f "$f.$$" "$f"
}

# ── The loop ──

seen=""; seen_at=$_START; turns=0
while :; do
  _NOW=$(( _START + SECONDS ))

  # The name is checked as well as the pid: macOS gives a pid out again, and a
  # helper once fed its figures to a stranger for days.
  stats=$(ps -o %cpu=,%mem=,rss=,command= -p "$TARGET_PID" 2>/dev/null) || break
  [[ "$stats" == *claude* ]] || break
  # Another helper's pid means it took over. No pid at all means macOS cleared old
  # files out of /tmp, as it does after three days, so it is written again.
  first "$PID_FILE"
  if [[ -z "$REPLY" ]]; then echo "$$" > "$PID_FILE"; elif [[ "$REPLY" != "$$" ]]; then break; fi
  read -r cpu mem rss _ <<< "$stats"

  # Is the session doing anything?
  first "/tmp/claude-tokens-${TARGET_PID}"; mark="$REPLY"
  first "/tmp/claude-tools-${TARGET_PID}"; mark+=" $REPLY"
  if [[ -f "/tmp/claude-tools-${TARGET_PID}" ]]; then IFS= read -r -d '' tools < "/tmp/claude-tools-${TARGET_PID}" 2>/dev/null || true; mark+=" ${tools:-}"; fi
  [[ "$mark" != "$seen" ]] && { seen="$mark"; seen_at=$_NOW; }
  if (( _NOW - seen_at > 60 )); then tick=$IDLE_TICK; git_every=45; else tick=$TICK; git_every=10; fi

  was_cwd="$cwd"; due cwd 90 && find_cwd
  [[ "$cwd" == "$was_cwd" ]] || { _at_git=0; git_skip=0; _at_pr=0; _at_age=0; }
  due git "$git_every" && read_git
  was_alias="$alias"; who_am_i
  [[ "$alias" != "$was_alias" ]] && _at_mail=0
  first "/tmp/claude-turns-${sid:0:8}"; turns=0; [[ -n "$sid" && "$REPLY" =~ ^[0-9]+$ ]] && turns=$REPLY
  due spark 30 && context_history

  {
    printf 'proc_cpu=%.0f\nproc_mem=%.0f\nproc_rss=%s\n' "${cpu:-0}" "${mem:-0}" "$(( (${rss:-0} + 512) / 1024 ))"
    [[ -n "$GIT_LINES" ]] && printf '%s\n' "$GIT_LINES"
    keep pr 90 folder_pr
    keep age 120 folder_branch_age
    shared memory 10 machine_memory
    shared traffic 8 machine_traffic
    shared latency 30 machine_latency
    shared pm2 30 machine_pm2
    shared sudo 10 machine_sudo
    shared tmux 30 machine_tmux
    shared desk 30 machine_desk
    keep mail 30 session_mail
    keep decisions 30 session_decisions
    # Offered until the session's first turn, and not looked up after it.
    if (( turns > 0 )); then echo 'catchup_path='; else keep checkpoint 30 session_checkpoint; fi
    keep wal 30 folder_wal
    keep notes 60 folder_notes
    keep changes 30 folder_changes
    keep ports 30 folder_ports
    keep mcp 120 folder_mcp
    keep disk 60 folder_disk
    keep focus 60 session_focus
    keep script 60 session_script
    # Called plainly: these remember their last reading, which $( ) would lose.
    token_speed
    cost_speed
  } > "$OUT_TMP" 2>/dev/null
  mv -f "$OUT_TMP" "$OUTPUT_FILE" 2>/dev/null || true

  sleep "$tick"
done
cleanup
