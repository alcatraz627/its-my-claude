---
brief: How to build macOS desktop widgets (WidgetKit) with only the command line tools and the shared kit. Feeding, buttons and links, cost and the redraw budget, signing, drawing, and proof on the real desktop. Read before adding or changing a widget in any app. Not for a menu bar panel or a live desk panel.
triggers:
  - topic:macos-widgets
  - phrase:"desktop widget"
  - phrase:"widgetkit"
  - phrase:"notification centre widget"
related:
  - features/mac-apps/README.md
  - features/mac-apps/perf.md
  - features/mac-apps/verify.md
  - features/mac-apps/design.md
tier: 3
category: features
reader: agent
updated: 2026-12-25
stale_after_days: 180
---

# Desktop widgets

Reader: an agent adding a WidgetKit widget to one of the owner's Mac apps. Twelve
widgets in six apps are built this way, with ad-hoc signatures and no Xcode
(macOS 27.2). Figures are measured unless a line names another source.

| Start from | For |
|---|---|
| `~/Code/Claude/audio-doctor/Widget/` | One widget, two sizes, three buttons: 3 short files |
| `~/Code/Claude/sys-monitor/Widget/` | Eight widgets in one extension, links to a place in the app |
| Kit `Widget/build.sh`, `Widget/WidgetParts.swift` | The build, and the parts every widget is drawn with |
| Kit `Sources/ClaudeMacKit/WidgetHost.swift` | The app's side: publish, redraw, hear a button |

## Widget or desk panel

| Need | Use |
|---|---|
| A figure still true 15 to 60 minutes later, a click that opens the app, a button for one harmless action | A widget |
| Live values, sliders, scrolling, typing | A desk panel: Switchboard's `Sources/DeskPanels.swift` |
| News the owner must see now | A notification. A widget redraws when macOS likes |

## How it runs

```
 app or script ──writes──▶ a file ◀──reads── YourWidget.appex (sandboxed)
                                                 ▲ getTimeline()
                                                 │ returns entries + "not before"
                                             chronod (macOS) ──▶ stored picture ──▶ desktop
```

macOS starts the extension, asks for a timeline, stores the drawn result and
shows that. The extension does nothing between redraws. Nothing polls.

## Budget

Apple's figure: 40 to 70 redraws a day for a widget that is often in view, about
one every 15 to 60 minutes, with entries at least 5 minutes apart. A new widget
may get more for the first few days.
Source: https://developer.apple.com/documentation/widgetkit/keeping-a-widget-up-to-date

| sys-monitor, large size | Measured 2026-12-22 |
|---|---|
| CPU and wakeups between redraws | 0 and 0 over 60 s |
| First add: start, gallery pictures of three sizes, two redraws | 0.28 s of CPU |
| One scheduled redraw, 9 hours of history | 0.08 s of CPU, 15 min 28 s after the last |
| Data work in a redraw, today's file only | 10 ms of CPU |
| Data work at its largest, two full days of history (1.1 MB) | 50 ms of CPU |
| Memory while loaded | 9.6 MB, peak 10 MB |
| Work added to the app itself | none: the widget reads a file the app already wrote |

With two full days of history a redraw should cost about 0.12 s. At 96 a day, the most
a 15 minute policy can ask for, that is about 12 s of CPU a day.

**The app's own limit.** `WidgetHost` redraws only when the headline changes (the one line a
person would act on), at most once in 30 seconds and 40 times a day, counted across restarts. The
figures under the headline ride along with the next redraw. Apps with a widget placed cost the
same as before within the noise: Xenon Doctor 0.05% of a core closed, Audio Doctor 0.17%.

What would turn one into a drain:

- Calling `WidgetCenter` yourself, which skips that limit.
- A headline that holds a number. "3 heavy apps" changes all day; "Busy" does not.
- Starting a process, or reading a large file, inside `getTimeline`.
- An app that samples only so the widget has something to show. Ask `WidgetHost.placed` first,
  and do no work for a widget nobody added.
- A 3D scene or a large drawing made in the extension. Let the app draw it to two pictures, dark and
  light, and the widget show them ("A drawn picture", below).
- `.after(date)` closer than 15 minutes. When the app knows about every change, 30 minutes is
  only for the cost line.

For a countdown, use `Text(date, style: .timer)` or `.relative`. macOS keeps it
moving with no redraw.

## Feeding it

The extension must be sandboxed, so it cannot list processes, run a script or read an arbitrary
path.

```swift
// The app, once at launch and then at each change:
widgets = WidgetHost(folder: "Audio Doctor"); widgets.start()
widgets.publish(state, headline: state.word)          // writes only when something changed
// The widget:
WidgetFiles.state("Audio Doctor", as: SoundState.self, while: "dev.audio-doctor.menubar")
```

