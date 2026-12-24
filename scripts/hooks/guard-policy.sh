#!/usr/bin/env bash
# guard-policy.sh: holds agents to the owner's allow/block policy for actions
# taken as the owner: GitHub, Slack, Linear, deploys, and heavy local models.
#
# The owner sets each policy with one click in the menu bar panel (pol.sh
# underneath). This hook maps a tool call to its policy key and applies the
# value: allow passes silently, block refuses with a message that says the
# owner switched it off (so the agent reports it instead of asking to approve),
# warn passes with a note. The same policy covers every route to the action:
# the gh CLI and the GitHub MCP, wrangler, the Vercel and Slack connectors.
#
# Runtime contract: PreToolUse on Bash and on the mcp__github__, Slack, Linear
# and Vercel connector tools. Reads the payload on stdin. Exit 0 = allow (maybe
# with additionalContext), exit 2 = block, reason on stderr. Read-only tools and
# commands never consult the policy. Fails open: no jq, no registry or an
# unreadable store means the policy has no opinion and the call proceeds.
#
# Commits and pushes are not here: guard-user-commit.sh and guard-git-push.sh
# read git.commit, git.push and git.push_main themselves, next to the checks
# they already own. The GitHub MCP's push tools are here because no git
# command runs for them.
#
# Bash commands are read through shellparse.py, so "wrangler deploy" inside a
# quoted string or a heredoc is a mention, not a deploy. Only when the parser
# cannot read a command does the raw string decide, and then a mention can
# still over-match.
#
# A second job rides in the same pass (conventions/soft-rails.md; atone
# merge-ask-deploys-production-against-standing-hold and recommended-against-a-carried-owner-ruling):
# when the session loaded a ruling (the checkpoint's "Standing constraints" or "Standing
# authorizations" line, read from the transcript) and this call goes against it, the call is
# held once with the ruling quoted. Rail ruling-hold, a soft rail: the agent may step past one
# call with  guard-policy.sh --skip "<the call>" --reason "<the owner's words that lifted it>".
#   merge   gh pr merge or the merge tool, against a hold that names merging: BLOCK. Replayed over
#           3,752 real sessions (90 days): armed in 60, and it would hold 6 merges in 2 of them (a
#           blanket "production should not change" hold, and an "--admin" hold). A hold that names
#           other PRs, other flags or carries a "but" never blocks.
#   deploy  a deploy command against a hold: NUDGE only. In the same replay, 44 deploy-shaped calls
#           fell in 9 held sessions and 27 of them named staging, dev or preview in the command,
#           which a command line cannot always tell from production.
#   comms   a comment, Slack or Linear write that names a person a ruling says not to route through:
#           NUDGE only, because a name is matched by a loose pattern.
# Only the transcript's checkpoint lines are read: a ruling that lives in memory or CLAUDE.md
# alone is not seen here. Owner off-switch: hook-snooze.sh add ruling-hold (expiring).
if [ "${1:-}" = "--skip" ]; then
  . "${BASH_SOURCE[0]%/*}/hook-common.sh" 2>/dev/null || exit 0
  _t=$(printf '%s' "${2:-}" | tr -s '[:space:]' ' '); _r=""
  [ "${3:-}" = "--reason" ] && _r="${4:-}"
  if [ -z "$_t" ] || [ "${_t#--}" != "$_t" ]; then
    echo 'usage: guard-policy.sh --skip "<the call>" --reason "<why, six words or more>"'; exit 2
  fi
  softrail_mint ruling-hold guard-policy "$_t" "$_r"; exit $?
fi
set -uo pipefail
command -v jq >/dev/null 2>&1 || exit 0
POL="${POL_SH:-$HOME/.claude/scripts/pol/pol.sh}"
[ -f "$POL" ] || exit 0

input=$(cat 2>/dev/null) || exit 0
tool=$(printf '%s' "$input" | jq -r '.tool_name // empty' 2>/dev/null)

key=""; what=""; hold_kind=""; hold_target=""

# ── The ruling rail (see the header): is this call against a ruling the session loaded? ──
# Sets its own output and exit when it holds a call; otherwise returns.
read -r -d '' RULING_PY <<'PY'
import json, re, shlex, sys

