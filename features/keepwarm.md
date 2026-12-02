---
brief: How keep-warm holds an idle session's prompt cache, when it dumps, /away holds, and the gate on messages to a cold session.
triggers:
  - topic:keep-warm
  - phrase:"keepwarm"
  - phrase:"keep-warm"
  - skill:away
related: [features/usage-speedbumps.md, features/context-retention.md]
tier: 2
category: features
updated: 2026-12-01
stale_after_days: 90
---

# Keep-warm

Keep-warm holds an idle session's prompt cache warm while the owner is away, then
leaves a `/core-dump` before it stops, so they return to either a warm session or a
checkpoint. The switch is `~/.claude/.keepwarm-on`; the code is
`~/.claude/scripts/keepwarm/keepwarm.py`.

## Each session is judged on its own

Owner ruling, 2026-12-01: keep-warm looks only at the session it is keeping warm. It
never reads what the owner is doing in other sessions, and no signal from another
session (a recent prompt elsewhere, "the owner is at the desk") may feed its clock, its
return chance or its decisions. Being at the desk says nothing about coming back to this
chat. Coming back means loading its context, checking what was done and writing the next
prompt, and with several sessions running the owner often chooses not to.

This keeps being proposed, because the telemetry does show a desk-level clock predicting
returns a little better (Brier 0.203 against 0.227, on 207 pings to 2026-12-01). The
answer stays no. Improve the per-session model instead.

## How a session waits

When a turn ends, a background process (`hook-idle`, an `asyncRewake` Stop hook) waits and
checks at least every 5 minutes. It wakes the model only when a ping or dump is really due,
and a ping lands at 52 minutes. An idle session prints nothing between pings.

This replaced a recurring job, because a job has to fire to find out it has nothing to do,
and every way of stopping a fire prints in the terminal. Checked on Claude Code 2.1.318:
`decision: block` prints the reason and the prompt whatever `suppressOutput` says, an empty
reason prints "Blocked by hook", `continue: false` prints "Operation stopped by hook", and
exit 2 prints "No stderr output". Only exit 0 from an `asyncRewake` hook is silent. A wake
shows one "Stop hook feedback" line and the one-word reply.

A new prompt does not stop a waiting process, so each one checks a token in
`keepwarm/<session>.waiter` and leaves when a newer turn has replaced it. Interrupting a turn
with Esc starts no waiter, so that session has none until its next turn ends.

Sessions started before this change keep their job until they end, because their settings
were read at start and two things must not ping one cache. They still print a line per idle
fire. `touch ~/.claude/.keepwarm-cron` puts every new session back on the job.

## What a ping asks the agent to do

A ping used to say "reply with exactly one word: warm. Start nothing else", which kept
agents idle for hours with their own next work named and undone (behaviour audit, finding
F1). Now the ping follows what the agent said it would do if no reply came. The last line
of a reply that waits on the owner, or on a job, can read:

- `If no reply: <action>`. The next ping hands the action back once: do it if it still
  applies, and end with a fresh line. Later pings are the plain one-word kind.
- `If no reply: hold, <what only the owner can give>`. The agent chose to wait for a yes;
  pings stay one word.
- No line. The ping allows, but does not force, work the reply named that waits on nothing
  from the owner.

`keepwarm.py hook-stop` reads the line with `declared_default()` and keeps it in the session
state as `declared`; a later owner turn without one clears it. The halting gate
(`scripts/hooks/named-next-work-stop.sh`) and the goal gate (`goal-proposal-stop.sh`) read the
same line through `keepwarm.py declared`, so all three agree on what was declared. Tests:
`keepwarm-declared.test.py`.

## How a check is decided

The waiter calls `next_step()` with plain numbers. The chart shows the job's wording and its
40 minute threshold; the waiter's threshold is 52 minutes, and for it "blocked" means it
keeps waiting, silently.

