---
brief: How keep-warm holds an idle session's prompt cache, when it dumps, /away holds, the gate on messages to a cold session, and how to change and test it.
triggers:
  - topic:keep-warm
  - phrase:"keepwarm"
  - phrase:"keep-warm"
  - skill:away
related: [features/usage-speedbumps.md, features/context-retention.md]
tier: 2
category: features
updated: 2026-12-18
stale_after_days: 90
---

# Keep-warm

Keep-warm holds an idle session's prompt cache warm while the owner is away. Before it
stops, it leaves a `/core-dump`. So the owner comes back to either a warm session or a
checkpoint.

| What | Where |
|------|-------|
| On/off for every session | `~/.claude/.keepwarm-on` (present means on) |
| The code | `~/.claude/scripts/keepwarm/keepwarm.py` |
| What the next check would do, and why | `python3 ~/.claude/scripts/keepwarm/keepwarm.py plan` |
| The one check to run after a change | `python3 ~/.claude/scripts/keepwarm/keepwarm-check.py` |
| Its log | `~/.claude/keepwarm/events.jsonl` |

## Rules keep-warm always keeps

These come from the owner. A change that breaks one is wrong, however the tests read.

- **One session at a time** (1 December). Keep-warm judges a session by that session alone,
  never by what the owner does in other sessions.
- **No dump unless nothing is next, or the window is truly running out** (30 November).
- **A busy session never gets a chosen dump** (30 November).
- **A session near its auto-compact point gets one ping, then its dump** (4 November).
- **Proof comes from what an action left behind** (6 December). A checkpoint row or a job
  list proves something happened. A tool name or a phrase does not.
- **Finish, checkpoint, halt** (6 December). When the owner leaves, the session finishes its
  own work, writes one checkpoint, and halts. Nothing warms after the checkpoint.
- **No bare warm while work is open** (18 December). Every wake reads the session's ledger of
  open work, and a wake text offers the one-word reply only when that ledger is empty.
- **No unasked dump where the project forbids it, or an hour after the owner wrote** (18
  December). See the two guards below.

Why one session at a time: being at the desk says nothing about coming back to this chat.
Coming back means loading its context and writing the next prompt, and with several
sessions running the owner often chooses not to.

- A desk-level clock does predict returns a little better: Brier 0.203 against 0.227, on
  207 pings.
- The answer stays no. Improve the per-session model instead.

## How a session waits

### The waiter

When a turn ends, a background process starts. It is `hook-idle`, an `asyncRewake` Stop
hook.

1. It checks at least every 5 minutes.
2. It wakes the model only when a ping or a dump is really due. A ping lands at 52 minutes
   of cache age.
3. Between pings, an idle session prints nothing. A wake shows one "Stop hook feedback"
   line and the reply.

A new prompt does not stop a waiting process. So each waiter checks a token in
`keepwarm/<session>.waiter`, and leaves when a newer turn has replaced it. Interrupting a
turn with Esc starts no waiter, so that session has none until its next turn ends.

The waiter replaced a recurring job because a job has to fire to find out it has nothing to
do, and every way of stopping a fire prints in the terminal. Checked on Claude Code 2.1.318:

| Way to stop a fire | What the terminal shows |
|--------------------|-------------------------|
| `decision: block` | the reason and the prompt, whatever `suppressOutput` says |
| an empty reason | "Blocked by hook" |
| `continue: false` | "Operation stopped by hook" |
| exit 2 | "No stderr output" |
| exit 0 from an `asyncRewake` hook | nothing (the only silent way) |

### The cron fallback

The waiter depends on one Claude Code behaviour, the silent async rewake. If an update ever
breaks it, `touch ~/.claude/.keepwarm-cron` puts every new session on a recurring job.

- The job only delivers wakes. It calls the same `precheck()` and `decide()` as the waiter,
  so a session gets the same answer either way.
- Its due time is 40 minutes, because it fires on a 20 minute grid.
- It prints a line for each idle fire.
- A `[keepwarm]` job that fires in a session the waiter runs is a stray. It is told to
  delete itself, never to arm.

The one-shot chain (`.keepwarm-oneshot`) was retired on 6 December. Nothing had used it
since November, and it decided with its own fixed plan instead of the shared rules.

## How a check is decided

Every check runs the same three steps, whichever path delivers it.

| Step | Function | What it does |
|------|----------|--------------|
| 1 | `precheck()` | ends the check before any weighing |
| 2 | `decide()` | gathers the numbers once, then calls `next_step()` |
| 3 | `next_step()` | a pure function of those numbers |