kind, target, text = sys.argv[1], sys.argv[2], sys.argv[3]
labels = {"Standing constraints": "", "Standing authorizations": ""}


def walk(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for v in o.values():
            yield from walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from walk(v)


# The last checkpoint field a user-side event (a tool result or the owner's message) put in front of the session.
for line in sys.stdin:
    try:
        d = json.loads(line)
    except ValueError:
        continue
    if d.get("type") != "user":
        continue
    for s in walk(d):
        for lab in labels:
            # The field is the label's own line plus any indented lines under it (a bullet list).
            m = re.search(re.escape(lab) + r":\*\*([^\n]*(?:\n[ \t]+[^\n]*)*)", s)
            if m:
                labels[lab] = m.group(1)


def items(field):
    """One ruling per " · " part or per line, with a leading bullet mark dropped."""
    parts = (re.sub(r"^\s*(?:[-*\u2022]\s+)?", "", p).strip() for p in re.split(r"\n| \u00b7 ", field))
    return [p for p in parts if p]


HOLD = re.compile(
    r"(?:\bdon'?t\b|\bdo not\b|\bnever\b|\bnot yet\b|\bhold\b|\bfreeze\b|\bfrozen\b|\bwait\b|\bshould not\b)\W+(?:\w+\W+){0,4}?"
    r"(?:merg\w*|deploy\w*|ship\w*|releas\w*)"
    r"|\bprod(?:uction)?\b[^.\u00b7]{0,40}\b(?:sacred|frozen|freeze|should not change|off.?limits)\b"
    r"|\bno (?:merges?|deploys?|deployments?|releases?)\b", re.I)
PROD = re.compile(r"\bprod(?:uction)?\b[^.\u00b7]{0,40}\b(?:sacred|frozen|freeze|should not change|off.?limits)\b", re.I)
CARVE = re.compile(r"\b(?:but|except|unless|supersedes|rest is fine)\b", re.I)
BAN = re.compile(r"(?:\bnot\b|\bnever (?:ask|route|involve|tie|assign)\w*|\bdon'?t (?:ask|route|involve|tie|assign)\w*"
                 r"|\bwithout (?:asking|involving))\s+(?:to\s+)?([A-Za-z][a-z]{2,})\b")
STOP = {"the", "yet", "any", "all", "only", "just", "been", "for", "from", "with", "this", "that", "them", "they",
        "you", "your", "more", "less", "have", "has", "but", "and", "use", "using", "merge", "deploy", "push",
        "touch", "change", "enough", "sure", "tested", "verified", "run", "raise", "delete", "apply", "yet"}

# gh pr merge options that take a value, so the value is not mistaken for the PR number.
VALUE_FLAGS = {"-R", "--repo", "-b", "--body", "-F", "--body-file", "-t", "--subject", "-A", "--author-email",
               "--match-head-commit"}


def merge_target(tgt):
    """The PR numbers and the --flags a merge command names, wherever the number sits among the flags."""
    prs = set(re.findall(r"(?:\bmerge\s+(?:https?://\S+/pull/)?|/pull/|#)(\d+)", tgt))
    try:
        words = shlex.split(tgt)
    except ValueError:
        words = tgt.split()
    if "merge" in words:
        skip = False
        for w in words[words.index("merge") + 1:]:
            if skip:
                skip = False
            elif w.startswith("-"):
                skip = w in VALUE_FLAGS
            elif w.isdigit():
                prs.add(w)
    return prs, set(re.findall(r"--[a-z][a-z-]*", tgt))


def merge_level(h, prs, flags):
    if not HOLD.search(h) or not (re.search(r"merg", h, re.I) or PROD.search(h)):
        return None
    named = set(re.findall(r"(?:#|\bPR\s*#?\s*|pull/)(\d+)", h))
    if named and prs and not (named & prs):
        return None
    hflags = set(re.findall(r"--[a-z][a-z-]*", h))
    if hflags and not (hflags & flags):
        return None
    return "nudge" if CARVE.search(h) else "block"


out = {"mode": "", "ruling": "", "target": target}
cons, auths = items(labels["Standing constraints"]), items(labels["Standing authorizations"])
if kind == "merge":
    # A call can hold several merges; each is judged, and the one a ruling blocks is the one reported.
    hits = []
    for tgt in [t for t in target.split("\n") if t.strip()] or [target]:
        prs, flags = merge_target(tgt)
        hits += [(merge_level(h, prs, flags), h, tgt) for h in cons]
    for want in ("block", "nudge"):
        hit = next((x for x in hits if x[0] == want), None)
        if hit:
            out = {"mode": want, "ruling": hit[1], "target": hit[2]}
            break
elif kind == "deploy":
    hit = next((h for h in cons if HOLD.search(h) and re.search(r"deploy|releas|prod|ship", h, re.I)), None)
    if hit:
        out = {"mode": "nudge", "ruling": hit}
elif kind == "comms":
    for h in cons + auths:
        for m in BAN.finditer(h):
            name = m.group(1)
            if name.lower() in STOP:
                continue
            if re.search(r"\b" + name[0].upper() + re.escape(name[1:]) + r"\b", text):
                out = {"mode": "nudge", "ruling": h, "name": name}
                break
        if out["mode"]:
            break
print(json.dumps(out))
PY
ruling_rail() {
  [ -n "$hold_kind" ] || return 0
  local tp lines verdict mode ruling text sid hh script sreason held
  . "${BASH_SOURCE[0]%/*}/hook-common.sh" 2>/dev/null || return 0
  tp=$(printf '%s' "$input" | jq -r '.transcript_path // empty' 2>/dev/null)
  [ -n "$tp" ] && [ -f "$tp" ] || return 0
  lines=$(rg -N -F -e 'Standing constraints:**' -e 'Standing authorizations:**' "$tp" 2>/dev/null | tail -n 12)
  [ -n "$lines" ] || return 0
  text=""
  [ "$hold_kind" = comms ] && text=$(printf '%s' "$input" | jq -r '[.tool_input | .. | strings] | join(" ")' 2>/dev/null)
  verdict=$(printf '%s\n' "$lines" | python3 -I -c "$RULING_PY" "$hold_kind" "$hold_target" "$text" 2>/dev/null) || return 0
  mode=$(printf '%s' "$verdict" | jq -r '.mode // ""' 2>/dev/null)
  [ -n "$mode" ] || return 0
  # With several merges in one call, the verdict names the one that was held.
  held=$(printf '%s' "$verdict" | jq -r '.target // empty' 2>/dev/null)
  [ -z "$held" ] || hold_target="$held"
  ruling=$(printf '%s' "$verdict" | jq -r '.ruling // ""' 2>/dev/null | cut -c1-240)
  sid=$(printf '%s' "$input" | jq -r '.session_id // empty' 2>/dev/null)
  if [ "$mode" = nudge ]; then
    hh=$(printf '%s' "$hold_target$ruling" | shasum 2>/dev/null | cut -c1-10)
    [ -e "/tmp/claude-ruling-nudge-${sid:0:8}-$hh" ] && return 0
    : > "/tmp/claude-ruling-nudge-${sid:0:8}-$hh" 2>/dev/null
    softrail_log ruling-hold nudge "$hold_target" "$sid"
    jq -cn --arg c "[ruling-hold, nudge] This session loaded the ruling (${ruling}), and this call (${hold_target:-$tool}) may go against it. Check it against the owner's words before you go on. If the call is outside what the ruling covers, carry on; if not, say so to the owner and leave the call undone." \
      '{hookSpecificOutput: {hookEventName: "PreToolUse", additionalContext: $c}}'
    return 0
  fi
  if sreason=$(softrail_take ruling-hold "$hold_target" "$sid" 2>/dev/null); then
    softrail_log ruling-hold skip-used "$hold_target" "$sid" "$sreason"
    bash "$HOME/.claude/scripts/hooks/warn-log.sh" --hook guard-policy --action soft --heeded unknown --detail "ruling-hold skipped" >/dev/null 2>&1 || true
    return 0
  fi
  if softrail_snoozed ruling-hold; then softrail_log ruling-hold snoozed "$hold_target" "$sid"; return 0; fi
  softrail_log ruling-hold block "$hold_target" "$sid"
  bash "$HOME/.claude/scripts/hooks/warn-log.sh" --hook guard-policy --action block --heeded unknown --detail "ruling-hold" >/dev/null 2>&1 || true
  script="${BASH_SOURCE[0]}"
  printf '⛔ ruling-hold (soft rail): this session loaded the ruling (%s), and this call (%s) goes against it. A ruling stays in force until the owner lifts it in words, so going ahead is not the agent'"'"'s call. Leave the call undone, say so in your reply, and ask the owner for the go in one line. If the owner already lifted it this session, step past this one call: bash %s --skip '"'"'%s'"'"' --reason "<the owner'"'"'s words that lifted it, %s+ words>". The reason is logged and read in the weekly hook review.\n' \
    "$ruling" "$hold_target" "$script" "$hold_target" "$SOFTRAIL_MIN_WORDS" >&2
  exit 2
}

# ── MCP connectors: decide read versus write by the tool's verb ──────────────
verb_of() { printf '%s' "${1##*__}"; }
is_read_verb() {
  case "$1" in
    get_*|list_*|search_*|read_*|count_*|aggregate_*|query_*|extract_*|filter_*) return 0;;
  esac
  return 1
}

