---
brief: What every Settings window in a Claude-made Mac app has beyond its switches. An About page, a live header card, size and appearance at the foot of the sidebar, and previews of what a page controls. The parts are in ClaudeMacKit as SettingsKit; each app adds a banner of its own. Read before building or changing a Settings window.
triggers:
  - topic:macos-settings
  - phrase:"settings window"
  - phrase:"about page"
  - phrase:"settings preview"
related:
  - features/mac-apps/windows.md
  - features/mac-apps/flair.md
  - features/mac-apps/motion.md
  - features/mac-apps/verify.md
tier: 3
category: features
reader: agent
updated: 2026-12-23
stale_after_days: 180
---

# Settings windows

Owner, 2026-12-22: every Settings window has "an about page with nice viusals and links
and release notes and paths and all that info", a top graphic that "can be more animated
and give a flair", "the size / dark-light theme controls" at the bottom of the sidebar, and
"preview windows for things being controlled" where possible.

**Which shape:** an app that has a window of its own puts all of this in it as tabs
(`SettingsKit.TopBar`), and never opens a second one. `windows.md`, "One window, two shapes".

`windows.md` has the window itself (activation, Dock, title bar). This page is what goes in
it. The parts are in the kit, so start there: `SettingsKit.Shell` is the whole window and an app
passes its pages, its icon and its banner. Shortest worked example:
`~/Code/Claude/audio-doctor/Sources/audio-doctor/UI/SettingsWindow.swift`

```
┌──────────────┬──────────────────────────────────┐
│ live header  │ Page title                       │
│ search       │ ┌──────────────────────────────┐ │
│ ▣ page       │ │ preview, does not scroll     │ │
│ ▣ page       │ └──────────────────────────────┘ │
│ ▣ About      │ controls, scroll under it        │
│              │                                  │
│ ▧ ▨ ▩ ▦      │                                  │
│ A A A A A    │                                  │
│ ☀   ☾   ◐    │                                  │
└──────────────┴──────────────────────────────────┘
```

## The four parts

| Part | Has | In `SettingsKit` |
|---|---|---|
| About page, last in the sidebar | Hero (live icon, name, one line, version, Check for updates), what the app itself costs, link tiles, what's new, places on disk with copy and show, one line about the Mac | `About`, given `Facts`; `UpdateButton`, or the app's own updater |
| Live header card | The app's own icon redrawn from live data, name, version, the app's own banner | `Header`; the icon and the banner are the app's |
| Sidebar foot | Top to bottom: the theme variants as drawings, if the app has any; five text sizes as letters A, each at its own size; Light, Dark, System as icons. It never scrolls away | `Foot`, `LookPicker`, `SizePicker`. Variants are the app's own: only i-dream has them |
| Preview above the controls | The thing the page changes, on the app's own data, answering at once | The app's own drawing code |

**Search** is part of both shapes. The app lists its settings once and marks each row; the kit has the
box, the matches and the keys (⌘F, arrows, Return, ⌘G, Esc).

```swift
@MainActor static let search = SettingsKit.Search([
    .init("size", "Text size", page: "look", words: "larger smaller zoom"),
], pages: pages, kept: "settings.search")            // kept: the last search survives closing the window
Shell(…, search: search) { page in … }               // or TopBar(…, search: search) and page.finds(search)
SizeRow().setting("size")                            // the row that is lit and scrolled to
```

- `words` are what a person might type that the title does not say: "dark" for Theme.
- A setting in the list with no row marked finds the page and lights nothing. Compare the two when adding one.
- `-settings.search theme` on the command line opens any picture mode with that search made.

A setting that shows in two places uses the same control in both: size and appearance on the
General page are the ones from the foot, not a second style.

A page that edits another tool's policy (sys-monitor's `SafeguardPage.swift` for zrecover)
collects changes and hands them over with Apply, asks first only when they allow more, and keeps
no copy of the values.

Sidebar rows are coloured tiles with white symbols, one colour a page (`PageRow`).

## About page

- **Release notes come from the changelog**, copied into the bundle by the build and parsed
  (`SettingsKit.Notes`). Never a second list. Leave out "Unreleased", or show it as "This build" where the
  owner runs builds ahead of the last release (Switchboard does). The newest is open,
  the installed one is marked.
- **Places are the ones that exist.** Filter by `fileExists`; a row for a missing file is a
  broken promise.
