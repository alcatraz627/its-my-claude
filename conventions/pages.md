---
brief: Which surface to show something on (markdown, local page, Artifact, decision page), and the shared kit and checks every HTML page uses
triggers:
  - topic:html-output
  - topic:reports
  - topic:artifacts
  - topic:previews
  - skill:page
  - tool:pagekit
  - phrase:"local preview"
  - phrase:"html report"
  - phrase:"list beside a reader"
related: [conventions/html-output.md, conventions/ui-brief.md, conventions/visual-design.md, conventions/ui-variant-ideation.md, rules/no-unasked-artifact-publish.md, rules/owner-decisions-go-through-a-wizard.md, rules/ui-visual-verification.md]
tier: 2
category: conventions
updated: 2026-12-24
stale_after_days: 90
---

# Pages

One rule for where something is shown, one kit for how it looks, one check for whether it works. The skills that make pages stay separate. They share these three.

## Which surface

Ask two things: who opens it, and does it need an answer back.

| Who opens it | Needs | Surface | Made with |
|---|---|---|---|
| Only the owner | Plain reading | A markdown file. The owner's browser renders markdown | Write the `.md` |
| Only the owner | Layout, tabs, or something to click | A local HTML page | `pagekit.py`, or a generator built on it |
| The owner must answer something | Picks, rulings, notes | A decision page | `/decision-wizard` |
| Someone else | Anything | An Artifact | The same HTML as the local page. Publish only when the owner asks |
| A room, from a screen | Slides | A deck | `/deck` |

Three rules that follow:

- Start at the top row. Move down only when the row above cannot do the job.
- A local page and an Artifact are the same file. Build and check it locally, then publishing is a separate step the owner asks for (`rules/no-unasked-artifact-publish.md`).
- A heavy one-off preview, such as a UI mock, is a local HTML page. It uses the kit for its frame, and its own styles only for the thing it previews.

A page a server keeps up (a dashboard, a tool, a hub) is listed on Home, the one
index at port 5000 on each device, by dropping an app file. Never build another
index page for it (`features/dev-servers.md`, "Home"). Its services page must be all the owner
needs from a phone with no memory of it: sign-in, steps and controls (same file, the section after Home).

## The kit

Everything is in `~/.claude/scripts/pages/`.

| File | What it gives |
|---|---|
| `pagekit.py` | `page()` wraps a body into one self-contained file. `from_markdown()` turns markdown into a styled body. `size_columns()` sets table widths from content. `browse()` lays out many records |
| `kit.css` | Type, tables, tabs, cards, side-by-side lists, notes, chips |
| `kit.js` | The theme switch, table headers that follow the reader, tabs |
| `tip.js`, `tip.css` | The tooltip. Decks use the same two files |
| `conventions/html-assets/colors.css` | Every colour. Rebrand by editing its hue numbers, and nothing else |
| `browse.css`, `browse.js` | The list, search, filters and reader of `browse()`. Only a page that calls it carries them |
| `demo.py`, `demo.md` | A page that uses every part of the kit |

The shortest path from markdown to a page:

```
uv run --with markdown python3 ~/.claude/scripts/pages/pagekit.py in.md out.html
```

### What every page carries

| Thing | Rule |
|---|---|
| Theme | Dark and light, with a switch in the bar. It follows the OS until the reader chooses, and only that choice is stored |
| Colour | Only through the variables in `colors.css`. No colour written on an element |
| Tables | Column widths from `size_columns()`. Headers follow the reader. A table scrolls sideways only from eight columns |
| Text | No paragraph over about 60 words. A table cell is a lead line, then bullets |
| One file | Styles and script inline, so the file opens anywhere and publishes as it is |
| Links to headings | Anchors from `pagekit.slug()`, which match what a markdown viewer makes |
| Size | sm, md, lg from one set of size tokens: text steps most, icons less, inputs and spacing least (`conventions/visual-design.md`, One product). Check md and lg renders, not only sm |

### Pick the shape from what the reader does

| The page holds | The reader | Use |
|---|---|---|
| Ten or more things of one kind: asks, threads, findings, pages, pull requests | Opens them one at a time, or looks for one | `pagekit.browse()` |
| A few things, each a page of its own | Switches between them | `tabs=` |
| Rows of short values | Compares them | A table |
| One story over about four screens | Jumps to a part | `sections=True`, or `--sections` on the command line |

