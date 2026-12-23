---
brief: One reader for every usage window (policy.sh: fable, codex, astra, the Claude week and the 5 hours, at the lines the owner sets in Switchboard, advisory only), the owner-approved expiring snooze (hook-snooze.sh, scoped, reasoned, listed in the brief), and the lifecycle header the tune-able set carry so hook-health can say whether a hook still earns its fire.
triggers:
  - tool:policy.sh
  - tool:hook-snooze.sh
  - topic:usage-window
  - topic:snooze
  - topic:hook-lifecycle
  - phrase:"snooze this hook"
  - phrase:"quota"
related:
  - rules/model-tier-routing.md
  - features/hook-design.md
  - scripts/ledger/hook-health.sh
tier: 2
category: features
updated: 2026-12-24
stale_after_days: 120
---

# Usage policy, snooze, and hook lifecycle

Three primitives that replace the machine-wide sentinel files for the hooks
whose value depends on a judgment that can drift. Plan and evidence:
`~/Code/Claude/i-dream/.claude/output/20260918-3wk-review/hook-lifecycle-plan.md`.
Mechanical guards (chain guard, safe-delete, secret reads, credentials) use
none of this; they stay dumb by owner ruling.

## policy.sh: the thresholds, in one place

`bash ~/.claude/scripts/policy.sh fable|codex|astra|general|5h [--json]` prints
`TIER<TAB>detail`; exit 0 OK or UNKNOWN, 1 WARN, 2 STRONG.

Each line is a policy key the owner sets in Switchboard; the number is its default.

| lane | WARN above | STRONG above | who reads it |
|---|---|---|---|
| fable | `ops.fable_warn_pct` 80: say in the Model Plan what fable buys | `ops.fable_strong_pct` 90: prefer not; ask the owner in one line if worth it | guard-model-tier on any fable dispatch |
| codex | `ops.codex_warn_pct` 80: weigh whether this review is worth the quota | none; seats stop at `ops.codex_gate_pct` | codex-gcc at seat start |
| astra | `ops.astra_warn_pct` 80: say what astra buys over sol | `ops.astra_strong_pct` 90: ask the owner. Set it below `ops.codex_gate_pct`, or it is never heard | review-lane, premium reviews |
| general | `ops.usage7d_warn_pct` 80: estimate big actions in one line | `ops.usage7d_danger_pct` 90: name the cost, get a go; snoozable per session only | hinters/25-weekly-usage |
| 5h | `ops.usage5h_amber_pct` 80: the same | `ops.usage5h_red_pct` 90: the same | hinters/25-weekly-usage |

The hinter speaks once per 45 minutes per session, and again at once when a window climbs from
WARN to STRONG.

`python3 ~/.claude/scripts/pol/knobs.test.py` sets every usage and model knob two ways and fails
when nothing an agent gets changes. A new knob needs a row there.

Every tier is advisory. The owner's words: "can still run, just advisory,
making the agent not just skip it but actually consider if there is value to
be had." A spent fable or codex quota is fine if it helped; the general window
above 90 is the pinchy one.

## hook-snooze.sh: expiring, scoped, reasoned, owner-approved

```
hook-snooze.sh add <hook|group> --for 3d --scope global|project|session --reason "…" --approved-by owner
hook-snooze.sh check <hook>      hook-snooze.sh list      hook-snooze.sh lift <id>
```

Groups: `reviews`, `fable`, `atone`, `prose`. Ledger `~/.claude/hooks/snooze.jsonl`.

**The agent never writes a snooze on its own.** It asks with AskUserQuestion,
and the option text carries all three fields, in this shape:

> Snooze `prose` (prose-smell, terse-reply, dense-shapes) for **this session**,
> **4 hours**, because you are dictating a spec in your own register and every
> reply trips the gate?  a) yes  b) global instead  c) no

On a yes it runs `add … --approved-by owner --by <sid8>`. The general-window
STRONG tier is snoozable at session scope only. A snoozed hook says so once
per session (`hook_snoozed` in hook-common.sh); the SessionStart brief lists
live snoozes with who, until and why.

## A setting that follows the signed-in account

A limit belongs to one claude.ai account, so a rule on a setting can name it:
`{"account": {"is": "<organization id>", "name": "Work"}}`, or `not` for every
account but that one. It joins with meters, resets and days like any other
condition. The engine is `scripts/pol/when.py`; it reads who is signed in from
`~/.claude.json`.

- A switch counts within a minute, when the scheduler next refreshes the answers.
- Signed out, or with the file unreadable, the plain value stands.
- A session started before the switch still spends from the account it began on.

Switchboard saves these through `Resources/lib/when_board.py settings` and
`settings-apply`, which take Claude's limits and Fable and refuse any other
setting. Only the owner may save a rule. No tab has a control for it yet.

## Lifecycle headers: the tune-able set

persona-suggest, prefer-tmp-py-over-inline, prefer-ripgrep,
no-task-nudge, guard-env-access, prose-smell,
dense-briefing-shapes, declared-ready, guard-duplicate-symbol,
weekly-usage. Each carries:

```
# instrument: heed-writeback <check> | self (<what>) | dry-run | none-yet
# review-by: 2026-10-16
# retire-if: heed-rate < 10% over 200 fires
```

`hook-health.sh` prints them beside fires and heed rate, flags a hook past its
review-by, and marks `none-yet` as UNMEASURED. Nothing retires itself; the
owner reads the table.
