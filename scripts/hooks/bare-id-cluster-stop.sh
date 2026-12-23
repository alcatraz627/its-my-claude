#!/usr/bin/env bash
# bare-id-cluster-stop.sh: Stop hook: when a reply lists ids with no words saying
# what they are, print their names under it on the owner's screen.
#
# THE FAILURE. Asked "show me what is pending on me", an agent replies with
# "#59 #91 #39 #153 #130 #89" and four hundred words of bold-headed prose. Every
# fact correct, and unusable: an id is a lookup key, and the person reading has
# to open a file to learn what any of them is. It recurs across sessions (the
# slug is dense-briefing-instead-of-a-direct-answer, and later
# bare-identifier-where-the-name-belongs), and the advisory version of this hook
# fired many times without changing the count. A block did not help either: 61 of
# 69 replies it sent back in a month were only reworded, so the owner read them
# twice (owner ruling, 23 December 2026: note it, and make an id easy to look up).
#
# WHAT IT LOOKS UP. #N in the session's own task list, and a commit hash in the
# project's repo. "PR #12" and "issue #12" are not tasks and are left alone. An id
# it cannot name is left out, and with no name at all it says nothing.
#
# WHAT COUNTS AS AN ID. #123, a ticket key such as VER-123, a D-code such as D12,
# and a commit hash (7 to 40 hex characters holding at least one digit and one
# letter, so plain words and plain numbers are not hashes). Backticks do not hide
# them: a hash is almost always written in backticks. Three or more of them
# joined only by spaces, commas, slashes, "·", "and" or "or" are a cluster; an id
# followed by its subject is what the gloss rule asks for and is never one.
#
# WHAT STAYS EXEMPT. A fenced code block. A rendered /tasks table is a ruled
# shape whose "done (98): #1 #2 #3 …" line is a deliberate collapse inside a
# block the reader can see is a table. The defect is a cluster loose in prose.
#
# ONCE. The identical message is never noted twice (hook_loop_check).
#
# Mute: touch ~/.claude/.no-bare-id-gate (machine-wide until removed).

# Advice for a person reading the reply: see hook_should_run.
. "$HOME/.claude/scripts/hooks/hook-common.sh" 2>/dev/null && { hook_should_run owner-turn || exit 0; }

set -uo pipefail
[ -f "$HOME/.claude/.no-bare-id-gate" ] && exit 0

input=$(cat 2>/dev/null) || exit 0
command -v jq >/dev/null 2>&1 || exit 0
command -v python3 >/dev/null 2>&1 || exit 0

HOOK_COMMON="$HOME/.claude/scripts/hooks/hook-common.sh"
[ -r "$HOOK_COMMON" ] || exit 0
. "$HOOK_COMMON"

sid=$(printf '%s' "$input" | jq -r '.session_id // empty' 2>/dev/null)
tp=$(printf '%s' "$input" | jq -r '.transcript_path // empty' 2>/dev/null)
[ -n "$sid" ] || exit 0
sid8=$(hook_sid8 "$sid")

# The reply that just ended the turn, from the Stop input (the transcript lags one
# message at Stop time, see hook_last_assistant_text).
text=$(hook_last_assistant_text "$input" "$tp")
[ -n "$text" ] || exit 0