`precheck()` stops on: switched off, already finished, no owner turn ever finished, the 5h
window at 100%, hibernating, or a changed account. `decide()` reads the cache age, time
away, context size, the window, the usage gate and whether the session is busy. It does the
slow reads only once a ping is due.

"Due" is 52 minutes of cache age for the waiter and 40 for the cron fallback. For the
waiter, "blocked" in the chart means it keeps waiting, silently.

```
check: is anything due?
        │
        ├─ switch off, finished, nothing answered yet ──► blocked
        ├─ window at 100% ──► blocked; recovers by itself after the reset
        ├─ hibernating ─────► blocked; usage5h.py owns the pings
        ├─ account changed ─► finished
        ▼
   next_step()
        ├─ cache older than 65 min ─────────────► finished, no ping on a cold cache
        ├─ a checkpoint exists ─────────────────► finished: the session halts
        ├─ owner gone 15+ min, window won't last
        │       ├─ 95% or more ─────────────────► /core-dump mini, finished
        │       └─ otherwise ───────────────────► full /core-dump
        ├─ window at 98% or more ───────────────► blocked
        ├─ /away given, no work running ────────► full /core-dump, finished (due or not)
        ├─ cache not yet due (52 or 40 min) ────► blocked, not due
        ├─ 2 pings with nothing between them ───► full /core-dump, finished (busy or not)
        ├─ usage gate closed ───────────────────► full /core-dump, finished (waits while busy)
        ├─ first ping, agent declared "nothing" ► full /core-dump, finished (waits while busy)
        ├─ first ping, anything else ───────────► warm, never a dump
        ├─ 1 ping done, context near auto-compact ► full /core-dump, finished
        ├─ 6 pings already ─────────────────────► full /core-dump, finished
        └─ break-even rule says yes ► warm; no ► full /core-dump, finished
```

Any turn that runs `/core-dump` finishes the session. That holds whether the owner typed it
as the whole prompt or at the end of a longer message. Their next prompt starts keep-warm
again.

A ping's turn is marked with `/tmp/claude-keepwarm-wake-<sid8>`. Advice gates skip it through
`hook_should_run` in `scripts/hooks/hook-common.sh`.

## What a ping asks the agent to do

The ping follows what the agent said it would do if no reply came. The last line of a reply
that waits on the owner, or on a job, can read:

| Closing line | What the next ping does |
|--------------|-------------------------|
| `If no reply: <action>` | hands the action back once: do it if it still applies, and end with a fresh line; later pings are one word |
| `If no reply: hold, <what only the owner can give>` | one-word pings; the agent chose to wait for a yes |
| `If no reply: nothing` (or `no action`, `done`) | the first wake may be the dump |
| no line | allows, but does not force, work the reply named that waits on nothing from the owner |

Three readers share one parser, so they agree on what was declared:

| Reader | How it reads the line |
|--------|-----------------------|
| keep-warm | `hook-stop` calls `declared_default()` and keeps the result as `declared`; a later owner turn without a line clears it |
| the halting gate | `scripts/hooks/named-next-work-stop.sh`, through `keepwarm.py declared` |
| the goal gate | `goal-proposal-stop.sh`, through `keepwarm.py declared` |

## Is another ping worth it?

    chance of return in the next hour x (catchup cost + friction) > context size

All three are in cached-read tokens.

- **Catchup cost.** A `/catchup` start measures 153k (median of 60 sessions) at the 1 hour
  write price, about 3M.
- **Friction.** `KEEPWARM_FRICTION` is what avoiding a catchup is worth, 3M by default.
- **Context size.** A larger session must clear a higher bar, so it dumps sooner.
- **Near auto-compact.** A session within 10 points of `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` skips
  the sum: one ping, then its dump. With the setting at 70, that means 600k tokens and up.

### The chance of return

It comes from `~/.claude/scripts/keepwarm/return_model.py`, a small logistic model of two
inputs.

1. Time away so far. It starts at the end of the owner's last turn. A turn the owner did not
   start (a background job's report, a peer message, a wake, a Stop hook's follow-up on one
   of those) keeps the cache warm but does not restart that clock.
2. The hour on this laptop's clock, so a timezone change carries over. The hour is a smooth
   curve with no hard edge.

The model starts from the Copernican rule in *Algorithms to Live By* (expect to wait about as
long again as you already have). It moves only as far as the data pushes it. Scored on each
block of time by a fit on the others, across 2,304 rows from 1,616 absences (Brier score,
lower is better):