# ── Remote pushes: any route that moves a branch on GitHub without git ───────
# Is owner/repo the GitHub remote of a repo in protected-repos.list? Those repos
# need a per-push owner approval, which only `git push` (guard-git-push.sh) can
# collect, so every other route is refused there.
protected_remote() {
  local want list entry url
  want=$(printf '%s/%s' "$1" "$2" | tr 'A-Z' 'a-z'); want="${want%.git}"
  [ "$want" != "/" ] || return 1
  list="$HOME/.claude/protected-repos.list"
  [ -f "$list" ] || return 1
  while IFS= read -r entry; do
    entry="${entry%%#*}"; entry=$(printf '%s' "$entry" | sed -E 's/^[[:space:]]+|[[:space:]]+$//g')
    [ -n "$entry" ] || continue
    case "$entry" in "~"/*) entry="$HOME/${entry#\~/}";; esac
    while IFS= read -r url; do
      url=$(printf '%s' "$url" | tr 'A-Z' 'a-z' | sed -E 's#^.*github\.com[:/]##; s#\.git$##')
      [ "$url" = "$want" ] && return 0
    done < <(git -C "$entry" remote -v 2>/dev/null | awk '{print $2}' | sort -u)
  done < "$list"
  return 1
}

# Sets key and what for a push of branch to owner/repo, or refuses it outright
# for a protected repo. An empty branch means the default branch: treated as main.
push_kind() { # owner repo branch via
  local b; b=$(printf '%s' "$3" | tr 'A-Z' 'a-z')
  if protected_remote "$1" "$2"; then
    printf '⛔ %s/%s is a protected repo: every push needs the owner'"'"'s fresh approval, which only `git push` from the local checkout can collect. This route (%s) has no approval step, so it is refused. Push with git instead.\n' "$1" "$2" "$4" >&2
    exit 2
  fi
  case "$b" in
    main|master|"") key="git.push_main"; what="a change to ${b:-the default branch} of $1/$2 through $4";;
    *) key="git.push"; what="a push to $b of $1/$2 through $4";;
  esac
}

case "$tool" in
  mcp__github__*)
    v=$(verb_of "$tool")
    if is_read_verb "$v"; then exit 0; fi
    case "$v" in
      add_issue_comment|create_pull_request_review) key="github.comment"; what="a GitHub comment";;
      merge_pull_request)
        key="github.write"; what="a GitHub write ($v)"; hold_kind=merge
        hold_target="mcp__github__merge_pull_request $(printf '%s' "$input" | jq -r '"\(.tool_input.owner)/\(.tool_input.repo)#\(.tool_input.pull_number)"' 2>/dev/null)";;
      push_files|create_or_update_file|delete_file|create_branch|update_pull_request_branch)
        o=$(printf '%s' "$input" | jq -r '.tool_input.owner // empty' 2>/dev/null)
        r=$(printf '%s' "$input" | jq -r '.tool_input.repo // empty' 2>/dev/null)
        b=$(printf '%s' "$input" | jq -r '.tool_input.branch // empty' 2>/dev/null)
        push_kind "$o" "$r" "$b" "the GitHub MCP";;
      *) key="github.write"; what="a GitHub write ($v)";;
    esac;;
  mcp__claude_ai_Slack__*|mcp__slack__*)
    # Slack tools carry a product prefix (slack_read_channel), so the verb follows it.
    v=$(verb_of "$tool"); v="${v#slack_}"
    is_read_verb "$v" && exit 0
    case "$v" in *_draft) exit 0;; esac
    key="slack.post"; what="a Slack action as you ($v)";;
  mcp__claude_ai_Linear__*|mcp__linear__*)
    v=$(verb_of "$tool")
    is_read_verb "$v" && exit 0
    key="linear.write"; what="a Linear write as you ($v)";;
  mcp__claude_ai_Vercel__*|mcp__vercel__*)
    v=$(verb_of "$tool")
    is_read_verb "$v" && exit 0
    case "$v" in status|web_fetch_vercel_url|artifact_query|search_vercel_documentation) exit 0;; esac
    key="deploy.vercel"; what="a Vercel change ($v)";;
  mcp__file-tools__http_request)
    # The sanctioned route for REST calls (credentialed curl writes are blocked
    # by block-curl-post-auth.sh), so a write to a service API meets the same
    # policy as its CLI and MCP.
    method=$(printf '%s' "$input" | jq -r '(.tool_input.method // "GET") | ascii_upcase' 2>/dev/null)
    case "$method" in GET|HEAD|OPTIONS) exit 0;; esac
    url=$(printf '%s' "$input" | jq -r '.tool_input.url // empty | ascii_downcase' 2>/dev/null)
    case "$url" in
      *api.github.com/*/comments*|*api.github.com/*/reviews*) key="github.comment"; what="a GitHub comment through the REST API";;
      *api.github.com/repos/*/*/git/refs*|*api.github.com/repos/*/*/contents/*)
        # Branch moves: a ref write names its branch in the path (or, for a new
        # ref, in the body); a contents write names it in the body or means the
        # default branch.
        rest="${url#*api.github.com/repos/}"; o="${rest%%/*}"; rest="${rest#*/}"; r="${rest%%/*}"
        body=$(printf '%s' "$input" | jq -c '.tool_input.body // {} | if type == "string" then (try fromjson catch {}) else . end' 2>/dev/null)
        case "$url" in
          */git/refs/heads/*) b="${url#*/git/refs/heads/}"; b="${b%%\?*}";;
          */git/refs*) b=$(printf '%s' "$body" | jq -r '.ref // empty' 2>/dev/null); b="${b#refs/heads/}";;
          *) b=$(printf '%s' "$body" | jq -r '.branch // empty' 2>/dev/null);;
        esac
        push_kind "$o" "$r" "$b" "the REST API";;
      *api.github.com/*) key="github.write"; what="a GitHub write through the REST API";;
      *slack.com/api/*) key="slack.post"; what="a Slack action as you through the API";;
      *api.linear.app/*)
        # GraphQL sends reads as POST too; only a mutation writes.
        printf '%s' "$input" | jq -r '.tool_input.body // "" | tostring' 2>/dev/null | grep -q 'mutation' || exit 0
        key="linear.write"; what="a Linear write through the API";;
      *api.vercel.com/*) key="deploy.vercel"; what="a Vercel change through the API";;
      *api.cloudflare.com/*) key="deploy.cloudflare"; what="a Cloudflare change through the API";;
      *) exit 0;;
    esac;;
  Bash)
    cmd=$(printf '%s' "$input" | jq -r '.tool_input.command // empty' 2>/dev/null)
    [ -n "$cmd" ] || exit 0
    # Most Bash calls name none of these tools; one in-process match on the
    # tool name as a whole word lets them leave before any grep runs.
    [[ "$cmd" =~ (^|[^[:alnum:]_-])(gh|wrangler|vercel|gcloud|imagine|mflux-generate[a-z-]*|see|lm)([^[:alnum:]_-]|$) ]] || exit 0
    # Start of a command word. "/" is included so /opt/homebrew/bin/gh and
    # ./node_modules/.bin/wrangler are the same command as gh and wrangler.
    S='(^|[;&|(`[:space:]/])'
    # Match the commands the shell would run, one per line with the tool name
    # first (npx and pnpm dlx unwrapped), so a tool named inside quotes or a
    # heredoc is data and `rg "vercel|gh"` stays quiet. When the parser cannot
    # read the command, the raw string is matched as before, so a broken parse
    # never opens this gate.
    if norm=$(printf '%s' "$cmd" | python3 "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/shellparse.py" lines 2>/dev/null); then
      cmd="$norm"; S='^'
      [ -n "$cmd" ] || exit 0
    fi
    GH="${S}gh[[:space:]]+"
    # gh api: the method is explicit (-X/--method) or implied. With no -X, any
    # field or input flag makes it a POST, exactly as gh itself decides.
    api_write=0; api_ep=""
    if printf '%s' "$cmd" | grep -qE "${GH}api([[:space:]]|$)"; then
      api_args=$(printf '%s' "$cmd" | grep -E "${GH}api([[:space:]]|$)" | head -1 | sed -E 's/.*(^|[;&|(`[:space:]\/])gh[[:space:]]+api([[:space:]]|$)//')
      m=$(printf '%s' "$api_args" | grep -oE '(-X|--method)[[:space:]=]*[A-Za-z]+' | head -1 | grep -oE '[A-Za-z]+$' | tr 'a-z' 'A-Z')
      case "$m" in
        POST|PATCH|PUT|DELETE) api_write=1;;
        "") printf '%s' "$api_args" | grep -qE '(^|[[:space:]])(-f|-F|--field|--raw-field|--input)([[:space:]=]|$)' && api_write=1;;
      esac
      api_ep=$(printf '%s' "$api_args" | tr ' ' '\n' | grep -vE '^-|^$|=' | head -1 | tr -d "\"'" | sed -E 's#^/+##')
      # GraphQL sends reads as POST; only a mutation writes.
      if [ "$api_write" = 1 ] && [ "$api_ep" = "graphql" ] && ! printf '%s' "$cmd" | grep -q 'mutation'; then api_write=0; fi
    fi
    if printf '%s' "$cmd" | grep -qE "${GH}(pr|issue)[[:space:]]+comment|${GH}pr[[:space:]]+review"; then
      key="github.comment"; what="a GitHub comment"
    elif [ "$api_write" = 1 ] && printf '%s' "$api_ep" | grep -qE '(comments|reviews)'; then
      key="github.comment"; what="a GitHub comment"
    elif [ "$api_write" = 1 ] && printf '%s' "$api_ep" | grep -qE '^repos/[^/]+/[^/]+/(git/refs|contents/)'; then
      o=$(printf '%s' "$api_ep" | cut -d/ -f2); r=$(printf '%s' "$api_ep" | cut -d/ -f3)
      case "$api_ep" in
        */git/refs/heads/*) b="${api_ep#*/git/refs/heads/}";;
        */git/refs*) b=$(printf '%s' "$api_args" | grep -oE 'ref=[^[:space:]]+' | head -1 | sed -E 's/^ref=//; s#^refs/heads/##' | tr -d "\"'");;
        *) b=$(printf '%s' "$api_args" | grep -oE 'branch=[^[:space:]]+' | head -1 | sed -E 's/^branch=//' | tr -d "\"'");;
      esac
      push_kind "$o" "$r" "$b" "gh api"
    elif printf '%s' "$cmd" | grep -qE "${GH}(pr|issue)[[:space:]]+(create|edit|close|reopen|merge|ready|lock|unlock|delete|transfer|pin|unpin|develop)|${GH}repo[[:space:]]+(create|delete|edit|fork|rename|archive|unarchive)|${GH}release[[:space:]]+(create|delete|edit|upload)|${GH}label[[:space:]]+(create|edit|delete)"; then
      key="github.write"; what="a GitHub write"
    elif [ "$api_write" = 1 ]; then
      key="github.write"; what="a GitHub API write"
    elif printf '%s' "$cmd" | grep -qE "${S}wrangler[[:space:]]+(deploy|publish|rollback|delete|versions[[:space:]]+deploy|pages[[:space:]]+deploy|secret[[:space:]]+(put|delete|bulk)|kv[[:space:]:]+(key[[:space:]]+)?(put|delete)|kv[[:space:]]+bulk[[:space:]]+(put|delete)|kv:bulk[[:space:]]+(put|delete)|r2[[:space:]]+object[[:space:]]+(put|delete)|r2[[:space:]]+bucket[[:space:]]+(create|delete)|d1[[:space:]]+(execute|migrations[[:space:]]+apply|delete))"; then
      key="deploy.cloudflare"; what="a Cloudflare change through wrangler"
    elif printf '%s' "$cmd" | grep -qE "${S}vercel[[:space:]]+(deploy|--prod|promote|rollback|redeploy|remove|rm|alias[[:space:]]+(set|rm)|env[[:space:]]+(add|rm|update)|domains[[:space:]]+(add|rm|remove))|${S}vercel[[:space:]]*($|[;&|])"; then
      key="deploy.vercel"; what="a Vercel deploy or change"
    elif printf '%s' "$cmd" | grep -qE "${S}(imagine|mflux-generate[a-z-]*)([[:space:]]|$)|${S}lm[[:space:]]+(imagine|see)([[:space:]]|$)|${S}see[[:space:]]+[^|;&]*\.(png|jpe?g|webp|gif)|${S}lm[[:space:]]+q[[:space:]]+[^|;&]*(--big|-m[[:space:]]+big)"; then
      key="model.heavy_local"; what="a heavy local model"
    elif printf '%s' "$cmd" | grep -qE "${S}gcloud[[:space:]]+(run[[:space:]]+(deploy|services[[:space:]]+update)|builds[[:space:]]+submit)"; then
      # No policy key: only the ruling rail looks at a gcloud deploy.
      hold_kind=deploy
    else
      exit 0
    fi
    printf '%s' "$cmd" | grep -qE "${GH}pr[[:space:]]+merge" && hold_kind=merge
    case "$key" in deploy.vercel|deploy.cloudflare) hold_kind=deploy;; esac
    # The call the ruling is judged against is the merge or deploy itself, never an earlier gh read in the same line.
    # Every merge is kept (one per line); the rail judges each.
    case "$hold_kind" in
      "") ;;
      merge) hold_target=$(printf '%s\n' "$cmd" | grep -E "${GH}pr[[:space:]]+merge" | sed -E 's/[[:space:]]+/ /g; s/^ +| +$//g');;
      *)
        hold_target=$(printf '%s\n' "$cmd" | grep -E -m1 "${S}(wrangler[[:space:]]+(deploy|publish|rollback|versions|pages)|vercel|gcloud[[:space:]]+(run|builds))" | sed -E 's/[[:space:]]+/ /g; s/^ +| +$//g')
        [ -n "$hold_target" ] || hold_target=$(printf '%s\n' "$cmd" | grep -E -m1 "(gh|wrangler|vercel|gcloud)[[:space:]]" | sed -E 's/[[:space:]]+/ /g; s/^ +| +$//g');;
    esac;;
  *) exit 0;;
