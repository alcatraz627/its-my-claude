---
brief: ClaudeMacKit, the shared Swift package every Claude-made Mac app will import (app menu, Dock presence, keys, tokens, motion, search, palette, window scaffolds, graph, headless flags). The target API, marked as being built, and which files to copy until it lands.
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
updated: 2026-12-11
stale_after_days: 60
---

# ClaudeMacKit

**Status: being built.** No package exists yet (checked 2026-12-11:
`fd -t d ClaudeMacKit ~/Code` finds nothing). Everything below is the target
API from the approved proposal
(`~/Code/Claude/i-dream/.claude/output/20261211-keepwarm-check/mac-apps-guidance-proposal.md`).
Before writing code against a name here, check it exists in the package. If it
does not, copy the source file listed under "Until it lands".

## Why a package

Hand-copied code drifts. On 2026-12-11 the Dock default had to be changed by
hand in six copies, and three apps had a second default in their Settings
switch that disagreed with the first. This replaces the 2026-09-28 ruling that
copying was fine and drift acceptable.

## Target API

| Module | Gives the app | Guide |
|---|---|---|
| `AppMenu` | The app menu: Quit ⌘Q, Hide ⌘H, Close ⌘W, Minimize ⌘M, Edit keys, Settings ⌘, | `windows.md` |
| `DockPresence` | Joins the Dock and ⌘Tab while a window is open, per the setting, default OFF; `decorate(window)` for the title-bar icon | `windows.md` |
| `SingleInstance` | A second launch shows the first and exits; spares headless runs | `windows.md` |
| `KeyMap` | The shared key set, rebinding, the Settings key list, hold-⌘ hints | `keyboard.md` |
| `Tokens` | Colour roles, type scale, spacing, radii, materials, three densities | `design.md` |
| `Motion` | Named durations, the default spring, reduced-motion gate | `motion.md` |
| `Search`, `CommandPalette` | ⌘F find with match stepping; ⌘K palette of every action and place | `keyboard.md` |
| `SettingsWindow`, `Dashboard`, `Panel` | The window kinds as scaffolds | `windows.md` |
| `LoadingLadder`, `HintLine`, `Tooltip` | Waits, the panel hint line, tooltip shape | `copy.md` |
| `Graph` | Force layout, cluster hulls, zoom and pan, drawn with Canvas | `viz.md` |
| `Headless` | `--dump`, `--snapshot`, `--self-test` wiring | `verify.md` |

Also planned since the 2026-12-03 round: a text editor, card, sidebar list,
logging view, and start-up and crash recovery.

Rules for the package itself:

- One default per setting, defined once in the package. A view's
  `@AppStorage` reads the same constant, never its own literal.
- No dependency outside AppKit, SwiftUI and Combine.
- Each app moves onto it one at a time; a moved app deletes its copies.

## Until it lands: copy these

| Need | Copy from |
|---|---|
| Design tokens | `~/Code/Claude/switchboard-mac/Sources/DesignKit.swift`, `Sources/Palette.swift`, `PT` in `Sources/PolicyPanel.swift`. Rules: `docs/dev/design-kit.md` (read before adding a colour or size) |
| Theme file shape | `~/Code/Claude/audio-doctor/Sources/audio-doctor/UI/Theme.swift` |
| App menu and Dock | `~/Code/Personal/ntfsutil/app/Sources/AppMenu.swift`, as is |
| Anchored panel, translucency | ntfsutil `app/Sources/StatusPanel.swift` (`VisualEffect`, `PanelSurface`, `AnchoredPanel`); switchboard-mac `Sources/AnchoredPanel.swift` |
| Key routing and palette | switchboard-mac `Sources/Keys.swift`, `Sources/Actions.swift` |
| Menu rows | `MenuRowView`, `ClosureMenuItem` in switchboard's DesignKit |
| Hint line | xenon-doctor `UI/Panel.swift` (`hoverHint`); i-dream `HoverHelp` |
| Updater | xenon-doctor `Updater.swift` |

When copying `AppMenu.swift`, check both defaults: the `?? false` fallback in
`DockPresence` and the `@AppStorage` default on the Settings switch
(`windows.md`). Check: `rg -n "switcherKey|showsInSwitcher" Sources` and read
every hit for the literal `false`.