| Rule | Score |
|---|---|
| This model | 0.170 |
| Copernican alone | 0.189 |
| Flat guess | 0.210 |

It refits about weekly in the background, from a Stop hook, when its file is over 7 days old.
It keeps the old model unless the new fit beats Copernican.

## When the usage window will not last

This is checked at every fire once the owner has been gone 15 minutes. It always wins,
because the record comes first. A mini dump carries a line saying how to build the full one.

The 5h window is optional (1 December). The Max x10 plan has none and the Max x5 plan has
one, so the 5h rules apply only while Claude Code sends a `five_hour` reading. Without it, the
statusline leaves the 5h block out of `~/.claude/widgets/.limits.json` and only the weekly
gate counts. `limits-check.sh` reports such a plan as open.

| Condition | Result |
|-----------|--------|
| 5h window at 95% or more | mini dump |
| pings still needed until the reset would reach 98% | full dump |
| window at 85% or more, and its pace would reach 98% by the reset | full dump |
| usage gate closed (either window past `ops.usage_gate_pct`) | no more warm pings; the next due fire is a full dump |

How the pings are counted: 0.75 of a point each, spaced by the session's own due time,
across every session whose cache is still warm.

The usage gate is not an emergency. It waits for the cache to be due, and it holds while the
session is busy. A gate closed on the 5h window alone is not believed while keep-warm's own
fresh 5h reading is under 85%. A closed weekly window always counts.


## Guards against a premature dump

Each guard exists because a session was dumped too early. The incidents are under History.

| Guard | In one line |
|-------|-------------|
| The first wake is a warm tick | it dumps only for a declared "nothing", the owner's done, or the window |
| The usage gate is cross-checked | a 5h-only gate is not believed against a fresh low reading |
| A busy session gets no chosen dump | a running job or open ipc ask turns a chosen dump into a warm tick |
| A wake reads the ledger | open work means the wake names it, and never allows a bare "warm" |
| A no-dump memory ends the order | a project memory saying "never dump" stops the dump, and the session ends |
| A dump waits an hour after the owner wrote | a chosen dump within 60 minutes of their last typed message is a warm tick, or a wait when the usage gate ordered it |
| The dump text says why now | the agent may decline in one line if its own work is running |
| Each window has an off switch | a window switched off in Switchboard no longer gates |
| A dump counts once it ran | proven by the checkpoint index row or the skill call |
| A compaction is not a return | only the cache clock restarts |

### The first wake is a warm tick

An empty or finished task list says nothing about the owner, who may be mid-conversation.

- The first wake dumps only when the agent's last reply ended `If no reply: nothing`, kept
  as `declared.done`.
- The owner's `/away done` and a window that will not last still dump.
- The break-even rule starts from the second wake.

### The usage gate is cross-checked

`usage_gated()` logs a `gate` event with what the gate read.

- A gate closed on 5h alone is ignored (`verdict: ignored`) while the 5h reading from
  `usage5h` is under 85%.
- `usage-gate.sh` drops a 5h figure whose own `resets_at` has passed. A session with an old
  figure can overwrite the shared limits file, so this matters.

### A busy session gets no chosen dump

Busy means a running background job that will finish, or an ask that
`claude-ipc owed --as <session>` lists. A job that runs until someone stops it does not count:
the inbox watcher, a dev server, `caffeinate`, `tail -f`, or a wait for the owner's answer on a
decision page (`ENDLESS_JOB` in `keepwarm.py`).

- While busy, the declared-nothing and break-even dumps become warm ticks.
- Window dumps, `/away done` and the near-auto-compact dump are never held back.
- Nor is the stillness dump: after two pings with no new tool call between them (`STILL_PINGS`;
  a call already made in this absence is a repeat, not work) the
  session checkpoints and halts, whether it is stuck, waiting on the owner or waiting on a job.
  The job keeps running. Its report waits for the owner, unless the agent ran `expect`.
- The job list comes from the last turn's Stop input, kept as `bg_live`. So both delivery
  paths judge busy the same way.

### A wake reads the ledger

`ledger()` is read at every warm wake, the first and every later one, so one wrong call at the
first wake cannot idle the whole absence (winhere-export, 9 December: 8 wakes on the word
warm while a PR drifted into a conflict). It lists:

- this session's task rows that are pending or in progress,
- decision pages handed to the owner and not cleared (`decision-page.sh pending list`),
  counted only when the page's `origin.session` is this session's UUID or a friendly id it
  registered with ipc (`session_aliases()`, read from `claude-ipc peers --by-session`), since that
  list is shared by every session. Pages store the friendly id, not the UUID. The project is never
  matched, so a sibling session in the same folder does not see the page,
