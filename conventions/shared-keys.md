---
brief: The one list of keys and behaviours every app the owner uses shares (Frontdesk, bfb, Switchboard, sys-monitor, gcc pages), so the same press does the same thing everywhere. Read before adding a key, a search box, or anything that opens and closes.
triggers:
  - topic:keyboard
  - topic:ui-design
  - topic:web-app
  - phrase:"keyboard shortcut"
  - phrase:"shared keys"
  - phrase:"command palette"
related:
  - features/mac-apps/keyboard.md
  - conventions/ui-brief.md
tier: 2
category: conventions
updated: 2026-12-22
stale_after_days: 180
---

# Shared keys and behaviours

The apps may look different. What a key does, and what happens when something opens, may not.

Remembering a different shortcut and a different way of closing things for each app is the cost this removes (owner ruling, 2026-12-22). It is about what to expect, not about one look.

This is the only shared list. An app's own guide holds only its extra keys and its recorded exceptions.

## Keys

| To | Web page | Mac app |
|---|---|---|
| Find, go to or do anything in the app | ⌘K | ⌘K |
| Find in this view | ⌘F, or `/` when not typing | ⌘F |
| Move in a list | ↑ ↓, also `j` `k` | ↑ ↓ |
| Open the selected row | Enter | Enter |
| Close, or go back one step | Esc | Esc |
| Pick the nth thing on this screen: a view, a tab, an option | `1` to `9` (the browser keeps ⌘1 to ⌘9) | ⌘1 to ⌘9 |
| Previous and next tab or place | `[` and `]` | ⌘[ and ⌘] |
| New item | `n` (the browser keeps ⌘N) | ⌘N |
| Send or submit what is being typed | ⌘Enter | ⌘Enter |
| Undo the last action, while its Undo is on screen | ⌘Z | ⌘Z |
| Save | ⌘S | ⌘S |
| Settings | `,` (⌘, too, where the browser passes it on) | ⌘, |
| Show the keys | `?` or ⌘/ | ⌘/ |
| Dark or light | `t` | system |
| Bigger, smaller, normal size | ⌘+ ⌘− ⌘0 (the browser's own zoom counts) | ⌘+ ⌘− ⌘0 |

- A key with ⌘ works while typing. A single letter works only when not typing.
- An app with nothing to save, make or send leaves that key unbound. It never gives a shared key another meaning.
- Inside a text editor, the editor's own keys win: ⌘K makes a link there, and ⌘F finds in the text.
- An app with one search uses it for both ⌘K and ⌘F.
- A single letter never destroys anything on one press.

## What happens

| When you | Expect |
|---|---|
| Search | Every word has to match. What did not match is gone, empty headings too. Matches are marked, the best one is already selected, and an exact name or number comes first |
| Press ↑ ↓ while typing a search | The selection moves and the cursor stays in the box |
| Press Esc in a search | The first press clears it, the second leaves it |
| Leave a search | What was open before it is open again, unless you opened a result |
| Open an item | The list stays where it was |
| Close an item | The keyboard is back on its row, and the next arrow goes on from there |
| Press Esc with words typed | The words are kept |
| Delete, stop or merge | It says what will change before it changes, or offers Undo after |
| Hover or tab to a control | Its name, and its key if it has one |

A menu bar panel closes on one Esc once its search is empty, even with a row open. That is how Mac panels behave.

## Checks

Run these in the real app, in this order. Each takes a few seconds.

1. Type half a sentence in a text box, press ⌘K, search, press Esc twice. The half sentence is still there.
2. Search for one exact item by its name or number. It is first, marked and selected, and nothing unrelated is on screen.
3. Open the third row, press Esc, press ↓. The fourth row is selected.
4. Press ⌘/. Every key listed works, and every key that works is listed.

## Where each app stands

| App | Still to change |
|---|---|
| Frontdesk | Marking a card done has no Undo; whether Chrome passes ⌘, to the page is untested |
| Switchboard | A search with no match on the open tab still shows that tab's heading. Results on the open tab stay above an exact name found elsewhere. The four checks above are still to be pressed by hand |
| sys-monitor | Matches from 1.5.0 by its self-test and a drawn search. The four checks above are still to be pressed by hand; remove this row after that |
| bfb | Esc in the listing filter and in find on a page clears and leaves in one press; the best match is not shown as selected in the filter or the search window; tips do not open on keyboard focus; ⌘/ is free |

Remove a row when its app matches. Sources: each app's own key table (Frontdesk `web/app.js` `KEYS`, bfb `src/keymap.ts`, Switchboard `Sources/Actions.swift` `KeyTable`, sys-monitor `Shell/PanelKeys.swift`).
