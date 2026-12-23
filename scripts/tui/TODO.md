<!-- sessions: sysmon-flair-7c@2026-12-23 -->

# TUI kit: what to build next

Open work on the terminal-UI kit in this folder. Each item says what it is, why it is wanted, and the first step.
Guides: `~/.claude/conventions/tui-handbook.md`, `tui-screen.md` and `tui-traps.md` beside it.

## 1. `lm hear` takes the new parts

- **What:** it uses `tuikit.look`, `clicked`, `layout` and the find box, as `zterminal` now does. It belongs to the `lm` repo.
- **Why:** it was built before those parts and still assumes a dark terminal and a wide window.
- **First step:** `smoke.sh --size 80x24,150x44 --image /tmp/x -- lm hear`, and read the light picture.

## Done

| Date | What |
|---|---|
| 2026-12-23 | `zterminal look`, `banner` and `inbox` read on a light terminal, answer clicks and `/`, and move the pane with the window |
| 2026-12-23 | Every picker in `pick.sh` takes its colours from `tui_pick_look`, so `gcc-schedule -i` and the rest read on a light terminal |
| 2026-12-23 | `zcmd doctor` starts every owned tool through its installed link and names those that fail |
| 2026-12-23 | Colour pictures (`--image`), `--until`, a list of sizes, `--click` in `smoke.sh` |
| 2026-12-23 | `look`, `layout`, `clicked`, `spark`, `meter`, `picture`, `clip`, `Store` in `tuikit.py`; the template rewritten on them |
| 2026-12-23 | `tui_confirm` asks in a box when called from an fzf bind |
| 2026-12-23 | `lint.py` knows A13, A17, A22, A24 and A29. A14 (an action offered without its precondition) cannot be seen in text |
| 2026-12-23 | The handbook split in three, and a `tui` topic of its own |
| 2026-11-10 | `tuikit.py`, `smoke.sh`, `lint.py`, `new-screen.sh`, the Stop hook |
