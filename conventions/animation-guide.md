---
brief: A method for any animation job in any medium (web, native, SVG, terminal, GIF, deck). The agent derives its own homework through six lenses and its own checks from the complaints a viewer could make. Covers choosing a form, craft numbers with their sources, the ceiling pass for sketches, content variants over one choreography, off-states, and a bank of rookie mistakes as questions.
triggers:
  - topic:animation
  - topic:motion
  - topic:micro-interaction
  - topic:sketch-gallery
  - topic:loading-state
  - phrase:"animated sketch"
  - phrase:"delight round"
  - skill:mock-app
  - skill:svg
  - skill:ui
  - skill:build-ui
related:
  - conventions/ui-brief.md
  - conventions/ui-exemplars.md
  - conventions/visual-design.md
  - conventions/mobile-ux-pattern-palette.md
  - personas/motion-illustrator.md
tier: 2
category: conventions
updated: 2026-12-01
stale_after_days: 365
---

# Animation guide

For anything that moves, in any medium. It gives you a way to work out your own homework and your own checks for the job in front of you. It is not a form, and a section with nothing to say for your job gets one line saying why.

## 1. Stances

1. **A sketch shows the ceiling; the build applies the limits.** In a sketch or gallery, draw the best version first and write what the build will cut. Never cut first. For a shipped surface the product's motion contract governs.
2. **Motion carries information.** Each mover says something: arrived, working, alive, finished, gone. A mover that says nothing is decoration, which is welcome in a sketch and suspect in a product.
3. **The product is the source of truth.** Its strings, icons, states, colours and the real shape of its data are read from source, not remembered.
4. **How often it is seen sets how big it is.** Seen once a day, it can be a moment. Seen on every tap, it is short and quiet.
5. **Every state is drawn, including off.** The dead, empty, failed, finished and motion-off states each look like themselves.
6. **One note names a class.** A correction on one element applies to every element of that kind.

## 2. Pre-homework: derive it

You write the questions, then answer them from sources. Generate questions by walking the animation's life:

- **Before it plays:** what triggers it, what is already on screen, what is the first frame.
- **While it plays:** what moves, what stays still, what the viewer is meant to see.
- **After it plays:** what remains, what removes each piece, what the next state looks like.
- **Elsewhere:** where else this kind of thing appears in the product.
- **For whom:** the viewer on first sight and on the fiftieth, the owner reviewing, the device, the next agent.

Then look through six lenses and add your own questions under each.

| Lens | The question it opens |
|---|---|
| Message | What one thing does this tell? Write "this shows X so that Y". If it takes two sentences, it is two animations |
| Subject's truth | What are the real nouns, strings, icons, states and variants? What does the data look like in life: does it repeat, cluster, run long, sit empty? |
| Medium's physics | What can this renderer do? Can it advance on a timer? What is cheap to animate, what are its size limits, how is motion turned off, how is it captured for review? |
| Time shape | How often is it seen? Loop or once? Enter, exit or in place? Can it be interrupted? What is the settled end state? |
| History | What has this owner or this surface already ruled? Which mistakes in section 9 are of this kind? |
| Variation | Which parts are choreography and which are content? Is this one animation with a deck, or a family of animations? |

**Stop rule.** Homework is done when every answer names its source: a file and line, a URL, or the owner's words. "Default" and "probably" are tasks to go and read.

Two short examples, to show the method is not about one medium:

- **A progress line in a terminal tool.** Message: the step is alive and how far along. Medium: redraw by carriage return; nothing advances between events unless something writes on a timer (a statusline spinner here once advanced per hook event, not per second); a log file or CI gets no redraw at all. Time shape: under a second needs nothing, a few seconds a spinner, over ten a bar with an estimate. End state: the line is replaced by a result, nothing left behind. History: this owner prefers a drawn spinner to typed dots.
- **A "timer finished" moment in a native Android app.** Message: this timer is done, noticed without reading the number. Medium: the system animator scale is read first, so what does done look like at scale zero; animate drawing properties, not layout. Time shape: once per timer, but it can fire while another screen is open. History: an animation once ran on the emulator and stayed still on the owner's phone, so where must this be seen?

## 3. Choose the form

**By what the data is.** Name the data kind before drawing. A few pairings as illustration, not a catalogue:

| Kind | A form that shows it working |
|---|---|
| Count-down | Digits that tick each second, a ring that steps with them, a marker at the ring's head, a finish that pays off |
| Share of a limit, over time | A graph that takes new samples, with the number and its change |
| Status of something far away | An icon, a sentence with only the state word coloured, when it was last checked, a motion that stops when the status does |
| A chain of steps | An icon and colour per step; a running state that fills gradually, a done state, how long each took |
| Something sent | The thing itself travelling from its source to its target, both ends reacting |

