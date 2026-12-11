---
brief: How to prove a Claude-made Mac app change works, and the floor checklist every app meets. Read receipts for audits, the headless flags and what a headless render can and cannot prove, the live round, multi-display test-rig traps, and the three test layers.
triggers:
  - topic:macos-menubar
  - topic:verification
  - phrase:"mac app audit"
  - phrase:"--snapshot"
  - phrase:"lsappinfo"
related:
  - features/mac-apps/README.md
  - rules/exercise-based-verification.md
  - rules/ui-visual-verification.md
tier: 3
category: features
updated: 2026-12-11
stale_after_days: 120
---

# Verify

## Read receipts first

Owner, 2026-12-11: "Do ensure agents don't skip guides and then later make an
excuse for not opening a link they were told to check for an audit".

- An agent told to read a guide or open a link for a build, audit or review
  opens its report with a "Read receipts" section.
- Each named file or link gets one row with a line quoted from it, or
  `NOT OPENED: <reason>`.
- A NOT OPENED row makes the report incomplete.
- The parent rejects a report without receipts and sends it back. It does not
  fill the gap itself.

Check: count the files the brief named; the receipts section has that many
rows.

## Headless flags

Every surface is exercisable without a screen, from the first commit:

- `--dump` prints state as text.
- `--snapshot out.png [--light] [--view <tab>] [--fixture <name>]` renders the
  real SwiftUI view offscreen (`NSHostingView` plus `cacheDisplay`) in a chosen
  `NSAppearance`. Fixtures draw states that are hard to cause (ntfsutil
  `Fixtures.swift`).
- `--self-test` runs the decision logic through every case.

Read each PNG in dark and light before calling a UI change done. A headless
render reports its own process's state (a power assertion it does not hold),
so check live-only state against the running app.

## What a headless render proves

From the 2026-12-11 comparison of headless renders against real captures
(`~/Code/Claude/csync/.claude/output/20261211-mac-apps-headless/report.md`):

| Trust headless for | Needs the real screen |
|---|---|
| Rows, strings, wrapping | Translucency and blur (draws nothing offscreen) |
| Text colours | Title bar, title text and icon |
| Layout and sidebar | Corners and shadow |
| | Switch tint (On reads close to Off in an inactive window) |
| | Tooltips and hover cards |
| | Menu bar, Dock, ⌘Tab, ⌘Q |
| | Real window size, motion |

Lessons from that round:

- Title text and switch tint show correctly only in an **active** window.
  Capture with the window frontmost. Title text was missing in both real
  captures; cause unknown.
- A running app with no window reads UIElement in `lsappinfo`; that proves
  nothing about the Dock switch.
- A second default can hide in the Settings switch's `@AppStorage`
  (`windows.md`).

## The live round

Planned: `mac-live-check.sh <app>` will open a window through accessibility,
read `lsappinfo`, restore settings, and never type. It does not exist yet.
Until it does:

1. `pgrep -lf <App>.app/Contents/MacOS` (which copy is running).
2. Open the main window, frontmost. With the Dock switch on:
   `lsappinfo info -only applicationtype <App>` reads Foreground; close the
   window, it reads UIElement. Restore the owner's stored setting after.
3. Close by script needs the app frontmost first:

```bash
osascript -e 'tell application "System Events" to tell process "<App>" to set frontmost to true' -e 'tell application "System Events" to tell process "<App>" to click menu item "Close" of menu 1 of menu bar item "Window" of menu bar 1'
```

4. Screenshot the panel and window with live data and read them.

Desktop automation rules apply: confirm before stealing focus, stop on any
failure (`features/desktop-automation.md`).

**Done means used** (owner, 2026-12-03, after an i-dream-bar showing "status
exited 9" was reported done): open the main surface on the real screen and read
it with live data. A menu or Dock check proves the wiring, not the app.

## Test-rig traps on multi-display Macs

- `NSScreen.main` may be an asleep display; a window centred there is
  invisible. Centre on the cursor's screen (`windows.md`).
- `cliclick` positioning is skewed by 40 to 170 px across two displays. Drive
  the UI through a programmatic one-shot trigger plus `screencapture`, and
  `caffeinate -u` so the display does not sleep mid-capture.

## Tests: key paths and edge cases

1. **The decision table.** `--self-test` or `--probe-engine` runs the pure
   logic through every case that matters, including the awkward ones
   (unplugged mid-write, asleep, stale state). Examples: ntfsutil
   `--probe-engine` (59 cases), sys-monitor `SelfTest.swift`.
2. **A picture of every state.** Fixtures plus `--snapshot` per view, dark and
   light.
3. **One live smoke test.** Launch the real app, cause one real event, check it
   reacts, quit (ntfsutil `tests/live-app.sh`).

Skip getters, one-line wrappers and SwiftUI layout. A test earns its place when
breaking what it protects turns it red.

## The floor checklist

Every app meets every row. The audit behind it, with a file:line per verdict:
`~/.claude/assets/reports/20261203-mac-app-audit/audit.md`

| Area | The app must | Detail |
|---|---|---|
| Icon | Ship an `.icns` named in `CFBundleIconFile` | `setup.md` |
| App menu | ⌘Q, ⌘H, ⌘W, ⌘M and Edit keys work in its windows | `windows.md` |
| Dock and switcher | Setting present, default OFF, both literals agree | `windows.md` |
| Title bar icon | `DockPresence.decorate(window)` on every main window | `windows.md` |
| Menu bar item | Template icon that changes with state, plus a hover card | `recipes.md` |
| Panel | Flush under the icon, closes on Esc and outside click | `windows.md` |
| Main window | One window, tabs or sidebar, opens under the pointer | `windows.md` |
| Settings window | System Settings layout, appearance options, update row | `windows.md`, `setup.md` |
| Translucency | Layered, `state = .active` | `design.md` |
| Rich, not cluttered | One focal element, three emphasis levels at most | `design.md` |
| Flair | Three pieces of three kinds, listed in AGENTS.md | `flair.md` |
| Keyboard | The shared key set; every key listed and rebindable | `keyboard.md` |
| Search | ⌘F on any window with more than a handful of entries | `keyboard.md` |
| Motion | Named durations, reduced motion, nothing moves while hidden | `motion.md` |
| Perf | Meets the budget, figures in the report | `perf.md` |
| Words | State lines short, one idea, no codes; tooltips owed and shaped | `copy.md` |
| Times | Relative, absolute in a tooltip | `design.md` |
| Loading | The ladder; refreshes keep rows | `copy.md` |
| Errors | Every failure reaches the screen; commands time out | `copy.md` |
| One copy | Second launch shows the first; headless runs spared | `windows.md` |
| Quitting | Asks only when something would be lost | `windows.md` |
| Headless checks | `--dump`, `--snapshot`, `--self-test` | above |
| Tests | Three layers | above |
| Repo files | README, CHANGELOG, LICENSE, AGENTS.md, docs, VERSION | `setup.md` |
| Releases | Version bump, changelog, tag, GitHub release | `setup.md` |
| Done means used | Real screen, live data, screenshot read | above |
