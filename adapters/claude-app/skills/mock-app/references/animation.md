# Animation: sketches that reach for the ceiling

Read this before drawing any animated sketch, motion mock or micro-interaction,
and before proposing one in words. It applies to animated artifacts, animated
SVG sketches and galleries of motion ideas. A README image has a tighter cap,
covered in the `persona` skill's motion illustrator reference.

## The rule everything else follows

**A sketch shows the ceiling. Product limits are applied at build, never in the
sketch.**

The failure this prevents: a first gallery obeyed the shipped app's limits (few
movers, no loops, restraint) while sketching, and every card came out at the
floor. The user's complaint was that it never reached toward a ceiling and never
surprised them with fitting animations, visuals and icons in places they had not
asked for.

So a sketch round has two passes, in this order:

1. **Ceiling pass.** Draw the richest version that still fits the subject. Add
   things the brief did not name.
2. **Cut at build.** On the card, write which product limits will apply when it
   ships (reduced motion, no always-on loop, battery, the product's motion
   rules) and what gets cut. The sketch itself stays full.

For sketches and galleries this guide overrides the restraint lines found
elsewhere ("use motion sparingly", "remove one accessory", a two-movers cap).
Those still hold for shipped pages.

## Before drawing: intake

Write these down. A blank is a reason to read the product, not to invent.

- The subject's real nouns and the **strings the product prints**: model ids,
  commands, file names, device names. Read them from the source or ask.
- The **icon set** the product uses. Name it. Every mark in the sketch comes
  from it.
- The subject's **states** (idle, working, done, failed, away) and its
  **variants** (kinds of thing sent, tools run, events shown).
- The **data kind** of every value shown (see the table below).
- The user's past rulings on this surface: earlier variant rounds, a decisions
  list beside an older mock.

## The richness floor

| Check | Floor |
|---|---|
| Moving or changing elements in one sketch | 3 or more |
| A path something travels | Markers along it that react as it passes, and something at each end |
| A list | 3 or more entries |
| A set of kinds | Every kind the product has, or 4 |
| A process with variants (a pull, a send, a load) | Cycles through 3 or more, and the card says how many the product gets |
| Rows that belong together | Drawn as a container, with two containers when the product has groups |
| States | The sketch visits at least working, done and one off state |

When the user asks for "an animation", offer a family. One pull-to-refresh
became ten that play at random.

## Sample content is varied and real

- In a run of like items, no two neighbours share colour, text and size.
- Colours are the product's tokens: a set of identity hues at one lightness for
  telling things apart, and the severity colours only for state.
- No hard-coded black, white or near-black. A theme wipe takes the destination
  theme's real background and draws that theme's content in it.
- No letter, initial, grey block or empty rounded square where an icon belongs.
- Labels are what the product prints. Model ids stay ids (`gpt-6.2-sol`), not
  display names.
- Cut any word an icon or motion already says. A moon on a sleeping device needs
  no "asleep".
- A named subject takes a named theme. A terminal gets a real terminal palette
  with six or more hues, a title bar and a prompt.

## Form follows the data kind

| Data kind | Form |
|---|---|
| Count-down | Digits that tick each second, a ring that steps with them, a ball at the ring's head, a finish that changes colour |
| Several timed things | One colour block each, draining as it runs, with its name and time |
| Share of a limit | A small graph over time with the number and its change |
| Time-of-day grid | Named and dated columns, weekend drawn differently, mixed event lengths, a line for now |
| Status of a far device | An icon, a short sentence with only the state word coloured, when it was last checked, a motion that stops when the status does |
| A chain of steps | An icon and a colour per step, a running state, a done state, how long each took |
| Something sent | The thing itself travelling from where it was made to where it lands, with its kind |
| A search for something absent | A scope with ticks, rings and a trailing beam, finds that ping in their own colour, placeholders that fill in |

Two readings of different kinds never share one form.

## Motion craft

- Every mover has a curve and a duration chosen for what it signals. Write them
  in a comment beside it.
- No `linear` on anything with intent or weight. Linear is for a satellite on an
  orbit and a beat crossing a line.
- A sweep has a fading trail (a conic gradient, not a wedge) and eases in and out
  of each turn.
- Arrivals settle or overshoot a little: `cubic-bezier(.3, 1.4, .5, 1)` for a
  knob, a ball, a badge.
- A reveal is quick first and then settles: `cubic-bezier(.22, .68, .18, 1)`,
  with a feathered leading edge.
