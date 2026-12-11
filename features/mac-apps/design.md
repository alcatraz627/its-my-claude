---
brief: How a Claude-made Mac app should look. Colour roles, type, spacing and the three densities, rich without clutter (one focal element, three emphasis levels), layered translucency, icons and times, and variant rounds when the look is unsettled.
triggers:
  - topic:macos-menubar
  - topic:visual-design
  - phrase:"translucency"
  - phrase:"cluttered"
  - phrase:"visual pass"
related:
  - features/mac-apps/README.md
  - features/mac-apps/flair.md
  - conventions/visual-design.md
  - conventions/ui-variant-ideation.md
tier: 3
category: features
updated: 2026-12-11
stale_after_days: 120
---

# Design

Read `conventions/ui-brief.md` before a new screen. The house colour and
typography rules are in `conventions/visual-design.md`; this file is what
differs for a Mac app.

## Tokens

Every colour and size comes from the token file (`kit.md`), never a literal in
a view. Check: `rg -n "Color\(red:|\.font\(\.system\(size:" Sources` hits only
the token file.

- **Colour by role**: state (ok, warning, error, the severity three), accent,
  surface levels, text levels (primary, secondary, tertiary). Dark and light
  come from the roles, never from a second set of literals.
- **Type scale**: a handful of sizes, named by job (title, section, body,
  caption, figure). Figures use monospaced digits so they do not jitter.
- **Spacing and radii**: one scale; cards share one radius.
- **Densities**: pick one per surface from the app's intent (README table).

| Density | Row height | Padding | For |
|---|---|---|---|
| compact | about 22 pt | tight | Switchboard, sys-monitor panels |
| comfortable | about 28 pt | medium | Doctor windows, Settings |
| spacious | 32 pt and up | generous | i-dream's deep-dive window |

The row heights are starting points to tune by eye, not measured values.

## Rich, not cluttered

i-dream's window is the case: "still very cluttered instead of rich" (owner,
2026-12-11). Rich means depth on demand; clutter means everything at once.

1. One focal element per screen. Name it before building.
2. At most three levels of emphasis (for example title, body, muted).
3. Detail appears on hover, selection or expand, not by default.
4. Summary first, with a path to drill in. Every summary row opens its source.
5. An empty state says what will appear and why it is empty now.
6. Section and card titles carry an SF Symbol in the section's tint.

Check (screen review): write the focal element's name and count what competes
with it. More than two competitors fails. Count emphasis levels on the
screenshot; more than three fails.

## Translucency: by layer, never a blanket

An opaque panel reads as a web page pasted into the menu bar (owner,
2026-12-02, on ntfsutil). Use system materials through an
`NSVisualEffectView` with `blendingMode = .behindWindow`. SwiftUI's
`.regularMaterial` blurs only within the window and does not give this effect.

| Layer | Material | Why |
|---|---|---|
| Panel hanging from the menu bar | `.popover` (or `.menu`) | Matches system dropdowns |
| Hover card on the icon | `.toolTip` | Lighter than the panel it previews |
| Window sidebar, title bar, toolbar | `.sidebar`, `.titlebar` | The chrome is translucent |
| Window content pane (lists, logs, forms) | opaque `.windowBackgroundColor` | Dense text stays legible over any wallpaper |
| Cards on a translucent layer | a light fill plus a hairline stroke | Groups content without hiding the blur |

A whole window on `.underWindowBackground` is only for small single-purpose
windows of a few cards (ntfsutil's manager). A window with a sidebar or a long
list goes layered.

- Set `state = .active`. An `.accessory` app is usually inactive (it can become
  active when code activates it or a click lands on one of its windows), so the
  default follows the window's active state and turns the material flat grey
  whenever the window is not key. `.active` keeps the blur on in both cases.
- A `--snapshot` cannot render behind-window blur. Snapshot on a coloured
  backdrop for layout; check the blur on the real screen (`verify.md`).

Code: `~/Code/Personal/ntfsutil/app/Sources/StatusPanel.swift`. Rollout to the
other apps: proposal `prop-20261202-182246-f3`.

## Times

Times read relative where recency matters ("4m ago", "today 04:30") and
absolute in a tooltip, in the user's locale and time zone. Check: hover a time.

## When the look is unsettled: variant rounds

Run a metaphor variant round (`conventions/ui-variant-ideation.md`). For a Mac
app:

- **The platform owns the chrome, the metaphor owns the rest.** Title bar,
  traffic lights, sidebar mechanics, system controls and SF Symbols stay
  native. The metaphor lives in the header card, icon tiles, section tints,
  card surfaces, content backdrop, motion and the app's flair (`flair.md`). A
  variant that fakes its own title bar or controls is out.
- **The brief's hard requirements are `verify.md`'s floor.** Name the window
  kind (`windows.md`) and list the rows that apply.
- **Ideate in HTML, port the pick.** Mock each variant with `/mock-app` at the
  window's real shape, then port only the pick. Native variants each get their
  own view files and render through `--snapshot` in dark and light.
- **A snapshot misses blur and motion.** When the metaphor leans on them, read
  the picked variant on the real screen before calling it done.