```
check: is anything due?
        │
        ├─ switch off, finished, nothing answered yet ──► blocked
        ├─ window at 100% ──► blocked; the job recovers by itself after the reset
        ├─ hibernating ─────► blocked; usage5h.py owns the pings
        ├─ account changed ─► finished
        ▼
   next_step()
        ├─ cache older than 65 min ─────────────► finished, no ping on a cold cache
        ├─ owner gone 15+ min, window won't last
        │       ├─ 95% or more ─────────────────► /core-dump mini, finished
        │       └─ otherwise ───────────────────► full /core-dump
        ├─ /away done ──────────────────────────► full /core-dump, finished
        ├─ window at 98% or more ───────────────► blocked
        ├─ cache under 40 min old ──────────────► blocked, not due
        ├─ inside an /away hold ────────────────► warm
        ├─ first ping, agent declared "nothing" ► full /core-dump, finished (waits while busy)
        ├─ first ping, anything else ───────────► warm, never a dump
        ├─ 1 ping done, context near auto-compact ► full /core-dump, finished
        ├─ 6 pings already ─────────────────────► full /core-dump, finished
        └─ break-even rule says yes ► warm; no ► full /core-dump, finished
```

A finished session's dump turn deletes its job. The owner's next prompt arms a new one,
and also replaces a job about to reach its 7-day expiry. A session finished without a
turn, such as on a cold cache or by `/clear`, keeps its job firing and blocked until then.
A blocked fire is one printed line and no API call. Only the model can delete a job, and
deleting it takes a turn, so the block is the cheap way to hold it. A job outlives `/clear`
because it belongs to the process, which is how a window with no message since a `/clear`
can keep printing "finished for this absence".

Any turn that runs `/core-dump` finishes the session, whether the owner typed it as the
whole prompt or at the end of a longer message. Their next prompt starts keep-warm again.

## Making sure the job exists

This section applies only to sessions on the job. A hook cannot create a job; it can only ask the model to, and the model sometimes does
not. The ~/Movies session of 2026-11-02 spent its first turn on 300 tool calls and never
did, so it pinged nothing and left no dump. Now every Stop reads `session_crons`, the job
list Claude Code hands to Stop hooks, and falls back to a real `CronCreate` call in the
transcript. If the job is missing, it blocks the turn and asks again, up to 3 times per
instruction, then logs `arm-failed`. Until a job is confirmed the statusline shows no next
ping.

This Stop hook must stay synchronous, because Claude Code discards a block from an async
hook. `keepwarm-recurring.test.py` reads the real settings file to check that.

A ping's turn is marked with `/tmp/claude-keepwarm-wake-<sid8>`, so advice gates can skip
it through `hook_should_run` (`scripts/hooks/hook-common.sh`).

`python3 ~/.claude/scripts/keepwarm/keepwarm.py plan` prints what the next fire would do
and why.

## Is another ping worth it?

    chance of return in the next hour x (catchup cost + friction) > context size

A session within 10 points of `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` skips this sum: one ping, then
its dump (owner, 2026-11-04). With the setting at 70, that means 600k tokens and up.

All in cached-read tokens. A `/catchup` start measures 153k (median of 60 sessions) at
the 1 hour write price, about 3M. Friction, `KEEPWARM_FRICTION`, is what avoiding one is
worth, 3M by default. A larger session has to clear a higher bar, so it dumps sooner.

**The chance** comes from `~/.claude/scripts/keepwarm/return_model.py`: a small logistic
model of time away so far and the hour on this laptop's clock, so a timezone change
carries over. Time away starts at the end of the owner's last turn. A turn the owner did
not start (a background job's report, a peer message, a wake, a Stop hook's follow-up on
one of those) keeps the cache warm but does not restart that clock. Before 2026-12-01 it
did: one session whose background jobs reported all night was priced at 52 minutes away
when the owner had been gone more than 5 hours, and it warmed four times instead of once. The hour is a smooth curve with no hard edge. It starts from the
Copernican rule from *Algorithms to Live By* (expect to wait about as long again as you
already have) and moves only as far as the data pushes it.

Scored on each block of time by a fit on the others, across 2,304 rows from 1,616
absences (Brier score, lower is better):

| Rule | Score |
|---|---|
| This model | 0.170 |
| Copernican alone | 0.189 |
| Flat guess | 0.210 |

