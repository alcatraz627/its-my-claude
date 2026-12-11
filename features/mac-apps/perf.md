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
120 MB, a graph-heavy window (i-dream) about 250 MB while open.

Every number in this table and in those caps is a provisional target. No owner
ruling fixes them; the owner's words are only "not a perf drain". A limit
becomes binding for an app when its `AGENTS.md` records a measured figure and
the limit chosen from it. Until then:

- Measure and report the figures (below). An app over a target does not pass
  silently: the report names the cause and the figure goes into `AGENTS.md` as
  its baseline.
- sys-monitor idles at 0.4% after the panel fix, four times the 0.1% target.
  It meets the floor by recording 0.4% as its baseline with the cause, and it
  has no recorded limit until its `AGENTS.md` holds one.
- Once a baseline exists, any change that raises a figure above it is a
  failure.

The report states the measured figures before anything is called done.

## Measuring

First, which copy is running: `pgrep -lf <App>.app/Contents/MacOS`. The running
copy may be the repo bundle while the docs say the installed one is live.
Rebuilding a bundle in place under a running instance invalidates its
signature, so restart it afterwards.

Run each state with nothing else touching the app: a settled app, no input, the
live data source running.

- **Idle CPU** (panel and windows closed). Window: 300 s. Read the app's total
  CPU time at both ends with `ps -o cputime= -p <pid>` (minutes, seconds and
  hundredths). CPU % = (end minus start, in seconds) / 300 x 100. Over 300 s
  the 0.1% target is 0.3 s of CPU, 30 times the 0.01 s the reading resolves.
- **Open CPU** (panel or window open). Window: 60 s, same formula, with the
  surface open and the data live. "Steady" means the 60 s mean; a short burst
  while it opens does not count, and a sustained one does.
- **Wakeups.** `top -l 2 -s 10 -stats pid,command,cpu,idlew -pid <pid>`. IDLEW
  is a running count, so the difference between the two samples divided by 10
  is wakeups a second. Run it in the idle state.
- **Memory.** `footprint -p <pid>`; read the `phys_footprint` line, the figure
  Activity Monitor shows as Memory, and `phys_footprint_peak`. Take it idle after
  the window has been opened and closed once, and again after 60 s open. `ps
  -o rss=` is resident size only and runs lower, so it is not the figure to
  compare against the caps.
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

- A hidden surface (closed panel, closed window, hidden hover card) stops
  sampling for itself, animating and redrawing, and its views stop observing the
  live store. The one allowed closed-window work is the cheap tick that updates
  the menu bar icon (next two-tier bullet), and it counts inside the idle
  budget. Remove a hover card's host view when it hides.
- Every repeating timer carries a tolerance (`timer.tolerance = interval *
  0.2`) and stops when nothing reads it. Check: `rg -n "Timer\." Sources` and
  find a tolerance beside each.
- Never poll the pointer on a timer; use tracking areas (`recipes.md`).
  Switchboard polled at 16 Hz until 2026-12-11; dropping the poll took its idle
  wakeups from about 9 a second to under 1.
- Two-tier sampling: a cheap always-on tick feeds only the menu bar icon and
  nothing else; the expensive tick and the panel's store run only while the
  panel is open (sys-monitor).
- Expensive reads (`top`, folder sizes) run in the background, rarely, and are
  cached (`recipes.md`).
- External commands have a timeout (`copy.md`, Errors).
- Measure after any change that adds work or motion.
