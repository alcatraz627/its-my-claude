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

These are the defaults every app starts from. An app may override one for a
reason it records; Switchboard's overrides are listed after the table.

| Group | Keys |
|---|---|
| App | ⌘Q quit, ⌘W close window, ⌘, settings, ⌘R refresh, ⌘H hide, ⌘M minimize |
| Find | ⌘F (and ⌘L) find in this view, ⌘G and ⇧⌘G next and previous match |
| Size | ⌘+ or ⌘= bigger, ⌘− smaller, ⌘0 default. The list keeps its place and typed words stay. Reference: Switchboard `Sources/SizeKeys.swift` |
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
without ⇧ (so a Caps Lock Hyper user hits it).

Switchboard's overrides of the defaults (source: `Sources/Keys.swift`,
`Sources/Hover.swift`, and the owner's rulings in the convention file):

| Default | Switchboard |
|---|---|
| ⌘1 to ⌘9 top-level page | ⌘1 to ⌘5 pick a space, in the panel and in the focused hover card. Tabs walk with ⌘⌥← and ⌘⌥→ and the palette (`Hover.swift:127` for the card) |
| Global "open me" chord | ⌥Space (`HotKeys.chords`, `Keys.swift:744`). ⌘⌘ still opens it where Accessibility permission is granted. The ⌃⌥⌘ letter chords were rejected by the owner on 2026-10-10 ("4 keys my fingers can't reach normally") |
| ⇧⌘P opens the palette | ⇧⌘P is the full palette; ⌘J is "go to a tab, note or timer", because 1Piece holds ⇧⌘A system-wide (`Keys.swift:923`). The October convention names ⇧⌘A for places and is out of date there |
| ⌘F find | ⌘L and ⌘F both open search (`Keys.swift:929`) |
| Return the row's main action | On an approval, Return opens it and ⌘Return confirms; ⌫ denies. Escape closes the panel and gives the keyboard back to the previous app |

Check: drive each row of the table with synthetic keys in the app's key probe
(Switchboard `Sources/KeyDrive.swift`), or by hand on the real screen.

## One action table

Every key is registered once with its title, key, surface and depth. The
palette, the hold-⌘ hints and the Settings key list all read that table, so a
key cannot be bound without being findable. This is the ClaudeMacKit `KeyMap`
requirement (`kit.md`), not something Switchboard already does. In Switchboard
today the palette and hints read `KeyTable` (`Sources/Actions.swift`), Settings
renders its own `keyGroups` (`Sources/Settings.swift:192`), and the router
(`Sources/Keys.swift`) branches on its own. The router answers both ⌘L and ⌘F
for search while the action table's search row lists only ⌘L, and the probe
checks a hard-coded subset of keys (`Actions.swift:375`).

Check: a test drives the router's real bindings (synthetic key events) and
fails when a bound key is missing from the palette, the hints or the Settings
list, or when a listed key does nothing. A test that walks only the table
cannot see a binding the router added on its own.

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
matches with Return and ⇧Return, ⌘G and ⇧⌘G, or visible next and previous arrow
buttons. Required for sys-monitor
Settings and the i-dream dashboard; not needed for small windows (Audio Doctor,
Xenon Doctor).

Check: ⌘F, type a term that matches several entries, see one highlighted; step
forward and back through all of them with the keys and, where the window shows
them, the arrow buttons; close and reopen, the query is still there.

## Listed and rebindable

Settings lists every key. Every key that is not a system standard can be
changed there.

Check: change one in Settings, then use it.