# JSON {"prose": <final message, fences removed>, "hits": [<cluster>, ...]}.
# Backticks cannot appear literally in the python: it lives inside a $(...)
# command substitution, where bash still treats a backtick as an open-quote even
# through a quoted heredoc. Spell them chr(96); `bash -n` is the check that
# catches a slip.
result=$(BAREID_TEXT="$text" python3 - <<'PY' 2>/dev/null
import json, os, re
last = os.environ.get("BAREID_TEXT", "")

bt = chr(96)
prose = re.sub(bt * 3 + ".*?" + bt * 3, " ", last, flags=re.S)
# Unwrap inline code instead of dropping it: a commit hash lives there.
prose = re.sub(bt + "([^" + bt + "]*)" + bt, r"\1", prose)
flat = prose.replace("**", "")

NOT_TICKETS = {"UTF", "SHA", "MD", "ISO", "RFC", "TLS", "AES", "HTTP", "ASCII", "RSA"}
TOKEN = (r"(?:#\d{1,5}\b"
         r"|\b[A-Z]{2,6}-\d{1,5}\b"
         r"|\bD\d{1,2}\b"
         r"|\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}\b)")
SEP = r"(?:\s*[,/·]\s*(?:(?:and|or)\s+)?|\s+(?:and|or)\s+|\s+)"
CLUSTER = re.compile(TOKEN + "(?:" + SEP + TOKEN + "){2,}")

hits = []
for m in CLUSTER.finditer(flat):
    toks = re.findall(TOKEN, m.group(0))
    real = [t for t in toks if t.split("-")[0] not in NOT_TICKETS]
    if len(real) >= 3:
        hits.append(m.group(0).strip())
print(json.dumps({"prose": prose, "hits": hits[:3]}))
PY
)
[ -n "$result" ] || exit 0
prose=$(printf '%s' "$result" | jq -r '.prose' 2>/dev/null)
hit=$(printf '%s' "$result" | jq -r '.hits[]?' 2>/dev/null)
[ -n "${prose//[[:space:]]/}" ] || exit 0

MARK="/tmp/claude-bareid-${sid8}"
if [ -z "$hit" ]; then
  if [ -f "$MARK" ]; then
    bash "$HOME/.claude/scripts/hooks/warn-log.sh" --hook bare-id-cluster \
      --heed-of "bare-id:$sid8" --heeded true >/dev/null 2>&1 || true
    rm -f "$MARK" 2>/dev/null || true
  fi
  exit 0
fi

if ! hook_loop_check "$MARK" "$prose"; then
  bash "$HOME/.claude/scripts/hooks/warn-log.sh" --hook bare-id-cluster \
    --heed-of "bare-id:$sid8" --heeded false >/dev/null 2>&1 || true
  exit 0
fi

cwd=$(printf '%s' "$input" | jq -r '.cwd // empty' 2>/dev/null)
store="${BAREID_STORE:-$(CLAUDE_CODE_SESSION_ID="$sid" "$HOME/.claude/scripts/task-table/resolve-store.sh" 2>/dev/null)}"
names=$(BAREID_PROSE="$prose" BAREID_HITS="$hit" python3 - "$store" "$cwd" <<'PY' 2>/dev/null
import json, os, re, subprocess, sys
store, cwd = sys.argv[1:3]
prose, hits = os.environ["BAREID_PROSE"], os.environ["BAREID_HITS"]

def task(n):
    if not store or re.search(r"(?i)\b(?:prs?|pull requests?|issues?)\s+[^.\n]{0,40}#" + n + r"\b", prose):
        return None
    try:
        row = json.load(open(os.path.join(store, n + ".json")))
    except (OSError, ValueError):
        return None
    return row.get("subject") and "%s (%s)" % (row["subject"], str(row.get("status", "")).replace("_", " "))

def commit(h):
    r = subprocess.run(["git", "-C", cwd or ".", "log", "-1", "--format=%s", h], capture_output=True, text=True, timeout=3)
    return r.stdout.strip() if r.returncode == 0 else None

for token in dict.fromkeys(re.findall(r"#\d{1,5}\b|\b[0-9a-f]{7,40}\b", hits)):
    name = task(token[1:]) if token[0] == "#" else commit(token)
    if name:
        print("  %s  %s" % (token, name if len(name) <= 90 else name[:89].rstrip() + "…"))
PY
)
bash "$HOME/.claude/scripts/hooks/warn-log.sh" --hook bare-id-cluster --action warn \
  --heeded unknown >/dev/null 2>&1 || true
[ -n "$names" ] && jq -cn --arg m "$names" '{systemMessage: ("What those ids are:\n" + $m)}'
exit 0
