---
brief: ClaudeMacKit, the shared Swift package for Claude-made Mac apps. Built so far are AppMenu with DockPresence, VisualEffect, ResizeEdge, SettingsKit with BannerView and TopBar, OutsideClick, WidgetHost and AppCost; every other module is a target not built yet. How an app takes the kit, and which files to copy for the modules still missing.
triggers:
  - tool:ClaudeMacKit
  - topic:swift-app
  - phrase:"ClaudeMacKit"
  - phrase:"design kit"
related:
  - features/mac-apps/README.md
  - features/mac-apps/setup.md
tier: 3
category: features
updated: 2026-12-23
stale_after_days: 60
---

# ClaudeMacKit

**Status: the parts in the table are built.** The package is a local git repo at
`/Users/alcatraz627/Code/Claude/claude-mac-kit` (first commit `b1966be`). It is
also at https://github.com/alcatraz627/claude-mac-kit, for backup and readers; no app builds from there. The target API below comes from the
approved proposal
(`~/Code/Claude/i-dream/.claude/output/20261211-keepwarm-check/mac-apps-guidance-proposal.md`).

| Built | What it holds |
|---|---|
| `AppMenu` | The app menu: About, Settings ⌘, , Hide ⌘H, Quit ⌘Q, Edit keys, Close ⌘W, Minimize ⌘M |
| `DockPresence` (in `AppMenu.swift`) | The Dock and ⌘Tab rule, with one default: `DockPresence.switcherKey` and `DockPresence.switcherDefault = false`. Also `decorate`, `apply`, `windowOpened`, `windowClosed` |
| `VisualEffect` | The translucent backdrop (`NSVisualEffectView`, behind-window, `state = .active`) |
| `ResizeEdge` | The resize edge of a floating window with no title bar: a 14 pt band (10 outside the content, 4 inside), 26 pt corners, a glow in the app's colour. Use: `windows.md` |
| `SettingsKit` | The Settings window's contents: `Shell`, `Header`, `About`, `Foot`, the changelog reader, the update check, what the app costs. Use: `settings.md` |
| `SettingsKit.BannerView` (in `Banner.swift`) | The base for an app's own moving banner: when to move, when to hold still, where the pointer is. Use: `settings.md` |
| `OutsideClick` | Closes a panel on a click elsewhere, the app's own window included, and leaves a click on the app's own icon to the icon. Use: `windows.md` |
| `SettingsKit.TopBar` | Banner, tabs and Settings pages along the top, for an app with one window of its own. `CostChip` and `FirstFocus` come with it. Use: `windows.md` |
| `WidgetHost` | The app's side of its desktop widgets: publish, redraw within a budget, hear a button, survive an update. Use: `widgets.md` |
| `SingleInstance` | A second launch shows the first and leaves. `claim(in:)` before anything is built, `whenAsked` once the app can show itself. The lock is named for the bundle id, so a dev copy runs beside the real app |
| `KitCommand` | Runs a command with a limit that is not optional; ends one that ignores being stopped, and one that leaves a helper holding its output |
| `AppCost` | What an app costs, as sys-monitor measured it. Use: `perf.md` |
| `Widget/` (synced to `Vendor/ClaudeMacWidget`) | `build.sh` builds the extension without Xcode, `WidgetParts.swift` is what widgets are drawn with, `sign.sh` signs the app so macOS keeps its permissions (`setup.md`) |

Before writing code against any other name below, check it exists in
`Sources/ClaudeMacKit/`. If it does not, it is not built yet: copy the source
file listed under "Modules not built yet".

## How an app takes the kit