Two readings of different kinds never share one form.

**By direction.** Entering decelerates, leaving accelerates, a change in place eases both ways. Constant-rate things (a spinner, an orbit, an indeterminate bar, a beat crossing a line) are linear by nature. Travel and arrival are not.

**By the wait, for loading.** Under about a second: nothing. A few seconds on one module: a spinner. A whole screen loading its own layout: a skeleton of that screen, drawn only over what is not yet known. Over about ten seconds: progress with an estimate. Never one page's skeleton on another page, and never bars over content that is already known.

**By payoff.** A finish is a moment: the ring that closes turns over, blooms or changes colour. A thing that only stops reads as stalled.

## 4. Craft numbers, with their weight

| Number | Value | Support |
|---|---|---|
| Simple feedback (a toggle, a press) | about 100 ms | NN/g; Material and Carbon define tokens near it |
| Mid-size change (panel, modal, card) | 200 to 300 ms | Agreed: NN/g, Material, Carbon |
| Feels slow | 500 ms and over for a routine change | NN/g. Design systems allow up to 1 s for expressive moments, so long is a choice you defend |
| Entering against leaving | entering a little longer | NN/g, Material |
| Frame budget | 16 ms at 60 Hz, 8 ms at 120 Hz | Agreed: web.dev, Android |
| Cheap to animate | transform, opacity, alpha, rotation; not layout | Agreed: web.dev, Android |
| Flash limit | no more than three flashes in any second | WCAG 2.3.1 |
| Autoplay | over five seconds beside other content needs a way to stop | WCAG 2.2.2 |

Starting points with no outside source, from this owner calling 3.4 s a beat and about 100 ms a character too slow: a pulse about every 1.1 s, a ping ring every 1.4 to 1.8 s, typing 20 to 55 ms a character with jitter. Overshoot curves such as `cubic-bezier(.3, 1.4, .5, 1)` are an author's pick. Treat all of these as a first guess the owner tunes by watching.

## 5. Ceiling and cut (sketch rounds)

