#!/usr/bin/env bash
# pol.sh: the owner's policy switches for what agents may do, read live by hooks.
#
# One place holds every allow/block and every tunable the owner sets without
# typing a sentence: GitHub, Slack, commits, pushes, deploys, model seats, a few
# thresholds. Values are global, with an optional override per project, and any
# value can carry a snooze that flips it at a set time. Hooks call `get` on
# every relevant tool call, so a change lands in every running session at once.
#
# Files (POL_ROOT, default ~/.claude/policy):
#   registry.json  what exists: key, label, group, type, options or bounds,
#                  default, scopes, help. The panel renders from it.
#   policy.json    {"global": {key: entry}, "projects": {"<repo root>": {key: entry}}}
#                  entry = {"value": v, "at": iso, ["until": epoch, "then": v, ["back": "unset"]]}
#                  back: at its time the entry stops counting, so what stands below it applies again
#
# Only the owner changes policy. set, snooze, unsnooze and clear refuse to run
# from an agent's shell (CLAUDECODE, AI_AGENT, a Codex seat) against the real
# store; the owner's own terminal and the menu bar panel are not agent shells.
#
#   pol.sh get <key> [--cwd <dir>]            resolved value; exit 3 unknown key
#   pol.sh set <key> <value> [--global | --project <dir>]
#   pol.sh request <key> <value> [--global | --project <dir>]
#                                             an agent asks; the owner's AskUserQuestion
#                                             pick applies it (policy-approve-ask.sh)
#   pol.sh snooze <key> (--for 30m|4h|2d | --until today|<epoch>) --then <value> [--global | --project <dir>]
#   pol.sh set-for <key> <value> --until <epoch|4h|today> --then <value|previous> [--if <rev>] [--global | --project <dir>]
#                                             set it now and back at a time, in one write. Exit 5: it is no longer
#                                             what --if names. Exit 6: a timer or a rule is on it already
#   pol.sh unsnooze <key> [--global | --project <dir>]
#   pol.sh clear <key> (--global | --project <dir>)
#   pol.sh list [--cwd <dir>]                 table for a terminal
#   pol.sh json [--cwd <dir>] [--key <key>]   everything the panel needs; each row carries the rev that --if takes
#   pol.sh inject                             SessionStart injector (payload on stdin)
#   pol.sh root <dir>                         the project key a directory maps to
#
# Test overrides: POL_ROOT, POL_NOW (epoch).
set -uo pipefail

DEFAULT_ROOT="$HOME/.claude/policy"
ROOT="${POL_ROOT:-$DEFAULT_ROOT}"
REG="$ROOT/registry.json"
STORE="$ROOT/policy.json"
NOW="${POL_NOW:-$(date +%s)}"
BACKUPS_KEPT=5

die() { printf 'pol: %s\n' "$1" >&2; exit "${2:-2}"; }
command -v jq >/dev/null 2>&1 || die "jq is required" 2

# The key a directory's policy overrides live under: the main checkout of its
# repository, so every worktree of one repo shares one override. Empty outside
# a repository, which means only global values apply there.
project_root() {
  local d="${1:-}" common top
  [ -n "$d" ] && [ -d "$d" ] || return 0
  common=$(git -C "$d" rev-parse --path-format=absolute --git-common-dir 2>/dev/null) || return 0
  if [[ "$common" == */.git ]]; then
    local root="${common%/.git}"
    printf '%s\n' "${root:-/}"
    return 0
  fi
  if [ "$(basename "$common")" = ".git" ]; then
    dirname "$common"
  else
    top=$(git -C "$d" rev-parse --show-toplevel 2>/dev/null) && printf '%s\n' "$top"
  fi
}

store_json() { # the store, or an empty one when absent or unreadable
  if [ -f "$STORE" ] && jq -e 'type == "object"' "$STORE" >/dev/null 2>&1; then cat "$STORE"
  else printf '{"global":{},"projects":{}}'; fi
}

registry_ok() { [ -f "$REG" ] && jq -e 'type == "array"' "$REG" >/dev/null 2>&1; }

# Shared jq: effective value of one stored entry, value validity, resolution.
JQ_LIB='
def entry_value($e; $now):
  if ($e | type) != "object" then null
  elif ($e.until != null) and ($e.until <= $now) then (if $e.back == "unset" then null else $e.then end)
  else $e.value end;
