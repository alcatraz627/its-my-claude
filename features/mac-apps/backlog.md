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
updated: 2026-12-23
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
| 1 | First click, in the apps not tried by hand | The icon click is fixed in five apps; i-dream was not checked, and Dictation has no icon. Whether a row's first click counts was tried by hand only in Switchboard and sys-monitor | `windows.md` "Three click faults"; the kit's `OutsideClick`; switchboard-mac `Sources/Kit.swift` `ScaledRoot` |
| 2 | `SidePopup` module | Rule and schedule editors open beside the panel, the row stays in sight | switchboard-mac `Sources/SidePopup.swift`; it leans on Switchboard's kit parts, so split the window from the look |
| 3 | `AnchoredPanel` module | Every app hand-copies the panel under the icon, and each copy has had its own click faults | switchboard-mac `Sources/AnchoredPanel.swift`, ntfsutil `app/Sources/StatusPanel.swift` |
| 4 | `KeyMap` module | One key set, rebinding and the key list, in place of six copies | `keyboard.md`; switchboard-mac `Sources/Keys.swift`, `Sources/KeyBinds.swift` |
| 5 | `Search`, `CommandPalette` modules | Same search behaviour everywhere | `keyboard.md`; switchboard-mac `Sources/Actions.swift` |
| 6 | `Tokens`, `Motion` modules | Colour, type, spacing and durations from one place | `design.md`, `motion.md`; switchboard-mac `Sources/DesignKit.swift`, `Sources/Motion.swift` |
| 7 | Move sys-monitor and Switchboard onto `SettingsKit` | Both built these parts before the kit had them, so a fix has to be made twice | `settings.md`; sys-monitor `Settings/`. Needs row 19 first |
| 8 | `Rehearsal` module | Finds faults that need a sequence, with no mouse or keyboard taken | sys-monitor `Preview/Rehearsal.swift`, `verify.md` last section |
| 10 | `Headless` module | `--dump`, `--snapshot`, `--self-test` wired once | `verify.md` |
| 11 | `LoadingLadder`, `HintLine`, `Tooltip` modules | Waits and tips in one shape | `copy.md` |
| 12 | `Dashboard` scaffold, `Graph` module | i-dream's window and its cluster map, for the next app that needs one | `windows.md`, `viz.md` |
| 13 | `mac-live-check.sh <app>` | The live Dock round is a page of steps done by hand | `verify.md` "The live round" |
| 15 | Text editor, card, sidebar list, logging view, crash recovery | Planned 2026-12-03, no app is waiting on them | `kit.md` |
| 16 | Bring the kit copies of Switchboard, i-dream and Dictation up to date, and sign them with `app_sign` | Each lacks `OutsideClick`, `SingleInstance`, `KitCommand` and `Widget/sign.sh` at least. Switchboard's own `Command` is where `KitCommand` came from, so it can drop that copy; Dictation's `answer` still has no limit. Dictation gains most: it asks for the microphone, and an ad hoc build asks again | `scripts/kit-sync.sh <app root>` in the kit |
| 17 | `BoxPanel` module: a non-activating panel people type in | Four faults no picture shows: the box opens without the cursor, a typed space then presses a focused button, ⌘Z and ⌘V do nothing, and a right click on selected words shows macOS's own menu | local-models `dictation/app/windows.swift` `Panel` (`takeCursor`, `edit`, `sendEvent`, `words(at:)`) |
| 20 | Five sizes and theme variants in `SettingsKit.Foot` | `settings.md` "Size" and "Theme variants" ask for them and the kit has three sizes and no variants | i-dream `tools/widget2/Sources/SettingsWindow.swift` `PickStrip`, `LookArt`; `Sources/Kit.swift` `UIScale` |
| 19 | Search in `SettingsKit.Shell` | `settings.md` draws a search box and the kit's shell has none, so an app with search builds its own sidebar | local-models `dictation/app/pages.swift` `Finder`, `Matches` |

## Done

| Date | What | Where |
|---|---|---|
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