- `state` is one small `Codable`, in a file both targets compile. It lands in
  `~/Library/Application Support/<app>/widget/state.json`, which the extension may read
  (`W_READS` in the build script, slashes at both ends).
- `while:` names the app when the state is only true while it runs. With the app gone the widget
  says "not running" instead of an hour-old state.
- What the sandbox does allow (memory, disk space, battery) can be read by the app's own reader,
  compiled into the extension.
- App groups and the network: UNCONFIRMED here. Prefer the file.

**A drawn picture.** A widget cannot run Metal live or move. sys-monitor's This Mac widget shows what its
3D view would: the app draws both looks with a renderer it then lets go, beside `state.json`, every
15 minutes and only while that widget is placed. It skips the turn on battery, in Low Power Mode and with
nobody there. 35 to 70 ms of processor a turn, under 0.01% of a core. Code: `UI/Mac3D/MacPortrait.swift`

Traps:

- `NSHomeDirectory()` is the extension's private container. Take the real home
  from `getpwuid(getuid())`.
- The writer replaces the file whole (write beside it, then rename), or appends
  whole lines, so a redraw never reads half.
- **An all-clear must come from a reading that can say otherwise.** sys-monitor's Left behind
  widget said "Nothing left behind" for a day while 20 things were: the cheap reading it used
  leaves out who started a process, so nothing could ever match. Test the bad state through the
  widget's own source, not only in a preview.
- Store the time of the reading in the data. Show it, and show a plain state when
  it is old: sys-monitor says "Not recording" after 10 minutes.
- What the widget shows is on the desktop for anyone passing. No message text,
  prompts, tokens or customer names.

## Building it without Xcode

An app adds three files and one line in its build script:

| File | Holds |
|---|---|
| `Widget/<Name>.swift` | Entry, provider, views, intents, `Widget`, `@main WidgetBundle` inside `#if !WIDGET_PREVIEW` |
| `Widget/Preview.swift` | Every state, drawn by `WidgetShots.draw` |
| `Widget/build-widget.sh` | Names, sources, readable folders and buttons, then `source …/Vendor/ClaudeMacWidget/build.sh` |

- The kit's script writes the Info.plist, the entitlements and the button metadata, compiles and signs.
- The extension's id is the app's id plus `.widget`, its version the app's.
- One extension holds all of an app's widgets, listed in the one `WidgetBundle`.
- `.widget(of: .app)` ends every widget. It brings the `containerBackground` that macOS requires.

### Signing order

1. Sign the extension with its entitlements.
2. Then sign the app, **without `--deep`**.

`codesign --force --deep` signs the extension again with no entitlements. Checked
2026-12-22 on a throwaway bundle: sandbox entitlement present after a plain sign,
gone after a `--deep` sign, and macOS loads only a sandboxed widget. An app whose
build script signs with `--deep` drops it before it carries a widget.

### Blank after an update

macOS keeps the widget's program running while the app is replaced under it, sees two versions,
throws the drawings away and leaves the widget blank until someone removes it. `WidgetHost.start()`
ends the old program and asks for a redraw. Three updates in a row kept their widgets (2026-12-23).
A widget app that does not call `start()` at launch has this fault.

### One copy only

Put the extension in the installed copy, never in the repo or dev bundle too. Two
bundles with one widget id both register and macOS picks either.

A URL scheme has the same fault. sys-monitor's dev copy claimed `sysmonitor://` too, and macOS opened the
dev copy for the link (2026-12-24). Give the dev copy a scheme of its own in the build script. To see who
answers: `NSWorkspace.shared.urlForApplication(toOpen:)`, which opens nothing.

## Clicks and buttons

**A click opens a place.** `WidgetLink(to:)` for each row on medium and large, `.widgetURL` for a
small one. The app names a URL scheme in its Info.plist and answers in `application(_:open:)`. Used
for real: a click on sys-monitor's Memory widget opens its panel at MEM, on the screen the widget is
on. A link only ever opens something, because any page or program can send the same link.

**A button acts.** `WidgetButton(intent:)` with an `AppIntent` whose `perform` sends one word:
`await WidgetWord.send("NextOutput", to: app)`; the app hears it with `widgets.on("NextOutput") { … }`.
Xcode normally writes the metadata these need; the kit's build writes it from `W_INTENTS`. Pressed on
the real desktop: 4 of 4 presses reached two apps.

- The word carries nothing, and any program on the Mac can send it. So a button does only what is
  harmless and easily undone: check again, next device, pause. Never quit, delete, unmount or send.
- The widget is drawn again about a second after the press. Say the new state then; do not promise
  one before.

## Whose widget it is

