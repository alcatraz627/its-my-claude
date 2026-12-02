---
brief: Xenon Doctor, the menu bar app that keeps two Stratos Xenon gamepads working with Steam and four games, with one-click repairs. Where it lives (repo folder is named controlelr), how to run it, and the patterns to borrow (per-consumer probes, repair-then-recheck, self-update from GitHub releases).
triggers:
  - tool:xenon-doctor
  - phrase:"xenon"
  - phrase:"gamepad"
  - phrase:"controller"
related:
  - features/macos-menubar-widget.md
tier: 3
category: features
updated: 2026-12-03
stale_after_days: 180
---

# Xenon Doctor

Reader: an agent about to work on Xenon Doctor, or to borrow one of its patterns.

Xenon Doctor keeps two Cosmic Byte Stratos Xenon gamepads working with Steam,
Stardew Valley, Factorio and Undertale. It watches the chain a play session
depends on: the Bluetooth radio, the pad, Steam, and one row per game. Each row
shows green, yellow with one button, or red with one sentence saying what to do.
It is built for one household and one pad model, on purpose.

| What | Where |
|---|---|
| Repo | `~/Code/Personal/controlelr` (the folder name is misspelt; GitHub `alcatraz627/xenon-doctor`) |
| Source | `Sources/XenonDoctor/` |
| Pads | Identified by pencil mark and Bluetooth address in a small registry file |

## Run it

```bash
./build.sh                                  # XenonDoctor.app, ad-hoc signed
.build/release/XenonDoctor --self-test      # parser, pad lookup, classifier
./release.sh                                # the zip to carry to another Mac
XenonDoctor --status                        # every row as text
XenonDoctor --repair K                      # one repair, then the whole chain again
```

## Borrow from it

- **Probe the path each consumer uses.** Each game row tests the input path that
  game reads: SDL, GameController, or key presses the app makes for it. Green
  means the game can see the pad, not just macOS.
- **Repair, then recheck everything.** Every button reads the whole chain again
  before any row turns green.
- **Self-update from GitHub releases.** `--check-update` and `--update` download
  the zip, swap the app in place and relaunch. Only the first install needs the
  right-click Open step.
- **CLI modes mirror the menu**, so an agent can drive it.

## Read first

`docs/how-it-works.md`, `docs/process.md`, `docs/logging.md`
