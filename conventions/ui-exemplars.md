---
brief: UI the owner praised, kept as examples to copy. Each entry says what it is, what makes it work, how to reuse its parts, how to tune it, and whether it may be shown outside. First entry is the versable-auth sign-in page, a parts diagram that turns behind an entry pass, with named presets picked at random.
triggers:
  - topic:ui-design
  - topic:ui-exemplar
  - topic:login-page
  - topic:animated-background
  - phrase:"good ui example"
  - phrase:"login page"
  - phrase:"animated background"
  - skill:mock-app
  - skill:ui-direction
related:
  - conventions/ui-variant-ideation.md
  - conventions/animation-guide.md
  - conventions/visual-design.md
tier: 3
category: conventions
updated: 2026-12-15
stale_after_days: 365
---

# UI the owner praised

Look here before starting a surface that should have character. Copy the method and the parts, not the subject: a brake hub suits a company that sells parts data, and another product needs its own object.

## 1. Sign-in page with a drawing that turns (versable-auth, 2026-12-15)

The owner, on seeing it live: "Wow this is pretty amazing, I didn't expect so much tuning to be possible" and "these animations are so so fuckign good I'm gonna need to get special approval to show them".

![Twelve presets of the page](../assets/docs/ui-exemplars/auth-signin-presets.png)

**What it is.** A wheel hub drawn as an exploded parts diagram fills the page and turns slowly. The form stands on an entry pass that hangs from a strap. Typing pushes the parts faster and prints the holder's name on the pass, and sending the form closes the parts into one hub.

**Showing it.** Staging only, on the auth portal's own pages. The owner wants approval before it goes wider: internal apps next, customer apps not planned. Do not put it in a customer app, a public page or a deck without the owner's yes.

### Why it works

- **The drawing is the company's subject.** Versable sells parts data, so the background is a parts diagram. A gradient or a generic blob would say nothing.
- **Motion answers the person.** Idle is slow, typing is a push, sending is a finish. Each one says something.
- **One colour makes everything.** Page, lines, strap, pass and button all derive from one value in CSS (`oklch(from …)` and `color-mix`), so a new colour is one change.
- **The form stays plain.** Fields, words and sizes are the ordinary ones. Only what surrounds them has character.
- **It came from a pick.** Four looks with far-apart ideas went on one decision page, and the owner asked for two of them combined.

### The parts to reuse

All in `~/Code/Versable/versable-auth/service/ui/look/`, with no library and no image files.

| File | What it gives |
|---|---|
| `drawing.ts` | The settings, and a function that draws the parts as SVG outlines for any turn angle |
| `look.tsx` | The turning scene, the pass, and a small still of any look for pickers |
| `look.css` | Everything derived from one colour, both themes, phone, tablet and reduced motion |
| `presets.ts` | Six colours and twelve named presets, with a random pick |
| `../console/pages/look-tuner.tsx` | The panel: preset thumbnails, colour balls, sliders, steppers, Copy settings |

### The preset template

1. Put every number that shapes the drawing in one typed object with defaults.
2. Name the good combinations in a list. Each is a full set, so a random pick is never an odd mix.
3. Pick on the server when the page is rendered, and send the name with the page, so the browser draws the same one.
4. Give people signing in no control. Keep a tuning panel in a demo, with thumbnails, a Random button and a button that copies the settings as a new list entry.
5. Let the address hold one (`?look=ember`), so a screenshot can be taken again.
6. Render a contact sheet of every preset in light and dark, and look at all of them.

### Tuning it later

Open https://auth.dev.versable.ai/v1/portal/demo/outside/sign-in, press Adjust look, then Copy settings, and paste the result into `presets.ts` with a name. Settings today: colour, solid or pale page, speed, spacing, size, tilt, line weight, bolts, drilled rings, bearing balls, gear teeth, grid, part numbers.

Ideas not built: other assemblies beside the hub (a turbo, a gearbox), a pause control, and a preset per season.

### Faults found by looking, not by tests

- Outlines were redrawn in the wrong order, so parts swapped shapes once the page started to turn. The first still frame looked right.
- Two outlines in one path ran in opposite directions and cut a hole in each other.
- A dark orange made by lowering lightness alone came out red. Mixing with black kept the hue.
- The slider labels pointed at the number beside them, not the slider. A browser check that filled the slider by its label caught it.

### What it gives up

On a phone the drawing is a thin strip behind the strap. The page redraws about 30 times a second while it is open, and its cost on a weak laptop has not been measured.

The other looks from that round, including a poster the owner wants to explore later, are in `~/Code/Versable/versable-auth/.claude/output/20261215-1500-signin-looks/index.html`
