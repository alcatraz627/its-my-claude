---
brief: Audio Doctor, the menu bar app that keeps macOS sound on the owner's preferred devices and explains each switch. Where it lives, how to run it, and the patterns to borrow (AnchoredPanel and hover card, Theme tokens, observe-only dev copy).
triggers:
  - tool:audio-doctor
  - phrase:"audio doctor"
  - topic:coreaudio
related:
  - features/macos-menubar-widget.md
tier: 3
category: features
updated: 2026-12-03
stale_after_days: 180
---

# Audio Doctor

Reader: an agent about to work on Audio Doctor, or to borrow one of its patterns.

Audio Doctor keeps sound on the devices the owner ranked, in that order. It
undoes macOS switching to whatever connected last, and it keeps Bluetooth
headsets in stereo. Every choice it makes comes with a plain reason.

| What | Where |
|---|---|
| Repo | `~/Code/Claude/audio-doctor` (GitHub `alcatraz627/audio-doctor`) |
| Source | `Sources/audio-doctor/`: `Core/` (CoreAudio, Bluetooth), `Policy/` (diagnosis, healer), `UI/` |
| Needs | macOS 14.2+, Command Line Tools |

## Run it

```bash
./build.sh --install              # build, copy to ~/Applications, launch
./build.sh --test                 # policy self-test
./build.sh --dev --observe        # a separate copy that never changes devices
.build/debug/audio-doctor --dump  # devices, formats, which apps use audio
```

## Borrow from it

- **The panel that hangs from the icon.** `UI/StatusController.swift` has
  `AnchoredPanel`: borderless, non-activating, its top edge pinned so it grows
  downward, and it closes on Esc or an outside click. It also has a 0.35 s hover
  card. NTFSUtil copied both.
- **One Theme file.** `UI/Theme.swift` holds a spacing scale, radii, card and
  stroke colours for both appearances, and type sizes. Every view takes its
  measurements from it.
- **An observe-only copy** for development, which explains but never acts.
- **It explains every decision.** Each device shows why it is the one in use.

## Read first

`docs/how-it-works.md`
