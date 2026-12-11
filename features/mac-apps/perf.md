---
brief: The performance budget for a Claude-made Mac menu bar app (idle CPU, wakeups, open CPU, memory) and how to measure it. Why a closed panel still burns CPU and the fix, timer tolerance, and checking which copy is running before measuring.
triggers:
  - topic:macos-menubar
  - topic:performance
  - phrase:"idle cpu"
  - phrase:"wakeups"
  - phrase:"perf drain"
related:
  - features/mac-apps/README.md
  - features/mac-apps/motion.md
tier: 3
category: features
updated: 2026-12-11
stale_after_days: 120
---

# Performance

Owner, 2026-12-11: apps that are "not a perf drain even with minimal
prompting".

## Budget

| State | CPU | Wakeups | Memory |
|---|---|---|---|
| Idle, panel and windows closed | under 0.1% | about 1 a second or fewer | per kind, below |
| Panel or window open | under 2% steady | as the live data needs | per kind, below |

Memory starting caps, to tune per app: a glance app (Audio Doctor, NTFSUtil,
Xenon Doctor) about 60 MB, a dashboard app (Switchboard, sys-monitor) about
120 MB, a graph-heavy window (i-dream) about 250 MB while open. These are
first guesses, not measurements; record the real figure in the app's AGENTS.md.

The report states the measured figures before anything is called done.

## Measuring

First, which copy is running: `pgrep -lf <App>.app/Contents/MacOS`. The running
copy may be the repo bundle while the docs say the installed one is live.
Rebuilding a bundle in place under a running instance invalidates its
signature, so restart it afterwards.

- CPU: `top -l 5 -s 4 -pid <pid>`; watch the TIME column grow.
- Wakeups: `top -l 2 -s 10 -stats pid,command,cpu,idlew -pid <pid>`. IDLEW
  is a running count, so the difference between the two samples over 10 is
  wakeups a second.
- Where the time goes: `sample <pid> 8 -file out.txt`, then look for
  `layoutIfNeeded` and CoreGraphics under the main thread.

Planned: `mac-perf-check.sh <app>` will run 60 s of `top` and powermetrics and
print one line per state. It does not exist yet; until it does, run the
commands above.

## A closed panel still costs CPU unless you stop feeding it

A panel ordered out but kept (`isReleasedWhenClosed = false`) keeps its SwiftUI
views alive. If they observe the live store, every publish lays out and redraws
a window nobody can see.

- Measured in sys-monitor: about 13% of a core in bursts with the panel closed.
- The fix is a second store the panel observes, fed from the live store by a
  Combine sink while the panel is open and dropped on close
  (`Shell/PanelController.swift`).
- After the fix the same app idled at 0.4%.

Check: close everything, measure idle; it meets the budget.

## Rules

- Nothing samples, animates or redraws while closed. Remove a hover card's
  host view when it hides.
- Every repeating timer carries a tolerance (`timer.tolerance = interval *
  0.2`) and stops when nothing reads it. Check: `rg -n "Timer\." Sources` and
  find a tolerance beside each.
- Never poll the pointer on a timer; use tracking areas (`recipes.md`).
  Switchboard polled at 16 Hz until 2026-12-11; dropping the poll took its idle
  wakeups from about 9 a second to under 1.
- Two-tier sampling: a cheap always-on tick feeds only the menu bar icon; the
  expensive tick runs only while the panel is open (sys-monitor).
- Expensive reads (`top`, folder sizes) run in the background, rarely, and are
  cached (`recipes.md`).
- External commands have a timeout (`copy.md`, Errors).
- Measure after any change that adds work or motion.
