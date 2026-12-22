---
brief: Interactive decision/feedback pages. When an agent needs a human verdict on MANY items (design review, migration plan, per-screen feedback), scaffold a pre-answered HTML page from the template instead of asking N questions; the human flips what's wrong and pastes ONE compact answer string back. Registry ~/.claude/assets/decision-pages/; hand the owner the folder link file:///Users/alcatraz627/.claude/assets/decision-pages/<slug>/, which opens inside bfb. The kanban server (:5106/dp/<slug>/) serves the same page for the phone over the tailnet.
triggers:
  - tool:decision-page.sh
  - skill:decision-wizard
  - topic:decision-page
  - topic:feedback-form
  - phrase:"minimize the work I have to do"
  - phrase:"answer complex forms"
related:
  - skills/decision-wizard/SKILL.md
  - conventions/html-output.md
  - features/dev-servers.md
tier: 2
category: features
updated: 2026-07-10
stale_after_days: 180
---

# Decision pages: structured human feedback with near-zero human effort

> **Front door: `/decision-wizard`.** The skill decides between an inline menu and
> an HTML page, drives the workflow, and carries the efficacious instructions. This
> file is the engine reference (CLI and schema). Reach for the skill first and drop
> to the CLI when you want the mechanics.

## When to reach for this

When a task needs the human to make **more than about 4 related judgments**
(per-screen design feedback, a migration go/no-go list, config triage), do NOT
serialize questions into chat and do NOT hand them an empty form. Build a
decision page. Every item carries YOUR drafted answer and recommendation, the
human flips only what is wrong, and one button copies a compact answer string
they paste back. Authoring effort moves to the agent, and the human's cost drops
to one skim and one paste.

The owner asked for this as a standing capability ("minimize the work I have to do"),
after a 13-screen design feedback pass in the versable-builder MVP-rework session
(2026-07-09) shrank to a 3-line paste.

## Mechanics

```
bash ~/.claude/scripts/decision-page/decision-page.sh new <slug> [--title "…"] \
  [--topic "…"] [--session <id>] \
  [--board <slug>] [--card <id>] [--goal "…"] [--row <n>] [--milestone "…"]
# --board seeds itself from the board whose root contains your cwd; pass the
# others when the page rules on a specific card, goal or milestone, so the hub
# and the page can link the answer back to the work it governs.
# → scaffolds ~/.claude/assets/decision-pages/<slug>/{index.html,config.json}
#   ensures the kanban server (:5106); the hub is its Decisions view (:5106/?view=decisions)
# agent then: writes real config.json + drops images
bash …/decision-page.sh check <slug>     # THE verification call before handoff
# → schema-lint (ids unique, exactly one rec:true per decision, images exist) +
#   HTTP-200 render check; every failure prints a "fix:" line; exits non-zero
#   until READY. Then hand the human the bfb link READY prints:
#   file:///Users/alcatraz627/.claude/assets/decision-pages/<slug>/ (opens inside bfb).
#   http://localhost:5106/dp/<slug>/ is the same page for the phone over the tailnet only.
```

Full command set (each failure proposes its fix, agent-first per
`conventions/agent-first-tools.md`):

| command | does |
|---|---|
| `new <slug> [--title …]` | scaffold + print the agent TODO; refuses to clobber an existing slug (points at check/open/rm) |
| `check <slug>` | verify schema + images + render; **run before every handoff** |
| `list` | slug · item counts (`2d+5s`) · age · URL · title |
| `status` | server up/down + page count + hub URL |
| `open [slug]` | open the page (or the hub) in the browser |
| `serve` | ensure the pm2 server + regenerate the hub manifest |
| `pending <add\|clear\|list\|count> [slug]` | mark/unmark "handed off, awaiting the human"; feeds the statusline `decide:N` chip. `add` on handoff, `clear` once the answer is in |
| `answer <slug> [--consume]` | print the answer the human hit **Submit** with; exits non-zero until they do. Poll it (or Monitor the file) after handoff, so no copy-paste is needed |
| `rm <slug>` | trash a page |
| `archive --older-than <days> [--dry-run]` | move unanswered old pages to Archived; nothing is deleted, they can still be answered, and `pending add <slug>` puts one back. The daily run does this at 5 days |
| `prune --older-than <days>` | trash old pages (confirms on a TTY) |

The **hub** (the kanban Decisions view, `:5106/?view=decisions`) lists every page,
pending first, each marked `untouched`, `viewed · as drafted`, `N flipped` or `broken config`.
It reads each page's answers straight from localStorage and can copy any page's
answer string without opening it. It is regenerated (`pages.json` + `index.html`)
on every mutating op.

