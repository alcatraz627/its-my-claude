---
brief: Agents slow down together as the 5-hour window fills. Near the top each one closes its work. Work left means hibernate in place with cheap pings, however far off the reset; only a spent window, which refuses pings, means write a checkpoint and stop.
triggers:
  - tool:usage5h.py
  - topic:usage-window
  - topic:hibernate
  - phrase:"5h window"
  - phrase:"usage limit"
related:
  - features/usage-policy.md
  - features/context-retention.md
  - scripts/keepwarm/keepwarm.py
tier: 2
category: features
updated: 2026-12-18
stale_after_days: 120
---

# 5h usage speed bumps and hibernation

No agent should reach 100% of the 5-hour window by surprise. Hitting it cuts a
turn off mid-work. Here the fleet slows down together, parks at a clean line,
and picks the same session back up once the window resets. Nothing is a wall:
every bump can be passed, and spilling a little over is fine. Design notes:
`~/.claude/assets/reports/20261021-usage-speedbumps/PLAN.md`.

## The zones

`python3 ~/.claude/scripts/usage/usage5h.py status` shows the reading and every
session that is hibernating.

| Zone | From | What each agent hears (PostToolUse) |
|---|---|---|
| amber | 80% | once: its rough share (what is left below 97, split across live agents); finish in-flight work, hold new fan-out |
| red | 90% | on entry, then every 15 tool calls: close the current unit of work, run `usage5h.py plan`, defer subagent-heavy work; with the reset under two hours off, also arm a wake for after it |
| brake | 96% | every 5 tool calls: stop at the next safe point |

Subagents get their own counter and a scoped line: finish the deliverable and
return. In red, an agent's first new `Agent` dispatch is bounced once with the
reason; re-issuing it goes through. Thresholds: policy keys
`ops.usage5h_amber_pct`, `ops.usage5h_red_pct`, `ops.usage5h_brake_pct`. With Watch the
5 hours off (`ops.usage_watch_5h`) the zone reads ok and none of this is said.

## Who finishes first, and who comes back when

Finishing one piece of work beats sharing the window evenly (owner, 2026-12-18). When two or more
sessions are live in amber or red, they get an order, nearest done first: a session the owner typed
in during the last 20 minutes, then fewest open tasks, then the largest context. One with no task
list goes after those that have one.

- **The first** finishes the work in hand and carries on through red to the brake line.
- **The others** close the unit they are in and start nothing new. In amber they also run `plan`
  when the reset is under two hours off; in red they always do.
- When the first closes out or parks, the next one hears that it goes first.

Places are given once per window and kept (`~/.claude/usage5h/order.<reset>`). Parked sessions wake
in the same order, 3 minutes after the reset and then 6 minutes apart, with the fifth and later
together at 27 minutes. A session the limit cut off still comes back with Claude Code's own notice.

Equal shares again: `touch ~/.claude/.no-usage5h-order`.

## Hibernating or checkpointing

`usage5h.py plan --work none|some|hibernate` gives the steps. Which one it picks
depends on the clock and the context size alone, never on how many sessions are
running (owner, 2026-12-06).

- **checkpoint** (work is left, the window is spent at 98% or more, the reset is
  an hour or more away, and the context is 150k tokens or more): delete any
  `[usage-resume]` or `[usage-carry]` job and the session's own self-wakes, write
  the `/core-dump` (`mini` at 95% and up), record `--strategy checkpoint`, and end
  the turn with one line telling the owner to `/clear` and `/catchup` after the
  reset. A spent window refuses pings, so the cache dies before the reset anyway.
  Keep-warm sees the dump and halts the session.
- **resume** (work is left and pings still run, however far off the reset is):
  record a note of what resumes, including deferred subagent work; arm the wake
  (`[usage-resume]`, a one-shot cron 3 minutes after the reset); arm a
  `[usage-carry]` ping every 54 minutes until the reset is within the hour; end
  the turn with one line. A context under 150k tokens gets the wake but no pings.

Why staying warm wins: the window counts tokens at list price, so a ping that
re-reads a cached context costs about a twentieth of rebuilding it. Measured
2026-12-18: list-price dollars explain the window's rises with r2 0.84 against
0.54 for raw tokens; one point is about $2; 1,140 warm pings cost a median $0.10
(0.05 of a point), a cold rebuild about $2. Even the longest wait a 5h window
allows (four or five pings) costs less than one cold rebuild. Numbers and scripts:
`assets/reports/20261218-hibernate-cost/NUMBERS.md`.
- **hibernate** is resume on the owner's word, whatever the clock says.
- **finish** (nothing is left): close out. A large context gets a full
  `/core-dump` first (owner grant 2026-10-21).

Why ping instead of letting the cache go cold: a ping reads the cached context
(about a tenth of its price) while a cold resume rewrites all of it at the 1-hour
cache rate this account uses (about 2 times), so on API prices pinging stays
cheaper for roughly 20 hours of waiting. Measured against the window itself
(`~/.claude/logs/statusline-ratelimit.log`, 2026-10-20 to 22): keep-warm pings
reading 300k to 800k tokens often moved the 5h percentage by 0 even with other
agents working, so one ping costs under 1 point. Pings stop when the window
passes 98%, because Claude Code would refuse them.

