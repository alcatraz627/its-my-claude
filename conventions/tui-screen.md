---
brief: The one shape for a terminal screen with a list and a preview, built by new-screen.sh. What the template already does (find, help, clicks, light terminals, narrow windows, trying before saving), the rules behind it, live lists, graphs in text, and how to look at it in colour.
triggers:
  - tool:tui/new-screen.sh
  - tool:tui/tuikit.py
  - phrase:"settings screen"
  - phrase:"list and preview"
  - phrase:"live list"
  - phrase:"confirm dialog"
related:
  - conventions/tui-handbook.md
  - conventions/tui-traps.md
  - conventions/shared-keys.md
tier: 3
category: conventions
reader: agent
updated: 2026-12-23
stale_after_days: 180
---

# The list-and-preview screen

Reader: an agent building or changing a terminal screen for the owner. This is the default shape for a tool with
more than a few settings or items, so the owner learns it once.

```bash
bash ~/.claude/scripts/tui/new-screen.sh mytool ~/some/folder      # the tool, its helper and its tests
```

It runs as made. Change the rows, the words and what a row does. References: the template itself
(`~/.claude/scripts/tui/templates/screen/`), `zterminal look`, `zterminal banner`.

## What the template already does

| Need | How it is met | Part |
|---|---|---|
| Find | `/` opens a box; escape clears it, then closes it, then leaves | binds `/`, `esc` |
| Help | `?` lists every key in a box over the screen | `notice` |
| Mouse | Each key in the footer can be clicked; double-click opens a row | `tuikit.clicked` |
| Light and dark terminals | fzf is told which it is on | `tuikit.look` |
| Narrow, short and resized windows | The pane is beside the list, under it, or gone | `tuikit.layout`, bind `resize` |
| Trying without saving | Saved, draft and history are separate files; a cut-off file is never written over | `tuikit.Store` |
| Keeping the place | The lit row stays lit when the list is read again, and after another screen | `--track --id-nth 1`, `--at KEY` |
| A question | A box over the screen, one key, no is the default | `tuikit.dialog`; in shell, `tui_confirm` does the same inside fzf |
| No terminal | Prints the rows as plain text | the last `case` |

## The layout and its rules

```
 one line of state, under 55 characters      │ name of the highlighted row
 GROUP HEADING                               │ ──────────────────────────────
   row           value          not saved    │ label     value      (always
   row           value                       │ label     value       these
 GROUP HEADING                               │ label     value       three)
   row           value                       │
 ─────────────────────────────────────────── │ ── SECTION ───────────────────
  enter change   u  put back   h  history    │ what the row changes, drawn
  s     save     x  drop all   q  quit       │ ── SECTION ───────────────────
```

Each rule was a defect before it was a rule. F and A numbers: handbook §3 and `tui-traps.md`.

1. **Logic in a helper, the shell only draws and asks.** The helper answers one word per
   step (`rows`, `header`, `detail KEY`, `try KEY VALUE`, `flow save`). Every step is then
   testable with no terminal, and the screen is a thin `fzf` call over them.
2. **The top line is the state**, in one short sentence (A12). It changes after every action
   (`transform-header`).
3. **The list is grouped** (F10) and each row is `label  value  marker`. The marker is a
   short word, never a sentence: the detail belongs in the pane.
4. **The pane has a fixed top**: `tuikit.title`, then the same three labelled lines for
   every row (F11). Below it, `tuikit.section` dividers in the same order everywhere.
5. **The footer is a legend** from `tuikit.legend` (F12), and every key in it is bound.
   A test asserts both directions.
6. **Questions are boxes over the screen** (F9), never a new screen. Anything lasting needs
   a yes from a key press; with no terminal to ask on, the answer is no.
7. **Trying is not saving.** Keep `saved` and `draft` as separate files, show the draft live,
   and write `saved` only on a yes. Keep every save in a history, starting with the state
   before the tool first ran, so there is always a way back.
8. **Never rewrite a config the owner maintains.** Add one include line once, on a yes,
   after a backup, and keep the tool's values in the tool's own file.
9. **A precondition is checked before the screen that needs it** (A14).
10. **The place is kept** when a row opens another screen and returns (F14).


## Asking and acting

Skeleton of the flow callback and its binds:

```bash
# in the tool: one word from the helper becomes what the screen does next
--__flow) word=$(helper flow "$2" "$3")
  case "$word" in
    refresh) printf 'clear-screen+transform-header(%s --__header)+refresh-preview+reload(%s --__rows)' "$q" "$q" ;;   # reload last (A29)
    redraw)  printf 'clear-screen' ;;
    abort)   printf 'abort' ;;
    edit\ *) printf 'become(%s --__screen edit %s)' "$q" "${word#edit }" ;;
  esac ;;

fzf "${LIST[@]}" "$(helper look)" --track --id-nth 1 \
  --header "$(helper header)" --footer "$(helper keys)" \
  --preview "$q --__detail {1}" --preview-window "$(fit)" \
  --bind "start:pos(${start:-2})" \
  --bind "enter:transform($q --__flow enter {1})" \
  --bind "s:transform($q --__flow save)" \
  --bind "q:transform($q --__flow quit),esc:transform($q --__flow quit)"
```

```python
# in the helper: the box, the key, and the one word back
import sys; sys.path.insert(0, str(Path.home() / ".claude/scripts/tui"))
from tuikit import GREEN, CYAN, choice, dialog, legend, section, title

def flow(step):
    if step == "save":
        key = dialog("Save this?", changes(), choice(("y", "save", GREEN), ("n", "keep trying", CYAN)))
        if key in ("y", "Y"):
            save()
        return "refresh"
```

Testing a screen built this way: the helper's steps run under plain `subprocess` with state
redirected to a temp folder by env vars; the tool is started through a link in another
folder (A10); and `smoke.sh` opens each screen by its installed name, one `--keys` per step.

## A list that changes by itself

- Read it again from a `load:` tick that sleeps and then reloads. Every 3 seconds or
  more when the list is tracked (A23). The feed answers in under 100 ms; anything slower is read by something else
  and left in a file.
- `--track --id-nth 1` with a stable key in the first column, or the lit row moves under the person's finger.
- Hold the order while someone is moving through it. Rows that change places under a key press open the wrong one.
- Say how old it is when it stops changing. A frozen list looks the same as a quiet one.

## Showing more than words

| To show | Use | Note |
|---|---|---|
| How something went over time | `tuikit.spark(values, width)` | A missing reading is a gap, never zero |
| A share of a whole | `tuikit.meter(share, width)` | Unknown is dots, never an empty bar |
| An image, an icon | `tuikit.picture(path, width)` | Draw nothing when it comes back empty |
| A state | One coloured word, the same word every time | Colour never says it alone |

One of these in the pane is what makes a screen worth opening; four of them compete. Movement: redraw what changed
and nothing else. No spinner under a second. A long job runs in the open with its own progress line, then waits for a
key (A17). Never animate a list.

## Look at it, in colour

```bash
bash ~/.claude/scripts/tui/smoke.sh --size 80x24,150x44 --image /tmp/mytool -- mytool     # writes dark and light pictures
bash ~/.claude/scripts/tui/smoke.sh --until "a row" --click "help" --expect "Keys" -- mytool   # press with the mouse
```

Read both pictures. Then one run for each screen a key opens, and the ones people forget: nothing to list, a search with
no match, 80 by 24, a very long row.
