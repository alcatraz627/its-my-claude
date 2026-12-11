---
brief: Moved. The Mac menu bar app guide is now the folder features/mac-apps/; start at features/mac-apps/README.md. This stub keeps old links working and maps each old section number to its new file.
triggers:
  - topic:macos-menubar
  - topic:appkit
  - topic:swift-app
  - tool:claude-instances
  - phrase:"menu bar widget"
related:
  - features/mac-apps/README.md
tier: 3
category: features
updated: 2026-12-11
stale_after_days: 180
---

# Moved: macOS menu bar app guide

The guide is now a folder of short files. Start at
`~/.claude/features/mac-apps/README.md`, and follow its read-receipt rule.

Where each old section went:

| Old section | New file |
|---|---|
| §0 Starting a new app, §6 Ship a bundle | `mac-apps/setup.md`, `mac-apps/kit.md` |
| §1 Settings window, §15 window kinds, app menu and Dock | `mac-apps/windows.md` |
| §2, §3, §4, §8, §11, §12, helper binary refused | `mac-apps/recipes.md` (R1 to R7) |
| §5 Test-rig gotchas, §7 Headless checks, §15 checklist, tests | `mac-apps/verify.md` |
| §9 Closed panel cost, §13 Which copy is running, resources | `mac-apps/perf.md` |
| §10 Motion | `mac-apps/motion.md` |
| §14 Translucency, §17 Variant rounds | `mac-apps/design.md` |
| §15 floor not ceiling, not bland | `mac-apps/flair.md` |
| §15 search, keyboard rows | `mac-apps/keyboard.md` |
| §15 words, errors, §16 Tooltips and loading | `mac-apps/copy.md` |
| §15 repo files, releases | `mac-apps/setup.md` |
| The apps built this way | `mac-apps/README.md` |
