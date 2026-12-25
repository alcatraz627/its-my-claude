---
brief: The running list of what is still to build or fix in the shared Mac app standard (gcc::mac) and its kit. Drain it whenever the owner asks to update gcc::mac; add to it whenever a Mac app teaches something every app should have.
triggers:
  - topic:mac-apps
  - phrase:"update gcc::mac"
  - phrase:"gcc::mac backlog"
  - tool:ClaudeMacKit
related:
  - features/mac-apps/README.md
  - features/mac-apps/kit.md
tier: 3
category: features
reader: agent
updated: 2026-12-24
stale_after_days: 60
---

# gcc::mac backlog

Owner, 2026-12-22: "lets keep a running list of future build todos and mark them
as we do them so it can act as a backlog to be drained whenever asked to update
gcc::mac".

## How to use it

- **Asked to update gcc::mac:** take the open rows from the top, finish each one,
  move it to Done with the date and commit. Stop when the rows left need the owner,
  and say which.
- **A Mac app gets a fix or a part that every app should have:** add a row in the
  same turn, even when the fix ships in that app today.
- **A row is done** when the code is in ClaudeMacKit (or the guide says what to
  do), a guide names it, `verify.md` has a check for it when a person could miss
  it, and one app uses it.
- Order is by what the owner meets most. Never delete a row: a dropped one moves to
  Done as `dropped` with the reason.

## Open

| # | What | Why | Start from |
|---|---|---|---|
| 1 | First click, in the apps not tried by hand | The icon click is fixed in five apps, checked with the real pointer on 2026-12-23. i-dream's own fault, another app coming forward in the middle of a click, was found and fixed that day. Dictation has no icon. Whether a row's first click counts was tried by hand only in Switchboard and sys-monitor | `windows.md` "Five click faults"; the kit's `OutsideClick`; switchboard-mac `Sources/Kit.swift` `ScaledRoot` |
| 7 | Move Switchboard onto `SettingsKit` | It built these parts before the kit had them, so a fix has to be made twice | sys-monitor did it on 2026-12-23: `Sources/sys-monitor/Settings/SettingsView.swift`, and its commit has the list of what had to survive |
| 16 | Bring Switchboard's kit copy up to date, and sign it with `app_sign` | Its session has taken this (23 December 2026). It lacks `OutsideClick`, `SingleInstance`, `KitCommand` and `Widget/sign.sh`. Its own `Command` is where `KitCommand` came from, so it can drop that copy | `scripts/kit-sync.sh <app root>` in the kit |
| 21 | Bring the kit's `0bb23db` and `99c7e3c` into Audio Doctor, NTFSUtil and Xenon Doctor at their next release | A panel closed when a button on its own question was pressed, and page names were cut at large text. sys-monitor 1.15.0 has both | `scripts/kit-sync.sh <app root>` in the kit, then the app's suites |
| 22 | Place sys-monitor's This Mac widget on the real desktop and click it | Drawn pictures of all three sizes were read; the desktop was not | `widgets.md` "Proving it", steps 3 and 4 |
| 23 | Move sys-monitor's "a build gives way to the installed copy" into the kit's `SingleInstance`, and give it to Audio Doctor | After the restart of 2026-12-25 both login entries pointed at build copies: sys-monitor's opened the repo copy, and Audio Doctor's a deleted one, so it did not start at all | sys-monitor `Sources/sys-monitor/Shell/SingleInstance.swift`, `better(than:)` and `gaveWay()`; `--here` keeps a build |

## Done

