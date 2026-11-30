#!/usr/bin/env bash
# guard-structural-claim.sh: Stop hook: holds a reply that says how a part of the system
# works when the turn never opened the thing it names.
#
# A structural claim is a sentence like "X is the source of truth", "`foo_cache` owns the
# session", "`writer.py` writes the manifest", "the hot path is ...". The gate does not
# judge whether the claim is true. It checks the turn's tool log: did a Read, Grep, Glob,
# Edit, Bash or similar call touch the file or symbol the claim names? If yes the reply
# passes. If the claim names a file or symbol and nothing in the turn touched it, the turn
# is held once (decision:block) with a message that quotes the claim and says what to open.
#
# Why evidence and not words (proposal prop-20261101-214548-a4): the first version cleared
# a reply on words in the reply itself: "verified", "I ran", any backtick path, any
# file:line. A reply could clear the gate by saying it had grounded the claim, and
# the mistake it guards kept growing while the gate fired. It also fired on text that had
# no checkable subject ("how 'a subsystem' works") and on quoted material (grader verdicts
# quoting a tool log), which taught the agent to ignore it. Now:
#   - a claim with no nameable file or symbol is not held (nothing to open);
#   - quoted material (fences, blockquotes, "double quotes") is not the agent's own claim;
#   - the only thing that clears a named claim is a tool call this turn that touched it.
#     A cited file:line counts only if that file was touched this turn.
#   - [UNVERIFIED] / [UNCONFIRMED] tags, person/team ownership, and talk about the gate
#     itself still pass: grounding is impossible or the text is not a claim about code.
#
# Shapes (STRUCTCLAIM_SHAPES, comma list; default authority,deploy,named):
#   authority  "is the source of truth / authority / hot path", "owns|mints the ..."
#   named      a named subject right before writes|owns|refreshes|mints|populates|persists
#   deploy     "can't go live / must wait because the deploy, CI or pipeline works this way";
#              grounded only by a read of deploy or CI material (DEPLOYREAD_RX)
#   callchain, extmech, manifest: off by default (see git history for the replay numbers)
#
# Response, loop-safe on the claim sentence (a repeat of the same sentence is never blocked
# again):
#   blind claim about named code or deploy  -> decision:block, once
#   authoring frame (ownership table, "should own") with no code touched at all
#                                           -> systemMessage nudge, never a block
# Telemetry: warn-log.sh with this hook's own session id (CLAUDE_SESSION_ID) so ledger rows
# carry the right sid; hook_heed_note settles the heed on the next Stop for the same subject.
# Mute: touch ~/.claude/.no-structural-claim-gate

# Advice for a person reading the reply: see hook_should_run.
. "$HOME/.claude/scripts/hooks/hook-common.sh" 2>/dev/null && { hook_should_run owner-turn || exit 0; }

set -uo pipefail
[ -f "$HOME/.claude/.no-structural-claim-gate" ] && exit 0

input=$(cat 2>/dev/null) || exit 0
command -v jq >/dev/null 2>&1 || exit 0
HOOK_COMMON="$HOME/.claude/scripts/hooks/hook-common.sh"
[ -r "$HOOK_COMMON" ] || exit 0
. "$HOOK_COMMON"

sid=$(printf '%s' "$input" | jq -r '.session_id // empty' 2>/dev/null)
tp=$(printf '%s' "$input" | jq -r '.transcript_path // empty' 2>/dev/null)
[ -n "$sid" ] && [ -n "$tp" ] && [ -f "$tp" ] || exit 0
sid8=$(hook_sid8 "$sid")
cwd=$(printf '%s' "$input" | jq -r '.cwd // empty' 2>/dev/null)
[ -z "$cwd" ] && cwd="$PWD"
# warn-log.sh reads the session id from this variable. Without it every row said "nosid".
export CLAUDE_SESSION_ID="$sid"

WARN="$HOME/.claude/scripts/hooks/warn-log.sh"
HOOK_ID="structural-claim"

SHAPES_ENABLED="${STRUCTCLAIM_SHAPES:-authority,deploy,named}"
is_enabled() { case ",$SHAPES_ENABLED," in *",$1,"*) return 0 ;; *) return 1 ;; esac; }