It refits about weekly in the background from a Stop hook, when its file is over 7 days
old, and keeps the old model unless the new fit beats Copernican.

## When the usage window will not last

Checked at every fire once the owner has been gone 15 minutes. It always wins, because
the record comes first. A mini dump carries a line saying how to build the full one.

The 5h window is optional (owner, 2026-12-01). The Max x10 plan has none and the Max x5
plan has one, so the 5h rules below apply only while Claude Code sends a `five_hour`
reading. On a plan without it, the statusline leaves the 5h block out of
`~/.claude/widgets/.limits.json`, keep-warm has no 5h reading, and only the weekly gate
counts. `limits-check.sh` reports such a plan as open.

- The 5h window is at 95% or more: mini dump.
- The pings still needed until the reset, at 0.75 of a point each across every session
  with a job, would reach 98%: full dump.
- The window is at 85% or more and its pace so far would reach 98% by the reset: full dump.
- The usage gate is closed (either window past `ops.usage_gate_pct`): no more warm pings, so
  the next due fire is a full dump instead. Unlike the three lines above, this one is not an
  emergency: it waits for the cache to be due and holds while the session is busy. A gate
  closed on the 5h window alone is not believed while keep-warm's own fresh 5h reading is
  under 85% (see "Guards against a premature dump"); a closed weekly window always counts.

A hard `/away` hold carries on after a full dump if the window allows.

## Guards against a premature dump

Owner ruling 2026-11-30: no dump unless the agent thinks nothing is next, or the window is
truly running out. Three sessions had been dumped at 2% used with the window just reset, and
one at 52 idle minutes in the middle of a conversation.

- **The first wake is a warm tick.** An empty or finished task list says nothing about the
  owner, who may be mid-conversation, so it no longer means "everything left is the owner's".
  The first wake dumps only when the agent's last reply ended `If no reply: nothing` (or
  `no action`, or `done`), kept in the state as `declared.done`; the owner's `/away done`
  and a window that will not last still dump. This also applies to the break-even rule, which
  starts from the second wake.
- **The usage gate is cross-checked.** `usage_gated()` logs a `gate` event with what the gate
  read. A gate closed on 5h alone is ignored (`verdict: ignored`) while the 5h reading from
  `usage5h` is under 85%. `usage-gate.sh` also drops a 5h figure whose own `resets_at` has
  passed, the way `usage5h.reading()` does, because the statusline lets a session with an old
  figure overwrite the shared limits file. Not confirmed: which of the two caused the 2%
  dumps, since the gate keeps no log and the file has been rewritten since.
- **A busy session does not get a chosen dump.** While the Stop input lists a running
  background job (the inbox watcher excepted), or `claude-ipc owed --as <session>` lists an
  ask, the declared-nothing and break-even dumps become warm ticks. Window dumps, `/away done`
  and the near-auto-compact dump are never held back. The job check reads the Stop input the
  waiter was started with, so it covers `hook-idle`; the recurring job checks ipc only, and one-shot mode
  checks neither.
- **The dump text** tells the agent to finish or park unblocked work of its own first, and to
  start nothing new, instead of "start nothing else". It also says why the dump fired now
  (which window, at what reading) and that an agent whose own work is still running may
  decline in one line.
- **Each window has an off switch** (2026-12-03). `ops.usage_watch_7d` and `ops.usage_watch_5h`
  (Switchboard, Agents tab, Limits) default to on. A window switched off is dropped from the gate
  check, so a full week or 5h window no longer stops warming or forces the gate dump, and the
  usage warning (`hinters/25-weekly-usage.sh`) stays quiet for it. The 95% 5h record dump
  (`window_dump`) is not the gate and still runs; the warden's stand-down is untouched. The gate
  event logs `verdict: watch-off` with the windows it dropped.
- **A closed gate is not an emergency** (2026-12-02). With the weekly window at 92 to 98%,
  the gate check ran ahead of the due check and the busy hold, so every session was dumped
  about 15 minutes after the owner's last turn, and the wake said "the usage window will not
  last", which agents read as the misfire this section exists to stop. The gate now only ends
  warm pings: it dumps at the due fire, never while busy.