| Date | What | Where |
|---|---|---|
| 2026-12-24 | How to build a 3D view, a widget that shows a drawn picture, the lid's angle, and four checks that misled | `viz.md`, `widgets.md`, `recipes.md` R8, `verify.md`; from sys-monitor 1.12 to 1.14 |
| 2026-12-24 | `OutsideClick` leaves a question asked from the panel alone (was row 20) | claude-mac-kit `0bb23db`, with a test; not yet tried on the real screen. Audio Doctor uses it and gets it at its next sync; NTFSUtil has its own check |
| 2026-12-24 | Settings page names stay whole with large text | claude-mac-kit `99c7e3c`; Xenon Doctor 0.9.0, the others at their next sync |
| 2026-12-24 | Four faults no made-up picture shows | `verify.md` "What only the real screen shows" |
| 2026-12-23 | One command that says what an app costs and which function is doing it | claude-mac-kit `tools/perf-check.py`; `perf.md` "An app is slow or hot" |
| 2026-12-23 | Kit copies of i-dream and Dictation up to date (part of row 16) | i-dream signs with `app_sign` and uses `SingleInstance`. It keeps its own panel, which also closes when another app comes forward. Dictation keeps the certificate it had, because a new one would ask the owner for both permissions again. It has five sizes, and its size is kept by name |
| 2026-12-23 | sys-monitor on `SettingsKit` (half of row 7) | sys-monitor `Settings/`; its own sidebar, search, size, About, release notes and update check are gone |
| 2026-12-23 | `KitMotion` (half of row 6) | claude-mac-kit 0.7.0; sys-monitor, Audio Doctor, NTFSUtil, Xenon Doctor. NTFSUtil moved with Reduce Motion on until then |
| 2026-12-23 | `KitRehearsal` (was row 8) | claude-mac-kit 0.7.0; `--rehearse` in sys-monitor, Audio Doctor, NTFSUtil; `verify.md` |
| 2026-12-23 | The live round as a tool (was row 13) | claude-mac-kit `tools/live-check.swift`; `verify.md` "The live round" |
| 2026-12-23 | `KeyMap` (was row 4): dropped | The shared keys now come with the parts that answer them: `AppMenu` (⌘Q ⌘H ⌘W ⌘M), `Shell` and `TopBar` (⌘1-9, ⌃Tab, ⌘, ⌘F ⌘K ⌘G ⌘[ ⌘] ⌘+ ⌘− ⌘0), `HangingPanel` (Esc, arrows). Only Switchboard and Xenon Doctor let a key be changed, and their tables have different shapes. Back when a third app rebinds |
| 2026-12-23 | `Search`, `CommandPalette` (was row 5): dropped | Settings search is built. Outside Settings only Switchboard has a palette and only Switchboard and sys-monitor search a list, each in its own way. Copy from switchboard-mac `Sources/Actions.swift` |
| 2026-12-23 | `Tokens` (other half of row 6): dropped | Text sizes are `SettingsKit.Size`. Colours are each app's own on purpose, as its banner is |
| 2026-12-23 | `Headless` (was row 10): dropped | Five apps draw pictures in about 15 lines each, and what differs is what each waits for. The flags' names are the shared part, and `verify.md` has them |
| 2026-12-23 | `SidePopup` (was row 2), `BoxPanel` (was row 17), `Dashboard` and `Graph` (was row 12): dropped | One app uses each: Switchboard, Dictation, i-dream. Copy from there: `windows.md` "The side popup", local-models `dictation/app/windows.swift` `Panel`, i-dream `tools/widget2`. Each comes back as a row when a second app wants it |
| 2026-12-23 | `LoadingLadder`, `HintLine`, `Tooltip` (was row 11), and the five of row 15: dropped | No app waits for them. The words and timings are in `copy.md`, and a hint line is ten lines in each app's own type |
| 2026-12-23 | `ResizeEdge` for a panel's foot, and sys-monitor's panel on it | claude-mac-kit 0.6.0; `windows.md` "The resize edge" |
| 2026-12-23 | Search in `SettingsKit` (was row 19), in the sidebar and in `TopBar` | claude-mac-kit 0.6.0; Audio Doctor, NTFSUtil, Xenon Doctor; `settings.md` |
| 2026-12-23 | Five text sizes in `SettingsKit` (was row 20) | claude-mac-kit 0.6.0; the same three apps. Theme variants dropped: only i-dream has any, and its own row draws them. They come back when a second app has variants |
| 2026-12-23 | `HangingPanel` (was row 3) | claude-mac-kit 0.5.0; Audio Doctor, NTFSUtil, Xenon Doctor, the s4s light. Switchboard and i-dream have their own until they sync |
| 2026-12-23 | `SingleInstance` and `KitCommand` (were rows 9 and 18) | claude-mac-kit `c539edf`; Audio Doctor, NTFSUtil, Xenon Doctor. sys-monitor keeps its own two, which also know a headless run |
| 2026-12-23 | One signing certificate for the apps (was row 21), so macOS keeps its permissions across builds | claude-mac-kit `Widget/sign.sh`, `scripts/signing-cert.sh`; Audio Doctor, NTFSUtil, sys-monitor; `setup.md` |
| 2026-12-23 | A GitHub home for the kit, a repo of its own | https://github.com/alcatraz627/claude-mac-kit |
| 2026-12-23 | `TopBar`: Settings and About as tabs of the app's one window | claude-mac-kit; Audio Doctor 0.3, NTFSUtil 1.5, Xenon Doctor 0.7; `windows.md` |
| 2026-12-23 | `WidgetHost`, `WidgetParts`, `build.sh`: desktop widgets with buttons, without Xcode, that survive an update | claude-mac-kit; eleven widgets in six apps; `widgets.md` |
| 2026-12-23 | `AppCost`: every app shows what it costs, measured by sys-monitor | claude-mac-kit; `perf.md` |
| 2026-12-23 | `OutsideClick` also hears a click in the app's own window; `FirstFocus` for panels | claude-mac-kit `9a9ff05`; `windows.md` |
| 2026-12-23 | Switchboard signs without `--deep` (was row 14) | dropped here: its own session has it, with the widget ideas |
| 2026-12-23 | `SettingsKit`: the Settings window's contents (was row 7) | claude-mac-kit; first used by Audio Doctor, NTFSUtil and Xenon Doctor |
| 2026-12-23 | `BannerView`, and a banner of its own for each app | claude-mac-kit `33efe8d`; `settings.md` |
| 2026-12-23 | `OutsideClick`: a click on the icon closes the panel and leaves it closed (part of rows 1 and 3) | claude-mac-kit `4456681`; `windows.md` |
| 2026-12-23 | The hover card opens in Audio Doctor, NTFSUtil and Xenon Doctor; it never had | `recipes.md` R3 |
| 2026-12-22 | `ResizeEdge`: a floating window's edge is wide enough to catch, and glows | claude-mac-kit `dcf43ef`; `windows.md`, `verify.md`; first used by Switchboard's desktop windows |
| 2026-12-22 | Settings window contents: About, live header card, size and appearance, previews | `settings.md` |
| 2026-12-22 | Desktop widgets without Xcode | `widgets.md`, sys-monitor `Widget/` |
| 2026-12-11 | `AppMenu`, `DockPresence`, `VisualEffect` | claude-mac-kit `b1966be` |
