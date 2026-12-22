---
brief: Motion in a Claude-made Mac app. Named durations, one default spring, reduced motion, nothing moving while hidden, what each SwiftUI animation costs, and how to avoid layout jumps and flicker on refresh.
triggers:
  - topic:macos-menubar
  - topic:animation
  - phrase:"animation"
  - phrase:"spring"
related:
  - features/mac-apps/README.md
  - features/mac-apps/perf.md
  - conventions/animation-guide.md
tier: 3
category: features
updated: 2026-12-11
stale_after_days: 120
---

# Motion

Motion is how a panel stops feeling clunky, and it is not free. The general
method (derive the form, craft numbers, off-states) is
`conventions/animation-guide.md`; this file is the Mac app vocabulary.

## Vocabulary

| Name | Duration | For |
|---|---|---|
| instant | 0 | Reduced motion, a value the owner just typed |
| fast | 130 ms | A press, a toggle, a hover highlight, a value changing in place |
| slow | 260 ms | A row moving, a section opening, a card appearing, a sheet, a panel, a view change |

Two speeds and one curve, `.timingCurve(0.2, 0, 0, 1)`, the same tokens as the
session hub's web pages, so a thing moves the same in the browser and under
the menu bar. Owner ruling 2026-10-03 (Switchboard's
`docs/plans/20261003-animation-direction.md`). On 2026-12-11 the owner chose
these over this guide's earlier three-speed draft (120, 200, 350 ms).
Switchboard's `Sources/Motion.swift` is the reference.

One default spring for anything that moves position:
`.spring(response: 0.3, dampingFraction: 0.85)`. It is a first guess to tune
by watching, not a measured value. Anything past 500 ms needs a reason.

Check: `rg -n "\.animation\(|withAnimation" Sources` shows only the named
values from the token file.

## Rules

1. **Reduced motion is honoured.** Read
   `accessibilityReduceMotion`; moves become fades or instant. Check: turn on
   Reduce motion in System Settings and use the app.
2. **Nothing moves while a window is closed or hidden.** No timers, no
   `repeatForever`, no `TimelineView` in a closed panel (`perf.md`).
3. **No endless glow or pulse loops.** A pulse marks a change once, then
   stops. Xenon Doctor's breathing "enjoy the game" row is a kept exception
   (flair, owner-approved). So is the banner behind the
   header card in Settings, one per app, drawn as `settings.md` says.
4. **One owner per element.** Two animations on one view animate it twice.
5. **Reserve the height of a line that appears later**, so nothing shifts when
   the first data lands.
6. **Hold the last list, dimmed, while a fresh one is measured.** Blanking to a
   "measuring" message on every open reads as a flicker.

## What it costs

| Motion | Cost | Use it for |
|---|---|---|
| `.animation(_, value: ids)` on a `LazyVStack` | low | rows sliding to a new rank |
| `.transition(.opacity)` on a section | low | a section opening |
| `.contentTransition(.numericText())` | an image kept for every digit drawn: 200 changes held 85 MB and took 96 ms of CPU each, against 2 ms for plain text (sys-monitor, 2026-12-22) | never on a live figure; use plain text with `.monospacedDigit()` |
| `repeatForever` or `TimelineView` | continuous redraw | only while visible, and only for a live readout |

Check idle CPU after any change that adds motion (`perf.md`).

## Verifying motion

A still render cannot show motion. Say so in the report, and ask the owner to
look, or record the real screen.
