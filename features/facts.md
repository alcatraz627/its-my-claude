---
brief: One shared reader for values that are true right now (usage limits first), so tools read a small file instead of each asking the source
triggers:
  - tool:facts
  - topic:usage-limits
  - topic:shared-data
  - phrase:"how much of the week is left"
  - phrase:"add a source"
related:
  - skills/shared/ledger-format.md
  - features/usage-speedbumps.md
tier: 2
category: features
updated: 2026-12-16
stale_after_days: 180
---

# facts: what is true right now

Several tools used to read the same limits in their own way, and some went blind when Codex moved a field. `facts` reads each thing once. Everything else opens the answer.

The ledger keeps what happened. `facts` keeps what is true now.

```bash
facts=~/.claude/scripts/facts/facts
$facts get claude.week          # 61
$facts get claude.week.fable    # 6
$facts list                     # everything, with its age, and any source in trouble
$facts why codex.week           # where it comes from, and the last failure
```

`get` exits 0 for a good value, 3 when there is none (this plan has no 5-hour limit), and 4 when it is not known or too old. Never treat 3 or 4 as zero.

## Reading from another program

Open `~/.claude/facts/now/NAME.json`. Use the value only when all of these hold:

- `shape` is 1
- `state` is `good`
- the time now is before `good_until`

`good_until` already allows for both age and a limit that has reset. A `none` state carries its reason in `why`. After failed reads the state is `unknown`, and the last good value sits under `last` for showing as old, never for deciding.

## Adding a source

Add `scripts/facts/sources/NAME.json`. The reader needs no change.

| Key | What it says |
|---|---|
| `about` | one sentence on what it reads |
| `facts` | the names it finds; `claude.week.*` covers names only known at run time |
| `run` | the command; `./` means beside the declaration |
| `every_min`, `stale_min`, `timeout_s` | how often, when too old, when to give up |
| `rests` | skip reads while nobody types and no agent works |
| `history` | also keep each change in `~/.claude/facts/history/` |
| `shares` | another source may find the same fact; the newest reading stands |
| `pushed` | this source hands readings over with `facts put` and has no command |

The command prints JSON, one entry per fact: `{"codex.week": {"value": 37, "unit": "percent", "resets_at": 1797895278}}`. A value of null with a `why` means there is none. Anything else (no output, missing facts, undeclared ones) counts as a failure.

Then run `facts check` and `facts run NAME`.

## How it runs

The gcc scheduler wakes it every minute, and it reads only what is due. `touch ~/.claude/.no-facts` turns it off. Failures go to `~/.claude/logs/facts.log`.

## Presence stays private

To know when to rest, the reader checks how long ago the keyboard or mouse was used. It never saves that and offers no fact for it. Agents are often left working while nobody is at the Mac, so no other tool should act on it (owner ruling, 2026-12-16).
