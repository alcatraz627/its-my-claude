#!/usr/bin/env bash
# named-next-work-stop.sh: Stop hook: a "Doing now" section is a claim, not a plan.
#
# The account's second most-fired slug, named-the-next-work-then-stopped: 15
# events, 7 in the week to 2026-09-08. The newest shape (forge-brains,
# mist-20260908-072846-a0, juror very-wrong): a plain-words task list whose
# first section was headed "Doing now", three items, every input in hand, turn
# ended. The standing precheck asks about permission, and that halt did not feel
# like asking permission, so it never triggered. The RCA's own proposal is this
# hook: key on the reply text, not on the agent's sense of what it is doing.
#
# So a final message that carries a "Doing now" / "Doing next" / "Next I will" /
# "Next steps" heading or bold label is blocked ONCE, with the precheck as the
# reason: for each item, name the input it still lacks; if none lacks one, do
# the items in this turn; if one does, move it under "waiting on" with the
# input named. A message that already puts the items under a waiting-on or
# blocked-on label passes, but only when that label comes after the section: a
# "Waiting on you" list higher up is the owner's items, not the agent's.
#
# A second shape blocks too: a closing line, within the last three, that says
# what comes next and hands the go back ("I'll start item 1 next unless you'd
# rather redirect").
# Both were found by replaying this gate over replies the owner corrected
# (i-dream gate replay, 2026-11-23: 0 of 5 halting corrections caught before).
#
# Two more come from the behaviour audit (findings F1 and F5): a reply that says
# nothing waits on the owner over a list of open work, and a reply that ends
# waiting on a job with no word on what happens if no reply comes. Each block
# offers the declared default, "If no reply: <action>" or "If no reply: hold,
# <why>", which keep-warm's next wake follows. A reasoned hold always passes:
# the owner asked that an agent may still choose to wait for a yes.
#
# A hold for a go already given, or on a question the reply answers itself, and work
# parked behind a question or a job it does not need, block too: halt_shapes.py.
#
# A turn that ends idle while the agent's own background job runs blocks once
# (replay case C7, owner ruling 2026-11-29), unless the reply asks the owner
# something or names its "If no reply:" default. When one of the session's own
# tasks is pending and unblocked, neither excuses it: the block names the task.
#
# A reply that ends on "If no reply: hold" while such a task sits untouched blocks
# too, once per task in a session, since a hold parks the whole session behind one
# answer. Over 14 days 144 of 385 holds left the agent's own work undone. A task
# that truly waits is marked blocked, and the hold passes.
# Loop-safe: stop_hook_active steps aside, one block per message hash.
# Mute: touch ~/.claude/.no-named-next-work-gate  (machine-wide until removed)
# Advice for a person reading the reply: see hook_should_run.
. "$HOME/.claude/scripts/hooks/hook-common.sh" 2>/dev/null && { hook_should_run owner-turn || exit 0; }

set -uo pipefail
[ -f "$HOME/.claude/.no-named-next-work-gate" ] && exit 0
input=$(cat 2>/dev/null) || exit 0
command -v jq >/dev/null 2>&1 || exit 0
[ "$(printf '%s' "$input" | jq -r '.stop_hook_active // false')" = "true" ] && exit 0
tp=$(printf '%s' "$input" | jq -r '.transcript_path // empty'); sid=$(printf '%s' "$input" | jq -r '.session_id // empty')
[ -n "$sid" ] || exit 0

# The shared reader sits beside this hook when HOME has no copy (a test home).
type hook_last_assistant_text >/dev/null 2>&1 || . "$(dirname "$0")/hook-common.sh" 2>/dev/null || exit 0
# The reply comes from the Stop input (the transcript lags one message at Stop time).
text=$(hook_last_assistant_text "$input" "$tp")
[ -n "$text" ] || exit 0

