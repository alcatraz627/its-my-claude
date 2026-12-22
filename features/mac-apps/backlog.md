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
updated: 2026-12-22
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
| 1 | First click and icon click, in every app | A panel that needs two clicks, or reopens when its icon is clicked, reads as broken. Switchboard and sys-monitor have both fixes. A search on 2026-12-22 found neither in Audio Doctor, ntfsutil, Xenon Doctor or i-dream widget2; try each by hand first, since a panel built another way may not need them | `windows.md` "Three click faults"; switchboard-mac `Sources/AnchoredPanel.swift` `onIcon`, `Sources/Kit.swift` `ScaledRoot` |
| 2 | `SidePopup` module | Rule and schedule editors open beside the panel, the row stays in sight | switchboard-mac `Sources/SidePopup.swift`; it leans on Switchboard's kit parts, so split the window from the look |
| 3 | `AnchoredPanel` module | Every app hand-copies the panel under the icon, and each copy has had its own click faults | switchboard-mac `Sources/AnchoredPanel.swift`, ntfsutil `app/Sources/StatusPanel.swift` |
| 4 | `KeyMap` module | One key set, rebinding and the key list, in place of six copies | `keyboard.md`; switchboard-mac `Sources/Keys.swift`, `Sources/KeyBinds.swift` |
| 5 | `Search`, `CommandPalette` modules | Same search behaviour everywhere | `keyboard.md`; switchboard-mac `Sources/Actions.swift` |
| 6 | `Tokens`, `Motion` modules | Colour, type, spacing and durations from one place | `design.md`, `motion.md`; switchboard-mac `Sources/DesignKit.swift`, `Sources/Motion.swift` |
| 7 | `SettingsWindow` scaffold with its About page | Each app builds it by hand today | `settings.md`; sys-monitor `Settings/` |
| 8 | `Rehearsal` module | Finds faults that need a sequence, with no mouse or keyboard taken | sys-monitor `Preview/Rehearsal.swift`, `verify.md` last section |
| 9 | `SingleInstance` module | A second launch shows the first | ntfsutil `takeSingleInstanceLock` |
| 10 | `Headless` module | `--dump`, `--snapshot`, `--self-test` wired once | `verify.md` |
| 11 | `LoadingLadder`, `HintLine`, `Tooltip` modules | Waits and tips in one shape | `copy.md` |
| 12 | `Dashboard` scaffold, `Graph` module | i-dream's window and its cluster map, for the next app that needs one | `windows.md`, `viz.md` |
| 13 | `mac-live-check.sh <app>` | The live Dock round is a page of steps done by hand | `verify.md` "The live round" |
| 14 | Switchboard signs without `--deep` | It cannot carry a desktop widget until then | `widgets.md` "Signing order" |
| 15 | Text editor, card, sidebar list, logging view, crash recovery | Planned 2026-12-03, no app is waiting on them | `kit.md` |
| 16 | Bring the other five apps' kit copies up to date | `ResizeEdge` is in Switchboard's copy only; none of the five has a window that needs it, so sync each when it is next built | `scripts/kit-sync.sh <app root>` in the kit |
| 17 | `BoxPanel` module: a non-activating panel people type in | Four faults no picture shows: the box opens without the cursor, a typed space then presses a focused button, ⌘Z and ⌘V do nothing, and a right click on selected words shows macOS's own menu | local-models `dictation/app/windows.swift` `Panel` (`takeCursor`, `edit`, `sendEvent`, `words(at:)`) |
| 18 | A time limit on every command an app runs | Without one, a command that hangs leaves the app waiting for ever, with no word of it on screen | local-models `dictation/app/dictate.swift` `answer` |
| 19 | Search in `SettingsKit.Shell` | `settings.md` draws a search box and the kit's shell has none, so an app with search builds its own sidebar | local-models `dictation/app/pages.swift` `Finder`, `Matches` |

Needs the owner: a GitHub home for `claude-mac-kit`. The repo on this Mac is the only copy.

## Done

| Date | What | Where |
|---|---|---|
| 2026-12-22 | `ResizeEdge`: a floating window's edge is wide enough to catch, and glows | claude-mac-kit `dcf43ef`; `windows.md`, `verify.md`; first used by Switchboard's desktop windows |
| 2026-12-22 | Settings window contents: About, live header card, size and appearance, previews | `settings.md` |
| 2026-12-22 | Desktop widgets without Xcode | `widgets.md`, sys-monitor `Widget/` |
| 2026-12-11 | `AppMenu`, `DockPresence`, `VisualEffect` | claude-mac-kit `b1966be` |
