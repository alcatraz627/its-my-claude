---
brief: The short brief to read before writing any UI, internal tools included, with each rule's check. Injected by a hook on the first UI edit.
triggers:
  - topic:ui-design
  - topic:html-output
  - topic:dashboard-tool
  - topic:small-tool
  - skill:build-ui
  - skill:bloop
  - phrase:"service hub"
related:
  - conventions/visual-design.md
  - conventions/pages.md
  - conventions/dashboard-tools.md
  - conventions/ui-charter.md
  - conventions/ui-variant-ideation.md
  - rules/ui-visual-verification.md
tier: 2
category: conventions
updated: 2026-12-23
stale_after_days: 180
---

# Before you write UI

A small local tool gets the same care as a product page, and passing the page check does not cover it. The check proves the page works. It says nothing about whether the page reads well, and the owner rejects pages on sight that pass it.

Owner, 2026-11-01: "needs a much better UI, the html and ui best practices for various aspects. Sigh, I have to keep repeating this feedback".

## Before the first line of markup

1. Say the one decision the page serves, and what a first-time reader must manage in 10 seconds.
2. Read `conventions/visual-design.md`, and run `frontend-design` for anything new or reshaped. An existing surface goes through `/ui`, which needs a list of what it does today.
3. Look up what the owner already rejected on this surface: its charter (`conventions/ui-charter.md`), its git log, and `rg -il "<surface name>" ~/.claude/memory ~/.claude/projects/*/memory`. A fix that restores a rejected look is the worst outcome here. It nearly happened on the hub: the cure for "this looks like plain text" was a boxed dropdown and a blue button on every row, the exact look already rejected.
4. Open one sibling page and follow it, or say in a sentence why this one differs.
5. A new surface, or a full redo whose look nobody can name yet, gets a variant round before any build: one shared brief, one metaphor per variant, a pick on one decision page (`conventions/ui-variant-ideation.md`). A brief that says only "make it better" returns tidy, flat variants.
6. Anything that moves (an animated sketch, a motion mock, a micro-interaction) starts from `conventions/animation-guide.md`: work out your own homework and checks for the job, draw every state including motion off, and in a sketch draw the richest version first.

## What the owner sees first

Owner, 2026-11-03, on a page that passed every check and an independent review: "My gripe is what I see." The kit now carries most of this, so use it and do not rebuild it.

| Rule | Check |
|---|---|
| A favicon, a meta description and an svg icon in the bar. `pagekit.page(icon_name=..., description=...)` gives all three | `check_page.py` prints a note when one is missing |
| The theme switch looks the same on every page: the kit's one icon, never a word or a homemade control | Compare against any kit page |
| Buttons are plain: an icon and a word, or an icon with a tooltip, and a shade on hover. Use `.kit-btn` and `.kit-icon-only`. A border or a fill needs a reason | Read computed border and background at rest |
| **The owner's most repeated correction, in every Versable app:** a neutral button drawn as an outline or solid box. Use the kit `Button` with `variant="text"` and an Icon, `shade` on the main one in its group (two at most), and the colour of what it does. Solid is only the one main action, in its colour. An outline you can defend has both an icon and a tooltip; anything else says why on the button, `bareReason="..."` (owner, 2026-12-23: "failed at the very basic test") | List every button on the page before judging anything else. The hook `bare-button.py` refuses the edit that writes one, and sends the turn back for one written through Bash; `npx canon-check` fails the diff |
| An error or warning sits close under its field, about 4px, and showing it moves nothing | Measure from the field's edge to the words, and the form's height before and after |
| Every button that acts has an icon, from the kit's sprite, and every icon-only control has a tooltip and a label | Search the rendered page for controls without an svg or `data-tip` |
| The bar, search and alerts belong to one design: same background, same control height, same radius as what is below them. Search can live in the bar | Screenshot the top 200px and ask whether they look like one page |
| A tip says ONE thing the screen does not show, in five words or fewer and no comma, or it is not there (`conventions/language-quality.md`, the ONE-thing rule) | Read each tip beside its label |
| No footer of words nobody reads. Key lists and explanations go in a help icon's tooltip | Read the last line of the page and ask who it is for |
| No `...` or `…` anywhere on screen, including progress text. Say "Starting bfb-phone" and show progress with a real indicator | Search the page's strings for both forms |
| Plain, formal words on controls: "Confirm stop", never "Sure?" | Read every label aloud as a stranger would |
| Read every screen, not the main one: start page, failure page, logs with hundreds of real lines, menus, armed states, empty and error | List each screen with the screenshot you read |
| A control that opens something shows it at rest, with a chevron beside its value | Screenshot with no hover and ask what can be clicked |
| A log or text viewer is a reading surface: line numbers, a hover per line, one-action copy for a line and the whole, errors separable | Open it with 200 real lines |