- **A dump counts once it ran.** A dump wake records `dump_asked`; `hook-stop` marks the
  session dumped and finished only when that turn really called `/core-dump`. A declined
  dump is logged `dump-declined` and the session stays live, so keep-warm asks again at the
  next due fire; after `MAX_DECLINES` (3) in one absence it stops asking. Before 2026-12-02 a
  dump wake marked the session finished when it was sent, so slack-automation 7906e55b,
  which declined because its jobs were running, went cold with no dump at all.
- **A compaction is not the owner coming back.** A session start after an auto-compact keeps
  the finished state, the wake count, the away clock and any `/away` hold; only the cache
  clock restarts. Before 2026-12-01 it reset all of them, so a session dumped near its
  compact point was compacted by its own dump turn and then warmed again on a fresh count.

## /away

Optional, and it never stops work. A hold only takes effect once the session goes idle,
and the owner's next message clears it.

    /away 3h | 90m | 21:30 | tonight   hold warm until about then
    /away done                         finish, dump and stop
    /away soon                         default rule

Vague phrasing becomes a soft hold with `--soft`. An agent may set one itself when it
ends a turn waiting on the owner. A soft hold never replaces the owner's. A long hold
states its price once.

A hold never resumes work by itself. Waiting for the 5h reset and then carrying on is
a hibernation, which usage5h runs (`features/usage-speedbumps.md`; the owner's word for
it is "hibernate"). So `away` hands a hold to usage5h when the hold is really that
wait: it reaches the reset (or ends up to 30 minutes short of it) and the window is
80% used or more, or the why says hibernate. `away hibernate [why]` asks for it
outright. Either way it prints usage5h's steps (the wake to arm, the pings), and
keep-warm then stands aside while the hibernation runs.

    /away hibernate [why]              wait for the 5h reset, then resume the work

## The cold-session gate

Sending to a session whose cache has lapsed rewrites its whole context. The gate asks
first, in `hook_prompt`, before any API call, so asking costs nothing. AskUserQuestion
could not do this: the model has to run to ask, and that request is the rebuild.

It fires when the last answer is 60+ minutes old and the context is 100k+. It shows the
idle time, the rewrite size and the cheaper way back. The blocked text comes back in the
input box by itself, so Enter sends it; up-arrow would replace it with an older prompt.
Sending again within 10 minutes goes through; a blocked send does not count as the owner
returning. Commands that never
reach the model, such as `/clear`, pass. Mute: `touch ~/.claude/.no-cold-gate`.

## Going back to one-shots

`touch ~/.claude/.keepwarm-oneshot` restores the earlier chain of one-shot jobs and its
fixed plan (small: warm, warm, dump; large: warm, dump). Sessions on a one-shot move to
the recurring job at their next fire when the file is absent. Nothing in the gcc creates
that file; only the owner's `touch` turns the mode on, so it stays as a documented
escape hatch. A closed usage gate follows the same rules there as in the recurring job:
the dump waits for the due fire, a session with an open ipc ask is not dumped, a window
switched off in Switchboard does not count, an existing dump ends the chain, and the dump
only counts once the wake turn really ran `/core-dump` (a declined one keeps the chain
armed). The one-shot plan's own last dump is still marked stopped without that check.

## Limits worth knowing

- A window that jumps from under 95% to 100% between two fires still loses its dump.
- A session hibernating for the window does not dump here; `usage5h.py` owns it.
- The cold gate cannot see the 5-minute cache of usage overage, and it estimates by
  time, so it can occasionally ask about a cache that was still warm.
- A session that goes cold with no dump falls back to `/catchup --from` on its transcript.

Tests: `python3 ~/.claude/scripts/keepwarm/keepwarm-idle.test.py` (the waiter),
`keepwarm-recurring.test.py` (the job), `keepwarm.test.py` (one-shot mode), and `keepwarm-live.test.py` (a real Haiku session, about 6 minutes).
