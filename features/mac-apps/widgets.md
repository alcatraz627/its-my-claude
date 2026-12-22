---
brief: How to build a macOS desktop widget (WidgetKit) with only the command line tools, what it may cost, how to feed it, sign it, draw it and prove it. Read before adding a widget to Switchboard, Audio Doctor or a gcc surface. Not for a menu bar panel or a live desk panel.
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
updated: 2026-12-22
stale_after_days: 180
---

# Desktop widgets

Reader: an agent adding a WidgetKit widget to one of the owner's Mac apps.
Working example: `~/Code/Claude/sys-monitor/Widget/`, on the owner's desktop
since 2026-12-22 (macOS 27.2, ad-hoc signature, no Xcode). Every figure below
was measured on it unless the line names another source.

## Widget or desk panel

| Need | Use |
|---|---|
| A figure still true 15 to 60 minutes later, a click that opens the app | A widget |
| Live values, sliders, scrolling, buttons that act in place | A desk panel: Switchboard's `Sources/DeskPanels.swift` |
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

What would turn one into a drain:

- The app calling `WidgetCenter.shared.reloadTimelines(ofKind:)` on a timer. Call
  it only when the shown value changed, and never more often than every 5 minutes.
- Starting a process, or reading a large file, inside `getTimeline`.
- An app that samples only so the widget has something to show.
- `.after(date)` closer than 15 minutes. Use `.never` plus a reload from the app
  when the app knows about every change.

For a countdown, use `Text(date, style: .timer)` or `.relative`. macOS keeps it
moving with no redraw.

## Feeding it

The extension must be sandboxed, so it cannot list processes, run a script or
read an arbitrary path. Three ways in, best first:

1. **A file, through a read-only exception.** Proven here, ad-hoc signed:
   `com.apple.security.temporary-exception.files.home-relative-path.read-only`
   with the narrowest folder that works, slashes at both ends
   (`/Library/Application Support/<app>/history/`).
2. **Compile the app's own readers into the extension** for what the sandbox does
   allow (memory, disk space and battery work), so both show one figure.
3. **App groups or the network.** UNCONFIRMED here. An app group normally wants a
   developer team. Prefer a file.

Traps:

- `NSHomeDirectory()` is the extension's private container. Take the real home
  from `getpwuid(getuid())`.
- The writer replaces the file whole (write beside it, then rename), or appends
  whole lines, so a redraw never reads half.
- Store the time of the reading in the data. Show it, and show a plain state when
  it is old: sys-monitor says "Not recording" after 10 minutes.
- What the widget shows is on the desktop for anyone passing. No message text,
  prompts, tokens or customer names.

## Building it without Xcode

Copy `Widget/` from sys-monitor and change the names.

| File | Holds |
|---|---|
| `Widget/<Name>.swift` | Entry, provider, views, `Widget`, `@main WidgetBundle` |
| `Widget/Info.plist` | `CFBundlePackageType` `XPC!`, `NSExtensionPointIdentifier` `com.apple.widgetkit-extension`, `LSMinimumSystemVersion` 14.0 |
| `Widget/Widget.entitlements` | `app-sandbox` plus the read-only exception |
| `Widget/Preview.swift` | Draws every size and state to PNG |
| `Widget/build-widget.sh` | Compiles, signs, places it in `App.app/Contents/PlugIns/` |

- Compile: `swiftc -parse-as-library -application-extension -Xlinker -e -Xlinker _NSExtensionMain`.
- The extension's bundle id is the app's id plus a suffix: `<app id>.widget`.
- Its version equals the app's. Stamp both from one `VERSION`.
- One extension can hold many widgets: list them all in the one `WidgetBundle`.
- `.containerBackground(_:for: .widget)` is required, and needs macOS 14.
- `source tools/sdk.sh` first when `@State` fails to compile.

### Signing order

1. Sign the extension with its entitlements.
2. Then sign the app, **without `--deep`**.

`codesign --force --deep` signs the extension again with no entitlements. Checked
2026-12-22 on a throwaway bundle: sandbox entitlement present after a plain sign,
gone after a `--deep` sign, and macOS loads only a sandboxed widget.
**Switchboard's `scripts/build.sh` signs with `--deep` today**, so that line
changes before it can carry a widget. Keep its `-r=` requirement.