Every app in `README.md` has a copy (the kit's `apps.txt` lists them). The kit stays the one source, and each app
keeps a vendored copy, so every app repo builds on its own.

- `scripts/kit-sync.sh [app-root...]` copies `Sources/ClaudeMacKit` into
  `<app>/Vendor/ClaudeMacKit/` and writes a `VENDORED.md` with the kit commit.
  With no argument it reads the app roots from the kit's `apps.txt`.
- `scripts/kit-sync.sh --check` lists apps whose copy differs from the kit.
- The app compiles that folder as a local SwiftPM target (sys-monitor and
  audio-doctor `Package.swift`) or adds it to its `swiftc` file glob.
- Never edit the vendored copy. Edit the kit, run the sync.
- Commit the kit first, so the stamp names a commit. The sync copies the working files, so it
  also takes another session's half-done edit: run `git status` in the kit before it.
- `scripts/sdk.sh` picks an SDK the Command Line Tools can build SwiftUI with. The macOS 27.2 one
  fails on every `@State` without Xcode. Copy it into the app and source it from the build script.
- `scripts/test.sh` runs the kit's tests. Plain `swift test` fails with "no such
  module 'Testing'" under the Command Line Tools, and the script adds the paths
  and the macro plugin that fix it.

## Decision: one source, vendored copies (owner, 2026-12-11)

Chosen because the same agents on the same Mac do all the work, and every app
repo must still build alone and stay easy to fork. Revisit if the sync step
hurts. Considered and set aside:

- **Plain copies, no kit.** Cheapest, but the copies drift (the Dock default
  above).
- **Apps depend on a GitHub-hosted kit.** No drift, but a fresh clone needs the
  network and swiftc apps need a linked library; forks depend on this repo.
- **Build from the kit when it is on disk, fall back to the copy.** The first
  thing to try if syncing by hand hurts. Its cost: what runs here can differ
  from what is committed, so the build must refuse when kit and copy differ.

## Why a package

Hand-copied code drifts. On 2026-12-11 the Dock default had to be changed by
hand in six copies, and three apps had a second default in their Settings
switch that disagreed with the first. This replaces the 2026-09-28 ruling that
copying was fine and drift acceptable.

## Target API

| Module | Gives the app | Guide | State |
|---|---|---|---|
| `AppMenu` | The app menu: Quit ⌘Q, Hide ⌘H, Close ⌘W, Minimize ⌘M, Edit keys, Settings ⌘, | `windows.md` | built |
| `DockPresence` | Joins the Dock and ⌘Tab while a window is open, per the setting, default OFF; `decorate(window)` for the title-bar icon | `windows.md` | built |
| `VisualEffect` | The translucent backdrop | `design.md` | built |
| `ResizeEdge` | An edge that can be caught and glows | `windows.md` | built |
| `SingleInstance` | A second launch shows the first and exits; headless runs do not call it | `windows.md` | built |
| `KeyMap` | The shared key set, rebinding, the Settings key list, hold-⌘ hints, one registry the router also reads | `keyboard.md` | not built yet |
| `Tokens` | Colour roles, type scale, spacing, radii, materials, three densities | `design.md` | not built yet |
| `Motion` | Named durations, the default spring, reduced-motion gate | `motion.md` | not built yet |
| `Search`, `CommandPalette` | ⌘F find with match stepping; ⌘K palette of every action and place | `keyboard.md` | not built yet |
| `SettingsKit` | Everything inside a Settings window | `settings.md` | built, without search |
| `OutsideClick` | A panel that closes on a click elsewhere and not on its icon | `windows.md` | built |
| `SettingsWindow`, `Dashboard`, `Panel` | The window kinds as scaffolds | `windows.md` | not built yet |
| `LoadingLadder`, `HintLine`, `Tooltip` | Waits, the panel hint line, tooltip shape | `copy.md` | not built yet |
| `Graph` | Force layout, cluster hulls, zoom and pan, drawn with Canvas | `viz.md` | not built yet |
| `Headless` | `--dump`, `--snapshot`, `--self-test` wiring | `verify.md` | not built yet |

What to build next, in order, and what is done: `backlog.md`.

Rules for the package itself:

- One default per setting, defined once in the package. A view's
  `@AppStorage` reads the same constant, never its own literal:
  `@AppStorage(DockPresence.switcherKey) var on = DockPresence.switcherDefault`.
- No dependency outside AppKit, SwiftUI and Combine.
- Each app moves onto it one at a time; a moved app deletes its copies.

## Modules not built yet: copy these

| Need | Copy from |
|---|---|
| Design tokens | `~/Code/Claude/switchboard-mac/Sources/DesignKit.swift`, `Sources/Palette.swift`, `PT` in `Sources/PolicyPanel.swift`. Rules: `docs/dev/design-kit.md` (read before adding a colour or size) |
| Theme file shape | `~/Code/Claude/audio-doctor/Sources/audio-doctor/UI/Theme.swift` |
| Anchored panel | ntfsutil `app/Sources/StatusPanel.swift` (`PanelSurface`, `AnchoredPanel`); switchboard-mac `Sources/AnchoredPanel.swift` (`VisualEffect` is in the kit) |
| Key routing and palette | switchboard-mac `Sources/Keys.swift`, `Sources/Actions.swift` (their router and tables are separate, see `keyboard.md`) |
| Menu rows | `MenuRowView`, `ClosureMenuItem` in switchboard's DesignKit |
| Hint line | xenon-doctor `UI/Panel.swift` (`hoverHint`); i-dream `HoverHelp` |
| Updater | xenon-doctor `Updater.swift` |

An app that has not moved onto the kit yet still carries its own copy of
`AppMenu.swift`. Check both defaults there: the `?? false` fallback in
`DockPresence` and the `@AppStorage` default on the Settings switch
(`windows.md`). Check: `rg -n "switcherKey|showsInSwitcher" Sources` and read
every hit for the literal `false`.
