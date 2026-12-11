---
brief: How to build a macOS menu-bar app here. Copy the design kit and packaging from switchboard-mac, add headless checks, then the AppKit patterns (settings window, live-propagation, composited badge, hover popover), the cost of a hidden panel, cheap motion, reading other processes, a WidgetKit widget built without Xcode, and variant rounds for an app's look.
triggers:
  - topic:macos-menubar
  - topic:appkit
  - topic:swift-app
  - tool:claude-instances
  - tool:switchboard
  - phrase:"menu bar widget"
  - phrase:"menu bar app"
  - phrase:"settings window"
  - phrase:"widgetkit"
  - phrase:"desktop widget"
  - topic:macos-process-sampling
related:
  - conventions/visual-design.md
  - features/desktop-automation.md
  - conventions/ui-variant-ideation.md
tier: 3
category: features
updated: 2026-12-11
stale_after_days: 180
---

# macOS menu-bar widget patterns (AppKit)

Distilled, reusable patterns for building an `.accessory`-policy macOS menu-bar
app (an `NSStatusItem` dropdown + optional panels/windows). Extracted from three
real apps in this account: **`~/Code/Claude/switchboard-mac/`** (the one to copy
from: packaged, headless-checkable, documented), **`~/.claude/widgets/claude-instances/native/`**
(the richest dropdown) and **`~/Code/Claude/sys-monitor/`**. It captures the
cross-project scaffolding and the non-obvious gotchas that cost real debugging time.

## 0. Starting a new app: copy these, in this order

1. **The design kit.** Copy `switchboard-mac/Sources/DesignKit.swift` and
   `Sources/Palette.swift` (AppKit/SwiftUI only, no other deps), and `PT` from
   `Sources/PolicyPanel.swift` if the app has a SwiftUI panel. Trim
   `PaletteToken` to what you use; keep the severity three. Copying is the
   ruled approach (owner, 2026-09-28): no shared package, drift between apps is
   acceptable. The rules the kit encodes, and why, are in
   `switchboard-mac/docs/dev/design-kit.md`; read it before adding any colour or size.
2. **The packaging.** Copy `scripts/build.sh`: it globs `Sources/*.swift` (no
   hand-kept source list to drift), builds a real `.app` bundle with
   `LSUIElement`, ad-hoc signs it, installs to `~/Applications` and registers a
   LaunchAgent. See §6.
3. **The headless flags.** Add `--dump` and `--snapshot out.png [--light]` in
   `main.swift` before the UI grows (§7). Copy `scripts/snapshots.sh`.
4. **The tests.** Copy the shape of `tests/run-tests.sh` (bash + swiftc +
   python3, no framework) and one probe from `tests/fixtures/`.

## 1. A standalone Settings window (the scaffold)

An `.accessory` app has no Dock icon and no key window by default, so a Settings
window needs an explicit activation dance. Use a plain owner class (NOT an
`NSWindowController` subclass, and NOT `@MainActor` unless the whole codebase is, since
menu actions already run on main) that hosts an existing SwiftUI view via
`NSHostingController`, so the dashboard tab and the window render one implementation.

```swift
final class SettingsWindowController {
    private var window: NSWindow?
    private let onWillOpen: () -> Void          // owner closes any open menu/popover
    init(onWillOpen: @escaping () -> Void) { self.onWillOpen = onWillOpen }
    func show() {
        onWillOpen()
        if window == nil {
            let host = NSHostingController(rootView: SettingsView())   // reuse the existing view
            let w = NSWindow(contentViewController: host)
            w.styleMask = [.titled, .closable]
            w.isReleasedWhenClosed = false      // keep + reuse; don't rebuild each open
            w.setContentSize(NSSize(width: 600, height: 680))
            window = w
        }
        // Open on the screen UNDER THE CURSOR, not NSScreen.main: main can be an
        // asleep/secondary display, and the window then opens invisibly there.
        if let w = window {
            let scr = NSScreen.screens.first { NSMouseInRect(NSEvent.mouseLocation, $0.frame, false) } ?? NSScreen.main
            if let vf = scr?.visibleFrame {
                w.setFrameOrigin(NSPoint(x: vf.midX - w.frame.width/2, y: vf.midY - w.frame.height/2))
            } else { w.center() }
        }
        NSApp.activate(ignoringOtherApps: true)   // the accessory activation dance
        window?.makeKeyAndOrderFront(nil)
    }
}
```

