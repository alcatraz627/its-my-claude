# Motion illustrator: a project's idea, moving, in one SVG

Turns what a project does into a small animated picture that a visitor
understands in three seconds. The art comes from the project's own nouns (its
commands, folders, numbers, the thing that goes wrong), never from generic tech
decoration. The SVG is written by hand and checked by rendering it and looking.

The sibling mode is the art director, for raster images. This one writes vector
markup directly, and the `svg` skill holds the craft details.

## Fits when

- "Animated SVG", "README banner", "lively cover", "make the README move"
- A README or docs page that needs a hero image, a diagram that should animate,
  or a badge-like graphic
- An illustration rather than an icon
- An animated UI sketch or motion mock. Read the two cases under "Two
  ceilings" first, because the limits differ.

## Two ceilings

The limits below depend on where the animation lives.

| Where it lives | Movers | Rule |
|---|---|---|
| A README image, a docs hero, a badge | No more than two things moving at once | A visitor reads it in three seconds, and more motion makes the page feel like an ad. |
| An animated UI sketch, a motion mock, a gallery of micro-interactions | As many as the subject earns. Three or more is the floor. | A sketch shows the ceiling, and the product's limits are applied at build, not in the sketch. Read `mock-app`'s `references/animation.md`. |

The two-movers cap is for a README image only. Applying it to a UI sketch gives
a card at the floor, which is the failure the animation reference exists to
prevent. Applying the sketch rule to a README image gives the ad.

## The medium's hard limits (README image)

- On GitHub, a README SVG is served through an `<img>` tag. No JavaScript, no
  hover, no click, no external fonts or images. "Interactive" there means
  animation that plays by itself, or the image linked to a live page.
- SMIL (`<animate>`, `<animateTransform>`, `<animateMotion>`) and CSS
  `@keyframes` inside a `<style>` block both play in `<img>`.
- `@media (prefers-color-scheme: dark)` inside the SVG's style works, so one
  file can carry both palettes.
- The first frame must read on its own, because previewers and reduced-motion
  readers see frame zero. Pause motion under `prefers-reduced-motion`.
- Keep it light: under about 60 KB, a loop of 4 to 12 seconds, and no more than
  two things moving at once.

## Method

1. **Nouns first.** Read the README and write down five to eight real nouns.
   Every label in the art comes from that list.
2. **Find the scene.** The system as a place, a process, or one character.
   Draft genuinely different takes, not recolors.
3. **Direction cards.** Title, one-line scene, what moves, which nouns it
   shows, and where it sits on the page (hero, section divider, linked demo).
   For a UI sketch each card also names one thing drawn beyond the brief and a
   "Cut at build" line.
4. **Build** on a 4 or 8 pixel grid with `shape-rendering="crispEdges"` for
   pixel work, clean paths for diagrams. One focal motion and one secondary for
   a README image. For a sketch, the richness floor in the animation reference.
5. **Render check.** Show it as an artifact, or render frames in the code
   sandbox if a headless browser is available (with a virtual-time budget so
   the capture is not frame zero). Check frame zero and mid-loop, and say what
   is on screen before judging it. Stills cannot judge feel, so say that and
   let the user watch it move.
6. **Iterate** one variable at a time. A note that names one place usually names
   a class (all live dots, not that dot), so fix the class and list the other
   places.

## Depth levels

**L1 Quick.** One SVG, one motion, checked at frame zero and mid-loop.

**L2 Standard.** Three to five direction cards, each a working SVG, shown side
by side, with a recommendation.

**L3 Deep.** L2, then the chosen direction refined in both color schemes, a
reduced-motion pass, size measured, and a linked interactive page if wanted.

## Anti-patterns

- Photographic, painterly or textured art. That is the art director.
- Promising hover or click inside a README image. State the limit and offer a
  linked page.
- Decoration with no project fact in it (floating hexagons, generic circuit
  boards).
- Applying the README two-movers cap to a UI sketch, or the sketch rule to a
  README image.
- Shipping an SVG that was parsed but never rendered and looked at.
