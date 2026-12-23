---
brief: Windows in a Claude-made Mac menu bar app. Which window kind to pick, the Settings window scaffold and layout, the app menu so ⌘Q and ⌘W work, Dock and app switcher presence (default OFF), the title-bar icon, one running copy, and quitting.
triggers:
  - topic:macos-menubar
  - topic:appkit
  - phrase:"DockPresence"
  - phrase:"AppMenu"
related:
  - features/mac-apps/README.md
  - features/mac-apps/kit.md
  - features/mac-apps/settings.md
tier: 3
category: features
updated: 2026-12-23
stale_after_days: 120
---

# Windows, menus and the Dock

## One window, two shapes

Owner, 2026-12-23, on Settings opening as a second window beside an app's own: "I want you to combine
them both … single window for these ones too". An app has one window. Settings is a part of it.

| The app | Its window | Kit |
|---|---|---|
| Has nothing but a panel and preferences | Settings, with a sidebar | `SettingsKit.Shell` |
| Has pages of its own (status, devices, drives) | Those pages as tabs under the banner, then Settings and About as two more tabs. Settings shows its pages as chips under the tabs | `SettingsKit.TopBar` |

Both have the live banner, theme, size and what the app costs, so nothing is lost by choosing one.
`TopBar` is a view apart from the content, so AppKit tabs can sit under it (Xenon Doctor
`UI/DoctorWindow.swift`); in SwiftUI see Audio Doctor. ⌘, goes to Settings on the page that was open
last, ⌘ and a digit picks a tab, Control-Tab moves along.

When melding two windows, write down first where every page, switch, preview and key goes, and check the
list against the result.

Faults this found:

- **A gap over the banner.** `TopBar` leaves room for the title bar itself. A hosting view adds the same
  room again: `host.safeAreaRegions = []`, or `.ignoresSafeArea(edges: .top)`.
- **The tab says one page, the content shows another.** A view made in answer to a `@Published` change is
  made before the new value lands, and is never told. Send `objectWillChange` on the next turn of the
  main queue.
- **A thick ring round the first control on opening**, on a Mac set to move the keyboard between
  controls. Put `SettingsKit.FirstFocus()` in the background of a window or a panel.

## Window kinds

| Kind | Looks like | Example | Use it for |
|---|---|---|---|
| Panel | Flush under the menu bar icon, a header with state and the main switch, cards, a footer of actions | ntfsutil, audio-doctor | The everyday glance and actions |
| Doctor window | Segmented tabs over a stack of cards on a translucent backdrop | audio-doctor, xenon-doctor | A small app with a few views of one thing |
| Settings window | System Settings: translucent sidebar of pages with a header card, a grouped form per page, search | sys-monitor Settings | Preferences, anything with many knobs |
| Dashboard | Translucent sidebar, a grid of solid summary cards, charts, lists, a status line, key help | i-dream dashboard | A dense live overview |
| Manager | A few tabs of cards on a translucent backdrop | ntfsutil manager | Acting on a short list of things |

Rules, each with its check:

| The app must | Check |
|---|---|
| Panel hangs flush under the icon (no popover arrow) and closes on Esc and an outside click | Click the icon on the real screen |
| One main window for what the panel cannot hold, with tabs or a sidebar, opened on the screen under the pointer | `--snapshot … --view <tab>` per tab |
| Settings window in the System Settings layout: translucent sidebar of pages, each with a coloured icon tile, a see-through title bar, the page's grouped `Form` beside it. Never one long form | Screenshot the real window |
| Every sidebar of pages (Settings window or Dashboard) opens with a non-clickable header card: app icon, app name, one-line subtitle (version or state) | Screenshot; the card is the first thing in the sidebar |
| Every main window shows the app icon beside its title: `DockPresence.decorate(window)` | Screenshot the real, active window |
| A window or panel with no title bar that a person can resize does it by `ResizeEdge`, never by `.resizable` alone nor by a grip drawn in its content | Press on the very edge and drag, then again just outside it: both resize, and the edge glows before the press |
| Settings offers appearance (System, Light, Dark) and size at the foot of its sidebar, an About page, a live header card and previews: `settings.md` | Flip each and screenshot |

Five click faults that no picture shows:

- A click on the app's own menu bar icon also reaches a global mouse monitor on newer systems.
  A panel that closes on outside clicks then closes on the press and opens again on the release.
  Use the kit's `OutsideClick`: `start()` when the panel opens, `stop()` when it closes, and ask
  `justClosed` before opening. The last one is for the icon on a second display, which cannot be
  recognised by its place.
- A click in the app's own window does not reach that global monitor, so the panel stays open over it.
  `OutsideClick` listens for both since 2026-12-23.