# ── Turn boundary: slice the tail at the LAST REAL USER MESSAGE so the evidence check
# sees only THIS turn's tool calls.
window=$(tail -n 800 "$tp" 2>/dev/null) || exit 0
[ -n "$window" ] || exit 0
boundary=$(printf '%s\n' "$window" | jq -rc '
  select(.type=="user"
    and ( (.message.content|type=="string" and (.|length>0))
       or (.message.content|type=="array" and (any(.[]?; .type=="text"))) ))
  | input_line_number' 2>/dev/null | tail -n 1)
if [ -n "$boundary" ]; then
  turn_json=$(printf '%s\n' "$window" | tail -n +"$boundary")
else
  turn_json="$window"
fi
[ -n "$turn_json" ] || exit 0

# ── Final assistant message text: the claim lives here. Taken from the Stop input's
# last_assistant_message because the transcript tail lags one message at Stop time.
text=$(hook_last_assistant_text "$input" "$tp")
[ -n "$text" ] || exit 0

# ── Regexes ──────────────────────────────────────────────────────────────────
AUTHORITY_RX='\bis the (authority|source of truth|final (check|word|authority|arbiter)|only (writer|owner|source)|hot path|canonical (source|owner)|single source of truth)\b|\b(owns|mints|minted|is the only thing that writes) the\b|\bis the only (writer|owner|authority) (of|for|on)\b|\b(is|are)\s+(just|merely|only)\s+a\s+(jwt|cookie|cache( hit| lookup)?|single (function|call|query)|thin wrapper|getter|setter|no-?op)\b'

# A named thing (backtick span, snake_case, UPPER_SNAKE, file.ext, CamelCase) directly
# before a state-changing or ownership verb. Case-sensitive: the capitals are the anchor.
NAMED_SUBJ='`[^`[:space:]]{3,}`|\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b|\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b|\b[A-Za-z0-9_-]+\.(?:py|ts|tsx|js|jsx|mjs|go|rs|rb|sh|json|jsonl|md|ya?ml|toml)\b|\b[A-Z][a-z0-9]+(?:[A-Z][a-z0-9]+)+\b'
NAMED_RX="(?:${NAMED_SUBJ})\\s+(?:alone\\s+|also\\s+|only\\s+)?(?:writes|owns|refreshes|mints|populates|persists|overwrites|regenerates)\\s+(?:the|a|an|its|to|into|all|every|each|this|that)\\b"

# DEPLOY: a limit asserted about deploys, CI, pipelines or infrastructure. Each form needs
# a blocker word so a plain mention of deploying never matches.
DEPLOY_RX='\b(can(no|'\''?)t|cannot|won'\''t|will not|unable to|must wait|have to wait|needs? to wait|waits? (for|on|until)|blocked (on|by|until)|stuck until)\b[^.\n]{0,60}\b(deploy\w*|go(es)? live|going live|ship\w*|releas\w*|publish\w*|roll(s|ed)? out|rollout)\b[^.\n]{0,100}\b(because|since|until|due to|needs?|requires?|uses?|spends?|consumes?|triggers?|runs? (on|through))\b|\b(not|isn'\''t|aren'\''t|nothing|none of (it|them|this|these)( is| are)?)\b[^.\n]{0,25}\b(live|deployed|deploys?|shipped|released)\b[^.\n]{0,120}\b(because|until|due to|since|waiting (for|on))\b|\b(deploy(ing|s|ment)?|pushing|a push|the (deploy|pipeline|build|ci))\b[^.\n]{0,60}\b(would|will|must|has to|needs? to|requires?)\b[^.\n]{0,40}\b(use|spend|consume|burn|trigger|start|run|need|require)\w*\b[^.\n]{0,40}\b(actions|minutes|ci|pipeline|workflows?|runners?|builds?|quota)\b'
# What counts as having read the deploy subject: a tool call that touches deploy or CI
# material. A generic code read does not ground a claim about how the deploy path works.
DEPLOYREAD_RX='deploy|cloudbuild|\.github/|workflows?/|dockerfile|makefile|terraform|\.tf\b|pipeline|\.gitlab-ci|circleci|render\.ya?ml|fly\.toml|procfile|cicd|\bci\b|release|gcloud|kubectl|helm|wrangler|vercel|netlify'

