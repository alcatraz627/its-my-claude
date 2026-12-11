---
brief: NTFSUtil, the menu bar app and CLI that mounts external NTFS drives read-write on macOS only when checks pass. Where it lives, how to run it, and the patterns to borrow (anchored translucent panel, root helper behind one sudoers line, fixture snapshots per state).
triggers:
  - tool:ntfsutil
  - phrase:"ntfs"
  - phrase:"NTFSUtil"
related:
  - features/mac-apps/README.md
tier: 3
category: features
updated: 2026-12-03
stale_after_days: 180
---

# NTFSUtil

Reader: an agent about to work on NTFSUtil, or to borrow one of its patterns.

NTFSUtil mounts external NTFS drives read-write on macOS. It writes to a drive
only when the driver has passed a self-test and the drive is healthy. It has two
faces:

- a bash CLI (`ntfsutil rw`, `ro`, `off`, `selftest`)
- a Swift menu bar app that mounts drives when they are plugged in and unmounts
  them before sleep

| What | Where |
|---|---|
| Repo | `~/Code/Personal/ntfsutil` (GitHub `alcatraz627/ntfsutil`, v1.2) |
| App source | `app/Sources/` (single-module `swiftc`, no Xcode) |
| Root helper | `root/ntfsutil-root`, installed to `/Library/PrivilegedHelperTools/ntfsutil/` |
| Installed app | `~/Applications/NTFSUtil.app`, LaunchAgent `io.github.alcatraz627.ntfsutil` |
| Owner's stakes | The primary backup drive is NTFS. Never run a repair (`ntfsfix` without `-n`). |

## Run it

```bash
ntfsutil app install       # build, install, start at login
ntfsutil install-helper    # one password: root helper + sudoers line + root self-test
ntfsutil doctor            # what is in place and the fix for each
```

Tests: `tests/helper.sh`, `tests/cli-parity.sh`, `tests/scenarios.sh`, `tests/live-app.sh`,
and `NTFSUtil --probe-engine` (the decision table).

## Borrow from it

- **Anchored translucent panel.** `StatusPanel.swift` has `AnchoredPanel` (flush
  under the icon, no popover arrow), `VisualEffect` with `state = .active`, and
  the hover card. See `features/mac-apps/design.md`, "Translucency".
- **Root work behind one sudoers line.** A root-owned script with a fixed verb
  list, run through `sudo -n`, and a receipt bound to the driver's hash.
- **A picture of every state.** `Fixtures.swift` plus
  `--snapshot out.png --fixture <name> --view menu|hover|drives|setup`. This draws
  states that are hard to cause, such as a pulled drive.
- **Scripted scenarios** (`Sim.swift`) drive the real coordinator against image
  files in dev mode.

## Gotcha it paid for

`/var` and `/tmp` are links. The mount table lists `/private/var/...`, so match
mount points by their resolved path.

## Read first

`docs/menu-bar-app.md`, `docs/automatic-mounting.md`, `docs/root-helper.md`,
`docs/safety-model.md`