The hosted SwiftUI settings view must be self-contained (reads UserDefaults /
its own stores, no dependency on the dashboard's live data object) so it can host
in both the window and a dashboard tab with zero refactor.

## 2. Live-propagation: one broadcast, one observer

The house pattern here (claude-instances) is deliberately coarse and cheap: every
control writes a `UserDefaults` key then posts ONE `Notification` (e.g.
`.menuBehaviorDidChange`); a SINGLE observer does the union of side effects
(invalidate caches, restart timers, re-render rows, redraw the badge). Adding a
control is then mechanical: define a key, expose it (`@AppStorage` + `.onChange {
post() }`), read it via a global accessor. Prefer this over per-setting Combine
sinks unless the app already uses them (sys-monitor does), because the broadcast avoids
wiring a new sink per control.

## 3. Menu-bar badge as a composited NSImage

A status item's button is **single-line**: `attributedTitle` collapses newlines,
so a multi-row / multi-color badge (icon + count + stacked rows + colored dots)
must be drawn into ONE `NSImage`:

```swift
let img = NSImage(size: NSSize(width: totalW, height: NSStatusBar.system.thickness),
                  flipped: false) { _ in /* icon.draw / attrStr.draw(at:) / NSBezierPath dots */ true }
img.isTemplate = false          // MANDATORY for per-element color: template flattens to fg
btn.image = img; btn.imagePosition = .imageOnly; btn.title = ""
```

`.variableLength` status items auto-size to the image width, so no manual length.
The menu-bar height budget is ~22pt; auto-fit row height to the row count.

## 4. Hover popover on the status item

Add an `NSTrackingArea` to `statusItem.button` with
`[.mouseEnteredAndExited, .activeAlways, .inVisibleRect]` and implement
`@objc func mouseEntered(with:)` / `mouseExited(with:)` on the owner, which may be
a plain `NSObject` controller. audio-doctor, ntfsutil and switchboard-mac all do
this. A second tracking area on the card's own view keeps it open while the pointer
is on it; close after a short linger so crossing the gap between icon and card does
not close it.

Do not poll the pointer on a timer. Switchboard polled at 16 Hz until 2026-12-11;
dropping the poll took its idle wakeups from about 9 a second to under 1.

```swift
button.addTrackingArea(NSTrackingArea(rect: .zero,
    options: [.mouseEnteredAndExited, .activeAlways, .inVisibleRect], owner: self, userInfo: nil))
```

Match the dropdown's material with an `NSVisualEffectView(material: .menu)` as the
popover content; guard on "menu not open" so the hover and the click-menu don't fight.

## 5. Test-rig gotchas (multi-display Macs)

- `NSScreen.main` may be an **asleep** external/built-in display; a window centered
  there is invisible. Center on the cursor's screen (see §1).
- `cliclick` cursor positioning is **badly skewed** across a dual-display setup
  (asked-for vs landed coords differ by 40–170px), so don't trust it for pixel-precise
  automated hover tests; drive UI via a programmatic one-shot trigger + `screencapture`
  instead, and `caffeinate -u` so the display doesn't sleep mid-capture.

## 6. Ship a bundle, not a bare binary

A bare `swiftc` binary works until the app needs a version, its own
preferences domain, or files beside it. Build a `.app` from day one:

- **Helpers and assets inside the bundle** (`Contents/Resources/lib`), found
  via `Bundle.main.resourcePath`, with an env override (`<APP>_LIB`) so tests
  run them from the source tree. Never hard-code `~/.claude/widgets/<app>/…`:
  it breaks the moment the repo moves or someone clones it.
- **State in `~/Library/Application Support/<App>/`**, with an env override
  for tests. When moving state from an old location, copy (never move) on first
  read, so a rollback still finds it.
- **Preferences follow the bundle id.** A bare binary's defaults domain is its
  process name; a bundle's is its id. When an app changes identity, copy the
  known keys once from `UserDefaults(suiteName: "<old-domain>")` behind a
  `migrated…` flag (see `PreferenceMigration` in switchboard's `AppSupport.swift`).
- **Single-instance dedupe must spare headless runs.** Killing every process
  with your name at launch also kills a `--dump` running beside the new
  instance (it did, exit 143). Skip pids whose args carry a `--flag`.
- **Optional integrations hide, never break.** Anything outside the repo
  (a `~/.claude` script, pm2, a CLI) goes through one `Integrations` check;
  a missing tool hides its row or tab.

## 7. Headless checks from the first commit

Every surface should be exercisable without a screen: `--dump` prints the rows
as text, `--snapshot` renders the real SwiftUI view offscreen via
`NSHostingView` + `cacheDisplay` in a chosen `NSAppearance`. Then read the PNG
in dark and light before calling a UI change done. A headless render reports
its own process's state (e.g. a power assertion it does not hold), so check
live-only state against the running app, not the snapshot.

## 8. View-based menu items never send their action

An `NSMenuItem` with a custom `view` gets no action and no highlight: the view
owns the mouse. Use `MenuRowView` from the design kit (handles `mouseUp`,
draws its own hover) and `ClosureMenuItem` for plain closure items.

## 9. A closed panel still costs CPU unless you stop feeding it

A panel that is ordered out but kept (`isReleasedWhenClosed = false`) keeps its
SwiftUI views alive. If they observe the live store, every publish lays out and
redraws a window nobody can see.

- Measured in sys-monitor: about 13% of a core in bursts with the panel closed.
- The fix is a second store that the panel observes. Feed it from the live store
  with a Combine sink while the panel is open, and drop the sink on close.
- After the fix the same app idled at 0.4%.
- How to see it: `sample <pid> 8 -file out.txt`, then look for
  `layoutIfNeeded` and CoreGraphics under the main thread.

Check idle CPU after any change that adds animation. `top -l 5 -s 4 -pid <pid>`
and the growth of its TIME column is enough.

## 10. Motion: what is cheap and what is not

Animations are how a panel stops feeling clunky, but they are not free.

| Motion | Cost | Use it for |
|---|---|---|
| `.animation(_, value: ids)` on a `LazyVStack` | low | rows sliding to a new rank |
| `.transition(.opacity)` on a section | low | a section opening |
| `.contentTransition(.numericText())` | a blurred redraw per figure | a handful of header figures, never a list |

Two more rules from the same work.

- Reserve the height of a line that appears later, so nothing shifts when the
  first data lands.
- Hold the last list, dimmed, while a fresh one is measured. Blanking to a
  "measuring" message on every open reads as a flicker.

Motion cannot be verified from a still render. Say so, and ask the owner to look.

## 11. Reading other processes without an entitlement

An ad-hoc signed app can read only the user's own processes. Three facts cost
real time to learn.

- **CPU time is in mach ticks.** `pti_total_user` and `pti_total_system` from
  `proc_pidinfo` are not nanoseconds. On Apple Silicon a tick is 125/3 ns, so
  skipping `mach_timebase_info` shows every process at 1/42 of its real CPU.
  Guard it with a test that burns a known amount of CPU and reads itself back.
- **`/bin/ps` is setuid root.** It reports CPU time and resident memory for
  every process, system ones included, in about 30 ms. Parse
  `ps -Axco pid=,ppid=,time=,rss=,comm=` and delta the time yourself.
- **`top` is the only source of footprint for system processes**, and it costs
  0.6 to 0.7 s of CPU per listing, even for one pid. Read it in the background,
  rarely, and cache it.

What does not work for `kernel_task`: `ps` omits it, the kernel refuses pid 0,
`top` prints its CPU time to the second, and subtracting all processes from the
machine total does not leave kernel_task (measured: 210% of a core left over
against under 10% real).

Folder sizes: `du -skx` per top-level folder, on demand, cached. macOS shows a
permission prompt before an app may look inside Desktop, Documents or
Downloads, so only scan on an explicit click.

## 12. A WidgetKit widget without Xcode

The command line tools include the WidgetKit SDK, so an extension can be built
by hand. Working recipe: `~/Code/Claude/sys-monitor/Widget/build-widget.sh`

- Compile with `swiftc -parse-as-library -application-extension`, and link with
  `-Xlinker -e -Xlinker _NSExtensionMain`.
- The bundle is `App.app/Contents/PlugIns/Name.appex`. Its Info.plist needs
  `CFBundlePackageType` `XPC!` and `NSExtensionPointIdentifier`
  `com.apple.widgetkit-extension`.
- The extension must be sandboxed. Sign it with its entitlements first, then
  sign the app that contains it.
- Put it in the installed copy only. Two bundles with the same widget both
  register.
- Compile the app's own sampler sources into the extension, so the widget and
  the app share one formula.
- Check registration with `pluginkit -m -v -i <extension bundle id>`.

Limits to design around.

- macOS refreshes a widget every few minutes at best. Show only figures that
  stay true that long.
- A sandboxed widget cannot list processes. Anything like "top process" has to
  come from the app.

Open as of 2026-11-12: with an ad-hoc signature the widget host (`chronod`)
registers the extension and then logs "purging instead because we shouldn't
cache it". Whether the widget still appears in the gallery was not confirmed.
Read `/usr/bin/log show --last 3m --predicate 'process == "chronod"'` after an
install before believing a widget shipped.

## 13. Which copy is running

Check before measuring or restarting: `pgrep -lf <App>.app/Contents/MacOS`
The running copy may be the repo bundle while the docs say the installed one is
live. Rebuilding a bundle in place under a running instance invalidates its
signature, so restart it afterwards.

## 14. Translucency: layered, not blanket

macOS surfaces let the desktop show through, blurred. An opaque panel reads as
a web page pasted into the menu bar (owner, 2026-12-02, on ntfsutil). Use the
system materials through an `NSVisualEffectView` with
`blendingMode = .behindWindow`. SwiftUI's `.regularMaterial` blurs only within
the window, so it does not give this effect.

Apply it by layer, the way Apple's own apps do:

| Layer | Material | Why |
|---|---|---|
| Panel hanging from the menu bar | `.popover` (or `.menu`) | Matches system dropdowns |
| Hover card on the icon | `.toolTip` | Lighter than the panel it previews |
| Window sidebar, title bar, toolbar | `.sidebar`, `.titlebar` | The chrome is translucent |
| Window content pane (lists, logs, forms) | opaque `.windowBackgroundColor` | Dense text stays legible over any wallpaper |
| Cards on a translucent layer | a light fill plus a hairline stroke | Groups content without hiding the blur |

The full-window blanket (a whole window on `.underWindowBackground`) is only
for small single-purpose windows whose content is a few cards, as in ntfsutil's
manager. A window with a sidebar or a long list goes layered.

Two gotchas:
- Set `state = .active`. An `.accessory` app is never frontmost, so the default
  follows the window's active state and turns the material flat grey.
- An offscreen `--snapshot` cannot render behind-window blur; it draws nothing.
  Snapshot on a coloured backdrop to check layout, and check the blur itself on
  the real screen.

Code: `~/Code/Personal/ntfsutil/app/Sources/StatusPanel.swift` (`VisualEffect`,
`PanelSurface`, `AnchoredPanel`). The rollout to the other apps is
`prop-20261202-182246-f3`.

## 15. The standard every Claude-made Mac app meets

Reader: an agent building a new Mac menu bar app, or bringing an existing one up
to standard. Each row is checkable. The audit that produced this list, with a
file:line for every verdict, is in
`~/.claude/assets/reports/20261203-mac-app-audit/audit.md`

**This list is a floor, not a ceiling** (owner, 2026-12-06: "WE DON'T WANNA MAKE
APPS BORING, we're just limiting the floor not the ceiling"). Meet every row, then
keep what gives the app its character: Xenon Doctor's 3D controller in the button
tester and its breathing "enjoy the game" row, i-dream's flow chart. Bringing an app
up to standard never removes or flattens a surface like these. Rebuild around it,
and list it in the app's `AGENTS.md` constraints so the next agent keeps it too.

### The checklist

| Area | The app must | Check it with | Best example |
|---|---|---|---|
| Icon | Ship an `.icns` and name it in `CFBundleIconFile` | `rg CFBundleIconFile build.sh` | ntfsutil `app/make-icon.sh` |
| App menu | Install `AppMenu` at launch: Quit Cmd-Q, Hide Cmd-H, Close Cmd-W, Minimize Cmd-M, and the Edit keys | Open a window, then `osascript … get name of menu bar items` | ntfsutil `app/Sources/AppMenu.swift` |
| App switcher | Join the Dock, Cmd-Tab and AltTab while a window is open; leave when it closes; reopen from a Dock click | `lsappinfo info -only applicationtype <App>`: `Foreground` while open, `UIElement` after | `DockPresence` in the same file |
| Menu bar item | A template icon that changes with state, plus a hover card for the glance | Read every state's icon in `--snapshot` | audio-doctor `UI/StatusController.swift` |
| Panel | Hang flush under the icon (no popover arrow); close on Esc and on a click outside | Click the icon on the real screen | ntfsutil `AnchoredPanel`; switchboard-mac `Sources/AnchoredPanel.swift` keeps NSPopover's calls, for an app moving off a popover |
| Main window | One window for everything the panel cannot hold, with tabs or a sidebar; open on the screen under the pointer | `--snapshot … --view <tab>` for each tab | switchboard, i-dream-bar |
| Translucency | Layered per §14, with `state = .active` | The real screen; a snapshot cannot show blur | ntfsutil `StatusPanel.swift` |
| Settings window | The System Settings layout: a translucent sidebar of pages, each with a coloured icon tile, under a see-through title bar, and the page's grouped `Form` beside it. Never one long form | Screenshot the real window | sys-monitor `Settings/SettingsView.swift` |
| Done means used | Before calling an app done, open its main surface on the real screen and read it with live data. A menu or Dock check proves the wiring, not the app | A screenshot of the panel showing real rows | (owner, 2026-12-03: an i-dream-bar showing "status exited 9" was reported done) |
| One copy | A second launch tells the first to show itself, then exits | Launch twice | ntfsutil `takeSingleInstanceLock` |
| Quitting | Ask first only when quitting would lose something; never block a shutdown | Quit with the risky state set up | ntfsutil `applicationShouldTerminate` |
| Words on screen | Plain sentences: the state, why, and the one fix. No codes or jargon | Read every string in the snapshots aloud | ntfsutil `Blocker.sentence`/`.fix` |
| Errors | Every failure reaches the screen as a sentence with what to do. External commands have a timeout | `rg "try\?"` and read each hit | switchboard `Lights.swift:82` |
| Resources | Nothing samples, animates or redraws while closed. Timers carry a tolerance | `top -l 5 -s 4 -pid <pid>` at idle | sys-monitor §9 |
| Headless checks | `--dump` (state as text), `--snapshot` (a view as a PNG), `--self-test` (the decision logic) | Run each flag | ntfsutil, switchboard |
| Tests | Cover the decisions and edge cases, not every function | See "Tests" below | ntfsutil `tests/`, sys-monitor `SelfTest.swift` |
| Repo files | `README.md`, `CHANGELOG.md`, `LICENSE`, `AGENTS.md`, `docs/`, `VERSION` | `ls` | ntfsutil |
| Releases | A version bump, a changelog entry, a tag and a GitHub release | `gh release list` | xenon-doctor (self-update from releases) |

### More rows (owner, 2026-12-03)

| Area | The app must | Check it with |
|---|---|---|
| Title bar icon | Every main window shows the app icon beside its title: `DockPresence.decorate(window)`. A SwiftUI `NavigationSplitView` or `.navigationTitle` moves the title into a toolbar and the icon disappears; build the sidebar as an `HStack` instead (sys-monitor, xenon-doctor `SettingsWindow.swift`) | Screenshot the window |
| Switcher setting | Settings has "Show in Dock and app switcher while a window is open". macOS ties the Dock icon and Cmd-Tab together (`.regular` gives both), so there is no switcher-only mode; the Dock is decided per app and is usually off | Toggle it, open the window, `lsappinfo info -only applicationtype <App>` |
| Search | A window with more than a handful of pages or entries gets search on Cmd-F. It searches everything: pages, page sections, each setting, created entries. It shows what matched and where, keeps the last query until cleared, and steps through matches with Return and Shift-Return (or the arrow buttons). Not needed for small windows (audio-doctor, xenon-doctor); required for sys-monitor Settings and the i-dream dashboard | Cmd-F, type a setting's name, see it highlighted; close and reopen, the query is still there |
| Not bland | A sidebar of pages opens with a non-clickable header card: app icon, app name, one-line subtitle (version or state). Every screen gets a blandness pass: a plain list beside a plain box fails | Screenshot; name the one thing that gives it character |
| Icons on titles | Section and card titles carry an SF Symbol in the section's tint | Screenshot |
| Times | Times read relative where recency matters ("4m ago", "today 04:30") and absolute in a tooltip, in the user's locale and time zone | Hover a time |
| Tooltips | Every element in §16's list has one, in §16's shape, in the medium that shows on that surface (a footer hint line in a menu bar panel) | Hover each; in a panel, read the hint line |
| Loading | Every wait follows §16's ladder: nothing under a second, a spinner on the part, a skeleton of the surface on a first load, progress past ten seconds; refreshes keep the rows | Induce each wait and screenshot it (`--snapshot` states) |
| Appearance | Settings offers appearance (System, Light, Dark), text size, and any other common visual options | Flip each and screenshot |
| Updates | Settings shows the version, the update channel (stable or beta) and when it last checked, with "Check now". Self-updating apps follow xenon-doctor's `Updater.swift` | Read the row |
| Keyboard | Every shortcut is listed in Settings, and the ones that are not system standards can be changed | Change one, use it |
| Status words | Every state line is short and plain: one idea, no codes, no run-on sentences ("Working", "Muted at the system level") | Read each state in the panel, the hover card, the window |

### Window kinds, to pick from

| Kind | Looks like | Example | Use it for |
|---|---|---|---|
| Doctor window | Segmented tabs over a stack of cards on a translucent backdrop | audio-doctor, xenon-doctor | A small app with a few views of one thing |
| Settings window | System Settings: translucent sidebar of pages with a header card, a grouped form per page, search | sys-monitor Settings | Preferences, anything with many knobs |
| Dashboard | Translucent sidebar, a grid of solid summary cards, charts, lists, a status line, keyboard help | i-dream dashboard | A dense live overview. The best template here; improve it with the header card and search |
| Manager | A few tabs of cards on a translucent backdrop | ntfsutil manager | Acting on a short list of things |
| Panel | Flush under the menu bar icon, a header with state and the main switch, cards, a footer of actions | ntfsutil, audio-doctor | The everyday glance and actions |

Planned shared composites (later, after this round is reviewed): text editor, graph, card, sidebar list, search, logging, start-up and crash recovery.

### The app menu and the Dock: copy this file

A menu bar app has no menu bar, but macOS still routes Cmd-Q, Cmd-W and the
editing keys through `NSApp.mainMenu`. Without one, those keys do nothing in the
app's windows and text fields. Copy
`~/Code/Personal/ntfsutil/app/Sources/AppMenu.swift` as is, then wire three
lines:

```swift
// At launch, once:
AppMenu.install(appName: "NTFSUtil", settings: (self, #selector(openSettings)))

// Where the main window is shown:
DockPresence.windowOpened()          // .regular + activate
window.makeKeyAndOrderFront(nil)

// NSWindowDelegate and the Dock icon:
func windowWillClose(_ n: Notification) { DockPresence.windowClosed() }
func applicationShouldHandleReopen(_ s: NSApplication, hasVisibleWindows: Bool) -> Bool {
    if !hasVisibleWindows { showMainWindow() }
    return true
}
```

`AppMenu` and `DockPresence` are `@MainActor`. AppKit delegate methods already
are, but a plain class or a static helper is not, and Swift then refuses the
call ("call to main actor-isolated static method in a synchronous nonisolated
context"). Window code always runs on the main thread, so wrap the call:
`MainActor.assumeIsolated { DockPresence.windowOpened() }` (Switchboard
`Transcript.swift`, Xenon Doctor `DoctorWindow.swift`).

A probe or test that compiles a hand-picked list of sources needs `AppMenu.swift`
added to that list (Switchboard `tests/fixtures/*-probe.sh`).

Set `.accessory` in `main.swift` before `app.run()`, and leave `LSUIElement` out
of `Info.plist`. The code already keeps the app out of the Dock at launch.
NTFSUtil dropped the plist flag so that app switchers which read it treat the app
like any other while its window is open. UNCONFIRMED: AltTab's own behaviour.

Testing Close by script needs the app frontmost first, because Close goes to the
key window:

```bash
osascript -e 'tell application "System Events" to tell process "NTFSUtil" to set frontmost to true' \
          -e 'tell application "System Events" to tell process "NTFSUtil" to click menu item "Close" of menu 1 of menu bar item "Window" of menu bar 1'
```

### A helper binary the kernel refuses

A CLI the app shells out to can start dying with `exit 9` (SIGKILL) while
`codesign -v` still says it is valid. The kernel log shows
`load code signature error 2 for file "<name>"`: the signature cached for that
file no longer matches. A fresh copy clears it:

```bash
cp -p ~/.local/bin/i-dream ~/.local/bin/i-dream.fresh
~/.local/bin/i-dream.fresh --version          # runs: the copy is accepted
mv ~/.local/bin/i-dream ~/.local/bin/i-dream.stale
mv ~/.local/bin/i-dream.fresh ~/.local/bin/i-dream
```

Find it with:
`/usr/bin/log show --last 1h --style compact --predicate 'eventMessage CONTAINS "code signature error"'`

### Words on screen: no word salad

- Every state is one short sentence a person would say: "Windows did not shut
  down fully on this drive."
- Every problem gets a second line with the one thing that clears it:
  "Start Windows with this drive attached and choose Shut down."
- No status codes, enum names, paths or stack traces in the panel. Put them in
  an Activity or log view the owner can copy.
- Buttons are verbs naming what happens: "Mount for writing", "Eject". Avoid
  "OK" and "Proceed".
- A risky action states the cost in its confirmation: "Anything those apps have
  not saved to the drive yet is lost."
- Prose rules: `rules/audience-aware-writing.md`,
  `rules/machine-token-where-human-words-belong.md`.

### Errors

```swift
// A shell-out always has a deadline, and a timeout is a sentence, not a hang.
if done.wait(timeout: .now() + timeout) == .timedOut {
    p.terminate()
    return (nil, "The bulbs did not answer in time.")
}
```

- `try?` is fine for a value that has a sensible default. It is never fine for an
  action the owner asked for: that failure goes to the screen.
- A failed action leaves a visible line on its row with a dismiss button, and an
  entry in the activity log.
- Code that runs as root or touches data defaults to refusing and says why.

### Resources

- Feed the panel only while it is open (§9). A closed panel must cost about 0%
  CPU.
- Give repeating timers a tolerance (`timer.tolerance = interval * 0.2`), and
  stop them when nothing reads them.
- Animate only what is on screen (§10). Remove a hover card's host view when it
  hides.
- Measure after any change that adds work: `top -l 5 -s 4 -pid <pid>`

### Tests: key paths and edge cases, not unit-test spam

Three layers, each one small:

1. **The decision table.** One flag (`--self-test` or `--probe-engine`) runs the
   pure decision logic through every case that matters, including the awkward
   ones (unplugged mid-write, asleep, stale state). Examples: ntfsutil
   `--probe-engine` (59 cases), sys-monitor `SelfTest.swift`.
2. **A picture of every state.** Fixtures plus `--snapshot` for each view, read
   in dark and light. They catch what no assertion does.
3. **One live smoke test.** Launch the real app, cause one real event, check it
   reacts, quit. Example: ntfsutil `tests/live-app.sh`.

Skip getters, one-line wrappers and SwiftUI layout. A test earns its place when
breaking the thing it protects turns it red (`rules/exercise-based-verification.md` §5).

### Repo files

**AGENTS.md** holds what an agent needs to work on the repo. It is the setup
guide:

```markdown
# <App> agent guide

## Layout
| Part | Code | Job |

## Build, run, test
<the exact commands: build, install, each test, each headless flag>

## Before calling a change done
<which suites, which snapshots, what to check on the real screen>

## Release
<version file, changelog, tag, gh release>

## Constraints
<what must never break, and why>
```

**CHANGELOG.md**, newest first, plain sentences:

```markdown
## 1.3.0 (2026-12-03)

### Added
- The app now has a standard menu bar: Cmd-Q quits, Cmd-W closes the window.

### Fixed
- The self-test no longer fails when run as root.
```

**README.md** sections, in this order: a banner or cover, one line on what it
does, badges, a screenshot, what it does, install, everyday use, develop and
test, a docs table, license.

### Releases

1. Bump `VERSION`. `build.sh` reads it into `CFBundleShortVersionString`
2. Add the `CHANGELOG.md` entry
3. Build, run every suite, install, and look at the real app
4. Commit, then push
5. `gh release create vX.Y.Z --notes-file <notes>`, with the notes taken from
   the changelog entry
6. Attach a zip only when the app is self-contained. Ad-hoc signed downloads
   need the quarantine cleared once (`xattr -dr com.apple.quarantine <App>.app`)
   or a right-click Open. xenon-doctor's `Updater.swift` shows self-update from
   releases.

## 16. Tooltips and loading states

Reader: an agent adding or reviewing any control, badge or wait in one of these apps.
Both halves came from a 2026-12-06 audit of five apps (reports in
`~/Code/Claude/csync/.claude/output/20261206-1640-tooltip-audit/`): most tooltips
were missing or ran to paragraphs, and every menu bar panel's tooltips never showed.

### Where a tooltip is owed

- Every icon-only control.
- Every dot, badge or colour that carries a state. The tooltip says the state in words.
- Every abbreviation, and every number whose unit or meaning is not obvious.
- Every text that can truncate. The tooltip holds the full text.
- Every relative time ("4m ago"). The tooltip holds the absolute time.
- Every disabled control. The tooltip says why it is disabled.

A labelled button whose label already says what it does needs none.

### The shape

One short phrase, about 60 characters at most, in sentence case with no final full
stop. It says what clicking does ("Open Settings") or what the thing is ("Battery of
the pad"). A shortcut goes last in brackets: "Settings (Cmd-,)". It never repeats the
visible label, never starts "Click to", and never holds a second sentence. Detail
that needs a sentence belongs on the screen or in a help page.

### The medium

| Surface | Medium |
|---|---|
| An ordinary window | `.help()` in SwiftUI, `toolTip` in AppKit |
| A menu bar panel or hover card (`.nonactivatingPanel`) | macOS never shows tooltips here. Put a one-line hint at the foot of the panel that says the phrase for whatever the pointer is over. At rest, the line says something useful ("Checked 2m ago"). A `.help()` here is a bug: it compiles and never appears |
| The status item | The hover card replaces it. Without a hover card, one line of state |

The hint line in SwiftUI (xenon-doctor `UI/Panel.swift`, `hoverHint`; i-dream `HoverHelp`):

```swift
@State private var hint = ""
// on each control:
.hoverHint("Quit Xenon Doctor (Cmd-Q)", $hint)
// at the foot of the panel:
Text(hint.isEmpty ? restingHint : hint).font(.system(size: 11)).lineLimit(1)
```

A tooltip is not the accessible name. Icon-only controls also get
`.accessibilityLabel`. A plain-styled SwiftUI button with a custom label can hide that
name from VoiceOver; add `.accessibilityElement(children: .ignore)` with the label, and
read the result with System Events before calling it fixed.

### The loading ladder

Measure the wait first (xenon-doctor `--timings` prints each probe, cold and warm).
Then pick the state by its length, from `conventions/animation-guide.md`:

| Wait | What shows |
|---|---|
| Under about a second | Nothing |
| A few seconds on one part | A small spinner on that part, with a verb ("Working", "Checking") |
| A whole surface's first load | A skeleton of that surface at real sizes, drawn only over what is unknown. Titles and icons that are known show at once |
| Over about ten seconds | Progress with an estimate, or the known bound ("can take 40 s") |

Five rules hold at every length:

1. A refresh keeps the rows already shown. Only the place that says when they were read
   changes, and only if the refresh outlasts half a second.
2. Parts that arrive at different times fill in as they arrive (xenon-doctor's `Chain.snapshot(onRow:)`).
3. No summary word ("all fine", "Healthy") shows before every part has answered.
   A half-read state is "Checking".
4. Every wait ends in content or in a sentence that says what to do. Nothing spins forever.
5. No `...` or `…` on screen. A menu item that opens a window ("Settings…") is the one
   macOS convention that keeps it.

Before calling a wait fixed, ask whether it should exist at all. Xenon Doctor's Status
tab waited 2.5 s on every read because the pad probe's cold-start wait ran in a warm
app. Bounding it to the first seconds after launch took a warm read from 2.5 s to
0.06 s. The skeleton is now for the first read only.

## 17. Variant rounds for a Mac app

When a new app's window, or a redo of one, has no settled look, run a metaphor
variant round: `conventions/ui-variant-ideation.md` has the method. What differs
for a Mac app:

- **The platform owns the chrome, the metaphor owns the rest.** The title bar,
  traffic lights, sidebar mechanics, system controls and SF Symbols stay native.
  The metaphor lives in the header card, the icon tiles and section tints, the
  card surfaces, the content backdrop, the motion, and the one piece that gives
  the app its character (§15, floor not ceiling). A variant that fakes its own
  title bar or controls is out.
- **The brief's hard requirements are §15.** Name the window kind from "Window
  kinds", and list the checklist rows that apply, so every variant meets the
  same floor.
- **Ideate in HTML, port the pick.** A Swift build per variant is slow, and
  seats building one target collide. Mock each variant as an HTML page drawn to
  the window's real shape (sidebar width, header card, grouped forms) with
  `/mock-app`, then port only the picked one. If the variants must be native,
  give each its own view files so no two seats share one, and make each
  renderable by `--snapshot` (§7) in dark and light.
- **A snapshot misses what Mac metaphors lean on.** Blur and translucency (§14)
  and motion (§10) do not show in a still offscreen render. When the metaphor
  depends on them, the picked variant is read on the real screen before the
  build is called done.

## The apps built this way

One page each: what it is, where it lives, how to run it, and what to borrow.

| App | Page | Borrow it for |
|---|---|---|
| Switchboard | `features/mac-app-switchboard.md` | The starting kit: design kit, packaging, headless flags |
| Audio Doctor | `features/mac-app-audio-doctor.md` | The panel hanging from the icon, the hover card, one Theme file |
| NTFSUtil | `features/mac-app-ntfsutil.md` | Translucent panel and window, root work behind one sudoers line, a snapshot per state |
| sys-monitor | `features/mac-app-sys-monitor.md` | Near-zero idle cost, process reading, a WidgetKit widget |
| Xenon Doctor | `features/mac-app-xenon-doctor.md` | Repair-then-recheck rows, self-update from GitHub releases |
| i-dream | `features/mac-app-i-dream.md` | A glance widget whose every row opens its source |

## Source of truth

- `~/Code/Claude/switchboard-mac/` (§0, §6-8): `Sources/DesignKit.swift`,
  `Sources/Palette.swift`, `Sources/AppSupport.swift`, `scripts/build.sh`,
  `docs/dev/design-kit.md`, `docs/architecture.md`.
- `~/.claude/widgets/claude-instances/native/SettingsWindowController.swift` (§1),
  `Bar.swift` (`updateButton` §3, `checkHover`/`showUsagePopover` §4, the
  `.menuBehaviorDidChange` observer §2), `Dashboard.swift` (the SwiftUI sections).
- `~/Code/Claude/sys-monitor/Sources/sys-monitor/` holds the Combine-sink variant of §2,
  and §9-13: `Shell/PanelController.swift` (the panel-only store),
  `Sampling/RestrictedProcessReader.swift` (`ps` and `top`), `Widget/`.
  The evidence behind each is in `~/Code/Claude/sys-monitor/docs/17-audit-2026-11.md`
- Full research notes: `~/.claude/widgets/claude-instances/.claude/output/20260704-widget/`.