1. Ask what the best version would be with no product limits, and draw that.
2. Ask what a keen designer would add that the brief did not name, and draw at least one: a state, an icon, a second motion, a related moment.
3. Ask whether the scene shows what the real product has there: how many things, how many kinds, what groups. One of something where the product has many is a draft.
4. When asked for "an animation", consider a family. One pull-to-refresh became ten that play at random.
5. On the card, write a **Cut at build** line: the limits that will apply (motion off, no always-on loop, battery, the product's motion contract) and what is lost.

This applies to sketches only. A restraint rule elsewhere (the `frontend-design` plugin, the README cap in `personas/motion-illustrator.md`) still governs shipped pages and README art.

## 6. Content variants: one choreography, a deck of content

When the same animation plays again, it can show different content without becoming a different animation.

- **Fixed: the choreography.** Which elements exist, where, in what order, with what durations and curves, along what paths.
- **Variable: content in named slots.** Text, colour, value, series, icon. Each slot has a bound: the longest text that fits at the real font and width, one colour tier, a real range, a fixed series length.
- **The deck is rows, not columns.** Each row is one coherent record, so a pick never pairs a title with the wrong icon. Every string is something the product could print. A few in-voice oddities are welcome.
- **Deal it like a shuffled bag.** Every row comes up before any repeats, and a new bag never opens with the row just shown.
- **Seed it.** One generator made once, seeded from the address or the command line, so a frame can be rebuilt. Offer a way to hold one variant.
- **Check every row, not the first.** Run each row through its slots and report the worst for overflow and contrast. Then compare the list of movers under two seeds: it must be identical. If a variant needs different movers, it is a new animation and belongs to a family.

Where it does not apply: live truth (a real status, a real count), state colour, a brand mark, a micro-interaction seen many times a day, a regression screenshot, and a baked medium (a GIF, a video, a scriptless SVG), where variants mean rendering several files.

Prior art for the parts, none for the whole: parametrized rendering (Remotion), theming slots (Lottie), data binding (Rive), shuffle bags from games. No study was found on whether it helps viewers; it rests on this owner's request.

## 7. Off-states and safety

Decide, per mover, what happens when motion should not play, and say which: **replace** (a crossfade for a large move), **freeze** (a static frame), or **remove**.

- The first frame reads on its own. Previewers and motion-off viewers see only it.
- Content that starts hidden and animates in must be visible when the trigger never fires.
- Know the medium's off switches: reduced motion, a system animator scale of zero, a non-terminal output, a no-colour setting.
- Large zooms, spins and parallax are the triggers for motion sickness. Fades and small scale changes are generally safe.
- Meaning survives without the motion: a state is never shown by movement alone.
- Nothing blocks the next action. If it can be interrupted, say how.
- A held keyframe stays held to the end of the loop, or things reappear late.
- One element has one animation owner. Two systems on one element animate it twice.

## 8. Post-checks: derive them

A check exists because someone could complain.

1. **Name who could complain.** The owner watching it move, the owner reading a still, the viewer on the fiftieth viewing, a person with motion turned down, the weakest device, the capture path (encoder, image proxy, screenshot tool), the next agent. Add any your homework found.
2. **Write each complaint in their words.** "The text does not disappear when loading is done." "Too slow." "The same line every time." Section 9 shows what real ones sound like.
3. **Turn each into a claim and an instrument that can prove it false.**

| Instrument | What it does |
|---|---|
| Measure | A number against a bound: a duration, a file size, the gap between a caret and the last letter |
| Sample | Frames at chosen moments: first, middle, last, settled, second loop, other seed, other theme, motion off |
| Enumerate | Every mover with its property, curve and duration, covering keyframes, transitions and scripted motion |
| Induce | Force a state today's data lacks: offline, empty, finished, motion off, slow device |
| Compare | Against siblings, other variants, the product's existing motion, the last round's notes |
| Break | Break what the check guards and watch it fail |

4. **Give each guard its opposite proof.** A check that stays green when the thing is broken is the defect.
5. **Keep a ledger:** complaint, claim, instrument, result. Every homework answer has a row. A row with no complaint behind it is deleted, which is what stops this becoming a checklist.
6. **Describe the frame before judging it.** Whole-page frames miss moments; take close-ups at the landing, the half-way point, the finish and the off-state.
7. **Mark what you could not check.** Stills cannot judge feel: `UNCONFIRMED: feel not judged, owner to watch`. Name the device the owner uses if you checked on another.

Two short examples:

- **A README banner as animated SVG.** A previewer shows frame zero, so sample it at time zero. "Something comes back late": sample at 95 and 100 percent of the loop. "It still moves": induce reduced motion and look. "The page is heavy": measure the file.
- **A Slack-sized GIF.** "Slack mangles it": measure dimensions, frame rate, colours and length against its limits. "The loop jumps": compare the last frame with the first. "Boring after twice": variants mean rendering several files, so say so.

## 9. Rookie mistakes, as questions to ask first

From this owner, in two rounds of notes on one gallery. These weigh most.

| Ask | What it prevents |
|---|---|
| With no product limits, what is the best this could be? | Drawing to the floor |
| What would a keen designer add here that nobody asked for? | A round with no surprise |
| How many of these exist in the real product, and does the scene show them? | One dot, one row, one event |
| Do any two neighbours match in colour, text and size? | Three identical rows |
| Which file do the product's icons come from, and does every mark come from it? | Letters and grey blocks standing in |
| What exact string does the product print? Does an icon already say this word? | A display name for an id; "asleep" beside a moon |
| What does each mover signal, and is its curve and speed chosen for that? | Linear, rigid, slow |
| What would show this is live? | A status dot that just sits |
| What kind of data is this, and what shows it working across its range? | A ring over a frozen number |
| Does the thing that acts look like a control? Do rows that belong together share a container? | A field that is not a button; loose rows |
| Did I measure it at the start, the middle and the end? | A caret off the end of the text |
| What is on screen after this finishes, and what removes each piece? | A label left behind when loading is done |
| Does each path start on its source and land on its target? Are the ends as alive as the path? | Arrows that miss; thin end objects |
| Does each state look like itself before any label? | Offline as a word, not a flatline |
| Can progress be shown as gradual? | A step that is only on or off |
| What is the completion moment? | A ring that just stops |
| If it reports, does the data visibly arrive? | A chart that sits |
| What patterns does real data have? | Events scattered at random |
| What deck could replace the fixed text? | The same line every play |
| Where else does this class appear? | Fixing one instance |

From recorded cases in this tree:

| Ask | What it prevents |
|---|---|
| Is this content already known? Then show it | Skeleton bars over a known title |
| Could the fallback draw one page's shape on another? | A wizard showing the list's skeleton |
| How many states or variants exist, and did I look at each? | Verifying one of a set |
| Have I listed every mover: keyframes, transitions and scripted? | Probing only the suspect |
| Is anything else already animating this element? | A double animation |
| Does another product here already use this picture? | The same waves behind four app names, then the same sound bars behind two |
| Do the words on top still read at rest, and at the busiest moment? | Outlines at half strength across a status line |
| Can the pointer interrupt the loop, or the loop the pointer? | A shape that snaps back when touched: give each its own layer |
| Does a new reading restart the loop? | A jump every few seconds |
| Why is this structure here? | Deleting a wrapper to fix a flicker and breaking rendering |
| Can this medium advance on a timer? | A spinner that moves only per event |
| If the trigger never fires, is the content visible? | Headings invisible under reduced motion |
| Did I look at the static frame and at frame zero? | An off-state "by design" that nobody rendered |
| Where does the owner actually see this? | Passing on an emulator, still on the phone |
| Did the motion path itself run? | A type check taken as proof |
| Can I get exactly this frame again? | Unseeded random |

From outside practice (leads, not law): animating layout instead of drawing properties; a routine change that takes half a second; a flourish on an action done fifty times a day; a skeleton where a spinner belongs; a loop over five seconds with no stop; a generator re-created inside a loop.

## 10. When a note comes back

List the other places the class appears, fix all of them, add the mistake to section 9 as a question, and add the instrument that would have caught it if one was missing.

## Appendix A: medium notes

**Web, CSS and SVG.** Worked versions: `/Users/alcatraz627/Code/Claude/csync/assets/android-delight-round/` (`build_v3.py`, `gallery_v3.css`, `gallery_v3.js`).

- Type from script by slicing the string. The caret is an inline element right after the text, about 1.5 px wide and 1.05 em tall. Never reveal proportional text with `width: Nch`; the caret drifts and words get cut.
- A CSS transform replaces an SVG `transform` attribute. Position with an outer group, animate an inner one. This guide's author made this mistake twice in one day.
- An inline custom property beats a state class, so a state that changes a colour must own the variable in CSS.
- A keyframe selector cannot be a variable. To light waypoints as something passes, sample the path by distance in the build script, invert the easing, and write one keyframe set per point.
- A soft reveal from a point: animate a registered `@property` length inside a `radial-gradient` mask.
- A turn-over: two faces with hidden backs inside a `preserve-3d` parent that has perspective.
- Fill text gradually with a two-stop gradient clipped to the text and a moving background position.
- Capture with a seed on the address. Take whole-page frames in both themes and close-ups at named moments. Listen for page errors in the same run.

**Mac apps.** `features/mac-apps/motion.md` has the durations and the costs. For a picture that moves all the time, subclass ClaudeMacKit's `SettingsKit.BannerView`: it already stops when covered and with Reduce Motion on.

**Native Android and iOS.** Read the system animator scale or Reduce Motion first. Animate drawing properties. Check on a release build and on the device the owner uses; an emulator is a different environment.

**Terminal.** Redraw is by carriage return or a full repaint. Ask whether anything can advance between events. A non-terminal output gets plain lines. Use the `tui` library's helpers before drawing your own.

**GIF and video.** Baked frames: limits on size, frame rate, colours and length come first. The seam between last and first frame is a frame to check. Variants mean several files.

**Deck or document.** Usually one still and one build step. Frame zero is the slide.

## Appendix B: worked case, the csync delight gallery (2026-12-01)

Three drafts in one day. The owner's notes, verbatim, are in `/Users/alcatraz627/Code/Claude/csync/.claude/output/20261201-1500-animation-audit/owner-feedback.md` and `/Users/alcatraz627/Code/Claude/csync/.claude/output/20261201-1700-animation-research/owner-feedback-round2.md`. The audits behind this guide are `animation-skills-audit.md` and `animation-guide-research.md` in those two folders, with every source, URL and trust level.

| Draft | What it was | What came back |
|---|---|---|
| One | 14 sketches drawn to the shipped app's limits | "didnt fall below the floor" instead of "reaching close to ceilings"; 14 notes, each asking for more |
| Two | The same sketches at the ceiling: real icons and ids, forms by data kind, ten refresh indicators | "Amazing, love this", and 8 notes: ends that meet, leftover text, gradual progress, payoff, live data, real data shape, a drawn dead state, and content variants |
| Three | One choreography per sketch with a deck of five content rows, dealt from a seeded shuffled bag | Not yet reviewed |

Numbers that fitted this gallery and are not rules: three or more movers per sketch, three or more list entries, five deck rows.

## Appendix C: helpers

None is built. Two would earn their place if animation work keeps coming, and each needs the owner's yes:

- **A frame sampler and inventory.** Given a page, times, themes and seeds, it lists every mover with its property, curve and duration, flags the usual faults, and writes named frames. It measures what the eye misses.
- **A deck validator.** Given a deck and its slot bounds, it reports each row's pass or fail and the worst row. Without it, only the first variant gets checked.

Not confirmed: this guide has not yet been used on a fresh job by someone who did not write it. That is its real test.