- background jobs the last Stop hook saw running (`bg_jobs`, the same filter as busy), a seat
  included,
- an ipc ask the session owes.

With any of these open, the wake text (`LEDGER_WAKE`) names the first three and asks for the
first reversible item, and says a bare "warm" is not an answer. With none, the old texts stand,
ending "Ledger of open work: empty." The wake event logs `ledger=<count>`. A job that finished
since the last turn's end still shows until the next turn, as it does for busy.

### A no-dump memory ends the order

Before any dump or mini dump is ordered, `dump_ban()` reads the project's memory folder
(`~/.claude/projects/<project>/memory/`, found from the transcript path, else from the working
directory). A `feedback*.md` file whose name or description says no, never or don't, then a
dump (`NO_DUMP_MEMORY`), forbids it. A ban word followed by skip, forget, lose or miss is a demand
to dump, and a heap, thread or memory dump is another kind of dump, so neither counts. The session stops with `dump-banned` in the log, because a
dump that would have been the last act is not worth another ping. An `/away` the owner gave is
an ask, so it is not stopped by the memory. The memory's body is never read.

### A dump waits an hour after the owner wrote

`typed_at` is set when the owner's own prompt arrives, never by a job report, a wake or a
hand-stop. A dump ordered less than `RECENT_OWNER_MIN` (60) minutes after it becomes a warm tick
and logs `dump-held`. A dump ordered by a closed usage gate is the exception: no ping is worth
paying for then, so it becomes a wait (no turn, look again later) with the same `dump-held` log,
and the dump comes once the hour has passed. Not held: an `/away`, a window dump and the near-auto-compact dump, since
the owner asked for the first and the other two have no other way out. The busy half of this
(a live job or seat) is the existing rule above, up to the ping cap.

### The dump text says why now

- It tells the agent to finish or park its own unblocked work first, and to start nothing new.
- It names the window and the reading that fired it.
- It says an agent whose own work is still running may decline in one line.

### Each window has an off switch

`ops.usage_watch_7d` and `ops.usage_watch_5h` (Switchboard, Agents tab, Limits) default to on.

- A window switched off is dropped from the gate check.
- The usage warning (`hinters/25-weekly-usage.sh`) stays quiet for it.
- With the 5h window off, a dump ahead of a window that will not last is not written.
- The 95% 5h record dump is not the gate, and still runs.
- For the rest of what each switch stops (Pace, the 5-hour steps): `features/usage-policy.md`.
- The gate event logs `verdict: watch-off`.

### A dump counts once it ran

A dump wake records `dump_asked`. `hook-stop` marks the session dumped and finished only when
that turn really wrote one.

- The proof is this session's row in the checkpoint index, or a call to the core-dump skill.
- A declined dump is logged `dump-declined`. It is asked again at the next due fire only
  while the session's own work still runs (a background job or an open ipc ask), because
  that is the one reason a later dump can succeed.
- A decline with nothing running ends the asking for this absence, and so do 3 declines
  (`MAX_DECLINES`).

### A compaction is not a return

A session start after an auto-compact keeps the finished state, the wake count, the away
clock and any `/away` entry. Only the cache clock restarts.

## /away

`/away` is optional, and it never stops work. It takes effect once the session's own work is
done, and the owner's next message clears it.

    /away 3h | 90m | 21:30 | tonight   finish, checkpoint, halt; the time goes in the checkpoint
    /away done                         finish, checkpoint, halt
    /away soon                         nothing recorded; the default rules apply
    /away hibernate [why]              wait for the 5h reset, then resume the work

The plan is the same whatever the time (owner, 6 December). Nothing keeps the session warm
after the checkpoint. A return within about an hour still finds the cache warm, because the
checkpoint turn refreshed it.

- `away` prints the plan in one `plan:` line, and the agent tells the owner that line. It
  never promises to keep the session warm.
- Vague phrasing is recorded with `--soft`. An agent's soft entry never replaces the owner's.
- While the session's own work still runs (a background job or an open ipc ask), the
  checkpoint waits for it.

The owner's `away.finish` setting (Switchboard, global or per project) changes step 1:

| Value | What the agent's own work does once the owner leaves |
|-------|------------------------------------------------------|
| `finish` (default) | it finishes; a context near the auto-compact line ends it with a checkpoint |
| `through` | it finishes, driving through compaction; a full context is no reason to stop |
| `stop` | it stops; an `/away` checkpoints even while a job runs |

