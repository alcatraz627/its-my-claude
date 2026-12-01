# UI brief: read before you write any UI

A small internal tool gets the same care as a product page. A page that works
and passes its checks can still read badly, and the user rejects such pages on
sight. The user's own words, after repeating the feedback many times: "needs a
much better UI, the html and ui best practices for various aspects". Another
time, about a page that passed every check and an independent review: "My gripe
is what I see."

Use this file before the first line of markup, and again before calling a page
done. The `ui-critique` skill runs the same rules from the other side, against
screenshots.

## Before the first line of markup

1. **Name the decision the page serves.** Say the one decision, and what a
   first-time reader must be able to manage in 10 seconds. If you cannot, ask.
2. **Read the visual-design reference** in this skill. For an existing surface,
   first write down what it does today (every control, state and view) before
   changing any of it. A restyle that drops a capability nobody listed is a
   silent deletion.
3. **Read the rejection record first.** Find what the user already rejected on
   this surface: the per-app rulings record (see `design-rulings.md`), earlier
   review notes in the conversation or Project files, and the change history if
   the repository is connected. A fix that restores a rejected look is the worst
   outcome. One service dashboard nearly did it: the cure for "this looks like
   plain text" was a boxed dropdown and a blue button on every row, the exact
   look already rejected. Name the earlier ruling in the plan.
4. **Open one sibling page and follow it**, or say in a sentence why this one
   differs. A sibling is the nearest page answering the same question, not the
   nearest file. If the project has a shared component library or page kit,
   use it and do not rebuild what it carries.
5. **Anything that moves** (an animated sketch, a motion mock, a micro-
   interaction) gets its own homework: decide what each state looks like
   including motion off, draw every state, and in a sketch draw the richest
   version first.

## What the reader sees first

Each rule has a check you can run on a screenshot or in the browser.

| Rule | Check |
|---|---|
| A favicon, a page description and an icon in the title bar | View the tab and the page head |
| The theme switch looks the same on every page: one icon, never a word or a homemade control | Compare against a sibling page |
| Buttons are plain: an icon and a word, or an icon with a tooltip, and a shade on hover. A border or fill needs a reason | Read computed border and background at rest |
| Every button that acts has an icon, and every icon-only control has a tooltip and an accessible label | Search the rendered page for controls with neither an icon nor a label |
| The bar, search and alerts belong to one design: same background, same control height, same radius as what is below them | Screenshot the top 200 pixels and ask whether they look like one page |
| No footer of words nobody reads. Key lists and explanations go in a help icon's tooltip | Read the last line of the page and ask who it is for |
| No `...` or `…` anywhere on screen, including progress text. Say "Starting build server" and show progress with a real indicator | Search the page's strings for both forms |
| Plain, formal words on controls: "Confirm stop", never "Sure?" | Read every label aloud as a stranger would |
| Read every screen, not the main one: start page, failure page, logs with hundreds of real lines, menus, armed states, empty and error | List each screen with the screenshot you read |
| A control that opens something shows it at rest, with a chevron beside its value | Screenshot with no hover and ask what can be clicked |
| A log or text viewer is a reading surface: line numbers, a hover per line, one-action copy for a line and for the whole, errors easy to separate | Open it with 200 real lines |

## What the page must do

Each rule was missed on a page that passed every check, and each check can be
run.

| Rule | Check |
|---|---|
| Say what each column or value is. A bare "Never" or ":5106" means nothing to a first reader | Cover the code and name every value on screen from the page alone |
| The common action carries the weight. Starting a process must not look louder than opening a running one | List the row's controls by visual weight, then by how often each is used. The orders match |
| Color means state. No brand fill repeated down a list, and a crash is the loudest thing on the page | With a crash on screen, it is what the eye lands on first |
| Status outranks settings. What a reader came for is the bright text, and what they rarely change is not | List the row's text by brightness: state comes first |
| One question gets one place. When two columns answer "when will this stop", write one sentence. A table with a dropdown on every row reads as a form, whatever its colors | Say aloud what each column answers, and merge any that overlap |
| A setting can live in the sentence it changes, with its box and arrow only where a pointer or keyboard is | Hover and tab to it, and check touch, where nothing can hover |
| An action that moves rows must not put the next row's action under the pointer. Anything that stops or deletes takes two presses | Click the same spot twice: only one thing happens |
| A warning means the same on every row. Decide it from what the reader feels (minutes left), not a share of each row's own limit | Compare two rows: the one closer to the event never looks safer |
| One thing has one name in the heading, menu, key legend and labels | Search the source for every name of the setting |
| Rows share one height and actions share one edge | Compare the height and left edge of every row's controls in the browser |
| A size step keeps the layout. If text grows, the page width grows with it, or `em` breakpoints collapse columns on a wide screen | Render the medium and large steps at 1440 wide and compare with the small step: same columns |
| The theme follows the OS until the reader chooses | Load with no stored choice, under OS light and OS dark |
| Words fit their control at every width, and wrap rather than clip | `scrollWidth > clientWidth` is empty for every control at 1440, 1024, 820 and 390 |
| Data is written for people. Agent or system bookkeeping ("retro-claim of orphaned worker fleet"), raw ids and internal reasons shown as descriptions do not reach the screen unedited | Read the page with real data, not a fixture you wrote |
| Rare facts stay out of the way, and one fact shows once. Machine-wide facts show once, at the top | Count how many times each fact appears |
| Keyboard use keeps your place. An action must not drop focus, and every row can be reached | Press the action's key, then the next key, and see that it still works |
| Loading, empty, error, busy and recovered each have their own surface | See the next section |

## See the states today's data does not show

The live page usually shows the calm case. One dashboard's real data had no
crash and no running countdown, so those states would never have been looked at.

Serve the page's data from a stand-in in the browser test and induce each state:
a crash, a low countdown, a booting service, a failed read and then recovery, a
failed action, and nothing to show. In chat, build the stand-in as a small
fixture object in the artifact or sandbox page, with one switch per state, and
read a frame for each. A stand-in also means no check ever touches a real
service. A state nobody induced is "not looked at", and the report says so.

## Before you call it done

- Keep the checks in a script beside the project, so a later change can fail
  them. In chat, hand the user the console snippets, or save them in a Project
  file.
- **Break two things on purpose** and watch the checks go red, then restore
  them. A check written after a bug was seen is the one most likely to pass by
  accident.
- Read the render. A green script once missed text running into the next button
  at 820 wide, and a screenshot caught it.
- Make a check measure what it claims. A row named "a crash stays the loudest
  thing" only tested that no button was blue, and it passed while the crash was
  one small dot.
- Have someone who did not write it read it. Open a fresh chat with only the
  screenshots and the `ui-critique` skill's categorical classes, or ask a
  reviewer to say what the user would reject.
- Report what you looked at and name the states you did not.
