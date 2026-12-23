---
brief: ClaudeMacKit, the shared Swift code of the owner's Mac apps. Where it lives, how an app takes it, what is planned and not built, and which app to copy from meanwhile. What is in it and how to call each part is in the kit's own docs/parts.md.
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

| | |
|---|---|
| The original | `~/Code/Claude/claude-mac-kit`, on this Mac |
| Its backup | https://github.com/alcatraz627/claude-mac-kit (public). No app builds from there |
| What is in it, and how to call each part | `~/Code/Claude/claude-mac-kit/docs/parts.md` |
| Changing it | `~/Code/Claude/claude-mac-kit/AGENTS.md` |
| Why apps copy it, and why it is a repo of its own | `~/Code/Claude/claude-mac-kit/docs/decisions.md` |

Code an app ships goes in the kit. How the apps should look and behave is guidance for agents and stays
in this folder. Nothing in `~/.claude` runs the kit's code, so there is no link between the two folders.

Before writing code against a name below, check it exists in `Sources/ClaudeMacKit/`. If it does not, it
is not built: copy the file listed under "Modules not built yet".

## How an app takes the kit

- `scripts/kit-sync.sh APP_ROOT` copies the sources into `<app>/Vendor/ClaudeMacKit/`, and the widget half
  into `Vendor/ClaudeMacWidget/` when that folder exists. `--check` lists copies that are behind.
- The app compiles that folder as a local SwiftPM target (sys-monitor, audio-doctor `Package.swift`) or
  adds it to its `swiftc` file glob. Never edit the copy.
- Commit the kit first, so the stamp names a commit. The sync copies the working files, so it also takes
  another session's half-done edit: run `git status` in the kit before it.
- In the app, `git add Vendor`. `git commit -a` misses a new file, and only a fresh clone shows it
  (Audio Doctor, 2026-12-23).
- `scripts/sdk.sh` picks an SDK the Command Line Tools can build SwiftUI with. The macOS 27.2 one fails on
  every `@State` without Xcode. Copy it into the app and source it from the build script.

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
