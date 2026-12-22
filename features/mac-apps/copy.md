---
brief: Words on screen in a Claude-made Mac app. State lines (short, one idea, no codes), where a tooltip is owed and its shape, the hint line for menu bar panels, errors that reach the screen, and the loading ladder for every wait.
triggers:
  - topic:macos-menubar
  - topic:ui-copy
  - phrase:"tooltip"
  - phrase:"state line"
  - phrase:"loading state"
related:
  - features/mac-apps/README.md
  - conventions/language-quality.md
  - rules/machine-token-where-human-words-belong.md
tier: 3
category: features
updated: 2026-12-11
stale_after_days: 120
---

# Words, tooltips, errors and waits

House rule for all product copy: `conventions/language-quality.md` §UI copy
(a status is a word, chip, dot or number, never a narrating sentence).

## State lines

Owner ruling, 2026-12-11: state lines are short, one idea, no codes.

- One idea per line ("Working", "Muted at the system level").
- A state word, chip or number, not a sentence that narrates.
- No codes, ports, paths, raw error text, slugs, semicolons or run-ons.
- A detail that is still needed moves to a second line or a tooltip. Shorten
  or move; never drop what the owner relies on.
- A problem gets a second line with the one thing that clears it: "Start
  Windows with this drive attached and choose Shut down."
- Buttons are verbs naming what happens: "Mount for writing", "Eject". Never
  "OK" or "Proceed".
- A risky action states the cost in its confirmation.
- Codes, enum names, paths and stack traces go in an Activity or log view the
  owner can copy.

The 2026-12-11 offenders, one row per app, are in
`~/Code/Claude/csync/.claude/output/20261211-mac-apps-headless/report.md`.
Panel headers were the worst ("0.5.4 · productive 12h ago · cycle 8h ago,
idle" is four facts).

Check: read every string in the snapshots aloud;
`python3 ~/.claude/scripts/style/code-copy-lint.py --sweep Sources`.

## Tooltips

Where one is owed:

- every icon-only control
- every dot, badge or colour that carries a state (the tooltip says it in words)
- every abbreviation, and every number whose unit or meaning is not obvious
- every text that can truncate (the tooltip holds the full text)
- every relative time (the tooltip holds the absolute time)
- every disabled control (the tooltip says why)

A labelled button whose label says what it does needs none.

Shape: one phrase, about 60 characters at most, sentence case, no final full
stop. It says what clicking does ("Open Settings") or what the thing is
("Battery of the pad"). A shortcut goes last in brackets: "Settings (⌘,)".
Never repeat the label, never start "Click to", never a second sentence.

| Surface | Medium |
|---|---|
| An ordinary window | `.help()` in SwiftUI, `toolTip` in AppKit |
| A menu bar panel or hover card (`.nonactivatingPanel`) | macOS never shows tooltips here. A one-line hint at the foot of the panel says the phrase for what the pointer is over; at rest it says something useful ("Checked 2m ago"). A `.help()` here compiles and never appears |
| The status item | The hover card replaces it; without one, one line of state |

```swift
@State private var hint = ""
.hoverHint("Quit Xenon Doctor (⌘Q)", $hint)            // on each control
Text(hint.isEmpty ? restingHint : hint).font(.system(size: 11)).lineLimit(1)   // panel foot
```

Source: xenon-doctor `UI/Panel.swift` (`hoverHint`), i-dream `HoverHelp`.
Background: the 2026-12-06 tooltip audit,
`~/Code/Claude/csync/.claude/output/20261206-1640-tooltip-audit/`.

A tooltip is not the accessible name. Icon-only controls also get
`.accessibilityLabel`. A plain-styled SwiftUI button with a custom label can
hide that name from VoiceOver; add `.accessibilityElement(children: .ignore)`
with the label, and read the result with System Events before calling it
fixed.

Check: hover each control in a window; in a panel, read the hint line.

## Errors

```swift
// A shell-out always has a deadline, and a timeout is a sentence, not a hang.
if done.wait(timeout: .now() + timeout) == .timedOut {
    p.terminate()
    return (nil, "The bulbs did not answer in time.")
}
```

- The limit covers the command's end too, because one can close its output and stay. Check that
  it is still running before a kill, since the process number may have been given to something else.
  One runner serves the whole app (sys-monitor `Sampling/Command.swift`).
- Show what could not be read as unknown. Green needs a reading.
- `try?` is fine for a value with a sensible default, never for an action the
  owner asked for: that failure reaches the screen.
- A failed action leaves a visible line on its row with a dismiss button, and
  an entry in the activity log.
- Code that runs as root or touches data defaults to refusing and says why.

Check: `rg -n "try\?" Sources` and read each hit. Example: switchboard
`Lights.swift:82`.

## The loading ladder

Measure the wait first (xenon-doctor `--timings` prints each probe, cold and
warm). Then pick by length (from `conventions/animation-guide.md`):

| Wait | What shows |
|---|---|
| Under about a second | Nothing |
| A few seconds on one part | A small spinner on that part, with a verb ("Checking") |
| A whole surface's first load | A skeleton at real sizes over only what is unknown; known titles and icons show at once |
| Over about ten seconds | Progress with an estimate, or the known bound ("can take 40 s") |

1. A refresh keeps the rows shown. Only the "read at" place changes, and only
   if the refresh outlasts half a second.
2. Parts fill in as they arrive (xenon-doctor `Chain.snapshot(onRow:)`).
3. No summary word ("Healthy") before every part has answered; until then,
   "Checking".
4. Every wait ends in content or a sentence saying what to do. Nothing spins
   forever.
5. No `...` or `…` on screen, except a menu item that opens a window
   ("Settings…").

Ask whether the wait should exist at all. Xenon Doctor's Status tab waited
2.5 s on every read because a cold-start wait ran in a warm app; bounding it to
the first seconds after launch took a warm read to 0.06 s.

Check: induce each wait and capture it (`--snapshot` states).