# Off by default; see the header.
CALLCHAIN_RX='\b(it|this|which|that|the [a-z][a-zA-Z]+|[A-Z][a-zA-Z0-9]+|`[^`]+`)\s+(hits|consumes|invokes|reads from|writes to|routes? (to|through)|goes through|feeds into|is consumed by|dispatched to|delegates to|proxies to)\b[^.\n]{0,40}?(`[^`]+`|\b[a-z][a-z0-9]*(_[a-z0-9]+)+\b|\b[A-Za-z0-9_]+/[A-Za-z0-9_./-]+\b|\b[a-zA-Z0-9_-]+\.(py|ts|tsx|js|jsx|go|rs|swift|rb|sh)\b)'
EXTMECH_RX='\b([A-Z][a-zA-Z0-9]{2,}(\.[a-z]+)?) (renders?|supports?|returns?|handles?|interprets?|strips?|escapes?|parses?|accepts?|serializes?|validates?)\b'
MANIFEST_RX='\bis (a |an )?(direct |transitive |dev )?(dependency|dep)\b|\bis (already |still )?(installed|in (package\.json|Cargo\.toml|go\.mod|requirements\.txt|pyproject\.toml|Gemfile|package-lock\.json|yarn\.lock|pnpm-lock\.yaml|go\.sum))\b|\bnpm (un)?install\b'

# Carve-outs where grounding is impossible or the text is not a claim about code. None of
# them looks at what the turn did; that is the evidence check's job.
UNVERIFIED_RX='\[UN(VERIFIED|CONFIRMED)\]'
# "owns" as responsibility, not mechanism: a person, team or role.
PERSON_RX='\b(whoever|the (team|person|dev|developer|maintainer)|someone) (that |who )?owns\b'
PERSON2_RX='\b(agent|juror|supervisor|parent|caller|sub-process|the team|the person|maintainer|developer|whoever|someone)\b[^.\n]{0,50}\bowns\b'
OWNEDBY_RX='\bowned by (@|[A-Z][a-z])'
# Talk about this gate or the pattern it guards.
META_RX='structural-claim|AUTHORITY_RX|CALLCHAIN_RX|EXTMECH_RX|MANIFEST_RX|atone pattern|the atone|guard-structural|this (structural-claim|grounding)[- ](gate|hook)|(gate|hook) (would )?fire on the (pattern|claim|authority)'

# An authoring frame (ownership table row, arrow-assignment, "should own", state-ownership
# map) is a design, not a report on existing code; it gets a nudge, never a hold.
AUTHORING_RX='\|[^|]*\b(owner|owns|authority|writer|owned)\b[^|]*\||──►|──?►|─►|->[[:space:]]*(hook|owns)|\bowns?\b[^\n]{0,50}→|→[^\n]{0,50}\bowns?\b|\b(should|will|would|propose[ds]?|plan(ned)? to|let'\''s have|going to) (own|be the (owner|authority|source)|act as)\b|state[- ]ownership map|ownership[- ]first|owns? its (data|state|shape|wiring)'

CODE_RE='\.(py|ts|tsx|js|jsx|mjs|cjs|go|rs|swift|rb|java|kt|c|cc|cpp|h|hpp|sh|sql|vue|svelte|scala|php|lua)([^a-zA-Z0-9]|$)'
MAN_RE='(package\.json|Cargo\.toml|go\.mod|requirements\.txt|pyproject\.toml|Gemfile|package-lock\.json|yarn\.lock|pnpm-lock\.yaml|go\.sum)'

work=$(mktemp -d 2>/dev/null) || exit 0
trap 'rm -rf "$work"' EXIT

# ── Stage 1: claim sentences. Quoted material is not the agent's own claim, so strip
# blockquote lines and "double-quoted" spans, and fenced blocks too (pasted logs and code
# samples). An authoring frame keeps its fences: ownership diagrams live inside them.
authoring=0
printf '%s' "$text" | rg -qiP "$AUTHORING_RX" 2>/dev/null && authoring=1
if [ "$authoring" = 1 ]; then
  strip='s/^[ \t]*>.*$//gm; s/"[^"\n]{8,}?"/"..."/g; s/\xE2\x80\x9C[^\n]{8,}?\xE2\x80\x9D/"..."/g'
else
  strip='s/```.*?```//gs; s/^[ \t]*>.*$//gm; s/"[^"\n]{8,}?"/"..."/g; s/\xE2\x80\x9C[^\n]{8,}?\xE2\x80\x9D/"..."/g'