def valid($r; $v):
  if $v == null then false
  elif $r.type == "bool" then ($v == "allow" or $v == "block")
  elif $r.type == "enum" then any(($r.options // [])[]; . == $v)
  elif $r.type == "number" then (($v | type) == "number" and $v >= $r.min and $v <= $r.max)
  # stretches of the day and where each stops: "22-8:56,9-14:64", or the word none. weekpace.py has the extras.
  elif $r.type == "hours" then (($v | type) == "string" and ($v | length) <= 200
    and ($v | test("^(none|(([01]?[0-9]|2[0-3])-([01]?[0-9]|2[0-3]):((100|[1-9]?[0-9])(>(100|[1-9]?[0-9]))?|w[0-9]{1,2})(/[1-9][0-9]?)?(@(wd|20[0-9]{2}-(0[1-9]|1[0-2])-([0-2][0-9]|3[01])))?(,(?=.)|$))+)$")))
  else false end;
def project_ok($r): any(($r.scopes // ["global"])[]; . == "project");
def snooze_of($e; $scope; $now):
  if ($e | type) == "object" and $e.until != null
  then {scope: $scope, until: $e.until, then: $e.then, expired: ($e.until <= $now)} else null end;
def resolve($r; $store; $proj; $now):
  ( if $proj != "" and project_ok($r) then ($store.projects[$proj][$r.key] // null) else null end ) as $pe
  | ($store.global[$r.key] // null) as $ge
  | entry_value($pe; $now) as $pv
  | entry_value($ge; $now) as $gv
  | if valid($r; $pv) then {value: $pv, source: "project"}
    elif valid($r; $gv) then {value: $gv, source: "global"}
    else {value: $r.default, source: "default"} end;
def own_entry($r; $store; $proj):
  if $proj != "" and project_ok($r) then $store.projects[$proj][$r.key] else $store.global[$r.key] end;
# The name of one state of a setting in one scope: its own entry, the value that comes out, and the plain values kept
# with its rules, here and for everywhere. Any change is another name.
def rev($r; $store; $proj; $now; $rules):
  [own_entry($r; $store; $proj), resolve($r; $store; $proj; $now).value,
   ($rules[] | .rows[]? | select(.target == $r.key and .base != null and ((.scope // "global") | . == "global" or . == $proj)) | [.scope, .base])]
  | tojson | @base64 | gsub("="; "");
def stop($code; $text): error("stop \($code) \($text)");
'

WHEN_JQ='
def when_answer($w; $r; $resolved; $proj; $now):
  ($w.targets[$r.key] // {}) as $scopes
  | (if $proj != "" and project_ok($r) then $scopes[$proj] else null end) as $project
  | ([$project, (if $resolved.source != "project" then $scopes.global else null end)]
     | map(select(. != null) | $w.answers[.] | select(valid($r; .value))) | first // null) as $answer
  | if $w.version != 1 or ($w.valid_from | type) != "number" or ($w.valid_until | type) != "number"
       or $now < $w.valid_from or $now >= $w.valid_until or ($answer.uncertain == true)
    then {recheck: true, plain: ($resolved.value | tojson), source: $resolved.source}
    elif $answer != null then $answer
    else {value: $resolved.value, rule: null, reason: "Plain value", stale: false, next_change: null}
    end;
'

agent_shell() {
  [ -n "${CLAUDECODE:-}${AI_AGENT:-}${CODEX_SANDBOX:-}${CODEX_THREAD_ID:-}${GCC_DISPATCH:-}" ]
}

refuse_agent_writes() {
  local real
  real=$(cd "$ROOT" 2>/dev/null && pwd -P)
  if agent_shell && [ "$real" = "$(cd "$DEFAULT_ROOT" 2>/dev/null && pwd -P)" ]; then
    die "policy is owner-set only. Ask the owner to flip it in the menu bar policy panel, or to run this from their own terminal." 4
  fi
}

# Parse the shared scope flags. Sets SCOPE ("global" or a repo root) and ARGS.
parse_scope() {
  SCOPE="global"; ARGS=()
  while [ $# -gt 0 ]; do
    case "$1" in
      --global) SCOPE="global"; shift;;
      --project)
        [ -n "${2:-}" ] || die "--project needs a directory"
        SCOPE=$(project_root "$2")
        [ -n "$SCOPE" ] || die "not inside a git repository: $2"
        shift 2;;
      *) ARGS+=("$1"); shift;;
    esac
  done
}

reg_entry() { # key -> registry entry JSON, or exit 3
  local e
  registry_ok || die "registry missing or unreadable: $REG" 3
  e=$(jq -c --arg k "$1" 'first(.[] | select(.key == $k)) // empty' "$REG")
  [ "$1" != ops.weekpace_schedule ] || die "Use pace-apply with the revision you reviewed"
  [ -n "$e" ] || die "unknown policy: $1" 3
  printf '%s' "$e"
}

# Turn a CLI string into the JSON value its type stores, or fail.
typed_value() { # regentry value -> JSON literal
  jq -cn --argjson r "$1" --arg v "$2" "$JQ_LIB"'
    (if $r.type == "number" then ($v | tonumber? // null) else $v end) as $x
    | if valid($r; $x) then $x else error("invalid") end' 2>/dev/null
}

# Apply a jq transform to the store under a lock, atomically, with backups.
mutate() { # jq-filter [--arg ...]
  local filter="$1"; shift
  mkdir -p "$ROOT" || die "cannot create $ROOT"
  lock="$ROOT/.lock"
  local n=0
  until mkdir "$lock" 2>/dev/null; do
    n=$((n + 1)); [ "$n" -gt 60 ] && die "store is locked ($lock); remove it if no pol.sh is running"
    sleep 0.05
  done
  trap 'rmdir "$lock" 2>/dev/null' EXIT
  # The temp file sits beside the store so the final mv is a same-volume rename,
  # which is atomic: a reader sees the old file or the new one, never half.
  local tmp="$ROOT/.policy.json.tmp" why=""
  if [ "$filter" = pace ]; then
    local helper="$(dirname "$0")/../usage/pace_store.py"
    local result="$ROOT/.pace-transform"
    umask 077
    python3 "$helper" "$NOW" > "$ROOT/.pace-transform" || die "Schedule unchanged"
    jq -ce .store "$result" > "$tmp" &&
      jq -ce .previous "$result" > "$ROOT/.previous.tmp" &&
      mv -f "$ROOT/.previous.tmp" "$ROOT/pace.previous" || die "Cannot preserve previous Pace"
    : > "$ROOT/.pace-transform"
    touch "$ROOT/pace.active" || die "Cannot mark Pace activation"
  elif [ -f "$STORE" ] && ! jq -e 'type == "object"' "$STORE" >/dev/null; then
    die "Repair unreadable policy before editing"
  elif ! { why=$(store_json | jq "$@" '.global //= {} | .projects //= {} | '"$filter" 2>&1 >"$tmp") \
         && jq -e 'type == "object"' "$tmp" >/dev/null 2>&1; }; then
    rmdir "$lock" 2>/dev/null; trap - EXIT
    # A filter can refuse the write itself, with its exit code and a sentence: "stop 5 It changed".
    if [[ "$why" =~ stop\ ([0-9]+)\ (.*) ]]; then die "${BASH_REMATCH[2]}; nothing was changed" "${BASH_REMATCH[1]}"; fi
    die "write failed; store unchanged"
  fi
  # Backups rotate through fixed slots (1 newest), so nothing is ever deleted.
  if [ -f "$STORE" ]; then
    local i=$BACKUPS_KEPT
    while [ "$i" -gt 1 ]; do
      [ -f "$STORE.bak.$((i - 1))" ] && mv -f "$STORE.bak.$((i - 1))" "$STORE.bak.$i"
      i=$((i - 1))
    done
    cp -f "$STORE" "$STORE.bak.1" 2>/dev/null
  fi
  mv -f "$tmp" "$STORE" || { rmdir "$lock" 2>/dev/null; trap - EXIT; die "write failed; store unchanged"; }
  if [ "$filter" = pace ]; then
    jq -c '.global["ops.weekpace_schedule"].value' "$STORE" > "$ROOT/.last.tmp" &&
      mv -f "$ROOT/.last.tmp" "$ROOT/pace.last" || die "Saved Pace. Recovery copy unavailable."
    cat "$ROOT/pace.last"
  fi
  rmdir "$lock" 2>/dev/null; trap - EXIT
}

# Rules can keep a plain value of their own for a setting, and it stands before the
# store. Once the owner sets the value here, that copy is let go.
release_rules() { # key scope
  [ -f "$ROOT/when.json" ] || return 0
  jq -e --arg k "$1" --arg s "$2" 'any(.rows[]?; .target == $k and (.scope // "global") == $s
      and (.base != null or any(.rules[]?; .id == "legacy")))' "$ROOT/when.json" >/dev/null 2>&1 || return 0
  POL_ROOT="$ROOT" POL_NOW="$NOW" python3 "${BASH_SOURCE[0]%/*}/when.py" release "$1" --scope "$2" >/dev/null \
    || die "saved, but this setting's rules still keep their own value for $1"
}

scope_path() { # scope -> jq path expression for the entry map
  if [ "$1" = "global" ]; then printf '.global'; else printf '.projects[$scope]'; fi
}

scope_allowed() { # regentry scope
  [ "$2" = "global" ] && return 0
  jq -e 'any((.scopes // ["global"])[]; . == "project")' <<<"$1" >/dev/null \
    || die "$(jq -r .key <<<"$1") is global only; it has no per-project override"
}

duration_end() { # 30m|4h|2d|today|<epoch> -> epoch
  local s="$1"
  case "$s" in
    today) date -v23H -v59M -v59S +%s 2>/dev/null || date -d 'today 23:59:59' +%s;;
    *m) [[ "${s%m}" =~ ^[0-9]+$ ]] && echo $(( NOW + ${s%m} * 60 ));;
    *h) [[ "${s%h}" =~ ^[0-9]+$ ]] && echo $(( NOW + ${s%h} * 3600 ));;
    *d) [[ "${s%d}" =~ ^[0-9]+$ ]] && echo $(( NOW + ${s%d} * 86400 ));;
    *) [[ "$s" =~ ^[0-9]{9,}$ ]] && echo "$s";;
  esac
}

iso_now() { date -u -r "$NOW" +%FT%TZ 2>/dev/null || date -u +%FT%TZ; }

cmd_get() {
  local key="${1:-}" cwd="" explain=""; shift || true
  [ "${1:-}" = "--cwd" ] && { cwd="${2:-}"; shift 2 || true; }
  case "${1:-}" in --why) explain=json;; --decision) explain=decision;; esac
  [ -n "$key" ] || die "usage: pol.sh get <key> [--cwd <dir>]"
  local proj out use_when=0
  proj=$(project_root "$cwd")
  if when_on && { [ -f "$ROOT/when.json" ] || [ -n "$explain" ]; }; then
    use_when=1
  fi
  cmd_lookup "$key" "$proj" "$explain" "$use_when" && return 0
  # Preserve the old recovery path for an unreadable policy store.
  registry_ok || exit 3
  out=$(store_json | jq -r --slurpfile reg "$REG" --arg k "$key" --arg p "$proj" --argjson now "$NOW" "$JQ_LIB"'
    . as $s | (first($reg[0][] | select(.key == $k)) // null) as $r
    | if $r == null then empty else resolve($r; $s; $p; $now).value end' 2>/dev/null)
  [ -n "$out" ] || exit 3
  printf '%s\n' "$out"
}

cmd_lookup() {
  local key="$1" proj="$2" explain="$3" use_when="$4" out snapshot=/dev/null policy="$STORE"
  if [ "$use_when" = 1 ] && [ -r "$ROOT/when.answers.json" ]; then
    snapshot="$ROOT/when.answers.json"
  fi
  [ -f "$policy" ] || policy=/dev/null
  out=$(jq -nr --slurpfile reg "$REG" --rawfile policy "$policy" --rawfile answers "$snapshot" \
    --arg k "$key" --arg p "$proj" --argjson now "$NOW" --arg explain "$explain" --arg when "$use_when" "$JQ_LIB$WHEN_JQ"'
    (if $policy == "" then {} else $policy | fromjson | objects end) as $s
    | (first($reg[0] | arrays | .[] | select(.key == $k)) // null) as $r
    | if $r == null then empty else
        resolve($r; $s; $p; $now) as $plain
        | if $when == "0" then $plain.value else
          (try when_answer(($answers | fromjson); $r; $plain; $p; $now)
           catch {recheck: true, plain: ($plain.value | tojson), source: $plain.source})
        | if .recheck then "recheck\t\(.source)\t\(.plain)"
          elif $explain == "json" then tojson
          elif $explain == "decision" then [.value, (if .rule then .reason else "" end)] | @tsv
          else .value end end
      end' 2>/dev/null)
  [ -n "$out" ] || return 3
  case "$out" in
    recheck$'\t'*)
      local tag source plain
      IFS=$'\t' read -r tag source plain <<<"$out"
      if [ "$explain" = json ]; then
        POL_NOW="$NOW" python3 "${BASH_SOURCE[0]%/*}/when.py" --json why "$key" \
          --scope "${proj:-global}" --source "$source" --plain "$plain" && return 0
      elif [ "$explain" = decision ]; then
        POL_NOW="$NOW" python3 "${BASH_SOURCE[0]%/*}/when.py" why "$key" \
          --scope "${proj:-global}" --source "$source" --plain "$plain" --decision && return 0
      else
        POL_NOW="$NOW" python3 "${BASH_SOURCE[0]%/*}/when.py" why "$key" \
          --scope "${proj:-global}" --source "$source" --plain "$plain" --value-only && return 0
      fi
      jq -r . <<<"$plain"
      ;;
    *) printf '%s\n' "$out";;
  esac
}

cmd_set() {
  parse_scope "$@"; set -- ${ARGS[@]+"${ARGS[@]}"}
  local key="${1:-}" val="${2:-}"
  [ -n "$key" ] && [ -n "$val" ] || die "usage: pol.sh set <key> <value> [--global | --project <dir>]"
  refuse_agent_writes
  local r; r=$(reg_entry "$key") || exit $?
  scope_allowed "$r" "$SCOPE"
  local v; v=$(typed_value "$r" "$val") || die "invalid value for $key: $val ($(jq -r 'if .type=="number" then "\(.min) to \(.max)" elif .type=="bool" then "allow or block" elif .type=="hours" then "hours and a percent, such as 22-8:56,9-14:64, or none" else (.options|join(", ")) end' <<<"$r"))"
  mutate "$(scope_path "$SCOPE")"'[$k] = {value: $v, at: $at}' \
    --arg scope "$SCOPE" --arg k "$key" --argjson v "$v" --arg at "$(iso_now)"
  release_rules "$key" "$SCOPE"
  printf '%s = %s (%s)\n' "$key" "$(jq -r 'tostring' <<<"$v")" "$SCOPE"
}

# request: an agent asks the owner to change a policy. Nothing changes here; this
# records the pending change under a one-use code and prints the AskUserQuestion
# option to offer. When the owner picks that option, policy-approve-ask.sh applies
# it. The agent never writes the store: it only asks, and the owner's pick decides.
cmd_request() {
  parse_scope "$@"; set -- ${ARGS[@]+"${ARGS[@]}"}
  local key="${1:-}" val="${2:-}"
  [ -n "$key" ] && [ -n "$val" ] || die "usage: pol.sh request <key> <value> [--global | --project <dir>]"
  local r; r=$(reg_entry "$key") || exit $?
  scope_allowed "$r" "$SCOPE"
  typed_value "$r" "$val" >/dev/null || die "invalid value for $key: $val"
  local sid="${POL_SESSION:-${CLAUDE_CODE_SESSION_ID:-}}"
  [ -n "$sid" ] || die "request needs the session id (CLAUDE_CODE_SESSION_ID); the owner's pick is matched per session" 64
  local nonce; nonce=$(od -An -N3 -tx1 /dev/urandom 2>/dev/null | tr -d ' \n')
  local label; label=$(jq -r '.label' <<<"$r")
  local where="global"; [ "$SCOPE" != "global" ] && where="project $(basename "$SCOPE")"
  local file="${POL_REQUEST_DIR:-$HOME/.claude}/.policy-request-$(printf '%s' "$sid" | tr -c 'A-Za-z0-9._-' '_')"
  jq -cn --arg n "$nonce" --arg k "$key" --arg v "$val" --arg s "$SCOPE" --argjson ts "$(date +%s)" \
    '{nonce:$n, key:$k, value:$v, scope:$s, ts:$ts}' > "$file" || die "could not record the request"
  printf 'Ask the owner with AskUserQuestion, one option labelled exactly:\n  Approve policy %s: %s = %s (%s)\n' \
    "$nonce" "$label" "$val" "$where"
  printf 'and a second option to decline. Their pick applies it; nothing changes until then.\n'
}

cmd_snooze() {
  parse_scope "$@"; set -- ${ARGS[@]+"${ARGS[@]}"}
  local key="${1:-}"; shift || true
  local when="" then=""
  while [ $# -gt 0 ]; do
    case "$1" in
      --for|--until) when="${2:-}"; shift 2;;
      --then) then="${2:-}"; shift 2;;
      *) die "unknown argument: $1";;
    esac
  done
  [ -n "$key" ] && [ -n "$when" ] && [ -n "$then" ] || die "usage: pol.sh snooze <key> --for 4h --then <value> [--global | --project <dir>]"
  refuse_agent_writes
  local r; r=$(reg_entry "$key") || exit $?
  scope_allowed "$r" "$SCOPE"
  local until; until=$(duration_end "$when")
  [ -n "$until" ] && [ "$until" -gt "$NOW" ] || die "snooze time must be in the future: $when"
  local tv; tv=$(typed_value "$r" "$then") || die "invalid value for $key: $then"
  # The value that holds until the flip: this scope's own value if it has one,
  # otherwise whatever currently applies here, so setting a snooze never moves
  # the present value.
  local proj=""; [ "$SCOPE" != "global" ] && proj="$SCOPE"
  local cur
  cur=$(store_json | jq -c --argjson r "$r" --arg p "$proj" --arg scope "$SCOPE" --argjson now "$NOW" "$JQ_LIB"'
    . as $s
    | (if $scope == "global" then $s.global[$r.key] else ($s.projects[$scope] // {})[$r.key] end) as $own
    | entry_value($own; $now) as $ov
    | if valid($r; $ov) then $ov
      elif $scope == "global" then $r.default
      else resolve($r; $s; $p; $now).value end')
  # a value kept with this setting's rules is the one the owner sees as plain
  local kept=""
  [ -f "$ROOT/when.json" ] && kept=$(jq -c --arg k "$key" --arg s "$SCOPE" \
    'first(.rows[]? | select(.target == $k and (.scope // "global") == $s and .base != null) | .base) // empty' "$ROOT/when.json" 2>/dev/null)
  [ -n "$kept" ] && cur="$kept"
  [ "$cur" != "$tv" ] || die "$key is already $then here; a snooze to the same value would change nothing"
  mutate "$(scope_path "$SCOPE")"'[$k] = {value: $cur, at: $at, until: $until, then: $then}' \
    --arg scope "$SCOPE" --arg k "$key" --argjson cur "$cur" --argjson then "$tv" \
    --argjson until "$until" --arg at "$(iso_now)"
  release_rules "$key" "$SCOPE"
  printf '%s stays %s, flips to %s at %s (%s)\n' "$key" "$(jq -r tostring <<<"$cur")" "$then" \
    "$(date -r "$until" '+%a %H:%M' 2>/dev/null || echo "$until")" "$SCOPE"
}

# A value for a while and then back, as one write: a crash cannot leave the first half standing, and a change made
# in between is seen. Everything is judged under the lock, on the store as it is then.
cmd_set_for() {
  parse_scope "$@"; set -- ${ARGS[@]+"${ARGS[@]}"}
  local key="${1:-}" val="${2:-}" when="" then="" seen=""
  shift 2 2>/dev/null || set --
  while [ $# -gt 0 ]; do
    case "$1" in
      --until|--for) when="${2:-}";;
      --then) then="${2:-}";;
      --if) seen="${2:-}"; [ -n "$seen" ] || die "--if needs the rev that json gave";;
      *) die "unknown argument: $1";;
    esac
    shift 2 2>/dev/null || shift
  done
  [ -n "$key" ] && [ -n "$val" ] && [ -n "$when" ] && [ -n "$then" ] ||
    die "usage: pol.sh set-for <key> <value> --until <epoch|4h|today> --then <value|previous> [--if <rev>] [--global | --project <dir>]"
  refuse_agent_writes
  local r v back=null until proj="" rules=/dev/null
  r=$(reg_entry "$key") || exit $?
  scope_allowed "$r" "$SCOPE"
  v=$(typed_value "$r" "$val") || die "invalid value for $key: $val"
  if [ "$then" != previous ]; then back=$(typed_value "$r" "$then") || die "invalid value for $key: $then"; fi
  until=$(duration_end "$when")
  [ -n "$until" ] && [ "$until" -gt "$NOW" ] || die "the time must be in the future: $when"
  [ "$SCOPE" != "global" ] && proj="$SCOPE"
  [ -f "$ROOT/when.json" ] && rules="$ROOT/when.json"
  mutate '. as $s | '"$JQ_LIB"'
      own_entry($r; $s; $p) as $own
    | resolve($r; $s; $p; $now).value as $current
    | ([$rules[] | .rows[]? | select(.target == $r.key and (.scope // "global") == $scope)] | first) as $row
    # A value kept with the rules of a setting stands before the stored one, so it is what the owner sees.
    | ($row.base // entry_value($own; $now)) as $had
    | if $seen != "" and $seen != rev($r; $s; $p; $now; $rules) then stop(5; "\($r.key) changed since it was read: it is \($current) now")
      elif ($own | type) == "object" and $own.until != null and $own.until > $now
        then stop(6; "\($r.key) has a timer already: \($own.value) until \($own.until), then \($own.then)")
      elif ($row.rules // [] | length) > 0 then stop(6; "\($r.key) follows rules, which stand before a value set here")
      else . end
    | (if $back != null then {then: $back}
       elif valid($r; $had) then {then: $had}
       # Nothing of its own here before, so nothing of its own after.
       else {then: (if $p == "" then $r.default else resolve($r; $s; ""; $now).value end), back: "unset"} end) as $after
    | if $after.then == $v then stop(2; "\($r.key) would be \($v) before and after the time") else . end
    | '"$(scope_path "$SCOPE")"'[$r.key] = ({value: $v, at: $at, until: $until} + $after)' \
    --argjson r "$r" --arg scope "$SCOPE" --arg p "$proj" --argjson v "$v" --argjson back "$back" --argjson until "$until" \
    --arg seen "$seen" --argjson now "$NOW" --arg at "$(iso_now)" --slurpfile rules "$rules"
  release_rules "$key" "$SCOPE"
  printf '%s = %s until %s, then %s (%s)\n' "$key" "$(jq -r tostring <<<"$v")" \
    "$(date -r "$until" '+%a %H:%M' 2>/dev/null || echo "$until")" "$then" "$SCOPE"
}

cmd_unsnooze() {
  parse_scope "$@"; set -- ${ARGS[@]+"${ARGS[@]}"}
  local key="${1:-}"; [ -n "$key" ] || die "usage: pol.sh unsnooze <key> [--global | --project <dir>]"
  refuse_agent_writes
  reg_entry "$key" >/dev/null || exit $?
  # An expired snooze has already flipped: keep the flipped value, drop the timer. One that went back to having no
  # value of its own here leaves nothing, so the scope below it still decides.
  local at; at=$(scope_path "$SCOPE")
  mutate "$at"'[$k] as $e
    | if ($e | type) == "object" and $e.until != null and $e.until <= $now and $e.back == "unset" then del('"$at"'[$k])
      else '"$at"'[$k] |= (if type == "object" and .until != null
        then (if .until <= $now then .value = .then else . end) | del(.until, .then, .back) else . end) end' \
    --arg scope "$SCOPE" --arg k "$key" --argjson now "$NOW"
  printf '%s snooze removed (%s)\n' "$key" "$SCOPE"
}

cmd_clear() {
  parse_scope "$@"; set -- ${ARGS[@]+"${ARGS[@]}"}
  local key="${1:-}"; [ -n "$key" ] || die "usage: pol.sh clear <key> (--global | --project <dir>)"
  refuse_agent_writes
  reg_entry "$key" >/dev/null || exit $?
  if [ "$SCOPE" = "global" ]; then
    mutate 'del(.global[$k])' --arg k "$key"
  else
    mutate 'del(.projects[$scope][$k]) | if (.projects[$scope] // {}) == {} then del(.projects[$scope]) else . end' \
      --arg scope "$SCOPE" --arg k "$key"
  fi
  release_rules "$key" "$SCOPE"
  printf '%s cleared (%s)\n' "$key" "$SCOPE"
}

# Everything the panel renders for one scope, resolved here so the panel and
# the hooks can never disagree about a value.
cmd_plain_json() {
  local cwd=""; [ "${1:-}" = "--cwd" ] && cwd="${2:-}"
  registry_ok || die "registry missing or unreadable: $REG" 3
  local proj rules=/dev/null; proj=$(project_root "$cwd")
  # An unreadable rule file must not blank the panel.
  jq -e 'type == "object"' "$ROOT/when.json" >/dev/null 2>&1 && rules="$ROOT/when.json"
  store_json | jq --slurpfile reg "$REG" --slurpfile rules "$rules" --arg p "$proj" --argjson now "$NOW" "$JQ_LIB"'
    . as $s
    | {
      now: $now,
      project: (if $p == "" then null else $p end),
      projects: ([$s.projects | keys[]] + (if $p == "" then [] else [$p] end) | unique),
      policies: [ ($reg[0][] | select(.type != "pace")) as $r
        | ($s.global[$r.key] // null) as $ge
        | (if $p != "" and project_ok($r) then ($s.projects[$p][$r.key] // null) else null end) as $pe
        | resolve($r; $s; $p; $now) as $res
        | $r + {
            value: $res.value, source: $res.source,
            global_value: (if valid($r; entry_value($ge; $now)) then entry_value($ge; $now) else null end),
            project_value: (if valid($r; entry_value($pe; $now)) then entry_value($pe; $now) else null end),
            snooze: (snooze_of($pe; "project"; $now) // snooze_of($ge; "global"; $now)),
            # What is stored, before any rule has its say, and the projects whose own value is another one.
            stored: $res.value,
            differs: [$s.projects | to_entries[] | select(project_ok($r)) | {project: .key, value: entry_value(.value[$r.key]; $now)}
                      | select(valid($r; .value) and .value != $res.value)],
            goes_back: ((if ($pe | type) == "object" and $pe.until != null then $pe else $ge end)
              | if type == "object" and .until != null and .until > $now then {at: .until, to: .then} else null end),
            rev: rev($r; $s; $p; $now; $rules),
            project_scoped: project_ok($r)
          } ]
    }'
}

. "${BASH_SOURCE[0]%/*}/./when-on.sh" 2>/dev/null || when_on() { return 1; }
cmd_json() {
  local a=() only=""
  while [ $# -gt 0 ]; do
    if [ "$1" = --key ]; then only="${2:-}"; [ -n "$only" ] || die "--key needs a setting"; shift 2; else a+=("$1"); shift; fi
  done
  set -- ${a[@]+"${a[@]}"}
  if [ -n "$only" ]; then
    reg_entry "$only" >/dev/null || exit $?
    cmd_json "$@" | jq --arg k "$only" '.policies |= map(select(.key == $k))'
    return
  fi
  if ! when_on || [ ! -f "$ROOT/when.json" ]; then
    cmd_plain_json "$@"
    return $?
  fi
  local plain enriched
  plain=$(cmd_plain_json "$@") || return $?
  if enriched=$(POL_NOW="$NOW" python3 "${BASH_SOURCE[0]%/*}/when.py" policy-json <<<"$plain"); then
    printf '%s\n' "$enriched"
  else
    printf '%s\n' "$plain"
  fi
}

cmd_list() {
  local cwd="${2:-}"; [ "${1:-}" = "--cwd" ] || cwd=""
  cmd_json --cwd "$cwd" | jq -r '
    (if .project then "scope: \(.project)" else "scope: global" end),
    (.policies[] | [ .group, .key, (.value | tostring), .source,
      (if .snooze and (.snooze.expired | not) then "→ \(.snooze.then) at \(.snooze.until | strflocaltime("%a %H:%M"))" else "" end) ]
      | @tsv)' | column -t -s $'\t'
}

# SessionStart injector: tells the session what the owner has set, and that
# an allowed action needs no approval request.
cmd_inject() {
  local payload cwd
  payload=$(cat 2>/dev/null || echo '{}')
  cwd=$(printf '%s' "$payload" | jq -r '.cwd // empty' 2>/dev/null)
  registry_ok || exit 0
  local j; j=$(cmd_json --cwd "$cwd" 2>/dev/null) || exit 0
  # once Pace has a schedule, the hour and percent keys it grew out of say nothing true
  local changed codex old=false
  store_json | jq -e '.global["ops.weekpace_schedule"] != null' >/dev/null && old=true
  changed=$(jq -r --argjson old "$old" '[.policies[] | select(.value != .default or .when_reason) | select(($old and (.key | startswith("ops.weekpace"))) | not)
    | "\(.key)=\(.value)\(if .source == "project" then " (this project)" else "" end)\(if .when_reason then " (" + .when_reason + ")" else "" end)"] | join(", ")' <<<"$j")
  codex=$(jq -r '.policies[] | select(.key == "model.codex") | .value' <<<"$j")
  # On the defaults there is nothing to tell the session: the hooks enforce the
  # policy either way, and `pol.sh get` answers if it is ever asked.
  [ -z "$changed" ] && [ "$codex" != "encourage" ] && exit 0
  local msg="[policy] Hooks enforce the owner's menu-bar policy. Allowed: just do it, no approval request. Blocked: say it is off, never ask to approve. Read: bash ~/.claude/scripts/pol/pol.sh get <key> --cwd <dir>."
  [ -n "$changed" ] && msg="$msg Non-default: $changed."
  [ "$codex" = "encourage" ] && msg="$msg Codex is encouraged: prefer a Codex seat for implementation and review work it fits."
  jq -cn --arg c "$msg" '{additionalContext: $c}'
}

sub="${1:-}"; shift || true
case "$sub" in
  pace-batch|pace-replay)
    python3 "$(dirname "$0")/../usage/weekpace.py" "${sub#pace-}";;
  pace-apply)
    refuse_agent_writes
    jq -e 'any(.[]; .key=="ops.weekpace_schedule" and .type=="pace")' "$REG" >/dev/null || die "Pace registry missing"
    mutate pace;;
  get)
    if [ "${1:-}" = ops.weekpace_schedule ]; then
      POL_ROOT="$ROOT" python3 "$(dirname "$0")/../usage/weekpace.py" load "${2:-UTC}"
    else cmd_get "$@"; fi;;
  set) cmd_set "$@";;
  request) cmd_request "$@";;
  snooze) cmd_snooze "$@";;
  set-for) cmd_set_for "$@";;
  unsnooze) cmd_unsnooze "$@";;
  clear) cmd_clear "$@";;
  json) cmd_json "$@";;
  list) cmd_list "$@";;
  inject) cmd_inject;;
  root) project_root "${1:-$PWD}";;
  ""|-h|--help|help) sed -n '2,35p' "$0" | sed 's/^# \{0,1\}//';;
  *) die "unknown command: $sub (try pol.sh help)" 64;;
esac
