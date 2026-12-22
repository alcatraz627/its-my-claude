---
brief: How to give a Claude-made Mac app character so it never feels barren. The flair catalog by kind (identity, living data, motion, material, voice), each priced in performance cost; pick at least three of different kinds per app, and keep the ones that already exist.
triggers:
  - topic:macos-menubar
  - topic:visual-design
  - phrase:"flair"
  - phrase:"bland"
  - phrase:"barren"
related:
  - features/mac-apps/README.md
  - features/mac-apps/design.md
  - features/mac-apps/perf.md
tier: 3
category: features
updated: 2026-12-23
stale_after_days: 120
---

# Flair

Owner, 2026-12-11: the agent should know "what all kinds of things to customize
/ tweak / how to add flair of at least three types to each app so they don't
feel barren".

## The rule

Each app carries at least three pieces of flair, of three different kinds from
the catalog, each priced below. Flair sits on top of the floor (`verify.md`)
and inside the perf budget (`perf.md`). It never adds clutter: a piece that
competes with the focal element (`design.md`) is the wrong piece.

Check: the app's `AGENTS.md` lists its flair under Constraints, one line each
with its kind, and a screenshot shows each one.

## Catalog

| Kind | Piece | Cost |
|---|---|---|
| Identity | Header card at the top of a sidebar: app icon, name, one-line subtitle (version or state), not clickable. Required on every sidebar of pages (`verify.md`) | none |
| Identity | One accent colour carried through icon tiles, section tints and focus ring | none |
| Identity | Menu bar icon that changes with state (template image per state) | none, drawn on change |
| Identity | Illustrated empty states (an SF Symbol composition or a small drawing) | none |
| Living data | Sparkline beside a figure | low; redraw only on new data |
| Living data | Number roll (`.numericText()`) on a figure that changes a few times a day | high: it keeps every digit it draws (`motion.md`). Never on a live reading |
| Living data | A one-shot pulse when a value changes | low; once, never looping |
| Living data | Heat tint on a row or cell by value | none |
| Motion | Press response (scale 0.97 on press) | low |
| Motion | Rows sliding to their new rank | low on `LazyVStack` |
| Motion | A success check that draws itself after an action | low, one-shot |
| Motion | Sheets and panels on the default spring | low |
| Material | Layered translucency (`design.md`) | low; GPU composited |
| Material | A subtle gradient or grain on the header card | low if static |
| Living data | A banner behind the app's name that follows a reading and answers the pointer. One picture per app, never shared (`settings.md`) | none for the app; the window server's share is not known |
| Living data | Things that belong together light together: point at a device, and its line in the route, its apps and its moments in the timeline light up | none at rest |
| Living data | The state as a drawing of the real chain, lit while each link holds, open where one is broken, with the fix at the break | none at rest |
| Living data | A figure read out at the point under the pointer, on any graph, meter or strip | none at rest |
| Voice | One line of personal copy at rest ("enjoy the game") | none |

High cost, needs a reason and a measured idle check: anything looping
(`repeatForever`, `TimelineView`), a 3D scene, a live particle effect.

## Pieces the apps already have (keep them)

| App | Flair |
|---|---|
| Xenon Doctor | 3D controller in the button tester whose parts sink, swing and lean as pressed; the map that lights a control, its line and its label together; the cable on Status; breathing "enjoy the game" row; the button shapes floating behind its name |
| i-dream | The flow chart |
| Switchboard | Hover card launcher with need-you badges; scrolling over the icon pages through limits, approvals, bulbs, pinned notes; hold-⌘ key hints |
| Audio Doctor | The rings of sound behind its name, with ripples under the pointer; the route that lights everything a box is joined to; the timeline and the list of events lighting each other |
| NTFSUtil | The block map behind its name, with a read head passing over it; each drive's space as a row of blocks |
| sys-monitor | Configurable live readout in the menu bar icon; the Settings icon drawn from live readings over drifting waves; one pointer shared by every graph |

Bringing an app up to standard never removes or flattens one of these
(`README.md`, floor not ceiling).

## Where to look for more

Ask what the app's subject looks like when it works and when it breaks, and draw that: sound as a route with a
level, a controller chain as a cable, a disk as blocks. A list of rows with icons is the fallback. When asked to
improve an app's look, take every page, the empty and the broken state too; "it already has a 3D
view" is not a reason to leave it (owner, 2026-12-23: "do jot leave lousy excuses for not improving things").

## Blandness pass

Every screen gets one. A plain list beside a plain box fails. Name the one
thing that gives the screen character; if there is none, add one piece from
the catalog that fits the app's intent.