fi
printf '%s' "$text" | perl -0pe "$strip" > "$work/clean.txt" 2>/dev/null || printf '%s' "$text" > "$work/clean.txt"
# A dot inside a file name or path does not end a sentence.
rg -oP '(?:[^.!?\n]|\.(?=[A-Za-z0-9_/`~]))+[.!?]?' "$work/clean.txt" > "$work/segs.txt" 2>/dev/null || true
[ -s "$work/segs.txt" ] || exit 0

: > "$work/claims.tsv"
for shape in authority named deploy callchain extmech manifest; do
  is_enabled "$shape" || continue
  case "$shape" in
    authority) rg -iP "$AUTHORITY_RX" "$work/segs.txt" 2>/dev/null ;;
    named)     rg -P  "$NAMED_RX"     "$work/segs.txt" 2>/dev/null ;;
    deploy)    rg -iP "$DEPLOY_RX"    "$work/segs.txt" 2>/dev/null ;;
    callchain) rg -iP "$CALLCHAIN_RX" "$work/segs.txt" 2>/dev/null ;;
    extmech)   rg -P  "$EXTMECH_RX"   "$work/segs.txt" 2>/dev/null ;;
    manifest)  rg -iP "$MANIFEST_RX"  "$work/segs.txt" 2>/dev/null ;;
  esac | while IFS= read -r s; do printf '%s\t%s\n' "$shape" "$s"; done >> "$work/claims.tsv"
done
[ -s "$work/claims.tsv" ] || exit 0

# ── Stage 2: carve-outs on the whole message.
for rx in "$UNVERIFIED_RX" "$PERSON_RX" "$PERSON2_RX" "$META_RX"; do
  printf '%s' "$text" | rg -qiP "$rx" 2>/dev/null && exit 0
done
printf '%s' "$text" | rg -qP "$OWNEDBY_RX" 2>/dev/null && exit 0