The wake is asked for on entering red with the reset under two hours off, before
the agent stops, so a session that gets cut off without hibernating still comes
back.

The owner calls this "hibernate". An owner prompt that tells the session to do it (not one that
only mentions the feature) gets one line naming `plan --work hibernate` as the tool. On a plan with a 5h window, every
session's start text names it next to `keepwarm.py away`, which only says when the
owner is back; on a plan without one it stays quiet. An agent that reaches for
`away` anyway is caught twice. `away` itself records the hibernation when the
hold runs to a reset under two hours off with the window 80% used or more
(`features/keepwarm.md`).
And an own wake from a session parked through `away` still resumes it. On
2026-11-29 two sessions parked with `away`: keep-warm dumped and stopped them, and
one's hand-made wake was skipped as not parked.

## What brings a session back (UserPromptSubmit)

| Prompt | Goes through when |
|---|---|
| `[usage-resume]` (own wake) | the session is hibernating, it holds through a keep-warm `away` that is still running or ended within the hour, or it was cut off at the limit with no record |
| Claude Code's "usage limit has reset" | the session hibernated, or was cut off mid-turn (its last answer stopped on a tool call). Not when it had closed out on its own (its last answer ended the turn, as clanky-opus did on 2026-10-21), finished, checkpointed, was cancelled by the owner, or a wake already ran in the last 30 minutes. With keep-warm on, a session cut off more than an hour before the reset is cold by then, and keep-warm holds the prompt for the owner instead |
| `[usage-carry]` ping | the session is hibernating, the window is not spent, and the signed-in organization is the one it hibernated under |

Whichever resume arrives first runs; the other is skipped. A resume also re-arms
keep-warm when it is on, so the burst that follows ends warm. While a session
hibernates, a task notification, ipc message, Claude Code's own limit notes, or
any prompt the session scheduled itself (matched by the hash guard-cron-prompt
records) gets "note it and end the turn". Only a prompt the owner typed cancels
the hibernation. Policy `ops.usage5h_reset_resume`: smart (default), always, or
never.

## Keep-warm and the wake breaker

Keep-warm skips its wakes while a session hibernates (the pings do that job),
skips wakes into a spent window, and does not mistake any of these prompts for
the owner. `wake-breaker.sh` lets the identical pings through.

A session that cannot get across the window leaves a dump while a turn still works
(owner, 2026-11-02). The rule and the rest of keep-warm's decisions are in
`features/keepwarm.md`. Its recurring job survives a spent window by itself, so a
usage resume only re-creates a job that is missing.

The prompt cache belongs to the claude.ai organization. After an account
switch, keep-warm wakes and hibernation pings are skipped before they reach the
model, because a ping would only pay the new account to rebuild a cache nobody
uses (2026-10-22: one ping rebuilt 632k cold). A switched hibernation is
cancelled, and the owner's next prompt resumes keep-warm on the new account.

Keep-warm also stops early for a session whose task list has no pending or
in-progress task: its first idle wake writes the full `/core-dump` and the chain
ends, rather than paying for warm-only wakes while it only waits on the owner.
A session with no task list keeps the usual plan.

## Taking over by hand

`/catchup --from <alias|sid>` builds a digest of a stopped session's work for a
fresh agent (`scripts/usage/resume-from.py`, no model call). Nothing starts it
automatically; it is for the owner to choose.

## Known limits

- The reading comes from the statusline's `~/.claude/widgets/.limits.json`. If
  nothing has rendered for 30 minutes, or its reset time has passed, the zone is
  `unknown` and nothing fires. Within one window a higher cached value outranks
  a session's lower reading only while a session confirmed it in the last 20
  minutes (`src_at`), so a real drop is no longer frozen out. A session whose own
  weekly number has not moved for 30 minutes is not refetching, so it can no longer
  outvote or refresh a lower cached figure (each session notes when it first saw its
  number in `widgets/.rl-seen/`). `widgets/.rate-limits-raw.json`, which the
  Switchboard reads, carries the same merged five_hour and seven_day figures, not
  whichever session rendered last. (2026-12-03: after the weekly counter restarted,
  five frozen sessions held the file at 98% while live ones read 20%.)
- Live agents are sessions with a tool call in the last 10 minutes, plus their
  subagents seen in that time. The count only sizes the "share" line in a nudge;
  no decision reads it.
- PostToolUse `additionalContext` does reach the subagent that made the call:
  real subagent transcripts carry it as a `hook_additional_context` attachment
  just before their next request.
- The weekly window gets the corrected reading, the hint at the owner's Warn at and Danger at, and a
  pace line of its own when the owner switches it on (`features/usage-weekpace.md`).
- Settings load at session start: a new matcher (the Workflow bump) reaches a
  running session only after a restart. Changes to `usage5h.py` itself apply on
  the next tool call.

Mute: `touch ~/.claude/.no-usage5h`. Events: `~/.claude/usage5h/events.jsonl`.