The checkpoint wake also tells the agent to delete the jobs it made to wake itself
(self-wakes, `/loop`), keeping any the owner asked for. If a `/goal` is armed and not met,
the agent names each unmet clause and the step only the owner can take.

How an armed `/goal` fits, from a probe on Claude Code 2.1.337 (6 December):

- While the goal checker still sees work the agent can do, it keeps the turn going. A turn
  that has not ended starts no waiter, so keep-warm never checkpoints early.
- When the only unmet clause needs the owner and the reply says so, the checker forced no
  further turns (none in 3 minutes), and the goal stayed armed.
- A later reply that did not name the owner's step (a bare "checked") forced no turns either,
  in 4 minutes (probe, 6 December, Haiku). An earlier turn of that session had named the
  step, so the checker may have read it there. A session that never names it is not measured.

`away` never resumes work by itself. Waiting for the 5h reset and then carrying on is a
hibernation, which usage5h runs (`features/usage-speedbumps.md`). So `away` hands a hold to
usage5h when the hold is really that wait:

- it reaches the reset, or ends up to 30 minutes short of it, the window is 80% used or
  more, and the reset is under two hours off, or
- the why says hibernate, or
- the owner ran `away hibernate`.

A hold to a reset two hours or more away stays a plain hold: the absence plan (finish,
checkpoint, halt) costs less than hours of pings (owner, 2026-12-06).

It then prints usage5h's steps (the wake to arm, the pings), and keep-warm stands aside while
the hibernation runs. When the session comes back, the waiter starts by itself at the turn's
end. Only the cron fallback needs its job re-armed.

## Halted and cold sessions

A session is halted once its checkpoint is written, by a keep-warm wake or by a `/core-dump`
in any turn. It starts no new work until the owner types. A session is cold when its last
answer is 60+ minutes old and its context is 100k+, so any turn would rebuild the whole
context.

What happens to a prompt the owner did not type, in either kind of session:

1. It is blocked before any API call, so it costs nothing. Claude Code prints the block and
   the prompt on screen.
2. Its text is saved to `keepwarm/<session>.held`.
3. The owner's next message there carries one line per held item: a job report's summary
   and output file, or the start of a peer's message. The file is then marked delivered.
4. `/catchup` lists undelivered items for the checkpoint's session, so a fresh session sees
   them too. `keepwarm.py held <session id>` prints the same list.

A prompt the session scheduled for itself (CronCreate or `/loop`, matched by the hash
`guard-cron-prompt.sh` records) counts as not the owner too. It never undoes a halt or
restarts the away clock. `ScheduleWakeup` prompts are not recorded yet, so they still read
as the owner.

Three kinds of prompt always pass: keep-warm's own wakes, a hibernation's resume while
hibernating, and anything with keep-warm switched off, unless the owner paused the session.
The owner's `away.halt_wakes` setting (Switchboard) set to `allow` turns the hold off for a project.

A message that only stops the session ("pause for now, I'll tell you when to resume") holds the
same way: no wake, job report or peer message starts a turn until the owner types again. One
that stops a single thing ("pause the fleet"), or waits for something other than the owner
("pause until the build finishes"), is an ordinary instruction.

A new or `/clear`ed window holds the same way until the owner first types there. Jobs and
monitors from the old context keep reporting into the window, and each would start a turn
nobody asked for. A resumed or compacted session is not new.

**Expected wakes.** An agent that parks while it waits on one result worth a turn lets that
one through, for a set time:

    keepwarm.py expect --kind seat|job|monitor|ipc|cron|any [--match TEXT] [--for 60m] [--repeat]

- The kind is read from the prompt: "Agent" is a seat, "Background command" a job, "Monitor
  event" a monitor, "request from <alias>" or a peer send is ipc, a hashed CronCreate prompt
  is cron.
- `--match` must appear in the prompt (a task id, seat name or peer alias). Empty matches any.
- The first match uses it up, unless `--repeat`. `--for` defaults to 60 minutes and is capped
  at 4 hours. `expect list` and `expect clear` show and drop them.
- It never keeps a session warm. Pings are decided as before (owner, 2026-12-11).
- `/core-dump` Phase 4 prompts the agent to set one only when something is worth collecting.

A session kept busy by a running job or an owed ipc ask is still warmed, but only up to the
ping cap. After that it checkpoints like any other; the job keeps running.