Never write a list, a pop-up reader, a filter bar or section links by hand: four generators did, and each missed something the others had. A window over the list is the one shape to avoid, because it hides where the reader is.

### Many records

```python
body = pagekit.browse(
    [{"id": "a1", "title": "Who owns billing?", "state": ("bad", "Miss"), "group": "Miss, key point missed",
      "tags": {"result": "miss", "part": "linear"}, "body": "<p>...</p>"}],
    name="ask", filters=[("result", "Result", [("miss", "Miss", "bad"), ("clean", "Clean", "good")]), ("part", "Part")])
html = pagekit.page("Title", body)
```

| The page gives | The kit does |
|---|---|
| Records, the ones to act on first | Opens the first one. `j` and `k`, or the arrows, go to the next. The list stays in view |
| `group` and a short `title` | A list to scan. Keep titles under about 35 letters, and give a `line` only to rows that need one |
| `filters`: the first is chips, the rest are menus | Counts on every choice, and "3 of 11" beside the open record |
| `state`: a tone and a word | `good`, `note`, `warn`, `bad`, `worst` or `none`, each with its own shape. `pagekit.mark()` draws the same mark elsewhere |
| `body`, or `kitBrowse.<name> = { draw(id, box), text(id) }` in `extra_js` for a page that draws its own | Search over it, with the words marked |
| A link such as `#ask/a1` or `#ask?result=miss` anywhere on the page | Opens that record, or that set. Filters live in the address, and Copy link gives one record |

Give the browse its own tab when the page also has a summary, with the tab's key the same as `name`. Link the summary's numbers to the sets they count. On a phone the list and the record take turns. The page is 1,360 px wide unless `width=` says otherwise.

### Writing markdown that lays out well

| In markdown | Becomes |
|---|---|
| `Lead line.<br>• point<br>• point` in a table cell | A lead line and a real list |
| A bold line, then a list, two or three times in a row | Lists side by side |
| `## Heading` | A section with an anchor |

### Tooltips

`<button data-tip="Fit width · text stays readable" data-key="w">` shows the name, one quieter line, and the key as a cap.

| Rule | |
|---|---|
| Parts | A name in a few words, at most one fact, the key. The fact follows ` · ` or a short name and a colon. A comma never splits |
| Key | Only in `data-key`, and set from the page's one list of keys, so a moved key moves here. Several caps are split by a space. `(Esc)` and `(Enter)` for one box may be typed in the text |
| Where | Name a key only where this page answers it |
| Which controls | An icon-only button always has one, and its name is the `aria-label`. A button that shows its words has one only when there is more to say |
| Words | The ONE-thing rule in `conventions/language-quality.md` |
| `title` | Read the same way, for markup another app draws too (`diagram.js`, which better-file-browser copies) |

## The check

```
uv run --with playwright python3 ~/.claude/scripts/pages/check_page.py out.html --out <folder>
```

It opens the page in headless Chrome and fails on any of these:

| Check | Fails when |
|---|---|
| Page errors | The page's script throws |
| Sideways scroll | The page, or any table, is wider than its box |
| Links | A link inside the page points at no heading. Pass `--hash-routing` when the page routes `#` links itself |
| Theme | There is no switch, or the switch changes nothing |
| Readable text | In either theme, any text has less than 3 to 1 contrast with what is behind it |
| Table headers | A tall table's header does not sit under the bar after scrolling |
| Tooltips | A key is typed into a tooltip's words |
| Many records | `j` skips a record or loses the row, a link opens the wrong one, or a search lists what does not match |

It saves a screenshot of each theme. Read both before calling the page done (`rules/ui-visual-verification.md`). A pass means the page works. It does not mean the page reads well, and a page the owner will use, small tools included, also follows `conventions/ui-brief.md`.

It also prints `notes`, which never fail the run: today, a page that ignores the OS theme and an icon-only control with no tooltip. Older pages not on the kit may show it until they move.

**Zoom belongs to the browser.** At 200 percent nothing is cut off and the page does not scroll sideways: look once at half the usual window width, which lays out the same.

## Variant rounds

When a whole page's look is open, run a metaphor variant round: `conventions/ui-variant-ideation.md` has the method. What differs for HTML:

