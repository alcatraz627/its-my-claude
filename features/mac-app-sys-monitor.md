---
brief: sys-monitor, the htop-style menu bar system monitor with near-zero idle CPU. Where it lives, how to run it, and the patterns to borrow (two-tier sampling, a store fed only while the panel is open, process reading without entitlements, a WidgetKit widget without Xcode).
triggers:
  - tool:sys-monitor
  - phrase:"system monitor"
  - topic:macos-process-sampling
related:
  - features/mac-apps/README.md
tier: 3
category: features
updated: 2026-12-03
stale_after_days: 180
---

# sys-monitor

Reader: an agent about to work on sys-monitor, or to borrow one of its patterns.

sys-monitor is an htop-inspired system monitor that lives in the menu bar. The
icon is a configurable live readout of CPU, memory, network, disk and battery.
Clicking it opens a panel with per-core CPU, memory pressure, top processes,
throughput, power and battery. It is built to run all day without adding to the
load it measures: about 0% CPU at idle and about 60 MB.

| What | Where |
|---|---|
| Repo | `~/Code/Claude/sys-monitor` (GitHub `alcatraz627/sys-monitor`) |
| Source | `Sources/sys-monitor/`: `Shell/`, `Sampling/`, `Widget/` |
| Owner rule | This repo is whitelisted for auto-push (see its project memory) |

## Run it

```bash
./build.sh --run       # build and launch
```

Releases carry a zip. It is ad-hoc signed, so a downloaded copy needs its
quarantine cleared once.

## Borrow from it

- **Two-tier sampling.** A cheap always-on tick feeds only the menu bar glyph.
  The expensive tick runs only while the panel is open.
- **A closed panel costs nothing.** `Shell/PanelController.swift` uses a
  panel-only store that is fed only while open. It took idle use from about 13%
  of a core to 0.4% (`features/mac-apps/perf.md`).
- **Reading other processes without entitlements.**
  `Sampling/RestrictedProcessReader.swift` reads `ps` and `top`.
- **A WidgetKit widget built without Xcode.** `Widget/`, see `features/mac-apps/recipes.md` R6.

## Read first

`docs/11-perf-audit.md` (the measured numbers), `docs/17-audit-2026-11.md`