Claude Code does not deliver a blocked job report again later (probe, 6 December). Without
the replay, the agent would never learn the job finished.

Peer messages need no notice to the sender. claude-ipc never starts a turn: its hooks inject
mail into the next turn, so a halted session's mail waits in the broker, and the sender can
see it is still queued (`claude-ipc sent <id>`). Claude Code's own cross-session message does
start a turn and is held, but none has appeared in keep-warm's log.

## The cold-session gate

Sending to a session whose cache has lapsed rewrites its whole context. The gate asks first,
in `hook_prompt`, before any API call, so asking costs nothing. AskUserQuestion could not do
this: the model has to run to ask, and that request is the rebuild.

- It fires when the last answer is 60+ minutes old and the context is 100k+.
- It shows the idle time, the rewrite size and the cheaper way back.
- The blocked text comes back in the input box by itself, so Enter sends it. Up-arrow would
  replace it with an older prompt.
- Sending again within 10 minutes goes through. A blocked send does not count as the owner
  returning.
- Commands that never reach the model, such as `/clear`, pass.
- Mute: `touch ~/.claude/.no-cold-gate`.

## The cron fallback's job

This section applies only to sessions on the cron fallback.

**Making sure the job exists.** A hook cannot create a job. It can only ask the model to, and
the model sometimes does not.

1. Every Stop reads `session_crons`, the job list Claude Code hands to Stop hooks.
2. Without that list, it looks for a real `CronCreate` call in the transcript.
3. If the job is missing, it blocks the turn and asks again, up to 3 times per instruction,
   then logs `arm-failed`.
4. Until a job is confirmed, the statusline shows no next ping.

This Stop hook must stay synchronous, because Claude Code discards a block from an async
hook. `keepwarm-recurring.test.py` reads the real settings file to check that.

**The job's life.**

- A finished session's dump turn deletes its job.
- The owner's next prompt arms a new one, and replaces a job about to reach its 7-day expiry.
- A session finished without a turn (a cold cache, `/clear`) keeps its job firing and blocked
  until then. A blocked fire is one printed line and no API call.
- Only the model can delete a job, and that takes a turn, so blocking is the cheap way to
  hold it.
- A job outlives `/clear` because it belongs to the process. That is why a window with no
  message since a `/clear` can keep printing "finished for this absence".

## Tuning it from Switchboard

Seven numbers are the owner's to set, in Switchboard's Usage tab under
Keep-warm. Each one defaults to the constant in `keepwarm.py`, so nothing
changes until a value is moved. A change reaches the waiter within five
minutes, because `apply_knobs()` caches policy reads that long.

| Row in Switchboard | Key | Default | What it changes |
|---|---|---|---|
| Cold start costs | `keepwarm.friction_m` | 3 (millions of tokens) | Added to the measured 3.06M. A session is pinged while chance of return x that total is more than its context size, so higher holds sessions longer |
| Ping every | `keepwarm.due_min` | 52 | Minutes of cache age before a ping. Capped five minutes under the cold line |
| Most pings | `keepwarm.max_pings` | 6 | Pings one absence can get before the checkpoint, for a session that works between them. An idle one stops after two |
| Checkpoint when within | `keepwarm.compact_margin_pct` | 10 | Points below the auto-compact size at which a session gets one ping, then its checkpoint |
| Hours from, Hours to | `keepwarm.band_from_hour`, `keepwarm.band_to_hour` | 0, 0 | A stretch of the day to treat differently. Equal ends mean the whole day |
| Chance in those hours | `keepwarm.band_weight_pct` | 100 | Inside those hours the fitted chance of return is multiplied by this. Lower lets sessions go cold sooner then |

Switchboard draws these on the Keep-warm tab under Usage, and a change there is
tried on the pictures first and saved by Apply. The board has a line per session
being held now, with the pings still ahead of it and what ends the run, from
`keepwarm.py lanes` (JSON; `--set` tries values). The
grid has an hour of the day per column and a length of absence per row; a cell
is green where a session of the chosen size would be pinged and red where it
would be left, and stronger where a return is more likely. A green cell past
about three hours away is reached only by a session that worked between pings.

### One session's own end

On the board the owner can drag the end of a session's line, press its flame to let it go
cold, or set every listed session at once. Each writes `keepwarm/keep/<session>.json`
through `keepwarm.py keep SESSION --for MINUTES | --until EPOCH | --off | --auto`, and takes
effect at once. It lasts for this absence: the owner's next message there removes it.