# ── Stage 3: what the turn touched.
# inputs: the file, pattern, path or command of every read-ish tool call. results: what
# Read/Grep/Bash/Glob returned (a symbol that shows up in a result was seen).
printf '%s\n' "$turn_json" | jq -r '
  select(.type=="assistant") | .message.content[]? | select(.type=="tool_use")
  | if (.name | test("^(Read|Grep|Glob|Edit|MultiEdit|Write|Bash|NotebookEdit|LSP)$"))
    then ((.input // {}) | [.file_path, .path, .pattern, .glob, .command, .filePath, .query, .notebook_path]
          | map(select(type=="string")) | .[])
    elif (.name | startswith("mcp__"))
    then ((.input // {}) | to_entries[]
          | select(.key | test("^(path|file|file_path|filePath|query|pattern|command|url|repo|name|ref|symbol|glob|q|search|uri)$"))
          | .value | strings)
    else empty end' > "$work/inputs.txt" 2>/dev/null || : > "$work/inputs.txt"

printf '%s\n' "$turn_json" | jq -rs '
  [ .[] | select(.type=="assistant") | .message.content[]?
    | select(.type=="tool_use" and ((.name | IN("Read","Grep","Bash","Glob"))
        or (.name | test("^mcp__.*(read|file|search|code|grep|find|get|fetch|contents)"))))
    | .id ] as $ids
  | .[] | select(.type=="user") | (.message.content? // empty) | arrays | .[]
  | select(.type=="tool_result" and (.tool_use_id as $i | $ids | index($i)))
  | (.content | if type=="string" then . elif type=="array" then (map(.text? // "") | join("\n")) else "" end)' > "$work/results.txt" 2>/dev/null || : > "$work/results.txt"

code_touch=0
if printf '%s\n' "$turn_json" | jq -e 'select(.type=="assistant")|.message.content[]?|select(.type=="tool_use" and (.name=="Grep" or .name=="Glob"))' >/dev/null 2>&1; then
  code_touch=1
fi
if [ "$code_touch" = 0 ] && rg -qiP "$CODE_RE" "$work/inputs.txt" 2>/dev/null; then code_touch=1; fi

web_lookup=0
if printf '%s\n' "$turn_json" | jq -e 'select(.type=="assistant")|.message.content[]?|select(.type=="tool_use" and (.name=="WebSearch" or .name=="WebFetch"))' >/dev/null 2>&1; then web_lookup=1; fi
[ "$web_lookup" = 0 ] && rg -qiP '\b(curl|wget)\b' "$work/inputs.txt" 2>/dev/null && web_lookup=1
manifest_read=0
rg -qiP "$MAN_RE" "$work/inputs.txt" 2>/dev/null && manifest_read=1

first_klass=$(head -n 1 "$work/claims.tsv" | cut -f1)

# ── Authoring frame: a design, nudged but never held. Cleared by any code interaction.
if [ "$authoring" = 1 ]; then
  [ "$code_touch" = 1 ] && exit 0
  claim_sentence=$(head -n 1 "$work/claims.tsv" | cut -f2-)
  body="you're assigning ownership/authority in a design ($first_klass shape) but this turn shows no Read/Grep/Edit of any code file: designing over code from memory is exactly how structural-claim (S3) recurs. Ground the design: read the modules you're designing over, then state the ownership. False positive (you read code / verified out-of-band)? Say so and proceed: this won't re-block the same claim. Mute: touch ~/.claude/.no-structural-claim-gate"
  MARK="/tmp/claude-structural-claim-${sid8}"
  hook_loop_check "$MARK" "$claim_sentence" || exit 0
  jq -cn --arg m "⚠ structural-claim (grounding gate): $body" '{systemMessage:$m}' 2>/dev/null || true
  [ -x "$WARN" ] && bash "$WARN" --hook "$HOOK_ID" --action soft --heeded unknown --cwd "$cwd" --detail "authoring, no code touched" >/dev/null 2>&1
  exit 0
fi

# ── Subject extraction. Prints "kind<TAB>token", best token to open first. Only things a
# reader could open: a path, a file name, a backtick span that looks like code, a
# snake_case or CamelCase or UPPER_SNAKE name. Plain words are never subjects.
extract_subjects() {
  local s="$1" k="$2"
  {
    printf '%s' "$s" | rg -oP '(?<![\w/.:~-])(?:~|\.{1,2})?/?[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+/?(?::\d+)?' 2>/dev/null \
      | rg '(\.[A-Za-z0-9]{1,5}(:[0-9]+)?$)|^[~/.]|/.*/' 2>/dev/null | sed 's/:[0-9]*$//' | sed 's/^/path\t/'
    printf '%s' "$s" | rg -oP '\b[A-Za-z0-9_-]+\.(?:py|ts|tsx|js|jsx|mjs|go|rs|rb|sh|json|jsonl|md|ya?ml|toml|html|css)\b' 2>/dev/null | sed 's/^/file\t/'
    printf '%s' "$s" | rg -oP '`[^`\s]{3,60}`' 2>/dev/null | tr -d '`' | rg '[_./~-]|[a-z][A-Z]|\(' 2>/dev/null | sed 's/()$//; s/:[0-9]*$//' | sed 's/^/tick\t/'
    printf '%s' "$s" | rg -oP '\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b|\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b' 2>/dev/null | sed 's/^/sym\t/'
    printf '%s' "$s" | rg -oP '\b[A-Z][a-z0-9]+(?:[A-Z][a-z0-9]+)+\b' 2>/dev/null | sed 's/^/sym\t/'
    if [ "$k" = extmech ]; then printf '%s' "$s" | rg -oP -m1 '\b[A-Z][a-zA-Z0-9]{2,}' 2>/dev/null | sed 's/^/sym\t/'; fi
  } | awk -F'\t' 'length($2) >= 4 && $2 !~ /^[0-9.\/:-]+$/ && !seen[$2]++'
}

# subject_touched <kind> <token>: did a tool call this turn touch it?
subject_touched() {
  local kind="$1" tok="$2" base
  base="${tok%/}"; base="${base##*/}"
  case "$kind" in
    path|file)
      [ -n "$base" ] && rg -qiF -- "$base" "$work/inputs.txt" 2>/dev/null ;;
    *)
      rg -qiF -- "$tok" "$work/inputs.txt" 2>/dev/null && return 0
      case "$tok" in */*) [ -n "$base" ] && rg -qiF -- "$base" "$work/inputs.txt" 2>/dev/null && return 0 ;; esac
      rg -qiF -- "$tok" "$work/results.txt" 2>/dev/null ;;
  esac
}

# ── Stage 4: the evidence check, per claim sentence. The first claim that names something
# and has no touch holds the turn. Claims that name nothing, or whose subject was touched,
# pass; a touched subject also settles an earlier hold's heed.
held_claim=""; held_klass=""; held_subject=""; held_kind=""; grounded_keys=""
while IFS=$'\t' read -r klass claim; do
  [ -n "$claim" ] || continue
  if [ "$klass" = deploy ]; then
    # The deploy path is the named subject. Grounded by a touch of deploy or CI material.
    if rg -qiP "$DEPLOYREAD_RX" "$work/inputs.txt" 2>/dev/null; then grounded_keys="$grounded_keys deploy-path"; continue; fi
    held_claim="$claim"; held_klass="$klass"; held_subject="the deploy path"; held_kind="deploy"; break
  fi
  [ "$klass" = extmech ] && [ "$web_lookup" = 1 ] && continue
  [ "$klass" = manifest ] && [ "$manifest_read" = 1 ] && continue
  subs=$(extract_subjects "$claim" "$klass")
  [ -n "$subs" ] || continue                      # names nothing to open: not held
  touched=""
  while IFS=$'\t' read -r kind tok; do
    [ -n "$tok" ] || continue
    if subject_touched "$kind" "$tok"; then touched="$tok"; break; fi
  done <<EOF
$subs
EOF
  if [ -n "$touched" ]; then grounded_keys="$grounded_keys $touched"; continue; fi
  IFS=$'\t' read -r held_kind held_subject <<EOF
$(printf '%s\n' "$subs" | head -n 1)
EOF
  held_claim="$claim"; held_klass="$klass"; break
done < "$work/claims.tsv"

if [ -z "$held_claim" ]; then
  # Every named claim was grounded. If an earlier hold was about one of these subjects,
  # this is the heed.
  for k in $grounded_keys; do hook_heed_note "$HOOK_ID" "$sid8" "$k" clean; done
  exit 0
fi

# ── Stage 5: hold once. Loop-safe on the claim sentence.
claim_short=$(printf '%s' "$held_claim" | tr -s '[:space:]' ' ' | sed 's/^ //; s/ $//' | cut -c1-160)
case "$held_kind" in
  path|file) open_hint="Read ${held_subject}" ;;
  deploy)    open_hint="Read the deploy script or the workflow file" ;;
  *)         open_hint="rg -n '${held_subject}' to find where it lives, then Read that file" ;;
esac
if [ "$held_klass" = deploy ]; then
  body="you said: \"${claim_short}\". That is a limit on how deploys, CI or infrastructure behave, and this turn touched no deploy script, pipeline or workflow file. A 'must wait until X' that rests on an unread deploy path is how three finished features sat undeployed for a day. Open it first: ${open_hint}. Then restate the claim, citing file:line, or tag it [UNVERIFIED]; and if a route avoids the blocked mechanism, offer it. False positive (you read it in an earlier turn)? Say so: this won't hold the same claim twice. Mute: touch ~/.claude/.no-structural-claim-gate"
else
  body="you said: \"${claim_short}\". It names '${held_subject}' but nothing this turn read or searched it. Pattern-matching is not evidence. Open it first: ${open_hint}. Then restate the claim, citing file:line from what you read, or tag it [UNVERIFIED]. A read in an earlier turn is not current evidence: re-open the part the claim rests on. False positive? Say so: this won't hold the same claim twice. Mute: touch ~/.claude/.no-structural-claim-gate"
fi
detail=$(printf '%s: %s' "$held_klass" "$claim_short" | cut -c1-79)
MARK="/tmp/claude-structural-claim-${sid8}"

if ! hook_loop_check "$MARK" "$held_claim"; then
  # Same claim as the last Stop: the agent was told and went on. Step aside with a
  # visible note, and record that the earlier hold was not heeded.
  hook_heed_note "$HOOK_ID" "$sid8" "$held_subject" fired
  jq -cn --arg m "⚠ structural-claim (grounding gate): repeated claim about '${held_subject}' with no read this turn. Not holding it again." '{systemMessage:$m}' 2>/dev/null || true
  exit 0
fi

hook_heed_note "$HOOK_ID" "$sid8" "$held_subject" fired
jq -cn --arg r "⛔ structural-claim (grounding gate): $body" '{decision:"block", reason:$r}' 2>/dev/null || true
[ -x "$WARN" ] && bash "$WARN" --hook "$HOOK_ID" --action block --heeded unknown --cwd "$cwd" --target "$held_subject" --detail "$detail" >/dev/null 2>&1
exit 0
