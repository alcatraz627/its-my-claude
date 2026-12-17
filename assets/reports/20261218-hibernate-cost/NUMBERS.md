# What holding a cache costs against the 5h window

Measured 2026-12-18 by gcc-work, at weekly-review's request (owner asked both
sessions to weigh hibernate strategies for waits over 1.5 hours).

## The answer

The Claude 5h limit counts tokens at list price, cache reads included at their
discounted rate. So a keep-warm ping costs about a twentieth of a cold rebuild,
and staying warm beats checkpoint-and-stop for every wait a 5h window allows.
The one exception is a spent window: it refuses pings, the cache dies anyway,
and a checkpoint is the cheaper restart.

## Evidence

`ping-test.py` bins every gap between two 5h readings
(`facts/history/claude.five_hour.jsonl`, 158 readings over about 12 hours) into
10-minute stretches, totals the tokens every transcript spent in each, and fits
the percentage rise against one number at a time:

| Model of the limit | r2 | 1% of the window |
|---|---|---|
| list-price dollars | 0.84 | about $2.00 |
| raw tokens | 0.54 | about 6.4M tokens |
| tokens without cache reads | 0.42 | about 113k tokens |

List price explains the rises clearly better. It also matches the 2026-10-22
reading of about $1.90 per point (`assets/reports/20261022-0243-adversarial-review/RECOMMENDATIONS.md`).

`ping-cost.py` prices keep-warm's own ping log (`keepwarm/events.jsonl`,
`ping-health` rows) at Opus 5.5 list price:

| Ping | Count | Median cost | p90 | Median cache read |
|---|---|---|---|---|
| warm | 1,140 | $0.099 (0.05 point) | $0.145 | 472k |
| cold | 2 | $1.95 (1 point) | $3.67 | 100k read, 241k written |

A 5h window's longest wait is four or five pings, about 0.25 of a point, against
about 1 to 2 points for one cold rebuild of a 400k+ context.

## What changed

- `scripts/usage/usage5h.py`: `halts()` checkpoints only when the window is spent
  (98% or more), the reset is an hour or more away, and the context is large.
  Before, any reset two hours off checkpointed a large session, which is the
  costliest path. Tests updated; a mutation that drops the spent check turns two
  tests red.
- `features/usage-speedbumps.md`: the strategy section and the reason.

## Left for keep-warm

`keepwarm.py` budgets a ping at `PING_COST_PCT = 0.75` (with a margin of 3) when
deciding `window_dump`. The warm median is 0.05. That constant is priced like a
cold ping, so keep-warm dumps far earlier than the window needs. Not changed
here; sent to weekly-review.
