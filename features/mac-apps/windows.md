---
brief: Windows in a Claude-made Mac menu bar app. Which window kind to pick, the Settings window scaffold and layout, the app menu so ⌘Q and ⌘W work, Dock and app switcher presence (default OFF), the title-bar icon, one running copy, and quitting.
triggers:
  - topic:macos-menubar
  - topic:appkit
  - phrase:"settings window"
  - phrase:"DockPresence"
  - phrase:"AppMenu"
related:
  - features/mac-apps/README.md
  - features/mac-apps/kit.md
tier: 3
category: features
updated: 2026-12-11
stale_after_days: 120
---

# Windows, menus and the Dock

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
| Every main window shows the app icon beside its title: `DockPresence.decorate(window)` | Screenshot the real, active window |
| Settings offers appearance (System, Light, Dark), text size, and other common visual options | Flip each and screenshot |

`NavigationSplitView` or `.navigationTitle` moves the title into a toolbar and
the icon disappears. Build the sidebar as an `HStack` instead (sys-monitor,
xenon-doctor `SettingsWindow.swift`).

## The Settings window scaffold

An `.accessory` app has no Dock icon and no key window, so a window needs an
explicit activation. Use a plain owner class that hosts the existing
SwiftUI view, so a dashboard tab and the window render one implementation.
Skip `NSWindowController` subclasses, and mark the class `@MainActor` only when
the codebase already does.

```swift
final class SettingsWindowController {
    private var window: NSWindow?
    private let onWillOpen: () -> Void          // owner closes any open menu or popover
    init(onWillOpen: @escaping () -> Void) { self.onWillOpen = onWillOpen }
    func show() {
        onWillOpen()
        if window == nil {
            let w = NSWindow(contentViewController: NSHostingController(rootView: SettingsView()))
            w.styleMask = [.titled, .closable]
            w.isReleasedWhenClosed = false      // keep and reuse
            w.setContentSize(NSSize(width: 600, height: 680))
            window = w
        }
        // The screen under the cursor, not NSScreen.main: main can be an asleep display.
        if let w = window {
            let scr = NSScreen.screens.first { NSMouseInRect(NSEvent.mouseLocation, $0.frame, false) } ?? NSScreen.main
            if let vf = scr?.visibleFrame {
                w.setFrameOrigin(NSPoint(x: vf.midX - w.frame.width/2, y: vf.midY - w.frame.height/2))
            } else { w.center() }
        }
        NSApp.activate(ignoringOtherApps: true)
        window?.makeKeyAndOrderFront(nil)
    }
}
```

The hosted view is self-contained: it reads UserDefaults or its own stores, not
the dashboard's live data object. Source:
`~/.claude/widgets/claude-instances/native/SettingsWindowController.swift`

## The app menu

A menu bar app has no visible menu bar, but macOS still routes ⌘Q, ⌘W and the
editing keys through `NSApp.mainMenu`. Without one those keys do nothing in its
windows and text fields. Use `AppMenu` (`kit.md`) and wire three places:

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

`AppMenu` and `DockPresence` are `@MainActor`. Delegate methods already are; a
plain class or static helper is not, and Swift refuses the call. Wrap it:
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
places. Live: with the switch on, open the window and run
`lsappinfo info -only applicationtype <App>`; it reads `Foreground`, and
`UIElement` after closing. A running app with no window open always reads
UIElement, which proves nothing about the switch.

Set `.accessory` in `main.swift` before `app.run()`, and leave `LSUIElement`
out of `Info.plist`. NTFSUtil dropped the plist flag so app switchers that read
it treat the app like any other while its window is open. UNCONFIRMED:
AltTab's own behaviour.

## One copy, and quitting

| The app must | Check | Example |
|---|---|---|
| A second launch tells the first to show itself, then exits | Launch twice | ntfsutil `takeSingleInstanceLock` |
| Single-instance dedupe spares headless runs: skip pids whose args carry a `--flag` (killing them gave exit 143 on a `--dump`) | Run `--dump` beside the live app | switchboard `Sources/App.swift` (the `pgrep` dedupe) |
| Ask before quitting only when quitting would lose something; never block a shutdown | Quit with the risky state set up | ntfsutil `applicationShouldTerminate` |