- A held session is pinged until its time, then checkpointed, whatever a ping is worth.
- It still yields to a cold cache, a spent or closing window, the usage gate, an `/away`,
  and a nearly full context.
- A session let go gets no ping and no checkpoint. Its cache runs out by itself.

Only the owner sets these. An agent that wants its session held says so in its reply.

The same picture in text, with values to try that are not saved:

    python3 ~/.claude/scripts/keepwarm/keepwarm.py preview --ctx 500000 --set keepwarm.band_from_hour=23,keepwarm.band_to_hour=7,keepwarm.band_weight_pct=40

A run with `KEEPWARM_DIR` set is a test and never reads the owner's policy, so
the suites and `keepwarm-check.py` keep seeing the constants.

## Changing keep-warm

Run the check before and after any change, and read its decision diff:

    python3 ~/.claude/scripts/keepwarm/keepwarm-check.py

Then find the kind of change you are making:

| You want to | Change | Never |
|-------------|--------|-------|
| add an input a rule needs | read it in `decide()` and pass it to `next_step()` | read files, clocks or subprocesses inside `next_step()` |
| add or move a rule | `next_step()`, at the rung that matches what it protects | place it by convenience: the order is the priority |
| stop a check before weighing | `precheck()` and `PRECHECK_TEXT` | add a check to one delivery path only |
| change wording an agent reads | the `UPKEEP`, `*_WAKE` and `*_BRIEF` strings | write wording a detector then has to match |
| change a threshold | the constant at the top of `keepwarm.py` | hard-code a number inside a function |

Three notes on those rows:

- In `decide()`, put a slow read behind the `due` check, as the task list and the gate are.
- Rule order in `next_step()` runs guards first, then record (dump) rules, then the economy
  rules.
- A threshold's comment names the ruling or the measurement behind it.

## Testing

| Command | What it proves | Time |
|---------|----------------|------|
| `keepwarm-check.py --quick` | invariants, rule coverage, decision diff | under a second |
| `keepwarm-check.py` | the above plus the three suites below | about 20 s |
| `keepwarm-idle.test.py` | the waiter: waiting, waking, silence, pre-checks, compaction | |
| `keepwarm-recurring.test.py` | the cron fallback, `next_step()` units, the return model, the cold gate, `/away`, behaviour both paths share | |
| `keepwarm-declared.test.py` | the `If no reply:` line | |
| `keepwarm-live.test.py` | a real Haiku session end to end | about 6 min |

What `keepwarm-check.py` does:

1. **Invariants.** About 52,000 session states go through `next_step()`, and every answer is
   checked against the rules that must always hold:
   - a cold cache is never pinged,
   - a busy session never gets a chosen dump,
   - the first wake dumps only for an allowed reason,
   - a session with a dump is never asked for another,
   - nobody is dumped while the owner was just here.
2. **Coverage.** Every reason `next_step()` can give must fire somewhere in the grid.
3. **Decision diff.** The answers are compared with `decision-baseline.json`, grouped by what
   changed from and to.
4. **Suites.** The three test files above (skipped with `--quick`).

How to read a failing check:

- **BROKEN** names an invariant and one state that breaks it. Fix the code, not the invariant,
  unless the owner changed the rule behind it.
- **NEVER FIRED** means no state in the grid reaches a reason. Add a grid value that reaches
  it, so a later change to that rule shows up in the diff.
- **Decision diff** lists every changed group. If every group is a change you meant, run
  `keepwarm-check.py --accept`, and say in your report which groups changed.

Two habits keep the suites honest:

- A new test checks an outcome (a state field, a skipped fire, a log event), never a tool name
  or a phrase.
- A test that leaves a session live marks it stopped when done. The suites share one state
  folder, so a leak can change an unrelated test.

The suites read `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` from your shell. Keep test contexts under
600k tokens unless the test is about that line. The check pins it to 70.

## Limits worth knowing

- A window that jumps from under 95% to 100% between two fires still loses its dump.
- A session hibernating for the window does not dump here; `usage5h.py` owns it.
- The cold gate cannot see the 5-minute cache of usage overage. It estimates by time, so it
  can occasionally ask about a cache that was still warm.
- Only sessions started in a terminal are covered. One started through Remote Control
  (`CLAUDE_CODE_ENTRYPOINT` is not `cli`) gets no ping and no dump.
- After a checkpoint, work let through by `expect` is neither warmed nor checkpointed again, and
  a report that lands after the cache lapsed rebuilds the whole context (local-models, 16 Dec: 258k).
