---
brief: Pressure on the weekly usage meter. Agents ease off as it nears the owner's aim, finish work that is close and park work that is not. Nothing is blocked.
triggers:
  - tool:weekpace.py
  - topic:usage-window
  - topic:weekly-limit
  - phrase:"pace line"
  - phrase:"weekly pace"
  - phrase:"weekly limit"
related:
  - features/usage-speedbumps.md
  - features/agent-policy.md
  - features/keepwarm.md
tier: 2
category: features
updated: 2026-12-16
stale_after_days: 120
---

# Weekly pace

Agents left running should land their work and ease off as the weekly meter
nears a number the owner picks, without being cut off two edits from done and
without grinding far past it. The pace is pressure against momentum, not a
wall. It changes what an agent is told after its tool calls and leaves the call
to the agent.

**One switch turns it off: Watch the week** (`ops.usage_watch_7d`, Usage, Claude, Week).
It covers this, the weekly warning and keep-warm's weekly half. The 90% stand-down for
background jobs (`ops.usage_gate_pct`) stays armed.

The owner sets the shape in Switchboard, on the Pace tab under Usage. The day is drawn
as blocks of hours, each with its own "Done by" (the aim), over what the meter
read and where the burn rate is taking it. A block is dragged by its ends or
stepped in its row. "Slow down over" (the ramp) and "Rise per day" (the daily
step) apply to every block.

Nothing changes until Apply; Reset goes back to what is saved. "Use until" runs
the new schedule only to a time the owner picks; it is kept inside the schedule as an
override, and End now drops it early.

From a terminal: `python3 ~/.claude/scripts/usage/weekpace.py status`, or
`preview` for the same picture in text. `preview --set aim=18,ramp=3,mode=always`
draws values without saving them.

## The formula

```
start    = aim - ramp
pressure = (meter - start) / ramp
line     = aim + max(2, ramp / 3)
aim today = min(aim, daily step x day of the weekly window)   when a daily step is set
```

| Meter | Zone | What each agent hears (PostToolUse) |
|---|---|---|
| under start | ok | nothing |
| start to aim | slow | the three marks, the pressure, the points left before the aim, the fleet's burn rate, and this agent's share when several are live (under a point means finish the step and stop). Weigh what is left of the milestone against that: finish it on priority if it fits (a few edits and a PR is worth finishing), otherwise finish the step, park the rest and end the turn. Repeats every 40 tool calls at the start of the ramp, every 12 near the aim |
| aim to line | over | carry on only if a few steps from done; otherwise stop at the next safe point. Every 8 calls |
| line and up | stop | stop at the next safe point, start nothing. Every 5 calls |

Aim 18 with ramp 3 eases off from 15 and puts the line at 20. Aim 40 with ramp
10 eases off from 30 and puts the line at 43.3, so a wider ramp also gives more
room past the aim.

Subagents get their own counter and a scoped line: finish the deliverable and
return. Past the aim, a session's first new `Agent` dispatch is turned back
once with the reason; sending it again goes through.

## The switches

| Key | Default | What it sets |
|---|---|---|
| `ops.weekpace` | off | off, overnight (only inside the hours below) or always |
| `ops.weekpace_aim_pct` | 70 | where agents should be done by |
| `ops.weekpace_ramp_pct` | 5 | points before the aim where the pressure starts |
| `ops.weekpace_daily_pct` | 0 | 0 keeps one aim. Above 0, the aim is this much on day one of the weekly window and rises by it each day, never passing the aim above |
| `ops.weekpace_from_hour` | 22 | overnight starts, local time |
| `ops.weekpace_to_hour` | 8 | overnight ends. The same hour as the start means all day |
| `ops.weekpace_day_aim_pct` | 0 | a separate aim for the hours outside overnight, with the same ramp and daily step. 0 is none: overnight leaves the day alone, always uses the usual aim |
| `ops.weekpace_blocks` | none | blocks of hours with an aim each, such as `22-8:56,9-14:64`. When set, they replace the overnight hours and both aims inside them; an hour in no block is left alone, or under always follows the usual aim |

A change reaches running sessions on their next tool call: the hooks cache policy reads
for five minutes, and drop the cache when the store is newer. Once `ops.weekpace_schedule`
is set, the keys above are not read, and the session-start line leaves them out.

## How it fits with the 5h window

`usage5h.py` owns both hooks. The 5h speed bumps speak first; the weekly pace
takes any tool call where they have nothing to say, so an agent never gets two
usage lines at once. `touch ~/.claude/.no-usage5h` mutes both. Events go to
`~/.claude/usage5h/events.jsonl` as `week-nudge` and `week-agent-bump`, each
with the meter, the aim and the burn rate at the time.

## Known limits

- The meter is the statusline's `~/.claude/widgets/.limits.json`, and its
  history is `~/.claude/logs/statusline-ratelimit.log`. The weekly number only
  rises inside one window, so an old reading is treated as a floor and the text
  says "at least". A reading older than 12 hours, or one whose reset has
  passed, says nothing.
- The burn rate is the whole fleet's over the last two hours. With under 15
  minutes of history there is no rate and the text leaves it out.
- It is one meter: the general weekly window.
- An armed `/goal` is a Stop condition and knows nothing of the pace, so a
  session with one may be pushed to keep going after it tries to end its turn.
  Past the aim, the text tells it to end with "Paused by the weekly pace at N%"
  and to repeat that line, doing no work, if it is sent back.
- Agents are told, not stopped. Whether they obey shows in the event log next
  to how far the meter moved afterwards.

Ideas not built yet: `~/.claude/assets/reports/20261215-usage-policy-ideas/IDEAS.md`.
