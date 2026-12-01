# Field notes from real decks

Lessons from four decks built with this method. Read this before the outline or
when a check keeps failing.

## Where the picture goes

The skeleton puts the diagram at slide 4 as a default slot. Three of the four
decks moved it later (to sixth, to third, and to after two problem slides). The
reason each time: the argument had to be made before the picture, and the
picture slide is where the "so what" starts. Drop the second-problem slide
unless there really are two problems. One deck kept the honest-numbers slide
small: the mock slide carried the one number, and the notes carried what was not
built.

## Curing the prose gate

The gate went from 43 findings to 6 to 0, from 14 to 0, and from 3 to 0. The
cure each time was moving detail into the notes, not rewording:

- Bullets over 140 characters became a table, or one sentence with the detail in
  the notes.
- A slide over 90 words lost its secondary points to the notes.
- A numbers slide with no source word got the source phrase in its notes.
- A rule-of-three list was cut to the claim, and the names moved to the notes.

After the split, re-check the overflow. One deck's extra bullet pushed the next
slide over budget.

## Screenshots on slides

- A full window screenshot reads as noise. Crop each one to the card or modal
  the slide is about.
- Two side-by-side images at full size overflow sideways and cannot be read. Use
  one full-width image with `object-fit: cover` and a maximum height.
- A measured overflow of zero does not mean the image reads. Look at the
  screenshots.

## Tone

Titles that assert honesty and notes braced for "why did this take a week" read
as defensive, and the author usually cannot see it. Say the plain fact and move
on. Naming the record of truth on slide 1 (a commit log, a spec, an audit) turns
several unsourced rows into sourced ones.

## Tracing claims

In every deck the reader of the claims found contradictions in the author's own
summarising words, never in a quoted number. Examples: a headline describing the
design instead of what shipped, a "before" claim the old code disproved, a
heading that said four steps done where the table said three, "on the right" for
an image stacked above, "four paying customers" where the source said three plus
one on speculation, "every row" where only some rows were driven. So check
headlines, before and after claims, spatial claims, counts and present-tense
status first. A claim ledger is a pointer, not a proof: re-run the commands it
cites. A deck that cites an audit inherits the audit's anchors, so spot-check
them.

## The shell

The shell is the approved look. Do not restyle it without a side-by-side and the
user's word.