- A session that goes cold with no dump falls back to `/catchup --from` on its transcript.

## History

Why each guard exists, newest first.

| Date | What happened | What changed |
|------|---------------|--------------|
| 23 Dec | "pause for now" counted as an ordinary message, so wakes and job reports kept a stopped session answering | a plain stop parks the session until the owner types |
| 18 Dec | the 9 Dec fix challenged a hold only at wake 1 and trusted the agent; csync's last wake ordered a dump three times against its own no-dump memory; a dump landed on a session the owner was typing in | every wake reads the ledger; a no-dump memory ends the order; a dump waits an hour after the owner wrote |
| 16 Dec | csync ran the same two checks on an offline Pi at each of five pings on 470k; any tool call reset the two-ping count, so it never halted | a call already made in this absence does not count as work |
| 15 Dec | a gcc-mods mail notice read as the owner, undid v-auth's halt after its checkpoint, and five pings on 460k followed overnight | keep-warm reads the shared `automated-prompts.txt`, which now lists the mods' notices |
| 15 Dec | local-models got six pings while its overnight tests ran and it did nothing itself | two pings with nothing happening, then checkpoint and halt (owner) |
| 15 Dec | `npm run mock` and `caffeinate` counted as work in progress, so the owner's 25% overnight weight never applied | a job that never finishes does not make a session busy |
| 15 Dec | an `/away done` from six hours earlier ordered a full dump 43 seconds after the owner stopped a bfb turn by hand | stopping a turn counts as the owner being here and clears the old `/away` |
| 11 Dec | a job report woke a `/clear`ed csync window; a session with a long-lived job was warmed 8 times with no output (1c966c47); a seat landing after the checkpoint was held with the bad wakes | new windows hold until the owner types; busy warms stop at the ping cap; `expect` lets one awaited wake through |
| 6 Dec | a session's own loop prompt read as the owner, so a kept loop undid the halt after each checkpoint | scheduled prompts are not the owner |
| 6 Dec | the window check multiplied ping cost by a count of sessions, which had been wrong once already | no rule counts sessions; a fixed margin stands in (owner ruling) |
| 6 Dec | job reports and peer messages woke halted and cold sessions, paying to rebuild them | non-owner prompts to those sessions are held and shown on return |
| 6 Dec | agents promised to keep sessions warm until the owner's stated time, and a hard `/away` hold kept warming after the checkpoint | `/away` records the plan (finish, checkpoint, halt); nothing warms after a checkpoint |
| 6 Dec | agents with the core-dump skill already loaded wrote the dump step by step, and were logged as declining and asked twice more | the checkpoint index row counts as proof |
| 6 Dec | 14 sessions dead since early November still counted in the window sum | only a warm cache counts as a live session |
| 6 Dec | a hibernation resume asked waiter sessions for a cron job, so two things pinged one cache | the resume asks for a job only on the cron fallback; a stray job deletes itself |
| 6 Dec | three delivery modes decided differently | one-shot retired; waiter and cron share one decision |
| 2 Dec | a dump wake marked the session finished when sent, so an agent that declined because its jobs ran went cold with no dump | a dump counts only once it ran |
| 2 Dec | with the weekly window at 92 to 98%, every session was dumped about 15 minutes after the owner's last turn | a closed gate dumps only at the due fire, never while busy |
| 1 Dec | one session's background jobs reported all night; it was priced at 52 minutes away after 5 hours, and warmed four times instead of once | turns the owner did not start keep the away clock |
| 1 Dec | a session dumped near its compact point was compacted by its own dump turn, then warmed again on a fresh count | compaction keeps the session's state |
| 30 Nov | three sessions were dumped at 2% used with the window just reset, and one at 52 idle minutes mid-conversation | first wake is a warm tick; the gate is cross-checked |
| 2 Nov | a session spent its first turn on 300 tool calls and never created its job, so it pinged nothing and left no dump | the Stop hook checks the job exists |
| earlier | a ping said "reply with exactly one word: warm. Start nothing else", which kept agents idle for hours with their own work undone | pings follow the `If no reply:` line |

Not confirmed: which of the gate's two flaws caused the 2% dumps of 30 November, since the
gate kept no log then. The dead sessions in the window sum are a third candidate.

## Sources

- The busy-hold incident of 2 December: slack-automation session 7906e55b.
- The missing-job incident of 2 November: the ~/Movies session.
- The idle-ping finding: behaviour audit, finding F1.
- The dump-proof incidents of 3 and 6 December: csync session 638e8049 and i-dream session
  70a1013f.
