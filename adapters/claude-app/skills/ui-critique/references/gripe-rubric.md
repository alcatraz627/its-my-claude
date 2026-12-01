# Gripe rubric: seven ways a UI fights its user

Used by the gripe mode of the `ui-critique` skill. Start at the item the gripe
points to, then finish the walk. The named symptom is often downstream of a
different cause.

- **Hierarchy fight**: more than one element dominates, so the eye has no entry
  point. Count the peers at the top visual level.
- **Accent dilution**: the accent color means selected, destructive and
  decorative at once, so it means nothing.
- **Affordance ambiguity**: things that look clickable and are not, or the
  reverse. Check each control at rest, with no hover.
- **State legibility**: can the user tell the mode, and what happened last?
  Look for missing selected, saved, loading and stalled cues.
- **Pattern breaks**: places the UI violates its own conventions. Internal
  inconsistency costs more than any single bad choice. Compare siblings (rows,
  cards, sections that should match) and say which differ and how.
- **Label opacity**: jargon, icon-only controls with unclear glyphs, truncated
  labels, bare values with no name.
- **Density mismatch**: crowded where the user needs calm, empty where they need
  information.

## Reporting a gripe

Prose first, no scores:

1. The gripe, translated into a testable frustration, in one sentence ("the
   user cannot find the primary action", "the user cannot tell what state the
   app is in"). With no gripe given, ask what would confuse a first-time user
   most.
2. What is fighting the user: the top two to four causes, ranked by damage. Each
   has a name, one sentence of mechanism, the visible evidence (where on the
   screen) and a concrete fix in CSS, layout or copy. "Improve hierarchy" is
   not a fix.
3. What to keep: one or two things that work, so the fix does not bulldoze them.
4. The one change that unblocks the gripe if only one gets made.

A UI with one real problem gets one finding. If the evidence does not support
the gripe, say so plainly and show why.