- Something live pings: a ring that grows and fades. A plain dot reads as a
  label.
- Anything that travels leaves a mark: a path that draws behind it, waypoints
  that light.
- A count that is real ticks in real seconds. Drive it from script, not from one
  long keyframe.

Tempo, as starting points (a 3.4 s beat and about 100 ms per typed character
were both called too slow):

| Thing | Tempo |
|---|---|
| Heartbeat or pulse line | one beat about every 1.1 s |
| Ping ring | every 1.4 to 1.8 s |
| Typing | 20 to 55 ms a character, with jitter |
| Icon answering a tap | 300 to 450 ms, once |
| Per-second ring step | 280 ms with a little overshoot, once a second |
| Theme or page reveal | 450 to 600 ms out |

## Recipes that were built and looked at

- **Typing with a caret.** Type from script by slicing the string. The caret is
  an inline element right after the text: 1.5 px wide, 1.05 em tall,
  `vertical-align: -.16em`. Never reveal proportional text with `width: Nch`
  and `steps(N)`, because the caret drifts off the last letter and words get
  cut.
- **Waypoints that light as something passes.** Sample the path by distance in a
  script, invert the easing to get the time each point is reached, and write one
  keyframe set per waypoint. A CSS keyframe selector cannot be a variable.
- **Ring that counts seconds.** Set `stroke-dashoffset` from script once a
  second with a transition. The ball is a circle rotated about the centre by the
  same fraction.
- **Soft reveal from a point.** Animate a registered `@property --r` length
  inside a `radial-gradient` mask, with about 26 px between the opaque and clear
  stops.
- **Radar.** Rings plus one dashed ring, ticks every 30 degrees, faint
  crosshairs, a conic-gradient beam with a bright leading line, and blips with
  their own ping and delay.
- **Icon inside a tile.** Put the SVG in the tile's own box. An overlay SVG
  scaled to the stage lands on the label.
- **A transform on an SVG group.** A CSS animation replaces the `transform`
  attribute, so wrap it: the outer group positions and the inner group animates.
- **Inline custom properties.** An inline `--x` beats a state class, so a state
  that changes the colour must own the variable in CSS.

## Before showing: the 12 checks

1. Count the movers in each sketch. Fewer than 3 is a draft.
2. In every run of like items, neighbours differ in colour, text and size.
   Groups are containers.
3. No letter or grey block stands in for an icon. The icon set is named.
4. Every label is a string the product prints. Words an icon already says are
   cut.
5. Each value's data kind is named, and it uses that kind's form.
6. Every mover has a named curve. Nothing with intent is linear. Sweeps trail,
   arrivals settle, live dots ping.
7. Each duration is checked against the tempo table.
8. The sketch visits 3 or more states and shows every variant the product has.
9. Typing: the caret sits on the last glyph at the start, middle and end.
10. Colours are tokens or a named theme. No hard-coded black or white.
11. A thing that acts looks like a control: fill or border, icon, pressed state.
12. Each card names one thing drawn beyond the brief, and has a "Cut at build"
    line.

Then look. Screenshot the whole gallery in dark and light at three moments of
its loops, read each frame card by card, and say what is on screen before
judging it. Catch page errors in the same run. In chat the user can screenshot
the artifact. Stills cannot judge feel, so say so and let the user watch it
move.

## When a note comes back

One note names a class. "Make the dots ping" on one card means every live dot in
the product. Fix the class, list the other places, and add the note to the
worked failures below.

## Worked failures: the first draft of a delight gallery

| Class | What the first draft did |
|---|---|
| Too little in the scene | One dot on an arc, one blip, one sent row, three events, one command |
| Sameness and default colour | Three identical rows, every step green, one blue event, a black disc |
| Stand-in marks and labels | Letters for makers, blank tiles, display names, "asleep" beside a moon |
| Motion with no character | A linear sweep, a beat every 3.4 s, slow typing, static live dots |
| Form does not fit the data | A ring over a frozen "0:00", two readings in one rolling-digit form, a week with no labels |
| Geometry never measured | A caret off the end of cut text, a field that was not a control, rows with no container |
| Aimed at the floor | Shipping limits applied to the sketch, and no card went past its brief |

Not yet confirmed: this checklist was written from one round of notes, so it
covers them by construction. Its real test is a first draft of different
sketches and the user's reaction to it.
