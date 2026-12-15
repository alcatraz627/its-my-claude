---
brief: How to ideate a whole UI surface whose look is still open (a greenfield page, a full redo, a round that came back "tidy but flat"). One shared brief, one metaphor per variant, parallel seats that read their own frames, a pick on one decision page, then the road from the picked mock to production. Skip it for one element's taste call (/mock-app variants) or a settled change (/build-ui).
triggers:
  - topic:ui-design
  - topic:ui-ideation
  - topic:greenfield-ui
  - topic:redesign
  - topic:themes
  - skill:ui
  - skill:mock-app
  - skill:ui-direction
  - skill:build-ui
  - phrase:"variants"
  - phrase:"explore directions"
  - phrase:"full redo"
  - phrase:"what should this look like"
related:
  - conventions/ui-brief.md
  - conventions/ui-exemplars.md
  - conventions/visual-design.md
  - conventions/pages.md
  - conventions/animation-guide.md
  - features/mac-apps/design.md
  - rules/ui-visual-verification.md
tier: 2
category: conventions
updated: 2026-12-11
stale_after_days: 180
---

# Greenfield UI ideation: one metaphor per variant

When nobody can say yet what a surface should look like, give each variant a named metaphor. The metaphor decides every element on the page. A shared brief keeps the variants comparable, parallel seats build them, and the owner picks by looking at frames. This is how the tech.versable.ai home got from two flat rounds to five directions the owner kept as themes.

The owner, 2026-12-11: "How did you generate these, this is amazing greenfield UI ideation (I've seem ui ideation fail at the end stages or even for a full redo for say winhhere and frontdesk)".

## When to use it

Use it for a whole surface whose look is open. That means a new page or app window, a full redesign, or a surface the owner called "lacking" last round. It costs one seat per variant, so it is wrong for small work.

| The ask | Use |
|---|---|
| One element or one style question ("which badge treatment") | `/mock-app variants`, varying named channels |
| A whole surface, look unknown | This method, run through `/mock-app variants` with a metaphor per variant |
| The owner can name what should change | `/build-ui`, no variant round |
| A direction needs evidence and a memo, not frames | `/ui-direction` |

## Why "make it better" fails

The likely reason earlier redesigns stalled (Winhere, frontdesk) is that their briefs said "make it better", with no metaphor and nothing to check against. A seat given that brief tidies what exists, so every variant comes back neat and flat, and they differ only in colour. The owner cannot pick between them, and the late rounds turn into a redo.

A metaphor fixes the first problem: a seat told "this page is a metro map" has to decide what a section, a chip and a divider are on a metro map, so each variant becomes its own product. A numbered requirements list fixes the second: every variant meets the same floor, so the owner compares looks, not completeness.

## The shape

```
 shared BRIEF.md ──┬─▶ seat: metaphor A ─┐  each seat shoots and reads
 (owner's words,   ├─▶ seat: metaphor B ─┤  its own frames, two rounds
  requirements,    ├─▶ seat: metaphor C ─┤
  borrow ranges)   └─▶ ...              ─┘
                                         ▼
                     main session reads every frame, sends weak ones back
                                         ▼
                     one decision page, a frame per variant ──▶ owner picks
                                         ▼
 spec ─▶ adversarial review ─▶ build split by file ─▶ render matrix
   (every finding dispositioned)   (one owner per file)
                                         ▼
          vision review vs the mock ─▶ fix seats ─▶ main reads after-frames
```

## 1. Write one shared brief

Every seat reads the same `BRIEF.md`. It holds four things.

1. **The owner's words, verbatim**, and one sentence on what the complaint means ("lacking means tidy but flat: no personality, no motion, plain chips").
2. **The starting point, with the data frozen.** Point at the previous mock or the live page and tell the seats to reuse its data. They then spend everything on design, and the variants show the same content.
3. **What to borrow, by line range.** Name the parts of the live surface worth keeping, such as a signature flourish, status dots or a comic section. Give file and line ranges, so seats copy the real thing rather than a memory of it.
4. **Numbered hard requirements every variant meets.** These are the constraints that survive any metaphor:
   - the layout's core shape
   - required behaviours (collapse, anchors, scroll-spy, a command bar)
   - both themes designed, not inverted
   - a phone width and reduced motion
   - one self-contained file, and the copy rules

   This list makes the variants comparable, and a reviewer checks each one against it.

