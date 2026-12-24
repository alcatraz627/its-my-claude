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
updated: 2026-12-24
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

Three readings that mislead (sys-monitor, 2026-12-22):

- An average hides what wakes the app. Read `proc_pid_rusage` once a second for a minute:
  that showed one NetworkStatistics subscription costing half of an idle app's CPU.
- `host_statistics` can return a copy up to a second old, so two calls close together
  may report no change.
- IOReport's CPU energy channels read zero on macOS 27.2 with an M5.

## An app is slow or hot: find out why

One command, about 30 s, read only:

```bash
python3 ~/Code/Claude/claude-mac-kit/tools/perf-check.py "Audio Doctor"            # nothing open
python3 ~/Code/Claude/claude-mac-kit/tools/perf-check.py "Audio Doctor" --limit 2  # its window open
```

It prints which copy is running, CPU second by second, wakeups, memory, and the app's usual and dearest
hour of the past day. Over the limit it exits 1 and names the app's busiest functions. Then:

| It says | Usual cause | Fix |
|---|---|---|
| `steady`, nothing open | A loop still drawing in a closed or covered window: `repeatForever`, `TimelineView`, `Canvas` | "A closed panel still costs CPU" below |
| `steady`, only while something is open | The window measuring itself or a chart redrawing each frame | Core Animation layers; ask for the size once a reading |
| `every N s`, and each tick is dear | The timer reads more than the icon needs | Two-tier sampling, "Rules" below |
| `bursts` that follow the Mac's load | A system subscription that reports every program (sys-monitor's was the network one) | Hold it only while the panel is open |
| Low CPU, many wakeups | A poll, often of the pointer | Tracking areas; a tolerance on each timer |
| Memory that grows and never falls | Digits animated with `.numericText()`, or a `Canvas` left behind | Plain digits; layers |
| All fine now, but a dear hour in the past day | Something that only happens then | `cost.json` has CPU for each hour; compare the hour with what was open, installed or tested |
| The app hangs, CPU near 0 | The main thread waiting on macOS or a command | "Nothing that can wait on macOS" below; `sample <pid> 5` while it hangs |

Run it three times for a closed app: never opened, opened and closed, opened and closed at once. To
prove a fix, run the old and the new build at the same moment, twice: on a busy Mac one run can differ
from the next by two points.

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

**A SwiftUI loop runs on in a window nobody can see.** `repeatForever`, `TimelineView(.animation)` and a
`Canvas` driven by either keep drawing after the window is closed or covered. Found three times on
2026-12-23, and each time every other check had passed:

| Where | Cost while closed | Fix |
|---|---|---|
| sys-monitor, grey waiting rows, panel closed before the first reading | 7 to 14% of a core, until the next opening | Drawn only while `PanelState.seen`; 0.03% |
| Audio Doctor, meters and pulse | 14 to 17% | Stopped with the window; 0.2% |
| Xenon Doctor, tester with no controller on | 8.5% | Core Animation layers that stop with the window; 0.4% |

So measure closed three ways: never opened, opened and closed, and **opened and closed at once**, before
anything has loaded. A `Canvas` also keeps about 80 MB for a full window; layers do not.

A page in a window that stays open needs the same: follow `didChangeOcclusionStateNotification` and stop while
`occlusionState` lacks `.visible`. sys-monitor's 3D page, in the Dock: no picture drawn, about 2% left, all of it the
ordinary readings (`Settings/MacPage.swift` `WindowWatch`).

## Nothing that can wait on macOS runs on the main thread

Asking for the microphone, system audio, Bluetooth or another app's data can stop until the person answers
the permission question. Called from a view or a click, the whole app hangs with it, and the question
may be on another screen. Audio Doctor froze this way twice (`Bluetooth.pairedNames`, the sound tap). Do it
on a queue of its own, show the page at once, and drop the answer if the page has gone. An app signed
ad hoc is asked again after every build, so its author meets this most.

## What each app costs, in one place

Owner, 2026-12-23: "allow sys-monitor to work as tjhe interfacte for all the apps to get a reading of
their own perf cost". sys-monitor measures every app in `~/Applications` once a minute, its widget and
helpers counted in, and leaves
`~/Library/Application Support/sys-monitor/shared/cost.json`. An app reads its own line with `AppCost`
and shows it in the banner (`CostChip`), on About and in the widget's last line. Do not measure it again
in the app. Past-day figures include your own test runs, so read them a day later.

## Long lists: where the freezes were

Measured on Switchboard, December 2026, by paired runs of two builds on the same data
(`~/.claude/assets/reports/20261217-sb-feedback/PERF.md` and `BRIEF-PERF.md`; sample-data
figures except the first row). Most freeze time was the view framework building and
re-laying-out rows nobody could see.

| Rule | Measured |
|---|---|
| Measure on the owner's real lists, not sample data | Tab switches held the main thread 130 to 890 ms on 1,746 real rows, 40 to 110 ms on made-up rows: 3 to 8 times longer |
| Build only the rows on screen (a native table reusing the app's own row views) | 300 rows: 1,005 ms to mount, 56 ms reused |
| ...but make rows that arrive later outside the scrolling list's own update | A new row built inside it cost 12 to 21 ms a step |
| One keyboard focus and one highlight for the whole list, never one per row | Focus: 292 ms to 6 ms on 300 rows |
| A list that lands does not redraw the pages nobody is looking at | UNCONFIRMED: named in the audit, no figure of its own |
| Give each tab a narrow snapshot of what it shows and compare rows by stable identity, so an unrelated update compares nothing | A 300-row clock tick ran 300 comparisons; graph and diff were 52% of the profile |
| Never animate a width. Fades and moves are free | A width change re-laid 300 key frames, 37 ms a frame; a fade or move cost under 0.1 ms |
| Compare two builds in turns, on the same data, several rounds, order reversed each round | A 1.3 ms saving had a spread crossing zero: one run cannot tell it from noise |
| Label every hold in the app's log with the action it belongs to | 66% of 327 s of holds (1,833 holds of 50 ms or more) had no label |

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
