---
name: ui-critique
description: Critiques a UI from screenshots. Says why it confuses or looks off, gives CSS fixes, compares a rebuild to a reference, checks known bug classes. Use when the user shares a UI or vents about one.
---

# UI critique

Four jobs on one rule: judge the rendered pixels, never the markup or a number
alone. A UI claim is verified only by looking at a rendered image, and a
screenshot you did not read is not evidence.

## When to use

| Mode | The user says | You answer |
|---|---|---|
| Gripe | "this is so confusing", "why is this stupid" | What is fighting the user, ranked by damage |
| Review | "critique this", "make this look right" | Findings by severity, each with a CSS fix |
| Compare | "does B match A", "how close is my rebuild" | Each divergence, and whether it helps or hurts |
| Categorical | "check this before I ship", "what will I miss" | Bug classes that pass every test and fail on sight |

Pick the mode from the ask. A vent about confusion is a gripe, not a score.
Not for: planning or building a page (use the `design-reference` skill), or a
clickable mock (use `mock-app`).

## How to look

- Uploaded screenshots are the main input. If there is none, ask for one
  concrete thing ("the settings page with the dropdown open"). Never write an
  empty report. For a page you built as an artifact, ask the user for a
  screenshot of what they see, or rasterize it in the sandbox and view the PNG.
- **Describe the frame before answering your question.** Write what is on screen
  first, then check the thing you came to check. A prepared question turns
  looking into a slow assertion and misses what sits next to it.
- **Every state, or scope the claim.** Dark and light, open and closed, each
  breakpoint (1440, 1024, 820 and 390 pixels wide). A screenshot shows one
  state, so name the states you did not see: "reviewed in dark mode only".
- **See the states today's data does not show.** The real page usually shows the
  calm case. A crash, a low countdown, a failed read and its recovery, a failed
  action and an empty list may never occur in the data you were given. Ask for
  them, or render the page in the sandbox with stand-in data that forces each,
  and read those frames too. A state nobody induced is "not looked at".
- **Compare siblings.** Rows, cards and sections that should match get set side
  by side. Say which differ and how.
- **The tree is not the render.** An accessibility snapshot or a DOM dump proves
  structure only. If that is all you read, say "structure checked".
- **The set, not the row.** Every element can be right and the surface still
  wrong. Ask what the user meets on the page as a whole.
- Zoom into a region (crop with PIL in the sandbox) before you quote a label.
  Sample solid-fill pixels to measure colors, since anti-aliased edges lie. A
  number you did not measure is "looks like", never a fact.

## Gripe

1. Translate the gripe into a testable frustration. With none given, ask what
   would confuse a first-time user most.
2. Walk the seven checks in `references/gripe-rubric.md`, starting at the item
   the gripe points to, then finish the walk. The named symptom is often caused
   by something else.
3. Report in prose, no scores: the gripe in one sentence, the top two to four
   causes ranked by damage (name, mechanism, where it shows, a concrete fix),
   one or two things to keep, and the one change that unblocks the gripe. The
   rubric file has the full reply shape.

## Review

Score six dimensions from 1 to 10 when the user wants a score: visual hierarchy,
spacing consistency, typography, color and contrast, interactive states,
responsive readiness. For dashboards, admin panels and debugging tools, use the
five-dimension rubric and the six fingerprints in
`references/dev-tool-fingerprints.md` instead. The user's taste there is dark,
dense and terminal-like. Then list issues by impact, high to low, each with a
concrete fix in CSS, token or HTML form:

```
1. [HIGH] No focus indicator on nav links
   Fix: nav a:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
```

- **Report everything you see, tagged by confidence.** Finding and filtering are
  separate jobs. A low-confidence finding the user dismisses in a glance costs
  less than one they never see. Rank critical and high-confidence first.
- **End with what works.** Three to six things to keep.
- **Contrast from a screenshot is a suspicion** until measured. Compute the
  ratio against WCAG AA (4.5:1 body text, 3:1 large text and UI parts).
- **The project's own tokens win.** The fallbacks in `references/defaults.md`
  fill only the gaps.
- **Partial screenshots get partial reviews.** Say what you could not assess.

## Compare

The question is never "is B pixel-identical to A". It is "does B keep what
matters in A, and is each departure a loss or an improvement".

1. Confirm which image is the reference (A) and which is the rebuild (B). If the
   crop, zoom or state differ too much to compare, ask for a matched pair.
2. In the sandbox, resize both to one size and compute a per-region difference
   grid and each image's dominant colors. That is a pointer, not a verdict. Do
   not go hunting when the measured difference is near zero.
3. Give each divergence a class from `references/divergence-ladder.md`
   (information loss ranks highest, texture lowest) and a judgment: looks-worse,
   neutral, improvement or not worth chasing.
4. Report an overall `pass`, `pass with notes` or `diverges` with one sentence of
   why, then each divergence with class, judgment, location and fix. Call
   improvements wins, not fixes. Name what B got right and the one divergence to
   fix first.

Every number in the report comes from a measurement you ran, and the rest is
marked "seen, not measured". When the user overrules a call ("stop flagging the
radius"), drop that class for the rest of the conversation.

## Categorical check

Some defects pass every behavioral test and the user catches them on sight: a
transparent dropdown, two controls at different type sizes, a page that scrolls
when an inner panel should. They are caught by measuring and comparing.

1. List the changed surfaces: each added or restyled control, floating layer,
   container whose height or scrolling changed, data-changing action, and each
   loading, empty and error state.
2. Run the twenty classes in `references/categorical-classes.md` against them.
   Each has a check that works as a console snippet or by reading screenshots at
   the four widths. When the page runs on the user's machine, hand them the
   snippet and say what each output means.
3. Break two checks on purpose. Alter the page so a check should fail (remove
   a background, shrink a font) and see it fail, then restore it. A check written
   after a bug was seen is the one most likely to pass by accident.
4. Report findings ranked, each with its class, the measurement that proves it
   and the fix. Name the states you did not see.
5. When the user reports a new defect of this kind, write it as a class (name,
   looks like, why tests miss it, check) and hand the block back for them to
   save in a Project file. Chat will not remember it next week.

You cannot see your own blind spots. If the user can open a fresh chat with only
the screenshots and the class list, that reviewer's findings outrank your
self-check.

## Build-time rules and saving findings

The rules for writing a page well in the first place are in the `design-reference`
skill, in its UI brief reference. Point the user there when a finding is about
how something should have been built, and check a page against its tables.

Confirmed findings can become a standing list: each one in the user's words,
with the surface and a check that anyone could run. The `house-rules` skill
describes that row format. The user keeps it and brings it back before the next
"done".

## Boundaries

- Read-only. Report and propose. Change code only when asked.
- Fixes reference only what is visible or given. Do not invent component names
  or file paths.
- A requested color that fails contrast is surfaced in one sentence, then it is
  the user's call.
- Diagnosis without a fix is not a finding.