esac

case "$key" in
  github.comment|slack.post|linear.write)
    [ -n "$hold_kind" ] || hold_kind=comms
    [ -n "$hold_target" ] || hold_target=$(printf '%s' "${cmd:-$tool}" | head -n 1 | tr -s '[:space:]' ' ' | cut -c1-120);;
esac
[ -n "$key" ] || { ruling_rail; exit 0; }
cwd=$(printf '%s' "$input" | jq -r '.cwd // empty' 2>/dev/null)
. "${BASH_SOURCE[0]%/*}/../pol/when-on.sh" 2>/dev/null || when_on() { return 1; }
why=""
if when_on; then
  decision=$(bash "$POL" get "$key" --cwd "$cwd" --decision 2>/dev/null) || exit 0
  IFS=$'\t' read -r val why <<<"$decision"
  why="${why:+ $why.}"
else
  val=$(bash "$POL" get "$key" --cwd "$cwd" 2>/dev/null) || exit 0
fi

case "$key:$val" in
  git.push_main:ask)
    # The one-time approval flow lives in guard-git-push.sh for git pushes; an
    # MCP push has no nonce channel, so ask means the owner does it this once.
    printf '⛔ %s needs the owner'"'"'s fresh approval (policy git.push_main = ask), and the GitHub MCP has no approval channel.%s Push with git instead, where guard-git-push.sh runs the one-time approval, or ask the owner to set git.push_main to allow in the menu bar policy panel.\n' "$what" "$why" >&2
    exit 2;;
  *:ask)
    # One owner OK per call, through the same typed-line channel the push gate
    # uses: this blocks with a token, the owner types "approve <key> <token>",
    # policy-ask-prompt.sh writes a single-use approval, and the retried call
    # consumes it here. Per session, per key and per call: approval-hold.py ties
    # each token to the very command or tool input it was printed for.
    sid_raw=$(printf '%s' "$input" | jq -r '.session_id // empty' 2>/dev/null)
    sid=$(printf '%s' "$sid_raw" | tr -c 'A-Za-z0-9._-' '_'); [ -n "$sid" ] || sid="nosession"
    ask_dir="$HOME/.claude/.policy-ask"
    mkdir -p "$ask_dir" 2>/dev/null
    base="$ask_dir/${sid}--${key}"
    holds="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/approval-hold.py"
    if [ "$tool" = Bash ]; then
      call=$(printf '%s' "$input" | jq -r '.tool_input.command // empty' 2>/dev/null | tr -s '[:space:]' ' ')
    else
      call="$tool $(printf '%s' "$input" | jq -cS '.tool_input // {}' 2>/dev/null)"
    fi
    call_id=$(printf '%s\n%s\n%s' "$key" "$cwd" "$call" | shasum -a 256 | cut -c1-32)
    if [ -f "$base.approved" ] && python3 "$holds" use "$base.nonce" "$base.approved" "$call_id" 2>/dev/null; then
      bash "$HOME/.claude/scripts/hooks/warn-log.sh" --hook guard-policy --action ask-approved-used --heeded yes --detail "$key" >/dev/null 2>&1 || true
      exit 0
    fi
    nonce=$(python3 "$holds" ask "$base.nonce" "$call_id" \
      "$(jq -cn --arg k "$key" --arg w "$what" --arg c "$(printf '%s' "$call" | cut -c1-300)" '{key:$k, what:$w, call:$c}')" "$base.approved" 2>/dev/null)
    [ -n "$nonce" ] || nonce=$(od -An -N4 -tx1 /dev/urandom 2>/dev/null | tr -d ' \n')
    printf '⛔ %s needs the owner'"'"'s OK first (policy %s = ask).%s Print this line to the owner, bare on its own line, then keep working on other things; do not call AskUserQuestion for it:\n     approve %s %s\nWhen a [policy-ask] line says it is approved, run the same call again; do not retry before that. Until then, hold the owner to it in your own words whenever you report to them. One approval covers this one call, unchanged: another one, or the same with other words, needs its own. The owner can also type: deny %s\n' "$what" "$key" "$why" "$key" "$nonce" "$key" >&2
    bash "$HOME/.claude/scripts/hooks/warn-log.sh" --hook guard-policy --action ask-blocked --heeded unknown --detail "$key" >/dev/null 2>&1 || true
    exit 2;;
  model.heavy_local:warn)
    msg="[policy · model.heavy_local = warn] RAM will be tight while $what runs, and other work on the machine may slow down.${why} Run it anyway when the output quality justifies it: do not swap in a smaller model, split it into weaker calls, or skip a check to save memory. One strong model call beats a dozen weak ones."
    jq -cn --arg c "$msg" '{hookSpecificOutput: {hookEventName: "PreToolUse", additionalContext: $c}}'
    exit 0;;
  *:block)
    printf '⛔ The owner has switched off %s (policy %s = block).%s Do not ask the owner to approve it: tell them it is off, and that they can turn it on in the menu bar policy panel if they want it. Carry on with the rest of the work.\n' "$what" "$key" "$why" >&2
    bash "$HOME/.claude/scripts/hooks/warn-log.sh" --hook guard-policy --action block --heeded unknown --detail "$key" >/dev/null 2>&1 || true
    exit 2;;
esac
ruling_rail
exit 0
