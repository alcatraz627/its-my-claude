---
brief: s4s (screen share slots) lets agents take turns with this Mac's screen, mouse and keyboard while the owner is away, without asking them each time. Read before any real click, key or focus change.
reader: agent
triggers:
  - tool:s4s
  - topic:screen-share-slots
  - phrase:"gcc:s4s"
  - phrase:"afk time"
related:
  - features/desktop-automation.md
  - GLOSSARY.md
tier: 2
category: features
updated: 2026-12-22
stale_after_days: 90
---

# s4s: screen share slots

One agent at a time holds the screen, mouse and keyboard, until an end it promised. The rest queue. `s4s help` lists the verbs.

```bash
s4s ask --for 10m --why "menu hover test"   # yours at once, or your place in the queue
s4s wait                                    # queued: run it in the background; it ends when the turn is yours
s4s holds                                   # before EVERY click, key or focus change; exit 1 = stop
s4s release                                 # done early
```

## What a turn allows

| | |
|---|---|
| Work the owner already knows about | The turn is the go. It stands in for the confirm in `features/desktop-automation.md` |
| A new kind of work, or anything that sends, deletes, buys or publishes | Still asked for, as always |
| Screenshots, headless browsers, tests that take no focus | Need no turn |
| Launching or relaunching an app with a window or a menu bar icon | Needs a turn: it takes focus from whoever holds the screen |

## Here and away

| | |
|---|---|
| Away | 5 minutes with no input from a person, and no app such as a call or a film keeping the screen on |
| Back | Typing, clicking or scrolling for over 5 seconds. Pauses of 3 seconds or more start the count again |
| Nudged | The pointer moved. You keep the turn; `s4s holds` says so for 30 seconds. Look again and repeat your last small step |

An agent's own clicks are told from the owner's by the program number macOS puts on each event. The owner working through Screen Sharing counts as the owner. Which key was pressed is never read.

## When it is your turn, or stops being

- An offer waits 5 minutes for `take`, `snooze` (once, 5 minutes at most), `down` or `release`. Unanswered, you go last; unanswered twice, you are out.
- `extend` works only in the last tenth of the turn, or its last minute if that is longer. A turn is 30 minutes at most in all.
- The owner coming back, a locked screen, your end time or your own process ending closes the turn. For the first two you are first in the queue for the time that was left.
- When `holds` says no, touch nothing more. Let an install that is already running finish, since it needs no screen.
- Leave it as you found it: the front app, the clipboard and the volume. s4s does not do this for you.

## For the owner

`s4s` shows who has the screen. `s4s stop` ends the turn and empties the queue. Typing for a few seconds does it too. Every change of hands is in `~/.claude/state/s4s/log.jsonl`

## How it runs

`scripts/s4s/s4s` holds the rules; `scripts/s4s/eyes.swift` reports input. The first `ask` starts one watcher, which ends 10 minutes after nobody holds or waits. There is no login item. It listens with the leave of the terminal that asked (Input Monitoring), so an agent whose terminal lacks it is refused. If the watcher stops, `holds` says no.

Tests: `python3 ~/.claude/scripts/s4s/s4s.test.py`

## Not built

- Nothing stops an agent that never asks. A check on the tools that click and type would.
- The microphone and speakers are not reserved separately.
- The screen is never unlocked by an agent, on purpose.