- **Another app comes forward in the middle of the click.** A panel that also closes when another app is
  activated closes on that, and the release opens it again (6 of 6 in i-dream, 0 of 6 once fixed). Remember
  when it closed for any reason but its own click, and do not open within 0.4 s of it. `justClosed` knows
  only about closes by a press.
- A tap gesture can miss the first click after the panel opens. Put
  `.allowsWindowActivationEvents(true)` on the panel's root view (macOS 15 and later).
- With a second window open for typing, the panel no longer has the keyboard, and macOS spends
  the next press on giving it back. Override `sendEvent` in every window that holds buttons and
  call `makeKey()` before a left press when `!isKeyWindow` (switchboard-mac
  `Sources/AnchoredPanel.swift`, `takeKeyboard`).

### The resize edge

macOS gives a borderless `.resizable` window an edge a few points thick and shows
nothing there, so the owner kept missing it. `ResizeEdge` (`kit.md`) wraps the
content, stands mostly outside it in a clear margin, glows softly while the pointer
is on the window and lights the side or corner a press would take.

```swift
let edge = ResizeEdge(content)                       // content: the card's own view
edge.tint = { lineColour }                           // asked again each time it lights
edge.cornerRadius = 12
edge.minimum = NSSize(width: 300, height: 30)
edge.widthOnly = isFolded                            // a folded window keeps its height
edge.ended = { save(ResizeEdge.contentFrame(for: window.frame)) }
let window = NSPanel(contentRect: ResizeEdge.windowFrame(for: cardFrame), styleMask: [.borderless], …)
window.contentView = edge                            // borderless, without .resizable
```

- The window's own shadow goes while the glow shows, or macOS outlines the glow in black.
  `ResizeEdge` does this by itself, for a window that has a shadow.
- Restore with `setFrameUsingName(name, force: true)`. A window without `.resizable` otherwise gets
  back its place and not its size (Dictation, 2026-12-23).
- The window is 10 pt larger than the card on every side. Save, place and compare
  `contentFrame(for:)`, never `window.frame`, or each launch grows the window.
- The clear margin takes presses only because `ignoresMouseEvents` is set to `false`
  outright. Left alone, macOS passes presses on clear parts to the window behind.
- Checked with `NSWindow.windowNumber(at:belowWindowWithWindowNumber:)`, which says
  which window a press would reach without moving the mouse.

**Who needs it** (owner, 2026-12-23: sys-monitor's panel was "hard to drag to resize", and the glow
"makes the borders prettier"; cost comes first, and the drag alone is enough where the glow costs):

| Window | Edge |
|---|---|
| Desk window, floating list, any borderless window the person sizes | `ResizeEdge(content)`: every side |
| Panel under the menu bar with a height to choose | `ResizeEdge(content, parts: .bottom)`: its foot only |
| Window with a title bar | macOS's own edge. Nothing to add |
| Panel that is as tall as its content, hover card, box | None. There is no size to choose, so no glow that promises one |

Has it: Switchboard's desk windows, Dictation's list, sys-monitor's panel. No other app here has a
borderless window with a size to choose (checked 2026-12-23).

**A panel's foot.** sys-monitor drew a 12 pt grip above 8 pt of padding. The padding took no press, so
a drag that began on the edge itself did nothing. `reach` covers the grip and the padding:

```swift
let edge = ResizeEdge(host.view, parts: .bottom)
edge.reach = gripHeight + padding                    // into the content; 10 pt more hang below it
edge.began = { edge.minimum = …; edge.maximum = … }  // once a drag: a content height costs a full layout
```

- **The least height is what the content can be drawn in, not what it would like.** A scrolling list has
  every row in its `fittingSize`, so a panel floored there cannot be dragged at all once the list is
  long: sys-monitor with 20 rows at large text was stuck at 1084 pt both ways, and the owner called it
  hard to drag. Ask `host.sizeThatFits(in: CGSize(width: w, height: 1))`, and give the hosting view a low
  vertical compression resistance. The most is the screen, not a number.
- **A chosen height is kept.** Whatever grows the window to its content has to stop once someone has
  dragged it, or the next reading undoes the drag. `edge.doubled` gives the double click that goes back
  to a height that follows the content.
- Test the drag with the owner's own saved settings (`defaults read <bundle id>`): largest text, longest
  list. The same edge passed every check at medium text with ten rows.
- Only the named sides get a margin, so the panel's top and width stay the window's own. Its height is
  10 pt more than what is seen: sys-monitor keeps that in `DropPanel.foot`.
- The soft glow stays inside the content there and the shadow stays. The shadow goes only while the
  foot itself is lit.
- `NSPanel.orderOut` calls `light([], over: false)`, because a panel that goes from under the pointer is
  not told that it left.