### One copy only

Put the extension in the installed copy, never in the repo or dev bundle too. Two
bundles with one widget id both register and macOS picks either.

## Clicking

- A click opens the app that contains the widget. Set `.widgetURL(...)` for the
  whole widget, or `Link` per row on medium and large, to land on one thing. The
  app needs the URL scheme in its Info.plist and `application(_:open:)`.
  UNCONFIRMED here: sys-monitor sets neither.
- Buttons and toggles inside a widget need App Intents, whose build step
  (`appintentsmetadataprocessor`) ships only with Xcode. It is not on this Mac.
  Design for a click that opens, not one that acts.

## Drawing it

- **The desktop takes the colour away.** While another window has focus, macOS can
  draw desktop widgets in grey. Seen on the owner's desktop: the green state dot
  and the gold bars both came out grey. Say state in a word, and mark trouble by
  shape, position or an icon as well as by colour. `@Environment(\.widgetRenderingMode)`
  tells the view which mode it is in.
- One question per widget, answered in the first line, the largest text on it.
- Small: one state and one figure. Medium: add a short list. Large: a list of up
  to eight rows. Give each size its own layout, never one layout scaled.
- Show the reading's time in a corner.
- No scrolling, no animation, no "loading" state. `placeholder(in:)` draws the
  shape with no data.
- Tokens, type and colour otherwise follow `design.md`.

## Proving it

1. **Pictures, before installing.** `bash Widget/build-widget.sh --preview <dir>`
   draws each size, dark and light, with live data, a full day, nothing, and old
   data. Read them. They do not show the grey desktop mode.
2. **Registered.** `pluginkit -m -v -i <extension id>` prints the installed path
   and the version just built.
3. **In the gallery.** The owner right-clicks the desktop, Edit Widgets, and looks
   for the app. An agent cannot add it for them.
4. **On the desktop.** Find the window owned by Notification Centre that carries
   the widget's display name (`CGWindowListCopyWindowInfo`), then
   `screencapture -x -o -l <window id> out.png`. This takes no focus.
5. **Not a drain.** `ps -o etime,time,rss -p <pid of the .appex>` twice, 60 s
   apart: TIME must not move between redraws. Then the app's own idle figure
   against its baseline (`perf.md`).
6. **How often it redraws.**
   `/usr/bin/log show --last 2h --style compact --info --predicate 'process == "<Name>" AND eventMessage CONTAINS "Request began"'`.
   macOS may drop these lines within hours, so read them the same day.

chronod logging "purging instead because we shouldn't cache it" after an install
does not mean failure. sys-monitor logged it and the widget worked.

## Next widgets, with where the data is

Paths checked 2026-12-22. Order is a recommendation, not a ruling. Each one shows a
single surface: the owner ruled on 2026-12-11 that decision pages, bfb comments,
Switchboard and frontdesk stay separate (`features/mac-app-switchboard.md`), so no
widget merges them into one inbox.

| # | Widget | Answers | Data | Lives in | Before it can ship |
|---|---|---|---|---|---|
| 1 | Decisions waiting | "Is anything waiting on me?" Count, titles, age | `~/.claude/assets/decision-pages/.pending.txt` (one id a line) and `pages.json` beside it (titles, times) | Switchboard | Signing fix above. A click opens the page |
| 2 | Limits | "How much Claude is left this week?" | `~/.claude/widgets/.limits.json` holds the week's percent and reset time | Switchboard | A read exception for a folder of its own: this file sits among unrelated ones |
| 3 | To read | "What was written for me?" | No single list found. bfb threads sit in `<file>.md.bfb.json` beside each document | Switchboard or bfb | Something must write one list first |
| 4 | Sound | "Which device is in use, and why?" | Audio Doctor keeps settings in UserDefaults and writes no state file | Audio Doctor | The app writes a small state file on each switch, then reloads the widget. Changes are rare, so `.never` fits |

Ship 1 and 2 as two widgets in one Switchboard extension.
