#!/usr/bin/env bash
# tell-all.sh: say one thing to every live session from any one of them.
#
# The message is an inform: nothing is owed, and no idle session is woken for
# it (that session reads it on its next turn). Services, Codex runs, offline
# sessions and the sending session are left out.
set -uo pipefail

usage() {
  cat <<'EOF'
usage: tell-all.sh [--dry-run] [--project DIR] "text"
       tell-all.sh [--dry-run] [--project DIR] --owner

  --dry-run      list who would get it, send nothing
  --owner        send the owner's latest typed turn, with their words attached
  --project DIR  only sessions working in DIR or below it
  -h, --help     this text

Exit: 0 done, 1 a send or the broker failed, 2 typed wrong.
EOF
}
wrong() { echo "tell-all.sh: $1. See: tell-all.sh --help" >&2; exit 2; }

dry=0; owner=0; project=""; text=""; have_text=0
while [ $# -gt 0 ]; do
  case "$1" in
    -h|--help|help) usage; exit 0 ;;
    --dry-run) dry=1 ;;
    --owner) owner=1 ;;
    --project) [ $# -ge 2 ] || wrong "--project needs a folder"; project="$2"; shift ;;
    --) shift; [ $# -eq 1 ] && [ "$have_text" = 0 ] || wrong "give the text as one quoted argument"; text="$1"; have_text=1 ;;
    -*) wrong "unknown flag $1" ;;
    *) [ "$have_text" = 0 ] || wrong "give the text as one quoted argument"; text="$1"; have_text=1 ;;
  esac
  shift
done

if [ "$owner" = 1 ]; then
  [ "$have_text" = 0 ] || wrong "--owner sends the owner's words, so it takes no text"
  text="The owner asked that every session hear this. Their words are attached."
elif [ "$dry" = 0 ] || [ "$have_text" = 1 ]; then
  [ -n "${text//[[:space:]]/}" ] || wrong "nothing to say"
fi
if [ -n "$project" ]; then
  project=$(cd "$project" 2>/dev/null && pwd -P) || wrong "no such folder for --project"
fi

peers=$(claude-ipc peers --by-session) || { echo "tell-all.sh: could not list sessions; try: claude-ipc daemon status" >&2; exit 1; }
me="${CODEX_THREAD_ID:-${CLAUDE_CODE_SESSION_ID:-}}"

# One line per session: name, status, folder. The name is the shortest alias a
# person would type, not a bare session id or a name with the id stuck on.
list=$(printf '%s' "$peers" | jq -r --arg me "$me" --arg dir "$project" '
  .peers[]
  | select(type == "object")
  | (.sessionId // "") as $sid
  | [ .aliases[]? | select(type == "string" and . != "") ] as $names
  | select($sid != "" and $sid != $me and ($sid | startswith("svc:") | not))
  | select(.status == "live" or .status == "idle")
  | select(($names | length) > 0 and (any($names[]; startswith("cx-")) | not))
  | (.cwd // "") as $cwd
  | select($dir == "" or $cwd == $dir or ($cwd | startswith($dir + "/")))
  | ($names | min_by([
        (if test("^[0-9a-f]{8}-[0-9a-f-]{27}$") then 1 else 0 end),
        (if contains($sid[0:8]) then 1 else 0 end),
        length, . ])) as $name
  | [$name, .status, (if $cwd == "" then "-" else $cwd end)] | @tsv
' 2>/dev/null) || { echo "tell-all.sh: the session list was not readable JSON" >&2; exit 1; }

if [ -z "$list" ]; then
  echo "no other live session${project:+ under $project}; nothing to send"
  exit 0
fi

total=$(printf '%s\n' "$list" | wc -l | tr -d ' ')
[ "$total" = 1 ] && noun="session" || noun="sessions"
echo "$total $noun will get it:"
printf '%s\n' "$list" | while IFS=$'\t' read -r name status cwd; do
  printf '  %-24s %-5s %s\n' "$name" "$status" "$cwd"
done
[ "$dry" = 0 ] || { echo "dry run: nothing sent"; exit 0; }

body=$(mktemp) || exit 1
trap 'command rm -f "$body"' EXIT
printf '%s' "$text" > "$body"
proof=()
[ "$owner" = 0 ] || proof=(--for-owner)

sent=0; failed=0
while IFS=$'\t' read -r name _ _; do
  if claude-ipc send --to "$name" --kind inform --no-reply-expected ${proof[@]+"${proof[@]}"} --body-file "$body" </dev/null >/dev/null; then
    sent=$((sent+1))
  else
    failed=$((failed+1)); echo "  not sent to $name" >&2
    # A refused owner proof is refused for everyone, so one answer is enough.
    [ "$owner" = 0 ] || [ "$sent" -gt 0 ] || { echo "tell-all.sh: --owner was refused; nothing was sent" >&2; exit 1; }
  fi
done <<< "$list"

echo "sent to $sent of $total"
[ "$failed" = 0 ]