- A rehearsal sets `edge.pointer`: the drag follows the real pointer, which sent presses do not move.

### The side popup

Owner, 2026-12-22, for Switchboard: rule and schedule editors get a side popup beside the
panel, so the row being changed stays in sight. A good default for any panel whose rows
open an editor. Copy switchboard-mac `Sources/SidePopup.swift` until the kit has it.

- One at a time. A row that opens takes the window from the row before it, and the
  close it sends must close that row only.
- It hangs from the window that holds the row, so it works from a desk window and
  from Settings too. It closes out of sight with its window and comes back with it,
  so a half-written form is not lost.
- It can take the keyboard; Esc closes it and hands the keyboard back.
- The window is as tall as the room and mostly clear; the editor grows inside it.
  Do not set `ignoresMouseEvents` here: presses on the clear part must fall through.

`NavigationSplitView` or `.navigationTitle` moves the title into a toolbar and
the icon disappears. Build the sidebar as an `HStack` instead (sys-monitor,
xenon-doctor `SettingsWindow.swift`).

## The Settings window scaffold

An `.accessory` app has no Dock icon and no key window, so a window needs an
explicit activation. Use a plain owner class that hosts the existing
SwiftUI view, so a dashboard tab and the window render one implementation.
Skip `NSWindowController` subclasses.

Mark the owner `@MainActor`. `NSWindow`, `NSHostingController` and `NSApp` are
main-actor isolated through `NSResponder`. Checked 2026-12-11 with Swift 6.3.3
and `swiftc -swift-version 6 -typecheck`: an unmarked `show()` draws seven
`ActorIsolatedCall` and main-actor mutation warnings (warnings, not errors, at
this compiler version), and the same method under `@MainActor` typechecks
clean. A menu callback running on the main thread does not make a plain method
main-actor isolated to the compiler, so a plain caller enters the actor with
`MainActor.assumeIsolated`.

One complete example: the window, the Dock lifecycle and the Settings switch.
`DockPresence` comes from ClaudeMacKit (`kit.md`).

```swift
@MainActor
final class SettingsWindowController: NSObject, NSWindowDelegate {
    private var window: NSWindow?
    private let onWillOpen: () -> Void          // owner closes any open menu or popover
    init(onWillOpen: @escaping () -> Void) { self.onWillOpen = onWillOpen; super.init() }

    func show() {
        onWillOpen()
        if window == nil {
            let w = NSWindow(contentViewController: NSHostingController(rootView: SettingsView()))
            w.styleMask = [.titled, .closable]
            w.isReleasedWhenClosed = false      // keep and reuse
            w.setContentSize(NSSize(width: 600, height: 680))
            w.delegate = self                   // reports the close
            DockPresence.decorate(w)            // app icon beside the title
            window = w
        }
        // The screen under the cursor, not NSScreen.main: main can be an asleep display.
        if let w = window {
            let scr = NSScreen.screens.first { NSMouseInRect(NSEvent.mouseLocation, $0.frame, false) } ?? NSScreen.main
            if let vf = scr?.visibleFrame {
                w.setFrameOrigin(NSPoint(x: vf.midX - w.frame.width/2, y: vf.midY - w.frame.height/2))
            } else { w.center() }
        }
        DockPresence.windowOpened()             // .regular if the setting is on, then activates
        window?.makeKeyAndOrderFront(nil)
    }

    func windowWillClose(_ n: Notification) { DockPresence.windowClosed() }
}

struct SettingsView: View {
    // Same key and same default as DockPresence reads: one literal, in the kit.
    @AppStorage(DockPresence.switcherKey) private var inSwitcher = DockPresence.switcherDefault
    var body: some View {
        Form {
            Toggle("Show in Dock and app switcher while a window is open", isOn: $inSwitcher)
        }
        // @AppStorage writes UserDefaults directly, so apply the policy here, while this window is open.
        .onChange(of: inSwitcher) { _ in DockPresence.apply() }
    }
}

// A plain NSObject (an app delegate, a menu target) enters the actor to use it:
final class Launcher: NSObject {
    private lazy var settings = MainActor.assumeIsolated { SettingsWindowController(onWillOpen: { /* close menu */ }) }
    @objc func openSettings() { MainActor.assumeIsolated { settings.show() } }
}
```

The kit targets macOS 13, where `onChange(of:perform:)` is the form that
compiles; on a macOS 14 or later target it is deprecated, so write
`.onChange(of: inSwitcher) { DockPresence.apply() }` there. Without the
`onChange`, flipping the switch leaves the Dock icon as it was until the next
open or close. Without `decorate`, `windowOpened` and the delegate, the window
never joins the switcher and the Dock icon never leaves.

