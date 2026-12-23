---
brief: s4s (screen share slots) lets agents take turns with this Mac's screen, microphone, speakers, webcam and Android emulator, without asking the owner each time. Read before any real click, key or focus change, and any recording or playback. Heavy work never waits.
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
updated: 2026-12-23
stale_after_days: 90
---

# s4s: screen share slots

A turn names what it needs and when it ends. Turns that clash never run together; the rest queue. `s4s help` lists the verbs, `s4s VERB -h` one verb, `s4s examples` worked commands.

```bash
s4s ask --for 10m --why "menu hover test"   # yours at once, or your place in the queue
s4s wait                                    # queued: run it in the background; it ends when the turn is yours
s4s ask --for 3m --needs mic --why "record a test phrase"      # only what you need, not the screen
s4s run --for 8m --needs emulator --why "app tests" -- make test      # one command: waits, runs it, gives the turn back
s4s holds                                   # before EVERY click, key or focus change; exit 1 = stop, also when your turn is only for a build
s4s ask --for 10m --at 18:30 --why "widget round"   # book it for later, up to 12 hours ahead
s4s release                                 # done early
```

A booking holds up nobody before its time. The owner sees it in the menu bar for the last 2 hours, so book a screen turn as soon as you know you will need one.

## Needs

`--needs` takes a list; without it the need is `screen`.

| Need | For | Clashes with | Waits for |
|---|---|---|---|
| `screen` | Mouse, keyboard, what is in front | `screen`, `still`, `apps` | Owner away, screen unlocked |
| `still` | The desktop left alone by everyone else | `screen`, `still`, `apps` | Owner away |
| `apps` | Opening or restarting an app | `screen`, `still`, `apps` | Owner away |
| `mic` | Recording, with nobody else making sound | `mic`, `speaker` | Owner away |
| `speaker` | Playing sound out loud | `speaker`, `mic` | Owner away |
| `webcam` | The camera | `webcam` | Owner away |
| `emulator` | The Android emulator, one at a time | `emulator` | |
| `heavy` | Most of the memory or processor. Optional: it starts at once, and the light shows it | | |
| `unlocked` | An unlocked screen, touching nothing | | Screen unlocked |
| `whole` | A step that must not be cut in half, such as an install | | |

`sound` is short for `mic,speaker`, and `devices` for `mic,speaker,webcam`. Ask for the fewest that do the job: a turn on the microphone alone runs beside somebody else's turn on the screen.

A turn does not give macOS's own permission for the microphone or camera. If a question for that comes up, only the owner can answer it: release the turn and ask them. When a turn on a device ends, stop the recording or the sound at once, since an open microphone reads as the owner being here.

An agent that could run but for somebody else keeps its place against those behind it.

## One command

`s4s run --for TIME --why TEXT [--needs LIST] -- COMMAND` is the way for a command that needs the emulator, the sound or the screen, since the turn ends when the command does. A build, suite or model run needs no turn: start it in the background.

- Its exit code is the command's. 124 means the turn ended first, and the command and everything it started were stopped. With `whole` it gets the 2 minutes first, unless the owner pressed Stop.
- A second command beside one that waits has a turn of its own, shown as `name+2`. Neither takes the other's place, and `s4s ask` is refused while your command waits.
- A command that runs over keeps its turn, 5 minutes at a time, up to the limit: 30 minutes, or 90 when it needs nothing of the owner's (`heavy`, `emulator`).
- `--for` is what the others are told, so keep it honest.
- Inside a turn you already hold it uses that turn and leaves it yours.
- Killed with `kill -9`, it gives the turn back but cannot stop the command.

## In a script

| | |
|---|---|
| Exit | 0 yes or done, 1 refused, 2 typed wrong. `run` gives the command's own |
| Streams | The answer is on stdout. Notes and errors are on stderr; `-q` drops the notes |
| `--json` | One object on every verb but `run`: `ok`, then `turn` (`yours`, `queued`, `booked`, `none`), `until` and `needs`, or `error` and `exit`. `holds` gives `left` in seconds |
| A word or option the verb does not take | Refused, never skipped |

## What a turn allows

A turn won while the owner is away is their go, a blanket one (owner, 2026-12-22). Do not ask again for each continuation, and do not use the confirm in `features/desktop-automation.md`.

It covers use of the Mac. Deleting, sending, buying and publishing keep their own rules. Screenshots, headless browsers and tests that take no focus need no turn.

## The light

While anybody holds or waits, a light sits in the menu bar (`scripts/s4s/light/`). It shows which things are in use, and its panel says who, why, until when, and what comes in the next 2 hours.