Owner, 2026-12-25: "it is hard to tell apart which is from what app; can gcc::mac have a standard
convention of having them incidate what app is is". Every widget ends in `.widget(of: .app)`, in place
of `containerBackground`, and the kit then draws the same three things in the same places:

| Sign | Where | From |
|---|---|---|
| The app's icon, 20 points | Top right corner, on the first line | `Brand.png`, made from the app's `.icns` by the kit's `build.sh`, which refuses to build a widget without one |
| A wash of the app's colour | Out of that corner | `WidgetBrand.tint` |
| The app's name | Start of the last line, where cost and name both fit | `WidgetFoot`, by itself |

```swift
extension WidgetBrand {
    static let app = WidgetBrand(name: "Audio Doctor", tint: …) { c, size in … }   // the closure is optional
}
```

The closure is the app's own touch, drawn behind the icon and faded out by the kit: rings of sound, two
waves, a block map, railway lines, the four pad shapes. Take it from the banner in the app's Settings
(`settings.md`, Live header).

- **It may not look like the widget's own figures.** NTFSUtil's blocks behind its block chart, and pad shapes
  over two pads, read as data. Where the shapes are the same, keep to the top 38 points.
- Nothing else goes in the top right corner. The time stands left of the icon by itself. Two columns start
  under the first line, never beside it.
- A widget with a ground of its own (i-dream's night) uses `.widget(of: .app) { ground }` and gets the icon and the name.
- The icon carries it when the desktop is grey, so look at it at 20 points: one bold shape.
- `W_ICON` in `build-widget.sh` is for the pictures.

## Drawing it

- **The desktop takes the colour away.** While another window has focus, macOS can
  draw desktop widgets in grey. Seen on the owner's desktop: the green state dot
  and the gold bars both came out grey. Say state in a word, and mark trouble by
  shape, position or an icon as well as by colour. `@Environment(\.widgetRenderingMode)`
  tells the view which mode it is in.
- One question per widget, answered in the first line, the largest text on it.
- Small: one state and one figure. Medium: add a short list. Large: a list of up
  to eight rows. Give each size its own layout, never one layout scaled.
- Show the reading's time in a corner (`WidgetHead`).
- **The last line is what the app costs**, on every size that has room (`WidgetFoot`): the share of
  one core over the past day and the memory now, from sys-monitor. It turns to a warning mark when the app
  is heavy, and is absent without sys-monitor.
- Fill the size. A state with little to say (one device, no button) still needs its own layout: the
  small Sound widget cut a name in half above an empty third.
- No scrolling, no animation, no "loading" state. `placeholder(in:)` draws the
  shape with no data.
- Tokens, type and colour otherwise follow `design.md`.

## Proving it

1. **Pictures, before installing.** `bash Widget/build-widget.sh --preview <dir>` draws each size and
   state, dark and light. Put them on one sheet and read it. Include the bad state, nothing to show,
   the app not running, and the longest real names. They do not show the grey desktop mode.
2. **Registered.** `pluginkit -m -v -p com.apple.widgetkit-extension` prints the installed path and
   the version just built.
3. **On the real desktop**, with a turn on the screen (`features/s4s.md`). An agent can place one:
   right-click the desktop, Edit Widgets, search for the app, drag it out. Press each button, click a
   row, then install the app again and see that the widget is not blank. Remove your own test widgets
   after: right-click, Remove Widget.
4. **A picture without the screen.** Find the window owned by Notification Centre
   (`CGWindowListCopyWindowInfo`), then `screencapture -x -o -l <window id> out.png`. Works while the
   owner is using the Mac, and takes no focus.
5. **Not a drain.** `ps -o etime,time,rss -p <pid of the .appex>` twice, 60 s apart: TIME must not
   move between redraws. Then the app's idle figure against its baseline (`perf.md`).

"Show the desktop" from a script is `open -a "Mission Control" --args 1`. Right-clicking a widget that
is behind a window opens that window's menu, so check what is in front first.

## What is built, and what could be

| App | Widgets |
|---|---|
| sys-monitor | What happened (what felt wrong today and why), Past day, The week, Memory, Storage, Your apps (what each costs), Left behind, This Mac (3D, a drawn picture) |
| Audio Doctor | Sound: where it goes and why, next device, pause healing |
| NTFSUtil | Drives: writable or not, how full, safe to unplug |
| Xenon Doctor | Controllers: battery, the chain, check again |
| Dictation, i-dream | One each, built here and wired by their own sessions |

Switchboard's are its own session's to build. The ideas sent to it: decisions waiting on the owner
(`~/.claude/assets/decision-pages/.pending.txt`) and the week's Claude limit. The owner ruled on
2026-12-11 that decision pages, comments, Switchboard and frontdesk stay separate, so no widget merges
them into one inbox.
