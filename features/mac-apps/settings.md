---
brief: What every Settings window in a Claude-made Mac app has beyond its switches. An About page, a live header card, size and appearance at the foot of the sidebar, and previews of what a page controls. Working code, costs and checks from sys-monitor 1.3.0. Read before building or changing a Settings window.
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
updated: 2026-12-22
stale_after_days: 180
---

# Settings windows

Owner, 2026-12-22: every Settings window has "an about page with nice viusals and links
and release notes and paths and all that info", a top graphic that "can be more animated
and give a flair", "the size / dark-light theme controls" at the bottom of the sidebar, and
"preview windows for things being controlled" where possible.

`windows.md` has the window itself (activation, Dock, title bar). This page is what goes in
it. Working code: `~/Code/Claude/sys-monitor/Sources/sys-monitor/Settings/`, version 1.3.0.

```
┌──────────────┬──────────────────────────────────┐
│ live header  │ Page title                       │
│ search       │ ┌──────────────────────────────┐ │
│ ▣ page       │ │ preview, does not scroll     │ │
│ ▣ page       │ └──────────────────────────────┘ │
│ ▣ About      │ controls, scroll under it        │
│              │                                  │
│ ◐ ☀ ☾   AAA │                                  │
└──────────────┴──────────────────────────────────┘
```

## The four parts

| Part | Has | Copy from |
|---|---|---|
| About page, last in the sidebar | Hero (live icon, name, one line, version, Check for updates), what the app itself costs, link tiles, what's new, places on disk with copy and show, one line about the Mac | `AboutPage.swift` |
| Live header card | The app's own icon redrawn from live data, name, version, a slow backdrop | `LiveHeader.swift` |
| Sidebar foot | Appearance (System, Light, Dark) as three icons; size as three letters A | `SettingsView.swift` (`foot`, `SizePicker`), `UI/TintTabs.swift` |
| Preview above the controls | The thing the page changes, on the app's own data, answering at once | `Previews.swift` |

A setting that shows in two places uses the same control in both: size and appearance on the
General page are the ones from the foot, not a second style.

A page that edits another tool's policy (sys-monitor's `SafeguardPage.swift` for zrecover)
collects changes and hands them over with Apply, asks first only when they allow more, and keeps
no copy of the values.

Sidebar rows are coloured tiles with white symbols, one colour a page (`SidebarRow`).

## About page

- **Release notes come from the changelog**, copied into the bundle by the build and parsed
  (`ReleaseNotes.parse`). Never a second list. Leave out "Unreleased", or show it as "This build" where the
  owner runs builds ahead of the last release (Switchboard does). The newest is open,
  the installed one is marked.
- **Places are the ones that exist.** Filter by `fileExists`; a row for a missing file is a
  broken promise.
- **Check for updates runs only when pressed**, against the GitHub releases API, with a 10 s
  limit and its own words for checking, up to date, newer and no answer. Compare versions by
  number: "1.10" is newer than "1.9". A private repo answers 404 to this, so there the app
  needs another source or no button.
- What the app costs goes here: CPU since it started, memory, how long it has run.

## Live header

Draw the app's own icon from what the app knows, so the graphic says something: sys-monitor's
bars are this Mac's cores. Candidates to try: Switchboard's switches in their real positions,
Audio Doctor's level of the device in use, i-dream's moon with the last dream's clusters,
NTFSUtil's drives, Xenon Doctor's two pads lit when connected.

The backdrop is the one loop allowed (`motion.md` rule 3 otherwise bans them):

- Core Animation layers in an `NSViewRepresentable`, never `TimelineView` or a SwiftUI
  `repeatForever`, which redraw the window for every frame.
- Two shapes, each two wavelengths wide, slid by one wavelength in 14 s or more.
- Remove the animation when the window is covered
  (`NSWindow.didChangeOcclusionStateNotification`), and never add it with Reduce Motion on.
- Two hues next to each other. Gold over teal came out a muddy green.
- Layers are missing from an offscreen render, so give the view a `draw(_:)` for one.

Measured on sys-monitor: 1.2% of a core with Settings open and 0.30% once closed, the same
as before. The window server's own share was not measured.

## Size

`scaleEffect` fails: it stretches a finished drawing, blurs text and leaves the window at its
old size (`~/Code/Claude/sys-monitor/docs/15-zoom.md`, seven attempts). What works is one
factor on every measurement:

- Write `12.pt`, a computed property that multiplies by the factor in use (`UISize.swift`).
  Small 0.9, medium 1, large 1.2.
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