- **Check for updates runs only when pressed**, against the GitHub releases API, with a 10 s
  limit and its own words for checking, up to date, newer and no answer. Compare versions by
  number: "1.10" is newer than "1.9". A private repo answers 404 to this, so there the app
  needs another source or no button.
- What the app costs goes here: the past day by hour and memory from sys-monitor's `AppCost`, or CPU since it
  started when sys-monitor is not there (`perf.md`). The chip in the banner leads here.

## Live header

Draw the app's own icon from what the app knows, so the graphic says something: sys-monitor's
bars are this Mac's cores, NTFSUtil has a light per drive, Xenon Doctor one per pad.

**The banner behind it belongs to one app.** Owner, 2026-12-22, on seeing the same waves in four
apps: "get a new visual interactive for the app banner for different apps wtf don't repeat it, be
creative but keep it similar size and complexity". Take the picture from what the app is about,
drive it with a reading, and let it answer the pointer:

| App | Banner | Follows | Under the pointer |
|---|---|---|---|
| sys-monitor | Two drifting waves | CPU and memory in use | nothing |
| Audio Doctor | Rings of sound leaving the headphones, `SoundRings.swift` | Volume sets their reach; they come faster while an app plays or records | It leaves ripples, as on water |
| Dictation | A bar for each recent dictation, `previews.swift` `WaveView` | How long each one was; red while the microphone is on | The bars rise |
| NTFSUtil | A disk's block map, `BlockMap.swift` | How full the fullest drive is; the read head is faster while working | Blocks light and fade behind it |
| Xenon Doctor | The four button shapes, floating, `PadShapes.swift` | Battery sets how many are in colour; faster in a game | They light up and move away |
| i-dream | A night sky | its moon | its own |
| Switchboard | Five railway lines with trains, `LiveMark.swift` | The icon's faders show what is left of three limits | nothing |
| Convert | Sheets drifting into a press at the middle: lines go in, grids come out rounder, `UI/Art.swift` `PressView` | They run faster while a file is being made | They step out of its way |

A new app reads this table first, adds a row, and does not take a picture that is used. Audio
Doctor and Dictation both arrived at bars of sound within a day, because neither had a table to read.

Subclass `SettingsKit.BannerView` (`kit.md`). It stops when the window is covered or closed and
with Reduce Motion on, follows the pointer without taking clicks, and draws itself for a picture
made without a screen. An app writes `place`, `move` and `pointer(at:)`, about 80 lines.

- Core Animation layers only, never `TimelineView` or a SwiftUI `repeatForever`, which redraw the
  window for every frame.
- Two layers for a thing that both floats and dodges: the pointer moves the outer one and the
  loop moves the inner one. On one layer each cuts the other short.
- Words sit on top. Marks rest at 0.35 opacity or less, and only the pointer takes them higher.
  Outlines at 0.5 made "Up to date" hard to read.
- Restart the loop only when its speed changes. Restarting on each reading makes it jump.
- Two hues next to each other. Gold over teal came out a muddy green.

Measured on sys-monitor: 1.2% of a core with Settings open and 0.30% once closed, the same
as before. NTFSUtil's banner in a test window, on a busy Mac: the app used 0.00% and 0.12% of a
core in two readings. The window server's share was lost in its own noise (53% to 67% of a core,
with and without the banner).

## Theme variants

