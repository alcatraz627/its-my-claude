---
brief: The shared key set every Claude-made Mac app answers (quit, close, settings, find, palette, page and tab keys, list and selection keys, Escape, hold-⌘ hints), how lists, tabs and focus behave, search, and rebinding. Read before adding any key or list.
triggers:
  - topic:macos-menubar
  - topic:keyboard
  - phrase:"keybind"
  - phrase:"shortcut"
  - phrase:"keyboard-only"
  - phrase:"command palette"
related:
  - features/mac-apps/README.md
  - features/mac-apps/kit.md
tier: 3
category: features
updated: 2026-12-11
stale_after_days: 120
---

# Keyboard

Owner, 2026-12-11: "shared set of common keybinds so I don't need to use a
separate keybind for common actions like quit or search or whatever, and other
keyboard support for list / tabs / selection / etc".

Every surface is usable with the keyboard alone. Switchboard is the reference:
"meant to be quickly used keyboard-only if need be". Its convention and owner
rulings: `~/Code/Claude/switchboard-mac/docs/plans/20261010-keyboard-convention.md`.

## The shared key set

| Group | Keys |
|---|---|
| App | ⌘Q quit, ⌘W close window, ⌘, settings, ⌘R refresh, ⌘H hide, ⌘M minimize |
| Find | ⌘F (and ⌘L) find in this view, ⌘G and ⇧⌘G next and previous match |
| Palette | ⌘K every action and place, each row showing its key; ⇧⌘P opens the same palette |
| Keys here | ⌘/ or `?` opens the palette filtered to keys that work here; hold ⌘ about a second to see them on screen |
| Pages and tabs | ⌘1 to ⌘9 top-level page, ⌃Tab and ⌃⇧Tab next and previous tab, ⌘⌥← and ⌘⌥→ the same |
| History | ⌘[ and ⌘] back and forward, where a view has history |
| Lists | ↑↓ (or j and k) rows, ← and → collapse and expand (or go up and down a depth), Return the row's main action, Space toggle or preview, ⌘C copy the row |
| Escape | Clears the search first, then goes up one depth, then closes. Closing returns the keyboard to the app that had it |

Rules from the owner's Switchboard rulings (2026-10-10), applied to every app:

- Never a ⇧ plus digit binding: it types characters.
- ⌘ plus digit is panel-local, never global, and must work while a hover card
  has focus.
- Related moves sit on neighbouring keys, so one hand position covers tab,
  sub-tab and row.

Each app also gets one global "open me" chord, rebindable, accepted with and
without ⇧ (so a Caps Lock Hyper user hits it). Switchboard's is ⌘⌘ and ⌃⌥⌘
letters.

Check: drive each row of the table with synthetic keys in the app's key probe
(Switchboard `Sources/KeyDrive.swift`), or by hand on the real screen.

## One action table

Every key is registered once with its title, key, surface and depth. The
palette, the hold-⌘ hints and the Settings key list all read that table, so a
key cannot be bound without being findable. Source: switchboard-mac
`Sources/Actions.swift`.

Check: a test walks the table and fails if any bound key has no row.

## Lists, tabs and selection

- Focus sits at one depth at a time (tab, zone, row, field). Arrows move within
  a depth; Return or → goes deeper; Escape or ← comes back up. Typing happens
  only at the deepest depth.
- A visible focus ring shows where the keyboard is. One selected row at a time.
- Selection survives a refresh: keep it by id, not by index.
- A list longer than the view scrolls to keep the selection visible.
- Return on a summary row opens its source (i-dream's rule).

Check: from a cold open, reach every tab and run one row action without the
mouse.

## Search

A window with more than a handful of pages or entries gets search on ⌘F. It
searches everything: pages, sections, each setting, created entries. It shows
what matched and where, keeps the last query until cleared, and steps through
matches with Return and ⇧Return (or ⌘G and ⇧⌘G). Required for sys-monitor
Settings and the i-dream dashboard; not needed for small windows (Audio Doctor,
Xenon Doctor).

Check: ⌘F, type a setting's name, see it highlighted; close and reopen, the
query is still there.

## Listed and rebindable

Settings lists every key. Every key that is not a system standard can be
changed there.

Check: change one in Settings, then use it.
