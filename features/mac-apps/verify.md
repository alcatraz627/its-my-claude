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
updated: 2026-12-24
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

## Suspects to check in an audit

Each of these hid a real fault in Switchboard's December 2026 audits
(`~/.claude/assets/reports/20261217-sb-feedback/`, `20261216-sb-smoothness/`).

| Suspect | Why it misleads |
|---|---|
| A still of the top of a page | It cannot show scrolling, stuck headers or a list that jumps; record the scroll |
| An object every row watches | One change wakes every row; 300 rows meant 300 comparisons per clock tick |
| A size measured twice | The window and its contents finish at different times, so the page looks ready and then resizes |
| A window resized with its content | Its size animates with the list; Notes took longest to reach its final size |
| A status word that covers several faults | One word for different causes sends the fix to whichever cause was looked at first |

When you show the owner versions of a change, show crops of only what changes, side by
side, each with the one thing to check in it.

## What a headless render proves

From the 2026-12-11 comparison of headless renders against real captures
(`~/Code/Claude/csync/.claude/output/20261211-mac-apps-headless/report.md`):

| Trust headless for | Needs the real screen |
|---|---|
| Rows, strings, wrapping | Translucency and blur (draws nothing offscreen) |
| Text colours | Title bar, title text and icon |
| Layout and sidebar | Corners and shadow |
| | Switch tint (On reads close to Off headless; the cause is unconfirmed) |
| | Tooltips and hover cards |
| | Menu bar, Dock, ⌘Tab, ⌘Q |
| | Real window size, motion |

Lessons from that round:

- Capture with the window frontmost, as a test condition. The comparison found
  no live capture of a Settings page: the switch tint explanation (an inactive
  window shows On close to Off) is an inference, still untested. Title text was
  missing in both real captures and the cause is unknown. Inspect title
  visibility and toolbar layout separately: Switchboard's Settings sets
  `titleVisibility = .hidden` (`Sources/SettingsWindow.swift:31`), which
  activating the window cannot change.
- A running app with no window reads UIElement in `lsappinfo`; that proves
  nothing about the Dock switch.
- A second default can hide in the Settings switch's `@AppStorage`
  (`windows.md`).

## The live round

```bash
s4s ask --for 5m --needs screen,apps --why "live round"
swift ~/Code/Claude/claude-mac-kit/tools/live-check.swift "<App>" <folder>
```

It rests on the icon, opens and closes the panel, presses elsewhere, and opens it after the app was
hidden, with the real pointer. It says which copy runs, takes pictures of the card and the panel, asks
`s4s holds` before each press and puts the pointer back. Exit 0 when all pass. By hand after that:

1. The live Dock check, below.
2. Close by script needs the app frontmost first:

```bash
osascript -e 'tell application "System Events" to tell process "<App>" to set frontmost to true' -e 'tell application "System Events" to tell process "<App>" to click menu item "Close" of menu 1 of menu bar item "Window" of menu bar 1'
```

3. Read the pictures, and one of each window with live data.

Desktop automation rules apply: confirm before stealing focus, stop on any
failure (`features/desktop-automation.md`).

### The live Dock check

An app that always turns `.regular` when a window opens and `.accessory` when it
closes passes a check that only tests On. This check passes only when the
policy follows the setting. The owner declined an outside `defaults write` on
2026-12-11, so every change of the setting goes through the app's own Settings
switch, and `defaults read` is only a read.

Let `<id>` be the app's bundle id and `<key>` its switcher key (`appSwitcher`
with ClaudeMacKit). `type` below is the `lsappinfo` reading:
`lsappinfo info -only applicationtype <App>` gives `Foreground` for `.regular`
and `UIElement` for `.accessory`.

1. Record the starting state: `defaults read <id> <key>` prints `1`, `0`, or
   "does not exist" (unset). Keep it for the restore step.
2. Unset case: only if the key does not exist at the start. Open the Settings
   window. The switch must show Off and `type` must read `UIElement`. Close it;
   `type` reads `UIElement`. If the key already exists, there is no outside way
   to unset it: write `UNCONFIRMED: unset case not run, key already stored`.
3. Stored On: with the window open, flip the switch to On. `type` reads
   `Foreground` at once, with the window still open. Close the window: `type`
   reads `UIElement`. Reopen it: `Foreground`.
4. Toggle with the window open: flip On to Off. `type` reads `UIElement` while
   the window is still open. Flip Off to On: `Foreground`.