- **One self-contained file per variant**, with colours as tokens on `:root`, so a later palette or theme swap is a token block and not a rewrite. A variant mock is a preview, so it may carry its own styles instead of the kit's.
- **A URL hash forces the theme** (`#t=light`, `#t=dark`), so a headless frame never depends on the OS.
- **Frames from headless Chrome**, read back after each round:

  ```
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --hide-scrollbars --window-size=1440,900 --virtual-time-budget=4000 --screenshot=<abs png> "file://<abs html>#t=dark"
  ```

  Take dark and light at 1440x900, a phone frame, and a tall frame (1440x3200 or more) that reaches the bottom of the page.
- **Phone frames need a wrapper.** Headless Chrome will not lay out narrower than 500px, so load the page in an iframe of the true width (390, and 320 for the narrowest check) inside a 600px window. The wrapper is a few lines: read `w`, `h` and `src` from its hash and append an `iframe` with that width, height and source.
- **Entrance animations must end visible.** A static screenshot fires no scroll, so a reveal that waits for an `IntersectionObserver` leaves blank sections. Reveal everything in view on load, or fall back to the end state after a short timeout.
- **Sizes in rem, breakpoints in rem**, and check the largest text size at 1440 and the narrowest width, where overflow and clipping show first.

## Diagrams

A mermaid flowchart on a page becomes a viewer you can pan, zoom, search and walk through, from `scripts/pages/diagram/`. Use it whenever a page shows a mermaid diagram; better-file-browser draws every diagram with the same code.

```
python3 ~/.claude/scripts/pages/diagram/diagram.py doc.md out.html     # one doc's diagram, full window
```

Inside a `pagekit.page()` page, `diagram.assets()` gives the CSS and JS and `diagram.block(src, md=..., file=...)` gives the element. The mermaid bundle (about 5 MB) is cached in `~/.cache/gcc/mermaid` and inlined; never commit it.

The reader gets one bar of icons. Layout picks Tidy (ELK, fewer crossings) or Compact (mermaid's own). Flow and Lines are toggles. A menu holds colour and shapes. Navigate, Focus and Walk change how you read it. The side panel hides and drags wider. A toggle shows the raw text. Download offers SVG, PNG, PDF, Markdown and text, with a done toast. Pointing at a line lights it and both its steps. The file's mermaid never changes. Every choice is a view choice, kept in the browser.

`MermaidLab.mount(el, opts)` options, for a host app:

| Option | What it does |
|---|---|
| `src`, `md`, `file`, `name` | The mermaid text; the markdown around it (its tables and text path fill the side panel); that file's URL; the export file name |
| `mermaid` | The mermaid object, or an async function that loads it (default `window.mermaid`) |
| `store`, `cache` | Where view choices live (default localStorage); a cache so a diagram seen before draws without mermaid |
| `compact` | A diagram inside a document: one slim bar, no modes or panel, the page keeps its wheel, sized to fit |
| `expand` | `true` for the built-in modal, or a function that opens the host's own with the full viewer |
| `tools`, `onTool` | Extra bar buttons and their handler |
| `title`, `subtitle`, `icon`, `onClose` | Put the name, a subtitle (the step and link counts are added) and a close button in the bar, so a host's dialog needs no bar of its own |
| `themeHost` | The element whose `data-theme="light"` means light (default `<html>`) |
| `onReady`, `onError` | Called once drawn, or when the source does not parse |

A diagram that is not a flowchart (sequence, gantt, pie) is drawn as mermaid draws it, with zoom and export. After changing the library, run `npm run sync:diagram` in better-file-browser so its copy matches.

## What is on the kit, and what is not yet

| Surface | State |
|---|---|
| `pagekit.py` pages | On the kit |
| The SoR docket (`~/Code/Versable/sor/docket/build_docket.py`) | Its own styles, with a theme switch, and the kit's column sizing and sticky headers copied in. It passes the page check. Not moved onto the kit yet |
| Decision pages (`scripts/decision-page/`) | Its own styles. Next to move |
| Decks (`scripts/deck/`) | Its own styles |
| `/create-report` and its thirteen styles | Old. To retire once the owner's picks are harvested |

Move one surface at a time, and run its own checks after each move.

## Older guidance

`conventions/html-output.md` was the earlier front door. Its colour system, `colors.css`, is what the kit uses. Its complexity tiers and snippet table still hold for pages that outgrow the kit.