Pages are temporary. The registry is a scratch surface, so prune freely. State
(the human's picks) lives in THEIR browser localStorage, keyed per page.

## The page is keyboard-first (power-user surface)

The human never has to hunt with a mouse. On any page: `j`/`k` move between items,
`1`–`9` pick an option in the focused decision, `a` toggles agree, `n` opens the
focused item's note, `m` switches to notes mode (a note field on every item), `f`
shows only flagged items, `p` opens the answer-preview drawer (the exact paste
text, live), `c` copies, `s` submits to Claude, `t` themes, and `?` shows the
shortcut card. A sticky header shows `N flagged` progress and the Copy button
badges the count. Untouched means agreed, so a full agree is one keystroke.

## Submit-to-wake: the human answers without touching chat

The kanban server (`scripts/kanban/server.ts`, pm2 app `kanban` on :5106) serves
every page at `/dp/<slug>/` and takes `POST /api/dp-submit/<slug>`. The page's
**Submit to Claude** button posts the answer string there. The server writes
`<slug>/.answer.json` and clears the pending marker. (The old `server.py` on :5197
is retired.) Since 2026-12-11 the server holds decision pages only: the kanban
board was retired (owner: "its only the dp stuff now that is well and widely
used"), its routes answer 410, and the hub opens on its Waiting view. After handoff the authoring agent watches for that file (the
**Monitor** tool, or polling `decision-page.sh answer <slug>`) and wakes when the
human clicks Submit, so there is no copy-paste round trip. **Arm the watcher in
the same turn as the handoff, before the turn ends.** A turn that ends with no
Monitor or poll never wakes, and the pending marker is a statusline chip, not a
wake path. If you are ending the session instead, say "read at next session
start", never "wake" (atone `promised-async-wake-without-arming-receiver`).
**Copy answers** remains the fallback, and the page falls back to the clipboard
automatically if the server has no submit endpoint.

## config.json schema

```jsonc
{
  "title": "…header + tab title…",
  "storageKey": "unique-slug",          // localStorage key
  "copyHeader": "rework feedback",      // first line of the pasted answer
  "intro": "one-line contract note",
  "notes": false,                        // OPTIONAL: omit for the default (notes on-demand);
                                         // false hard-disables the whole notes surface
  "accent": "#7c3aed",                   // OPTIONAL: per-page accent color
  "origin": {                            // OPTIONAL: `new` seeds this; shown on page + hub
    "session": "dec-wiz-7a", "project": "~/proj",
    "topic": "what this is about", "created": "2026-07-16",
    // What the page BELONGS to, so the answer can be read back at the work.
    // `board` seeds itself from the deepest board root containing your cwd;
    // the rest cannot be guessed, so pass them: --card --goal --milestone.
    // A `card` without a `board` fails check: card ids are per board.
    // `goal` as a 12-hex goal id plus `row` (--goal <id> --row <n>) makes the
    // ruling land in the work: on submit the server runs `gs note <goal> <row>`
    // with the answer and records the outcome in <page>/.ruling.json, which bfb
    // shows on the answered banner. Free-text goals are shown, never written to.
    "board": "-claude-244ec6", "card": "98fc85065372",
    "goal": "81fdf3de0595", "row": "16", "milestone": "aug24-ergonomics" },
  "groups": {                            // OPTIONAL: per-cluster helper context + color tint
    "API": { "context": "land before v1 freeze", "color": "#52bd8a" } },
  "decisions": [                         // radio groups, answered as D1a D2b …
    { "id": "D1", "question": "…", "context": "…",
      "note": "…",                       // OPTIONAL pre-seeded note (renders expanded)
      "images": ["evidence.png"],        // OPTIONAL evidence for the whole decision
      "none": true,                      // OPTIONAL built-in "None of these" option.
      "noneLabel": "Neither, ask again", //   Renames it; noneCode renames its code
      "noneCode": "z",                   //   (default "z", must not collide)
      // An option with `images` becomes a TILE and the group becomes a gallery:
      // that is the visual pick-one-of-N. Same inline zoom and same 1-9
      // keyboard as any other image. Mixing tiled and plain options is allowed.
      "options": [ { "code": "a", "label": "…", "rec": true, "images": ["v-a.png"] },
                   { "code": "b", "label": "…", "images": ["v-b.png"] } ] }
  ],
  "sections": [                          // item cards, answered as id: agree/DISAGREE: note
    { "id": "wm-01", "group": "Walmart", "title": "Dashboard", "prio": "MUST",
      "read": "my read…", "images": ["wm-01.png"], "note": "…",   // note OPTIONAL
      "slots": { "KEEP": "…", "CHANGE": "…", "VISUAL": "…" } }
  ],
  "captures": [                          // OPTIONAL boxes to record, attach or type in, answered as id: 5 takes, 1 file
    { "id": "lines", "group": "Your input", "title": "Three lines", "context": "One take a line.",
      "accept": ["audio", "image", "file", "text"],   // left out means all four
      "prompts": ["First line.", "Second line."], "optional": true }
  ]
}
```

Names the page reads:

| What | Write it as | What the page does with it |
|---|---|---|
| Picture file | `<screen>-<light\|dark>[-<width>].png`, same `<screen>` in every option | light and dark share one place with a switch; widths become buttons; options flip on the same screen |
| Option label | `v2 Sentence: each rule reads as plain words` | the part before the colon is the option's name, bold on the card and alone beside its pictures |
| Web address, `file://` or `~/` path in any text | as is | a link |

`check` notes a light or dark picture whose twin it cannot find.

Any `images` entry can be an object instead of a filename, to say what the picture shows and where to look:

```jsonc
{ "src": "wm-01.png",                    // the file, inside the page folder
  "caption": "Dashboard, dark, 1280 wide", // OPTIONAL: what the picture is
  "marks": [ { "x": 0.30, "y": 0.22, "w": 0.67, "h": 0.01, "label": "clear" } ] }
                                         // OPTIONAL boxes, x/y/w/h as fractions 0-1 of the picture
```

`check` refuses a mark that is not a fraction or runs off the picture, and a caption that is not text. The owner can pin a comment on any spot of a picture (the Pin button, or ⌥-click); each pin reaches the answer string as `pin on <card>:<file> at <x>%,<y>%: <note>`, and counts as flagged.

### Boxes: recordings, files, typed words

bfb draws the boxes and owns the store; its reference is "Recordings and files" in
`~/Code/better-file-browser/docs/doc-views.md`

| | |
|---|---|
| Read what was given | `<page>/captures/index.json`: `takes` (id, n, file, kind, mime, seconds, line, prompt), `texts` by box id |
| The files | `<page>/captures/<id>/<n>.<ext>`, served at `/dp/<slug>/captures/<id>/<n>.<ext>` |
| Over http | `POST /api/dp-captures/<slug>` with `{"do": "list\|add\|drop\|text", "id", …}` runs bfb's `native/dp_captures.py`; same-origin pages only, 45 MB a file, never logged |
| Speak | `POST /api/dp-hear/<slug>` runs bfb's `native/hear.py`, which turns speech into words on this Mac. Same rules as above; it writes nothing in the page's folder |
| In the answer | filled boxes only, after the section lines. An empty box is nothing given, never agreement |
| Private | a person's voice. The folder ignores itself in git; never copy a take into a report or send it to an outside model without the owner's word |

Answer string shape (what the human pastes back; parse it leniently):

```
rework feedback:
D1a D2a D3c D4a
D2 note: a free-text aside on a decision (only when the human wrote one)
wm-01: agree: exception note…
sw-03: DISAGREE
lines: 5 takes, 1 file
talk: text
talk text: Tea at four.
notes:
end-of-form notes for Claude, when the human filled that field
```

## Notes (optional, off by default)

Notes stay out of the way unless wanted. By default no per-item note fields render
and the paste stays minimal. The one always-visible note surface is the
end-of-form **"Notes for Claude"** card, the escape hatch for anything the form
can't hold. It renders empty and adds nothing to the paste until filled. The
human can add a note to any item on demand (focus it and press `n`, or use the
header **notes** toggle to reveal a field on every item). A note reaches the paste
only when it is non-empty. To prompt reasoning on a decision or section, pre-seed
`"note": "…"` there. `"notes": false` hard-disables the surface. Notes count as
a flag (the human went out of their way), so they show in the progress badge and,
on an otherwise-agreed page, suppress the "all items: agree as drafted" line.

## Rules for the authoring agent

- **Every option and section carries your draft and a recommendation** (`rec: true`
  on exactly one option per decision). An empty form defeats the purpose.
- Untouched means agreed. State that contract in `intro`.
- Images are optional but load-bearing for design feedback. Screenshot first and
  reference by relative filename inside the slug folder.
- **Verify with `check <slug>`, not by eye.** One call lints the schema, confirms
  every referenced image exists, and checks the page renders (HTTP 200). It exits
  non-zero with fix-proposing lines until READY. Don't hand over an unchecked page.
- The template renders dark AND light (toggle built in) and is keyboard-first.
- The template and hub are generic. If they can't express something, extend the
  template (`scripts/kanban/decision.html`) or `scripts/kanban/hub.html` instead of
  making a one-off copy, so the capability compounds. The answer-string logic is
  mirrored in the page and the hub, so change both if you change the shape.
- Every page renders from that one template, so a template fix reaches every page
  ever made. There is no per-page `index.html` to refresh.
- The **favicon** is a self-contained inline-SVG data-URI (a checkmark) baked into the
  template and hub. It needs no external file and works offline.