5. Stored Off: close, reopen with the switch Off. `type` reads `UIElement`. A
   `.regular` reading here means the app ignores the setting.
6. Restore: flip the switch back to the starting value and check
   `defaults read <id> <key>` against step 1. If the key started unset, the
   switch cannot remove it; report the stored value and the owner command
   `defaults delete <id> <key>` marked `UNCONFIRMED: not run`.

Each step's reading goes in the report, one line per step with the `type` it
saw. The counts of `false` literals in the source (`windows.md`) support this
check and cannot replace it.

**Done means used** (owner, 2026-12-03, after an i-dream-bar showing "status
exited 9" was reported done): open the main surface on the real screen and read
it with live data. A menu or Dock check proves the wiring, not the app.

## What only the real screen shows

All four were in released apps on 2026-12-24, with every suite green.

- **A panel that moves as it opens.** A row that waits for its first reading pushes down what is
  under it, and a quick press lands on the wrong thing. Open it twice and follow one control's place
  for six seconds. Give each row its place from the last reading, or say Reading.
- **The app seen by itself.** A level meter counts as an app using the mic, a test copy as the app's
  own cost. Look at the panel with nothing else going on.
- **A picture run that comes to the front.** Started from a shell, an `.accessory` app takes the
  keyboard from whoever is typing. Every flag that draws runs as `.prohibited`.
- **A view made again.** `.id(size)` starts the new view before the old one stops, so a shared
  `start()` and `stop()` end up stopped. Change the text size with the panel open. Count who wants
  it running, by view.

Four more ways a check misled, from sys-monitor 1.12 to 1.14 (2026-12-24):

| The check | What it got wrong | Do instead |
|---|---|---|
| A page that draws only while its window is seen, tested in a `.prohibited` copy | macOS never counts that copy's windows as seen, so the page drew nothing and looked broken | Open it in the installed app on a turn from `s4s`: picture, minimise, `sample`, bring back, picture |
| `cacheDisplay` of a window with a Metal view in it | It drew a hairline divider as a black line, in light only | Believe `screencapture -x -o -l <window id>` over it |
| A motion check that failed now and then | Taken for a bad threshold. The jump was real, and a busy Mac hid it on most runs | Print the figure for each picture before calling a check wrong |
| CPU read while the owner had the app open | 15 to 49% of a core, against 3 to 4% with nobody touching it | `sample` at the same moment; a resize or a picker in it means it was in use |

A notice macOS holds back looks like one that was sent: read `authorizationStatus`, not only
`alertStyle`.

## With a real mouse

A turn on the screen comes from `s4s` (`features/s4s.md`). What went wrong with one in hand:

- **A press must outlive its own release.** A helper that exits right after posting mouse-up loses it on
  a busy Mac, and the button stays down or nothing happens. Move, rest 120 ms, press 90 ms, release, stay alive
  250 ms. `cliclick c:` misses SwiftUI buttons for this reason.
- **Type only into the app you opened.** Before each key, check that it is in front. A ⌘W meant for an app that
  had frozen closed a tab in the owner's browser (2026-12-23).
- **Never start a copy that is unsigned or lives elsewhere** if it has the app's bundle id. macOS asks for
  permissions again in the real app's name.
- **Look before each click.** Ask which window is in front at that point (`CGWindowListCopyWindowInfo`,
  front to back) and skip the click if it is not the app's. Four page clicks meant for Audio Doctor
  changed nothing, another app's window was in front by the end, and the script reported no error.
- Read a picture after every step. A script that ends without an error has proved nothing.
- After a key with ⌘, check that no modifier is still held.
- Use a copy with its own bundle id (`build.sh --dev`) so the owner's settings stay as they are.
- A macOS permission question is the owner's to answer. Leave it, and say it is there.
- Test the entry point the owner uses: the icon, the key, the installed copy. A probe sends what
  the key sends. One of sys-monitor's sent an
  out-of-date signal and failed twice on a good build.

### The light is under the pointer

The owner's report on i-dream (23 Dec 2026): hover "selects at an offset from the cursor so it feels
like a phantom selection". Three causes, all green in every off-screen check:

| Cause | Rule |
|---|---|
| A label answered the pointer but only its mark, 70 to 110 px away, lit up | What is under the pointer lights, with its mark |
| A canvas drew in its own pixels and read the pointer in screen pixels, so it was out at every text size but the default | Divide the pointer by the zoom, `rect.width / offsetWidth`; test at the smallest and largest size |
| The arrow keys' row stayed lit while the pointer lit another | One lit row: the pointer's, or the keys' while they are in use. The next arrow starts from the pointer's row |

Check it with the real pointer and a cross drawn where it is: press two arrows, point at a label, a row
and a map mark, read each picture. Tell movement by position; a posted event can report none.

A shortcut posted with only a flag leaves ⌘ held on the whole Mac, and a ⌘-click on a menu bar icon does
nothing. Post ⌘ down, the key, ⌘ up. `s4s` lets go of held keys at each change of hands.

## Pages inside a Mac window (WKWebView)

| Fact | So |
|---|---|
| `@container` widths in px ignore CSS `zoom`; em widths follow it | Write container rules in em when text size is a zoom |
| `scrollHeight` can be 1 px over `clientHeight` when zoomed | Ask for more than 2 px before calling it overflow |
| A hidden or covered window gets no frames and no ResizeObserver calls | Redraw at once when hidden, and again when it comes back |
| A redraw resets the scroll | Keep the row being read, by its id and its height on screen, not the scroll number |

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
| Floating window | Its edge is `ResizeEdge`: caught 10 pt outside the card, glows before the press. A panel with a height to choose too, by its foot: shorter and taller, with the longest list at the largest text, and still so after the next reading | `windows.md` |
| One window | Settings is part of the app's one window, never a second one beside it | `windows.md` |
| What it costs | In the banner, on About and in the widget's last line, read from sys-monitor | `perf.md` |
| Permissions | With the question on screen and unanswered, the app still answers clicks | `perf.md` |
| Opened and closed at once | Idle cost is back to the baseline | `perf.md` |
| Desktop widget | Every state read from pictures; placed on the real desktop, pressed, and still drawn after an update | `widgets.md` |
| Settings window | System Settings layout, appearance options, update row | `windows.md`, `setup.md` |
| Settings contents | About page last in the sidebar (release notes, links, places, update check), five text sizes and light or dark at the foot, with a drawing for each theme variant if there are any, a preview on each page that changes something visible | `settings.md` |
| Banner | Its own picture, used by no other app, that follows a reading and answers the pointer | `settings.md` |
| Menu bar icon | Rest on it: the card opens. Click it twice: the panel opens, closes and stays closed | `recipes.md` R3, `windows.md` |
| Sidebar header card | Every sidebar of pages opens with a non-clickable card: app icon, name, one-line subtitle; in Settings the icon is drawn from live data | `windows.md`, `settings.md` |
| Translucency | Layered, `state = .active` | `design.md` |
| Rich, not cluttered | One focal element, three emphasis levels at most | `design.md` |
| Flair | Three pieces of three kinds, listed in AGENTS.md | `flair.md` |
| Keyboard | The shared key set; every key listed and rebindable | `keyboard.md` |
| Search | ⌘F on any window with more than a handful of entries | `keyboard.md` |
| Motion | Named durations, reduced motion, nothing moves while hidden | `motion.md` |
| Perf | Idle CPU, open CPU, wakeups and memory measured as `perf.md` says and put in the report; each figure meets the target or the app's recorded baseline | `perf.md` |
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

## Use it without taking the keyboard

Pictures of states miss faults that need a sequence: a key pressed before a box is ready, a
row that moves between two presses, Esc doing two things. sys-monitor drives its own panel
and Settings with key presses and clicks, in a window behind the desktop picture:

```bash
sys-monitor --rehearse <folder> "key cmd f; type chrome; key return; shot found; key esc"
```

Code: the kit's `KitRehearsal`. An app adds about 20 lines: its window, its own steps, and what the log says beside each
(Audio Doctor `Rehearsal.swift`; sys-monitor `Preview/Rehearsal.swift` for a panel). Put back every saved choice the
steps change, and use made-up data where a press could act on something real.
The window reports itself as key and never is, settings go to a scratch store, and the
readings are live. It found eight faults in a release that had passed every picture check.
**Look once with the owner's own settings before a release:** a scratch store opens nothing, so
sys-monitor 1.11.0 passed every rehearsal and then showed its new page in a quarter of the
panel, because the owner keeps two sections open above it.
Repeat a run while the Mac is busy: two of the eight showed only then. It cannot test the menu
bar icon, a hover, the global shortcut or an outside click.
