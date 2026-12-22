---
brief: zdictator, the Mac dictation app behind `lm hear key`. Hold a key, talk, and the words are typed at the cursor. Where it lives, how to run it, and what to borrow (a panel that types without taking focus, a cursor that lands in its box, a window that shows each step of a pipeline, a test bench, a diff of each edit with undo).
triggers:
  - tool:gcc-lm-dictate
  - phrase:"dictation app"
  - phrase:"zdictator"
  - phrase:"lm hear key"
  - topic:mac-apps
related:
  - features/mac-apps/README.md
  - features/mac-apps/settings.md
tier: 3
category: features
reader: agent
updated: 2026-12-23
stale_after_days: 180
---

# zdictator

| What | Where |
|---|---|
| Source | `~/Code/local-models/dictation/`, part of the `lm` repo; the Swift is in `app/` |
| Agent guide | `~/Code/local-models/dictation/AGENTS.md` |
| Installed app | `~/Applications/zdictator.app`, started by launchd as `gcc-lm-dictate`. The bundle id is still `com.alcatraz.gcc-lm-dictate`, since macOS ties the permissions to it |
| Its window | ⌘O: Pipeline (what each step did), Test bench, History, Presets. `lm hear test` and `lm hear presets` do two of them in a terminal |
| Desktop widget | built by `app/Widget/build-widget.sh` with the shared widget kit; counts and one state, never words |
| Words, live | `~/.config/lm/dictate/history.jsonl` (the owner's own dictations: never copy them anywhere) |

## Run it

```bash
lm hear key            # the key, the permissions, what is still needed
lm hear key restart    # build, install and start; restarts the owner's app, so check it is not recording
python3 ~/Code/local-models/dictation/tests/test_app.py
```

## Borrow from it

| Need | Copy from |
|---|---|
| A panel that acts on the app in front without becoming active, and hands the keyboard back | `app/windows.swift` `Panel`, `yield`; `app/dictate.swift` `giveBack` |
| The cursor in a box that opens in such a panel | `Panel.takeCursor`. SwiftUI's `@FocusState` says yes while the panel itself has the keyboard |
| No letter lost when someone types the moment a box opens | `Panel.early`: keys are held until the cursor has stayed. On a busy Mac up to 1 opening in 3 lost one before |
| ⌘Z, ⌘C and ⌘V in that box | `Panel.edit`; the menu bar serves only the active app |
| Your own right click on selectable words | `Panel.words(at:)`; SwiftUI's `.contextMenu` never gets that click |
| Tooltips in a panel that is never in front | `app/tip.swift` |
| One recorded run drawn several ways, with the same item picked in each | `pipeline.py` writes the record, `app/flow.swift` reads it, `app/pipeline.swift` draws it |
| A page of known cases that a person can run and add to | `cases.py`, `app/bench.swift` |
| A list of edits with before and after on hover, and undo for each | `app/floater.swift` `Changes`, `app/history.swift` `Edit` |
| A size that survives a restart in a window with `ResizeEdge` | `app/windows.swift`: `setFrameUsingName(_, force: true)`. Without `force` macOS restores only the place |
| A window that eases to a new size | `app/windows.swift` `Glide`: a display link, since AppKit's own animation draws about 16 frames a second |
| A time limit on a command it waits for | `app/dictate.swift` `answer` |
| Settings on `SettingsKit`, with search and previews | `app/pages.swift`, `app/previews.swift` |
