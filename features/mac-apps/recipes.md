---
brief: Numbered AppKit recipes for Claude-made Mac menu bar apps. Live settings propagation, a composited multi-colour menu bar badge, a hover card on the status item, view-based menu items, reading other processes without entitlements, a WidgetKit widget without Xcode, a helper binary the kernel refuses, and the lid angle, room light and screen brightness.
triggers:
  - topic:appkit
  - topic:macos-menubar
  - topic:macos-process-sampling
  - tool:claude-instances
  - phrase:"hover popover"
related:
  - features/mac-apps/README.md
  - features/mac-apps/perf.md
  - features/mac-apps/widgets.md
tier: 3
category: features
updated: 2026-12-24
stale_after_days: 180
---

# Recipes

Each recipe solves one AppKit problem that cost real debugging time. Sources:
`~/.claude/widgets/claude-instances/native/` (`Bar.swift`, `Settings.swift`,
`SettingsWindowController.swift`; its Dashboard window was removed on
2026-09-30),
`~/Code/Claude/sys-monitor/Sources/sys-monitor/`, research notes in
`~/.claude/widgets/claude-instances/.claude/output/20260704-widget/`.

## R1. Live settings: one broadcast, one observer

Every control writes a `UserDefaults` key, then posts ONE notification (for
example `.menuBehaviorDidChange`). A SINGLE observer does the union of side
effects: invalidate caches, restart timers, re-render rows, redraw the badge.
Adding a control is then mechanical: a key, `@AppStorage` plus `.onChange {
post() }`, a global accessor. Prefer this over a Combine sink per setting
unless the app already uses sinks (sys-monitor does).

Check: flip a setting; the panel and badge update without a relaunch.

## R2. A multi-colour menu bar badge

A status item's button is single-line: `attributedTitle` collapses newlines.
A badge with an icon, a count, stacked rows or coloured dots is drawn into one
`NSImage`:

```swift
let img = NSImage(size: NSSize(width: totalW, height: NSStatusBar.system.thickness),
                  flipped: false) { _ in /* icon.draw, attrStr.draw(at:), NSBezierPath dots */ true }
img.isTemplate = false          // required for per-element colour; template flattens it
btn.image = img; btn.imagePosition = .imageOnly; btn.title = ""
```

`.variableLength` items auto-size to the image. The height budget is about
22 pt; fit row height to the row count. A single-state icon stays a template
image so it follows the menu bar's appearance.

Check: read every state's icon in `--snapshot`.

## R3. Hover card on the status item

Add an `NSTrackingArea` to `statusItem.button` and implement the two callbacks
on the owner. A plain `NSObject` controller works only with the selector names
spelled out: macOS calls `mouseEntered:`, and a bare `@objc` on
`mouseEntered(with:)` exports `mouseEnteredWith:`. That compiles, then every
hover throws an error AppKit swallows, and the card never opens (i-dream,
Switchboard and Audio Doctor all had it, 2026-12-22). A subclass of
`NSResponder` that overrides the method needs nothing extra.

```swift
button.addTrackingArea(NSTrackingArea(rect: .zero,
    options: [.mouseEnteredAndExited, .activeAlways, .inVisibleRect], owner: self, userInfo: nil))

@objc(mouseEntered:) func mouseEntered(with e: NSEvent) { /* open the card after the delay */ }
@objc(mouseExited:) func mouseExited(with e: NSEvent) { /* start the linger timer */ }
```

i-dream declares both this way (`tools/widget2/Sources/App.swift`).

- A second tracking area on the card keeps it open while the pointer is on it;
  close after a short linger so crossing the gap does not close it. Audio
  Doctor opens after 0.35 s.
- Never poll the pointer on a timer (`perf.md`).
- Use `NSVisualEffectView` with `.toolTip` material (`design.md`), and guard on
  "menu not open" so hover and click do not fight.

Check: rest on the icon on the real screen; move onto the card; it stays. Then
this prints nothing for your app:
`/usr/bin/log show --last 5m --predicate 'eventMessage CONTAINS "_dispatchMouseEntered"'`