# The declared default (owner ruling D1, 2026-11-26): a reply that ends while the
# owner may be away says what the agent will do if no reply comes, as
# "If no reply: <action>" or "If no reply: hold, <what only the owner can give>".
# Keep-warm's next wake follows that line, so this gate reads it with keep-warm's
# own parser. A reasoned hold is the agent's call to wait, and passes; an action
# passes when the reply asks the owner something or a job is still running.
KW="${KEEPWARM_PY:-$(cd "$(dirname "$0")" && pwd)/../keepwarm/keepwarm.py}"
decl=$(printf '%s' "$text" | python3 "$KW" declared 2>/dev/null)
decl_kind=${decl%%$'\t'*}
asks=0
# An imperative ask ("Say if you'd rather keep it", "tell me which") puts a question
# to the owner as surely as a question mark does.
printf '%s' "$text" | tail -c 900 | rg -qi '\?(\s|$)|say go|your call|your go|do you want|would you like|\bsay (if|whether|which|when|the word)\b|\btell me (if|whether|which|what)\b|\blet me know\b|\bpick (one|which|a|an)\b|\bconfirm (if|whether|which)\b' && asks=1
shape=""
# A session idle behind its own job while one of its own tasks sits untouched
# (deep work D1, owner 2026-12-21): two weeks showed 115.5 h idle behind own jobs,
# and in 52.1 h of it a pending task could have started. "If no reply:" and a
# question to the owner do not excuse it, because the task needs neither. A task
# that truly waits is marked blocked (blockedBy, or metadata.blocked), and passes.
idle_jobs=$(printf '%s' "$input" | jq -r '[.background_tasks[]? | select(.status == "running")
  | select((.command // "") != "") | select((.command | test("watch-inbox|/scripts/watch\\b")) | not)
  | .command | .[0:60]] | join("; ")' 2>/dev/null)
open_task=""
if [ -n "$idle_jobs" ] || [ "$decl_kind" = hold ]; then
  store=$(timeout 3 bash "$(dirname "$0")/../task-table/resolve-store.sh" --as-session "$sid" 2>/dev/null)
  [ -n "$store" ] && [ -d "$store" ] && open_task=$(jq -rs '
    (map({key: .id, value: .status}) | from_entries) as $st
    | map(select(.status == "pending")
        | select((.metadata.blocked // false) | not)
        | select(all(.blockedBy[]?; ($st[.] // "completed") == "completed")))
    | sort_by(.id | tonumber? // 0) | .[0] // empty | "#\(.id) \(.subject)"' "$store"/*.json 2>/dev/null)
fi
HELD="/tmp/claude-nextwork-${sid:0:8}-held"
if [ -n "$open_task" ]; then
  if [ -n "$idle_jobs" ]; then shape="idletask"
  elif ! rg -qxF -- "${open_task%% *}" "$HELD" 2>/dev/null; then shape="holdtask"
  fi
fi
# A question or a stated reason used to excuse any stop. Over a month it let through 18 of
# the 19 replies the owner answered with "why did you stop", so the ways that excuse was
# empty are named in halt_shapes.py. Each is held once, and a second ending passes.
if [ -z "$shape" ]; then
  busy=0; hook_background_live "$input" && busy=1
  shape=$(printf '%s' "$text" | timeout 3 python3 "$(dirname "$0")/halt_shapes.py" "$decl_kind" "${decl#*$'\t'}" "$busy" 2>/dev/null)
  # Once a session for each way: a reminder, not a wall.
  rg -qxF -- "$shape" "$HELD" 2>/dev/null && shape=""
  empty_excuse="$shape"
fi
if [ -n "$shape" ]; then
  :
elif [ "$decl_kind" = hold ]; then
  # "hold, the budget split is yours" names the missing input; a bare "hold" does not.
  set -- ${decl#*$'\t'}
  [ $# -ge 3 ] && exit 0
  # A bare hold whose previous line already says what waits on the owner has its reason.
  prev=$(printf '%s\n' "$text" | awk 'tolower($0) ~ /if no reply/ {print prev; exit} NF {prev=$0}')
  printf '%s' "$prev" | rg -qi '\?(\s|$)|wait(s|ing)? (on|for) (you|your)|needs? (you|your)|your (call|pick|go|ruling|decision|answer|budget)|blocked on|only you' && exit 0
  shape="barehold"
elif [ "$decl_kind" = act ]; then
  [ "$asks" = 1 ] && exit 0
  hook_background_live "$input" && exit 0
  shape="declared"
fi
# A one-line reply this short (a keep-warm "warm", an ack) holds no section or list,
# and the idle-wait check below misfired on it.
[ -z "$decl_kind" ] && [ "${#text}" -lt 50 ] && [[ "$text" != *$'\n'* ]] && exit 0

# A heading or a bold label at line start. Inline prose ("next I will read the
# file, then…") is a sentence, not a section, and passes.
head_line=""
[ -z "$shape" ] && head_line=$(printf '%s\n' "$text" | rg -n -i -m1 '^\s*(#{1,6}\s*|\*\*|__)?\s*(doing now|doing next|next i will|next i.ll|next steps?|up next|what i.ll do next|next on my (side|end|plate)|my next steps?)\s*(\*\*|__)?\s*:?\s*$' | cut -d: -f1)
if [ -n "$head_line" ]; then
  # The items are parked only when the waiting-on label comes after them. A
  # "Waiting on you" section higher up lists the owner's items and says nothing
  # about the agent's own.
  wait_line=$(printf '%s\n' "$text" | rg -n -i '^\s*(#{1,6}\s*|\*\*|__)?\s*(waiting on|blocked on|blocked_on|waits on)' | tail -n 1 | cut -d: -f1)
  # A parked section is fine, and the closing-line check below still runs.
  { [ -n "$wait_line" ] && [ "$wait_line" -gt "$head_line" ]; } || shape="section"
fi
# The reply's last lines say what work comes next and then hand the go back
# ("I'll start item 1 next unless you'd rather redirect"). The owner reads that
# as waiting for a yes that was never needed. It has to name work to begin:
# "I'll keep the default unless you say otherwise" reports a choice already
# made. A quoted line is someone else's words.
starts_own=""
tail3=$(printf '%s\n' "$text" | rg -v '^\s*(>.*)?$' | tail -n 3)
if [ -z "$shape" ] && printf '%s' "$tail3" | rg -qi "\bI(.ll| will| am going to|.m going to)\s+(now\s+|then\s+|next\s+)?(start|begin|continue|proceed|pick up|move on|plan|tackle|take|do|run|merge|go ahead|work on|build|implement|write)\b[^\n]{0,160}\bunless you\b"; then
  shape="offer"; starts_own=1
fi
# The same hand-back worded as the owner's preference: "If you'd rather it read well
# inline, I can redraw it" (cc59de35 L188, then idle wakes and "why did you wait").
if [ -z "$shape" ] && printf '%s' "$tail3" | rg -qi "\bif you.d (rather|like|prefer)\b[^\n]{0,160}\bI (can|could)\s+[a-z]+|\bI (can|could)\s+[a-z]+[^\n]{0,160}\bif you.d (like|rather|prefer)\b"; then
  shape="offer"
fi
# The reply tells the owner nothing waits on them while it lists work still open
# (88339e91 L3905: "Nothing waits on you" over a "Still open" list, then six idle wakes).
if [ -z "$shape" ] && printf '%s' "$text" | rg -qi 'nothing (else |here )?(waits|is waiting) on (you|the owner)|nothing (here )?needs you|not blocked on you' \
   && printf '%s' "$text" | rg -qi 'still open|not yet|next (on my|step|i)|remaining|left to do|pending|not (yet )?(committed|released|pushed|run)\b'; then
  shape="nothingwaits"
fi
# The reply ends waiting on a job or a seat while its own release, merge, push or
# commit sits undone, and says nothing of what happens if no reply comes. This fires
# even while the job runs (a9519ebf L15170: suites passed, the release was the
# agent's, and it waited 77 minutes on unrelated seats). A plain wait on a build the
# next step needs passes: a replay over 363 real turn endings found 14 such waits.
if [ -z "$shape" ] && printf '%s' "$tail3" | rg -i "\bI.m (still )?waiting (on|for)\b|\bstill waiting (on|for)\b" | rg -qiv "waiting (on|for) (you|your)\b" \
   && printf '%s' "$text" | rg -qi "until someone|\b(isn.t|is not|not|nothing is|none of it is) (yet )?(released|in production|deployed|merged|pushed|committed)\b"; then
  shape="waiting"
fi
# A turn that ends while the agent's own job still runs is an idle wait (C7,
# 16029950 L4196, owner: "Why did you stop?"). Owner ruling 2026-11-29: block each
# one once, so the agent either does other work now or names its default. A reply
# that asks the owner something, or already says "If no reply:", has done that.
# Only a shell job counts: the harness also lists inbox watchers and sub-agents
# from before a /clear as running for days (a live fire on 2026-11-29 named one
# watcher and about 95 finished audit seats, none carrying a command).
if [ -n "${empty_excuse:-}" ]; then
  :
elif [ -n "$idle_jobs" ]; then
  case "$shape" in
    ""|offer|nothingwaits)
      # A question about something else does not excuse work the reply says it could start (C22).
      [ "$asks" = 1 ] && [ -z "$starts_own" ] && exit 0
      [ -z "$decl_kind" ] && shape="idlewait" ;;
  esac
elif hook_background_live "$input"; then
  # A sub-agent or watcher still listed as running: a closing offer or a
  # nothing-waits line steps aside, as it did before the C7 ruling.
  case "$shape" in offer|nothingwaits) exit 0 ;; esac
fi
[ -n "$shape" ] || exit 0
# The owner said stop: ending the turn with work open is the right answer.
python3 "$KW" paused "$sid" 2>/dev/null && exit 0

h=$(printf '%s' "$text" | shasum | cut -c1-12)
STATE="/tmp/claude-nextwork-${sid:0:8}"
[ "$(cat "$STATE" 2>/dev/null)" = "$h" ] && exit 0
printf '%s' "$h" > "$STATE"
[ "$shape" = holdtask ] && printf '%s\n' "${open_task%% *}" >> "$HELD"
[ -n "${empty_excuse:-}" ] && printf '%s\n' "$empty_excuse" >> "$HELD"
bash "$HOME/.claude/scripts/hooks/warn-log.sh" --hook named-next-work --action block --heeded unknown --detail "$shape" >/dev/null 2>&1 || true
declare_hint=' If you are choosing to wait for the owner anyway, end the reply with "If no reply: <what you will do>" or "If no reply: hold, <what only the owner can give>"; keep-warm follows that line.'
mute=' Blocks once per message; mute: touch ~/.claude/.no-named-next-work-gate'
precheck=' That is a claim about work, and the account has ended the turn on exactly this shape 15 times (named-the-next-work-then-stopped, 7 this week). Precheck, per item: name the input it still lacks. If no item lacks one, do the items in this turn, now, and send the reply after. If one does, move it under a "waiting on" label with the missing input named, and do the rest.'
case "$shape" in
  section)      lead='This reply has a "Doing now" / "Next" section and the turn is ending.'; r="$precheck$declare_hint" ;;
  offer)        lead='This reply ends by saying what you will do next and then hands the go back ("unless you ...", "if you would rather, I can ..."), and the turn is ending.'; r="$precheck$declare_hint" ;;
  nothingwaits) lead='This reply says nothing waits on the owner while it lists work still open, and the turn is ending.'; r="$precheck$declare_hint" ;;
  waiting)      lead='This reply ends waiting on something, with no line saying what happens if no reply comes.'
                r=' Name any work of yours that does not depend on what you are waiting on, and do it now.'"$declare_hint" ;;
  idlewait)     lead="This reply ends the turn while your own background job is still running (${idle_jobs}), and says nothing of what you do meanwhile or if no reply comes."
                r=' Do any work of yours that does not need the job, now. If there is none, end with "If no reply: <what you will do when it returns>"; its task notification will wake you.' ;;
  idletask)     lead="Your own background job is still running (${idle_jobs}) and task ${open_task} is pending, untouched and not blocked."
                r=' Start it now; the job'"'"'s notification will wake you. If it truly waits on something, mark it blocked (TaskUpdate addBlockedBy, or metadata {"blocked": "<what>"}).' ;;
  holdtask)     lead="This reply ends on a hold while your own task ${open_task} is pending, untouched and not blocked."
                r=' One open question does not stop the rest: start that task now and keep the question in the reply. If the task itself waits on something, mark it blocked (TaskUpdate addBlockedBy, or metadata {"blocked": "<what>"}) and end the turn again.' ;;
  goahead)      lead='This reply holds for the go, word or review of the owner.'
                r=' Look for it first: a goal, a spec, a plan they approved or an earlier message is a go, and it covers the steps that work needs. If you have it, or one step undoes the work and nobody else sees it, do it now and give the undo line. Hold only for what they alone can give: money they have not agreed to, a message to other people, deleting something, a password, a matter of taste. Then name that thing after "hold,".' ;;
  answered)     lead='This reply holds on a question it already answers with a recommendation.'
                r=' Take your own answer: do it now, say you did and how to undo it. Keep the question only if a wrong pick costs money, reaches other people or cannot be undone, and then say which.' ;;
  ownwork)      lead='This reply asks the owner something and leaves work the answer does not touch for "If no reply".'
                r=' Do that work now, in this turn, and keep the question for the end. "If no reply:" is for what the answer would change.' ;;
  parked)       lead='This reply leaves its next piece of work until a running job reports.'
                r=' If that work needs the result of the job, end the turn again and say so. If it does not, start it now: the notification will wake you.' ;;
  saysnow)      lead='This reply ends the turn on work it says is being done now, and nothing is running.'
                r=' Ending the turn stops that work. Do it now, and report when it is done.' ;;
  nextstep)     lead='This reply names its own next step and waits for a word to take it.'
                r=' The plan is the go: take the step now. If something only the owner can give is missing, name it.' ;;
  lookask)      lead='This reply asks whether to read, check or look something up.'
                r=' Looking changes nothing, so do it now and report what you found.' ;;
  barehold)     lead='This reply ends with "If no reply: hold" and gives no reason.'
                r=' A hold is for what only the owner can give: name it after the comma ("If no reply: hold, the budget split is yours"). If nothing is missing, do the work now.' ;;
  declared)     lead='This reply declares what you will do if no reply comes, but it asks the owner nothing, so nothing waits on them.'
                r=' Do that action now, in this turn, and report after. Keep "If no reply:" for turns that put a question to the owner.' ;;
esac
jq -cn --arg lead "$lead" --arg r "$r$mute" '{decision:"block", reason:($lead + $r)}'