Activation. `DockPresence.windowOpened()` activates the app with
`NSApp.activate(ignoringOtherApps: true)`, the form that works on macOS 13. From
macOS 14 `NSApp.activate()` is the newer form; the old one still compiles with no
deprecation warning on Swift 6.3.3. An `.accessory` app can be active, because
code can activate it and a click on one of its windows does too; it just has no
Dock icon.

The hosted view is self-contained: it reads UserDefaults or its own stores, not
the dashboard's live data object. Source:
`~/.claude/widgets/claude-instances/native/SettingsWindowController.swift`

## The app menu

A menu bar app has no visible menu bar, but macOS still routes ⌘Q, ⌘W and the
editing keys through `NSApp.mainMenu`. Without one those keys do nothing in its
windows and text fields. Use `AppMenu` (`kit.md`) and wire three places. The
Settings window above carries its own open and close calls; this is the same
wiring for a main window:

```swift
// At launch, once:
AppMenu.install(appName: "NTFSUtil", settings: (self, #selector(openSettings)))

// Where the main window is shown:
DockPresence.windowOpened()          // .regular + activate, if the setting is on
window.makeKeyAndOrderFront(nil)

// NSWindowDelegate and the Dock icon:
func windowWillClose(_ n: Notification) { DockPresence.windowClosed() }
func applicationShouldHandleReopen(_ s: NSApplication, hasVisibleWindows: Bool) -> Bool {
    if !hasVisibleWindows { showMainWindow() }
    return true
}
```

`AppMenu.install` and the `DockPresence` methods that touch windows
(`decorate`, `apply`, `windowOpened`, `windowClosed`) are `@MainActor`.
Delegate methods already are; a plain class or static helper is not, and Swift
refuses the call. Wrap it:
`MainActor.assumeIsolated { DockPresence.windowOpened() }` (Switchboard
`Transcript.swift`, Xenon Doctor `DoctorWindow.swift`). A probe that compiles a
hand-picked source list needs `AppMenu.swift` added (Switchboard
`tests/fixtures/*-probe.sh`).

Check: open a window, then
`osascript -e 'tell application "System Events" to get name of menu bar items of menu bar 1 of process "<App>"'`

## Dock and app switcher: default OFF

Owner ruling, 2026-12-11: "Default OFF" for "Show in Dock and app switcher
while a window is open". macOS ties the Dock icon and ⌘Tab together
(`.regular` gives both), so there is no switcher-only mode.

- The stored-value read falls back to `false`:
  `UserDefaults.standard.object(forKey: switcherKey) as? Bool ?? false`.
- **The hidden second default.** The Settings switch's
  `@AppStorage(switcherKey) var showsInSwitcher = false` carries its own
  literal. If it says `true`, the switch shows On while the app behaves Off for
  anyone with no stored value. Found in i-dream, NTFSUtil and sys-monitor on
  2026-12-11. Both literals must agree; with ClaudeMacKit both read one
  constant.
- Never write a default; a stored value always wins.
- When on: join the Dock and ⌘Tab while a window is open, leave when it closes,
  reopen from a Dock click.

Check: `rg -n "switcherKey|showsInSwitcher" Sources` shows `false` in both
places (or both read `DockPresence.switcherDefault`). The source check does not
show which store or setter the policy follows, so the live check in
`verify.md` ("The live Dock check") runs unset, stored On and stored Off, with
a toggle in both directions while the window is open. A running app with no
window open always reads UIElement, which proves nothing about the switch.

Set `.accessory` in `main.swift` before `app.run()`, and leave `LSUIElement`
out of `Info.plist`. NTFSUtil dropped the plist flag so app switchers that read
it treat the app like any other while its window is open. UNCONFIRMED:
AltTab's own behaviour.

## More than one screen

- A panel opens on the screen the pointer is on. `NSScreen.main` is the one with the keyboard, which is
  another one when the click was on a desktop widget.
- It never outgrows that screen. Set the ceiling from `visibleFrame`, and decide what gives way: the list
  first, then the sections scroll. Give a scrolling part its natural height as a maximum, or it takes all the
  room there is and leaves a gap (sys-monitor `PanelRootView.panelBody`).
- Read both on a 13 inch screen and a tall one, with every section open and the largest text.

## One copy, and quitting

| The app must | Check | Example |
|---|---|---|
| A second launch tells the first to show itself, then exits | Launch twice | ntfsutil `takeSingleInstanceLock` |
| Single-instance dedupe spares headless runs: skip pids whose args carry a `--flag` (killing them gave exit 143 on a `--dump`) | Run `--dump` beside the live app | switchboard `Sources/App.swift` (the `pgrep` dedupe) |
| Ask before quitting only when quitting would lose something; never block a shutdown | Quit with the risky state set up | ntfsutil `applicationShouldTerminate` |