## R4. View-based menu items do not send their action on a click

An `NSMenuItem` with a custom `view` gets no click action and no standard
highlight: the view owns the pointer and draws the row. Use `MenuRowView` from
the design kit (handles `mouseUp`, draws its own hover) and `ClosureMenuItem`
for plain closure items. The item's keyboard equivalent and type-select still
work, because they belong to the item and the menu, not to the view (Apple,
"Using Views in Menu Items").

Check: two separate runs. Click the row: its action runs. Then use the
keyboard: open the menu, arrow to the row and press Return, and press the
item's key equivalent if it has one. The click test covers only the pointer
path, so the keyboard run is required.

## R5. Reading other processes without an entitlement

An ad-hoc signed app can read only the user's own processes.

- **CPU time is in mach ticks.** `pti_total_user` and `pti_total_system` from
  `proc_pidinfo` are not nanoseconds. On Apple Silicon a tick is 125/3 ns, so
  skipping `mach_timebase_info` shows every process at 1/42 of its real CPU.
  Guard it with a test that burns known CPU and reads itself back.
- **`/bin/ps` is setuid root.** It reports CPU time and resident memory for
  every process, system ones included, in about 30 ms. Parse
  `ps -Axco pid=,ppid=,time=,rss=,comm=` and delta the time yourself.
- **`top` is the only footprint source for system processes**, and costs 0.6 to
  0.7 s of CPU per listing, even for one pid. Read it in the background, rarely,
  and cache it.
- `kernel_task` cannot be read: `ps` omits it, the kernel refuses pid 0, `top`
  prints its CPU time to the second, and subtracting all processes from the
  machine total leaves nonsense (measured 210% of a core against under 10%
  real).
- Folder sizes: `du -skx` per top-level folder, on demand, cached. Desktop,
  Documents and Downloads raise a permission prompt, so scan only on an
  explicit click.

Code: sys-monitor `Sampling/RestrictedProcessReader.swift`; evidence in
`~/Code/Claude/sys-monitor/docs/17-audit-2026-11.md`

## R6. A WidgetKit widget without Xcode

The command line tools are enough, with an ad-hoc signature. The whole method,
the budget, the signing trap and the proof steps are in
`features/mac-apps/widgets.md`

## R8. The lid's angle, the room's light and the screen's brightness

Read without a permission question or an entitlement, on an M5 Max with macOS 27.2.

| Reading | From |
|---|---|
| Lid, in whole degrees, 0 shut | HID device with `PrimaryUsagePage` 0x20 and `PrimaryUsage` 0x8A; feature report 1 is its number, then the angle, low byte first. About 1 ms |
| Room light, in lux | Registry value `CurrentLux` |
| Screen, in nits | Registry value `BrightnessMilliNits`, divided by 1,000 |

- Read the lid 4 times a second while it is on screen and 30 while it moves; fill in the steps between degrees, and let
  one degree of unrest move nothing.
- Lid shut does not mean the Mac is asleep: with an outside screen it works at 0 degrees.
- The motion sensors beside it are marked as restricted by macOS. Leave them alone.
- A Mac without the sensor gives nil. Draw the lid at its usual angle.

Code: sys-monitor `Sampling/LidSensor.swift`, `Sampling/SensorLinks.swift`

## R7. A helper binary the kernel refuses

A CLI the app shells out to can start dying with `exit 9` (SIGKILL) while
`codesign -v` says it is valid. The kernel log shows
`load code signature error 2 for file "<name>"`: the cached signature no longer
matches. A fresh copy clears it:

```bash
cp -p ~/.local/bin/i-dream ~/.local/bin/i-dream.fresh
~/.local/bin/i-dream.fresh --version          # runs: the copy is accepted
mv ~/.local/bin/i-dream ~/.local/bin/i-dream.stale
mv ~/.local/bin/i-dream.fresh ~/.local/bin/i-dream
```

Find it with:
`/usr/bin/log show --last 1h --style compact --predicate 'eventMessage CONTAINS "code signature error"'`
