<!-- sessions: sysmon-flair-7c@2026-12-23 -->

# TUI kit: what to build next

Open work on the terminal-UI kit in this folder. Each item says what it is, why it is wanted, and the first step.
Guides: `~/.claude/conventions/tui-handbook.md`, `tui-screen.md` and `tui-traps.md` beside it.

## 1. `zcmd doctor` checks installed links

- **What:** for each tool in the zcmd manifest, start it through its installed link and
  confirm the files it looks for beside itself are found.
- **Why:** that was the blank-pane cause, and it applies to every tool installed as a link.
- **First step:** run each tool's `--help` through the link with a short timeout and flag
  "No such file" in the output. Then run `lint.py` on its source for trap A10.

## 2. The older screens take the new parts

- **What:** `zterminal look`, `zterminal banner`, `lm hear` and `gcc-schedule -i` use `tuikit.look`, `clicked`, `layout`
  and the find box the template has.
- **Why:** they were built before those parts and still assume a dark terminal and a wide window.
- **First step:** `smoke.sh --size 80x24,150x44 --image /tmp/x -- zterminal look`, and read the light picture.

## Done

| Date | What |
|---|---|
| 2026-12-23 | Colour pictures (`--image`), `--until`, a list of sizes, `--click` in `smoke.sh` |
| 2026-12-23 | `look`, `layout`, `clicked`, `spark`, `meter`, `picture`, `clip`, `Store` in `tuikit.py`; the template rewritten on them |
| 2026-12-23 | `tui_confirm` asks in a box when called from an fzf bind |
| 2026-12-23 | `lint.py` knows A13, A17, A22, A24 and A29. A14 (an action offered without its precondition) cannot be seen in text |
| 2026-12-23 | The handbook split in three, and a `tui` topic of its own |
| 2026-11-10 | `tuikit.py`, `smoke.sh`, `lint.py`, `new-screen.sh`, the Stop hook |
