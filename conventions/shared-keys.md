---
brief: The one list of keys, behaviours, colour meanings, card words and speeds every app the owner uses shares (Frontdesk, bfb, Switchboard, sys-monitor, gcc pages), so the same press does the same thing and the same colour means the same thing everywhere. Read before adding a key, a search box, anything that opens and closes, or before any look change.
triggers:
  - topic:keyboard
  - topic:ui-design
  - topic:design-system
  - topic:web-app
  - phrase:"keyboard shortcut"
  - phrase:"shared keys"
  - phrase:"command palette"
related:
  - features/mac-apps/keyboard.md
  - conventions/ui-brief.md
tier: 2
category: conventions
updated: 2026-12-23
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

## What it means, and what it is called

Shared meaning, not a shared look. Each app keeps its own themes, surfaces, shadows, corners, icons, spacing and control heights (owner ruling, 2026-12-23).

| Shared | The one answer |
|---|---|
| Amber | It wants the owner, or will soon be a problem. Never an idle thing |
| Green | Working, connected, or a new answer |
| Red | Broken, refused, or about to delete |
| Grey | Idle, or nothing to say |
| A card stuck on the owner | **Needs you**, wherever the card is shown. Frontdesk names every card state (`web/stages.js`) and sends the word with each card; other apps show the word they are sent |
| Speed | 0.13 s for a press or a change, 0.26 s for something arriving, on the curve `cubic-bezier(.2, 0, 0, 1)`. A sky, a light or a train on a map keeps its own |
| Size | Small, Medium, Large: text at 1, 1.18 and 1.36 |
| The chosen one of a few | A soft tint with a ring. Solid fill is kept for the main action |

- **A look change names the row here that it follows, or it waits for the owner.** This replaced the stop on look work of 16 December.
- An app follows these rows when someone is already working on it. None gets a round of its own.
- A guide names the part and its file, never the value, so it cannot fall behind the app.

## Checks

Run these in the real app, in this order. Each takes a few seconds.

1. Type half a sentence in a text box, press ⌘K, search, press Esc twice. The half sentence is still there.
2. Search for one exact item by its name or number. It is first, marked and selected, and nothing unrelated is on screen.
3. Open the third row, press Esc, press ↓. The fourth row is selected.
4. Press ⌘/. Every key listed works, and every key that works is listed.

## Where each app stands

| App | Still to change |
|---|---|
| Frontdesk | Whether Chrome passes ⌘, to the page is untested. On a phone, Medium and Large change only part of the text |
| Switchboard | Card states carry its own words, not Frontdesk's. Results on the open tab stay above an exact name found elsewhere. The four checks above are still to be pressed by hand |
| i-dream | Settings is a page in the dashboard, not a window of its own. The four checks pass with real key presses in a headless browser, and are still to be pressed in the app itself |
| sys-monitor | Matches in 1.6.2. Every key was driven through the live panel out of sight, and is still to be pressed on a real keyboard |

Remove a row when its app matches. Sources: each app's own key table (Frontdesk `web/app.js` `KEYS`, bfb `src/keymap.ts`, Switchboard `Sources/Actions.swift` `KeyTable`, sys-monitor `Shell/PanelKeys.swift`, i-dream `tools/widget2/web/engine/keys.js` and `Sources/App.swift`).