For an app with more than one theme (owner, 2026-12-23: "in the sidebar bottom also show icon
preview tab buttons for different theme presets", "a thumbnail svg-esque art, bonus points if it
animates"). Worked example: i-dream, `tools/widget2/web/engine/sidebar.js`, `look-art.js` and
`web/themes/<look>/thumb-light.svg`

- **Every variant is one button in the sidebar foot, in every window that has a sidebar**, with
  text size and light or dark under it. Never a dropdown, never only a page in Settings.
- **The button is a drawing of what the theme is about**, not a colour swatch or a tiny
  screenshot: an open book, a constellation, contour lines, a culture dish. One SVG a scheme,
  about 48 by 30, in the theme's own colours, kept in the theme's folder, so the dashboard and
  Settings show the same file.
- **It rests, and one part of it moves once** when pointed at or picked: the page turns, the
  stars join up. No loop. Give the moving part a class in the SVG and animate it from the
  stylesheet, so Reduce Motion covers it. An `NSImage` cannot do this; there the drawing only rises a little.
- The picked one has a ring that travels from the old choice to the new.
- **A dice** at the head of the row picks another variant at random, never the one in use.
  Settings has "New look each time": roll when the window opens, before the page is made, so
  nobody sees it change.
- Look at every variant in light and dark before calling it done. A page reads well in the one
  you built in and fails in the others.

## Size

**Five sizes, as buttons: XS S M L XL, medium the default.** No slider, no dropdown, not three
(owner, 2026-12-23). ⌘+ and ⌘− step through them and ⌘0 goes back to medium.

**Text takes the whole step and the rest takes a share of it.** One factor on everything makes
headings shout and margins eat the window at the large end. With `step = 1.125` and `n` from -1
(XS) to 3 (XL), S being the size the app was drawn at:

| Part | Factor | XS | S | M | L | XL |
|---|---|---|---|---|---|---|
| Text | `step^n` | 0.89 | 1 | 1.13 | 1.27 | 1.42 |
| Icons | `step^(0.8n)` | 0.91 | 1 | 1.10 | 1.21 | 1.33 |
| Headings, large figures | `step^(0.75n)` | 0.92 | 1 | 1.09 | 1.19 | 1.30 |
| Spacing, corners, charts, sidebar width | `step^(0.6n)` | 0.93 | 1 | 1.07 | 1.15 | 1.24 |

An app drawn at medium puts `n = 0` there. In SwiftUI, `12.sp` for a distance and `12.ic` for an
icon (i-dream `Sources/Kit.swift` `UIScale`); on a page, the window's zoom carries spacing and
type is set against it (`web/engine/sizes.js`).

**A new size keeps the reader's place.** Note where the selected row, or the first row in view,
sits on the screen; put it back after the new layout. Test it with a long page scrolled halfway.

The kit has the steps: `SettingsKit.Size` with `text`, `icon`, `display` and `space`, each `(drawnAt:)`.
Stored "small", "medium" and "large" keep their meaning. An app that keeps the size as a number of its
place in `allCases` must shift it by one, because "smallest" now comes first. sys-monitor still has three.

`scaleEffect` fails: it stretches a finished drawing, blurs text and leaves the window at its
old size (`~/Code/Claude/sys-monitor/docs/15-zoom.md`, seven attempts). What works is one
factor for each kind of measurement:

- Write `12.pt`, a computed property that multiplies by the factor in use (`UISize.swift`).
  sys-monitor has small 0.9, medium 1 and large 1.2, on everything.
- Set the factor in the setting's `willSet`, before SwiftUI hears of the change, and put
  `.id(size)` on the root so every view is made again.
- Windows and panels re-take their size, minimum and maximum. A height the owner dragged is
  stored at medium and multiplied.
- `.controlSize` follows for system controls: small, regular, large.
- A test fails on a bare number in a font, frame, padding, spacing or corner radius. Written
  after a scripted conversion of 234 of them, it found five the script had missed.
- `--probe-sizes` compares the three natural sizes; each is the medium one times its factor.

Keep Appearance and Size as rows on the General page too, so search finds them.

## Previews

Add one where a control changes something you can see or count. A page of plain switches has
none.

| Kind of control | Preview |
|---|---|
| What is shown, its order or style | The real drawing code, on live data, dark and light. Something that is always dark in the app stays dark in a light window |
| A panel's options | The panel in miniature. Say which parts are examples |
| A limit or a threshold | The limit drawn over the past day, with how often it would have fired |
| A speed or an interval | The moments on a line, crossed by a marker in real time |
| Sound, light, a device | Try it: play, flash, or show the state it would set |

The preview stays above the scrolling form. It never starts work of its own: no scan, no
sampler, no write.

## Traps

- A grouped `Form` paints its own ground, a shade off the page: `.scrollContentBackground(.hidden)`.
- A picture of the window has to go through the app's own scaling wrapper, or it shows medium
  whatever the size setting is.
- A page picked with the mouse left the keyboard ring on the first row. `Shell` moves it.
- Pictures read the owner's saved theme and size. Set both, or say which ones they show.

## Checks

1. `--probe-settings <dir> dark`, then `light`, then with `large`. Read every page.
2. Open it on the real screen. Search for "theme", "size", "update", "path": each lands on
   its row.
3. Change the size with the panel open: it stays hung from the menu bar and nothing clips.
4. CPU over 45 s with Settings open and again closed. Closed must equal the app's baseline.
5. Reduce Motion on: nothing drifts.
6. The update check with the network off says so within 10 s.

sys-monitor 1.3.0 passed 1 and 4 on the real screen in light, and 3 through its
`--probe-size-change`, which opens the real panel and changes the size under it. 2 passed as
a unit test for "theme" only. UNCONFIRMED there: 5, and 6 with the network off.