## What the page must do

Each rule was missed on a page that passed every check, and each check is one you can run.

| Rule | Check |
|---|---|
| Say what each column or value is. A bare "Never" or ":5106" means nothing to a first reader | Cover the code and name every value on screen from the page alone |
| The common action carries the weight. Starting a process must not look louder than opening a running one | List the row's controls by visual weight, then by how often each is used. The orders match |
| What could not be read looks unknown, never fine. Green needs a reading behind it | Make the read fail: nothing on the page says or shows "all good" |
| Colour means state. No brand fill repeated down a list; a crash must be the loudest thing on the page | With a crash on screen, it is what the eye lands on first |
| Status outranks settings. What a reader came for is the bright text, and what they rarely change is not | List the row's text by brightness: state comes first |
| One question gets one place. When two columns answer "when will this stop", write one sentence instead. A table with a dropdown on every row reads as a form, whatever its colours | Say aloud what each column answers, and merge any that overlap |
| A setting can live in the sentence it changes, with its box and arrow only where a pointer or keyboard is | Hover and tab to it, and check touch, where nothing can hover |
| An action that moves rows must not put the next row's action under the pointer. Anything that stops or deletes takes two presses | Click the same spot twice: only one thing happens |
| A warning means the same on every row. Decide it from what the reader feels (minutes left), not a share of each row's own limit | Compare two rows: the one closer to the event never looks safer |
| What a person typed or changed survives every way the surface can close: a click outside, Escape, the window closing, switching tabs, the app quitting. Only an explicit Cancel, Reset or Discard throws it away (Apple's popover rule, and every app here) | Change something, close the surface each of those ways, reopen it: the change is still there, unapplied |
| One thing has one name in the heading, menu, keys legend and labels | Search the source for every name of the setting |
| Rows share one height and actions share one edge | Compare the height and left edge of every row's controls in the browser |
| A size step keeps the layout. If text grows, the page width grows with it, or `em` breakpoints collapse columns on a wide screen | Render md and lg at 1440, and compare with sm: same columns |
| The theme follows the OS until the reader chooses | Load with no stored choice, under OS light and OS dark |
| Words fit their control at every width, and wrap rather than clip | `scrollWidth > clientWidth` is empty for every control at 1440, 1024, 820 and 390 |
| Data is written for people. Agent bookkeeping ("retro-claim of orphan vite fleet"), raw ids and reasons shown as descriptions do not reach the screen unedited | Read the page with real data, not a fixture you wrote |
| Rare facts stay out of the way, and one fact shows once | Machine-wide facts show once, at the top |
| Keys, search, opening and closing work as in every other app here: `conventions/shared-keys.md` | Run the four checks at the end of that file |
| Keyboard use keeps your place. An action must not drop focus, and every row can be reached | Press the action's key, then the next key, and see that it still works |
| A row that opens or selects is clickable across its whole width, not through a small label at its edge | Click the middle of the row, then its far end: both do the thing |
| Sections open on their own. Opening one card never closes another unless the page is a true one-at-a-time stepper | Open two cards: both stay open |
| Open and close are eased, never a snap, and the heading above stays the same while they move | Record the toggle; the heading text is the same in every frame |
| One choice has one control, and it sits with what it changes, never mixed into unrelated settings | For each decision on the page, count its controls: one, in its own group |
| A summary stays joined to its detail. No divider between a line and the thing it sums up | Cover the divider: the summary still reads as the start of its section |
| A search field is one field. This page's matches come first under the page's name, then a short Go to group of places, records and actions from elsewhere, each with its kind (Tab, Note, Action) and an arrow. The placeholder says it covers both; Go to is drawn only while there is a query; an action shows what it does before it runs (owner pick, 2026-12-17) | Type a word that matches here and elsewhere: this page's rows come first, every Go to row names its kind, and a filter-only box and a find-anything box never sit side by side |
| A picture above a list stays put; only the list scrolls | Scroll to the end: the picture never moves |
| Group headers stop at the top and stack, three at most; older groups fold into one Earlier row that keeps their worst warning | Scroll a list with many groups down and back: at most three headers stack, and a hidden red group still shows red |
| A row keeps one background shape in every state (rest, hover, selected, failed); no text moves between states | Hover, select and fail one row: corner, inset and text position stay the same |
| A box marks only what needs attention, never every row | Count the boxed rows: each is one the owner must act on |
| A picture that stands for one product is used by that product only. Share the parts (the card, the size, when it holds still), never the picture (owner, 2026-12-22: "don't repeat it, be creative") | Put the products' headers side by side: each is known with its name covered |
| Keys pressed early are kept. A box or list that is still loading takes them when it is ready, and Return opens the row that was lit | Type and press Return at once on a busy machine: no letter lost, the right row opens |
| Nothing gets harder than the version it replaces | Do the commonest task in the old version and the new one, counting clicks: the new count is not higher |
| Loading, empty, error, busy and recovered each have their own surface | See the next section |

## In the hand

Owner, 2026-12-25, on a decision page that passed every phone-width check: "still hard to use". Fitting 390 wide is not the test. Someone holding a phone in one hand, going back and forth between a picture, an option and a note, is.

| Rule | Check |
|---|---|
| The foot of the page is what shows, not what the browser laid out. An address bar or the keyboard covers the rest. Size to `visualViewport.height`, never `100vh` | Run with a `visualViewport` about 96px shorter than the window, and again with the keyboard's height gone: every control ends above it |
| The things used again and again sit in the lower half, 44px or larger, and stay put while the content moves | Do the page's main task with a thumb alone. Count the reaches to the top: none in the loop |
| Things compared are swapped in place. Looking at an option is not choosing it | Go picture, other option, other picture, note, back: no scrolling, and nothing was picked by looking |
| Writing keeps what it is about in sight | Open the keyboard: the picture or question is still on screen beside the box |
| One bar at the foot. Two stacked bars take the room the content needed | Measure what is left for the content: at least two fifths of what shows |
| Every tab and button in the foot has its word. Nothing hovers on a phone | Read the bar with no tooltips |
| What is typed or half answered survives the call that interrupts it | Leave mid-word and come back |

Drive it by touch, with `isMobile` and `hasTouch`, while you build. Worked example: `~/Code/better-file-browser/e2e/dp-web-phone-walk.mjs`.

**Then use it on the Redmi before you call it ready or live.** It is the agents' own phone, and no word from the owner is needed. On 2026-12-25 a decision page went out twice with "not tried on a real phone" beside it, and the owner's answer was "it still sucks". That sentence is now a reason to go and try, never an ending.

| Step | How |
|---|---|
| Take a turn | `python3 ~/Code/Claude/csync/ops/mac/emu_slot.py --help`, and tell the csync session over claude-ipc |
| Reach it | `adb -s 100.112.216.99:5555`. Locked: type the PIN from the memory note `redmi-test-phone` |
| Open your page there | The Redmi cannot open the Mac's tailnet pages. Run `adb -s 100.112.216.99:5555 reverse tcp:PORT tcp:PORT` and open `http://localhost:PORT/` in its Chrome |
| Touch it | Real taps, swipes and pictures: `~/Code/better-file-browser/.claude/output/20261225-redmi/hand.py` |
| Judge it | Do the page's main task from start to end with the real address bar and keyboard showing. Look at the pictures, then fix, then do it again |

If the Redmi is away or taken, say so in the first line of the report, and leave the task open.

## See the states today's data does not show

The live page usually shows the calm case. The hub's real data had no crash and no running countdown, so those states would never have been looked at.

Serve the page's API from a stand-in in the browser test and induce them: crash, low countdown, booting, failed read then recovery, failed action, nothing to show. This also means no check ever stops a real service. Worked example: `~/Code/Claude/sys-pier/hub/ui-check.py`.

## Before you call it done

- Keep the checks in a script beside the project, so a later change can fail them.
- Break two things on purpose and watch the checks go red. A check written after a bug was seen is the one most likely to pass by accident.
- **List what is in the frame before you answer your question.** Every button first (its box, colour, icon, tooltip), then the gaps between each control and its text, then the rest. A picture opened to check one thing hides the others: an agent looked at the same frame twice to compare field heights and missed a bare button and a loose error line in it, and the owner saw both at once (2026-12-23).
- Read the render. A green script missed text running into the next button at 820 wide, and a screenshot caught it.
- Run `lm see page URL` on a web page: it measures text cut off, overlapping, spilling, misaligned or off the page, at desktop and phone width, dark and light, and saves boxed pictures. No model, so it says nothing about taste. Zero faults does not replace reading the render.
- Drive the entry point a person uses, with the event a person sends. Call the page's own function, and a dead button still passes.
- If it scrolls, animates or loads, record it and have the recording watched. Two screenshots cannot show a stutter (`conventions/smoothness-testing.md`).
- Make a check measure what it claims. A row named "a crash stays the loudest thing" only tested that no button was blue, and it passed while the crash was one small dot.
- Have someone who did not write it read it: `/ui-categorical-check`, or one review seat told to say what the owner would reject.
- Have someone who did not build it use it: one Sonnet seat with `--persona second-user`, told only what the thing is for. Of the 36 faulty builds the owner sent back in December 2026, using the thing once would have met 15 and looking at it another 15.
- Report what you looked at and name the states you did not.
