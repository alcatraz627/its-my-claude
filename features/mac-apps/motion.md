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
| quick | 120 ms | A press, a toggle, a hover highlight |
| standard | 200 ms | A row moving, a section opening, a card appearing |
| slow | 350 ms | A sheet, a panel, a view change |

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
   (flair, owner-approved).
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
| `.contentTransition(.numericText())` | a blurred redraw per figure | a handful of header figures, never a list |
| `repeatForever` or `TimelineView` | continuous redraw | only while visible, and only for a live readout |

Check idle CPU after any change that adds motion (`perf.md`).

## Verifying motion

A still render cannot show motion. Say so in the report, and ask the owner to
look, or record the real screen.