| It looks like | Meaning |
|---|---|
| A glowing coal with symbols | An agent has the mouse and keys, microphone, speakers, camera, apps or emulator. One ring goes out for each press it makes |
| A dashed outline | A turn is coming: its time when booked, a walking figure when it waits for the owner to leave |
| A faint chip | Heavy work only |
| Red | An agent is clicking or typing with no turn. Shown for a minute, with the program it used |

**Hand over now** in the panel, or `s4s go`, is the owner saying they are leaving: the next turn starts without the 5 minutes. Only the owner can.

The watcher starts it and it quits by itself, so there is no login item. It is built on this Mac the first time. `s4s light off` keeps it away. It reads `state.json` once a second and costs about 0.1% of a core.

An agent that never asks is seen only while the watcher runs, which is while anybody holds or waits and for 10 minutes after.

## Here and away

| | |
|---|---|
| Away | 5 minutes with no input from a person, no app using the microphone, and no app such as a call or a film keeping the screen on |
| Back | Typing, clicking or scrolling for over 5 seconds. Pauses of 3 seconds or more start the count again |
| Joined | A click or key from a person, then within a minute a call or a film that is nobody's turn. Back, however short the clicking |
| Nudged | The pointer moved. You keep the turn; `s4s holds` says so for 30 seconds. Look again and repeat your last small step |

An agent's own clicks are told from the owner's by the program number macOS puts on each event. The owner working through Screen Sharing counts as the owner. Which key was pressed is never read.

**The camera**, off until the owner runs `s4s camera on` in their own terminal: as a turn on the desk is about to start, one picture is checked on this Mac for a face and thrown away. A face means here, and the 5 minutes start again. It can only hold a turn back. macOS gives the leave to the whole terminal app, so every program run there could then use the camera; `s4s camera off` stops s4s only, and System Settings, Privacy, Camera takes the leave back.

## When it is your turn, or stops being

- An offer waits 5 minutes for `take`, `snooze` (once, 5 minutes at most), `down` or `release`. Unanswered, you go last; unanswered twice, you are out.
- `extend` works only in the last tenth of the turn, or its last minute if that is longer. A turn is 30 minutes at most in all.
- The owner coming back, a locked screen, your end time or your own process ending closes the turn. For the first two you are first in the queue for the time that was left. The owner coming back ends only turns that need them away.
- Let go of every modifier key you press. When the screen changes hands `s4s` releases any still down (⌘ ⇧ ⌥ ⌃ fn) and logs who left them as `keys_left_down`. With the owner back it releases only what a program holds.
- When `holds` says no, touch nothing more. With `whole` you have 2 minutes to finish the step without the screen while the others wait; then `s4s release`.
- The pointer goes back to where it was before your turn, unless the owner is back. The front app, the clipboard and the volume are yours to put back.

## Driving the screen without surprises

From the first night, each seen for real:

- Before typing, check which text box has the cursor, not only which app is in front.
- macOS can put Finder in front for a moment by itself. Check the front app before each key.
- A shortcut is ⌘ down, the key, ⌘ up. A key sent with only a flag leaves ⌘ held.
- `cliclick` drops the mouse-up when it is its last action: add `w:200`.
- Read another app through accessibility. `osascript` puts up a permission question only the owner can answer.

## For the owner

`s4s` shows who has the screen, what keeps you counted as here, and who loads the Mac once more than half of it is in use. `s4s stop` ends every turn and empties the queue; an agent that types it is refused, and gives its own turn back with `s4s release`. Typing for a few seconds does it too. Every change of hands is in `~/.claude/state/s4s/log.jsonl`

## How it runs

`scripts/s4s/s4s` holds the rules; `scripts/s4s/eyes.swift` reports input. The first `ask` starts one watcher, which ends 10 minutes after nobody holds or waits. There is no login item. It listens with the leave of the terminal that asked (Input Monitoring), so an agent whose terminal lacks it is refused. If the watcher stops, `holds` says no. After a change to `s4s` the watcher restarts itself on the new version once nobody holds a turn.

Tests: `python3 ~/.claude/scripts/s4s/s4s.test.py`. The light: `gcc-s4s-light --self-test`, and `--snapshot DIR` draws every state on dark, light, warm and cool menu bars (the program is in `~/.claude/state/s4s/Agent Light.app`)

## Not built

- Nothing stops an agent that never asks. A note tells it when another agent has or waits for the screen, and once a session when it presses keys with nobody there (`scripts/hooks/guard-s4s-turn.py`; mute: `touch ~/.claude/.no-s4s-turn-note`). Presses from inside a script are seen only by the light, while the watcher runs.
- No turns, lanes or bookings for the processor. Heavy jobs start at once and slow down only while the owner has claimed the Mac: `zrecover mine`, in `features/zrecover.md`.
- Whether the owner's phone is near is not read.
- The screen is never unlocked by an agent, on purpose.