End the brief with the deliverables: file names, the exact frame commands and sizes, and a note per variant. The note is five to eight sentences on the core idea, what is daring about it, and what it gives up. A variant that claims no cost has not been thought through.

## 2. Give each variant one metaphor

Pick metaphors that sit far apart, so the variants are different products and not re-skins. The metaphor decides every element: background, rail, section heads, chips, hovers, dividers, the empty and loading states, and the one playful piece.

The tech home round, as a worked example:

| Metaphor | Background | Rail | Section head | Status chip |
|---|---|---|---|---|
| Mission control at night | Aurora sky, a jagged ridge | A constellation of pins and orbit stops | A dot in a ring with a circling satellite | Glowing capsule, halo per state |
| Drafting table | Blueprint grid, sheets with torn tops | The drawing's title block | A crosshair registration mark with a leader line | A stamped luggage tag with an LED |
| Metro map | Drifting contour lines | Favourite-station tickets and a line index | A numbered route roundel | A platform sign with a departure readout |
| Glass bento | A rotating mesh gradient under shards | A floating glass dock | A progress ring that fills while reading | A breathing dot on a frosted tile |
| Print zine | A halftone screen on a duotone wash | A contents page with page numbers | A huge serif numeral in a misregistered ink | A tilted risograph sticker |

Each metaphor also designs its light theme as its own scene (night and dawn, navy linework and vellum with graphite), never an inversion of dark.

## 3. Run one seat per variant, in parallel

Each variant gets its own seat, Opus for taste work. The seat gets the shared brief, its metaphor and its own output files, so no two seats edit the same file. It builds, shoots its frames in dark, light and phone, and reads every frame back. Then it fixes what looks wrong and shoots again, at least two rounds before it returns. A seat that returns without reading its frames has not finished.

The dispatch carries the five clauses of `rules/subagent-dispatch-prompt.md`. Five Opus seats is a real spend, so price the round before sending it (`rules/contain-subagent-token-sprawl.md`).

## 4. Read every frame, then let the owner pick by looking

The main session reads every frame of every variant before the owner sees any. It describes each frame first (`rules/ui-visual-verification.md`) and sends the weak ones back with what is wrong. Then one decision page with a frame per variant, built with the `/mock-app variants` gallery: one `rec`, the "none of these" option, and a notes field. The owner may pick one, compose parts across variants, or keep several (the tech home kept all five as switchable themes).

## 5. From the picked mock to production

The mock proves a look. These steps carry it into the product without losing it or what the old surface did.

1. **A spec with a parity ledger.** Every surface the current page shows, and where it lives after the change. Nothing is dropped silently (`rules/no-silent-ui-surface-deletion.md`).
2. **An adversarial review of the spec** by a seat that did not write it (`/adversarial-review`, with Codex as the prosecutor). Every finding gets a row in a Review dispositions table in the spec: accepted and where it was fixed, or rejected and why.
3. **A build split by file ownership.** A contract file the parts build against, one seat for the shared engine, and one seat per variant, each owning a named set of files and told which it must not touch. The bar for each seat is fidelity to its mock's look and flair, on the real data.
4. **A render matrix.** Shoot every variant in every mode, palette and text size, at desktop, phone and the narrowest width. Add a tall frame that reaches the bottom of the page. Each seat reports four things: the frames it read, how it differs from the mock and why, what the shared parts lack, and what it could not check.
5. **One vision review round.** A vision model (Gemini) compares each built variant against its mock on the real page and returns numbered findings, each with a fix. This catches what the seats normalised, such as a summary strip reading "0 UP" above rows of live UP chips.
6. **Fix seats, one per variant.** Each gets its findings, the frames, and a list of what shared code already fixed so it does not redo it. It returns one row per finding: fixed, skipped with the reason, or needs a shared change.
7. **The main session reads the after-frames** before anything is called done.

## Before calling a round done

- Every variant meets every numbered requirement, checked against the brief, not remembered.
- Every frame was read by the seat that made it and again by the main session, with the paths listed.
- Each variant's note says what it gives up.
- The owner picked on one decision page, and the ruling is written into the brief's folder.
- For production: the spec's dispositions table has a row for every review finding, and the after-frames of the fix round were read.

## Type-specific notes

- HTML pages: frame commands, the phone-width wrapper and the screenshot traps are in `conventions/pages.md`, "Variant rounds".
- macOS apps: where the metaphor can live inside the platform's own chrome, and how to frame variants cheaply, is in `features/mac-apps/design.md`, "When the look is unsettled: variant rounds".
