---
brief: "Appetite is the owner's say over how much agents spend and on what: leans, the sub-agent settings and the seat-mix planner. How it fits with the 5-hour and weekly pacing and with keep-warm, and where each part is set."
triggers:
  - topic:appetite
  - topic:seat-mix
  - tool:seat-mix.py
  - phrase:"sub-agent effort"
related: [features/leans.md, features/keepwarm.md, features/usage-speedbumps.md, features/usage-weekpace.md, rules/model-tier-routing.md]
tier: 2
category: features
updated: 2026-12-18
stale_after_days: 90
---

# Appetite

Appetite is how you tell agents what you want them to spend on. You set it once, in the
Appetite tab of Switchboard, and every session hears it before it picks a model or hands
work to a sub-agent. It advises and never blocks: an agent weighs it against the job and
says so when the job needs something else.

Four other parts decide *when* agents spend, and keep-warm decides how long an idle
session stays ready. This page shows how they fit together.

```
 what to spend on (Appetite)           when to spend (pacing)
 ┌──────────────────────────┐          ┌──────────────────────────┐
 │ leans: more / less of X  │          │ weekly pace: ease off    │
 │ sub-agent model, effort, │          │   near your aim          │
 │   team size              │──plan──▶ │ 5-hour zones: amber, red,│
 │ seat-mix.py turns these  │          │   brake; nearest done    │
 │   into one seat plan     │◀─tightens│   finishes first         │
 └──────────────────────────┘          └──────────────────────────┘
              │                                     │
              ▼                                     ▼
        each session ─────── idle ──────▶ keep-warm: ping the cache,
                                          dump before it goes cold
```

## The parts you set

| Part | What it says | Set in |
|---|---|---|
| Leans | More or less of a model, a family, or a way of working ("several sub-agents at once"), with your words and an optional condition | Appetite tab, the rows under each heading |
| Rules on a lean | When a lean changes: above a meter, near a reset, at night, on one account | Appetite tab, a row's chevron |
| Sub-agent model | The model a sub-agent gets when nothing calls for another (default Sonnet) | Appetite tab, How they work |
| Biggest team | How many sub-agents one workflow may run: small under 5, medium under 12 | Appetite tab, How they work |
| Sub-agent effort | Lean, balanced or thorough (policy `ops.seat_effort`, default balanced) | The policy store; Switchboard row to come |

Leans are told to a session when it starts and again when a lean or a meter changes what
applies. Sub-agents do not hear them; the session that sends them does.

## Planning a set of sub-agents

Before sending more than one sub-agent, a session asks the planner:

```bash
python3 ~/.claude/scripts/pol/seat-mix.py 4 --unclear 2 --judgment 0
```

It answers with a model and an effort per seat, and how many may run at once:

| The seat's task | Balanced | Lean | Thorough |
|---|---|---|---|
| A goal open to reading (design, audit, anything vague) | Sonnet high | Sonnet medium | Sonnet high |
| Clear, bounded work | Sonnet medium | Sonnet low | Sonnet high |
| A call to judge or plan | Opus medium | Sonnet medium | Opus medium |

With Opus as the usual sub-agent, open goals go to Opus and clear work stays on Sonnet.

So four seats with two unclear goals come out as two Sonnet high and two Sonnet medium,
and a judge with two unclear goals as Opus medium and two Sonnet high.

The plan tightens by itself:

- **Leans.** Leaning against Opus, or asking to be asked first, gives a judge to Sonnet at
  high, and gives every seat to Sonnet when Opus is the usual sub-agent. Leaning against several at
  once runs them two at a time.
- **The 5-hour window.** In amber every seat steps down one, Opus gives way to Sonnet and two run at once. In red one
  runs at a time, and at the brake none start.
- **Team size.** More seats than Biggest team allows gets a note to merge some.

Reviews follow the same appetite. Opus is welcome while the week is roomy; past 80% of the week (95% through 2027-01-05) they go to
Sonnet or Codex, and an Opus seat needs your yes first (`rules/contain-subagent-token-sprawl.md`).

## Pacing: when agents spend

The **weekly pace** eases agents off as the week's meter nears your aim. They finish work
that is close and park work that is not. Guide: `features/usage-weekpace.md`.

The **5-hour window** has three zones you set: amber, red and brake. As it fills, agents
slow down together. Near the top, the session closest to done finishes first and the rest
wait, then wake six minutes apart after the reset instead of all at once. Guide:
`features/usage-speedbumps.md`.

## Keep-warm: an idle session

When a session goes idle, keep-warm holds its prompt cache so your next message is cheap.
It pings before the cache goes cold, at most a set number of times, and writes a checkpoint
before it lets go, so you come back to either a warm session or a `/core-dump`. When you
say you are away, the session finishes its own work, writes one checkpoint and stops; nothing
warms after that. Keep-warm judges each session alone. Guide: `features/keepwarm.md`.

Keep-warm spends from the same windows as the work. Its pings stop once usage passes the
background stand-down level (`ops.usage_gate_pct`, 90% by default). When you are away and
the 5-hour reset is under two hours off with the window 80% used, the hold becomes a
hibernation: the session waits for the reset and then carries on.

## Where to look

| Question | Where |
|---|---|
| What agents hear now | `python3 ~/.claude/scripts/pol/leans.py say` |
| A seat plan for this moment | `python3 ~/.claude/scripts/pol/seat-mix.py N --unclear K --judgment J` |
| The 5-hour zone and who finishes first | `python3 ~/.claude/scripts/usage/usage5h.py status` |
| What keep-warm will do next | `python3 ~/.claude/scripts/keepwarm/keepwarm.py plan` |
| Every rule in one list | Switchboard, Settings, Usage and rules |
