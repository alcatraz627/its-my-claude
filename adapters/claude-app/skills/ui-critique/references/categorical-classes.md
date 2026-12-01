# Categorical bug classes

Twenty classes of UI defect that pass every behavioral test and that a person
catches on sight. Each one earned its place because the user complained about
it after the checks were green. A class has four parts: what it looks like,
why tests miss it, the check, and where it applies.

## How to run the checks

Every check works one of two ways, so pick the one the user can give you:

- **Console snippet.** The user pastes it into the browser devtools console on
  their page (or you run it inside an artifact you built). Say what each
  output means before they run it. Snippets assume a normal browser page and
  read computed styles, so they measure the page as rendered.
- **Screenshots at four widths.** Ask for the surface at 1440, 1024, 820 and
  390 pixels wide, in the state the class needs. Read each frame, describe it
  first, then judge.

Two rules apply to all twenty. Check every state the class touches (open and
closed, dark and light, loading, empty, error), or say which states you did
not see. And a snippet that returns nothing proves only that the pattern it
looks for is absent, so still read the render.

When the user reports a new defect of this kind, write it up as a new class in
this same format (name, looks like, why tests miss it, check) and hand the
block back so they can save it in a Project file. A class earns a place by
having been complained about, and chat will not remember it next week.

## C1. Transparent floating layer

- **Looks like**: a dropdown, popover, drawer, tooltip or overlay that reads
  fine alone and turns to noise over dense content.
- **Tests miss it** because "it opens" passes. Nothing asserts that it hides
  what is behind it.
- **Check**: open every floating layer over dense content and screenshot it.
  The background must be fully opaque and the layer needs a border or shadow.

```js
[...document.querySelectorAll('[role=menu],[role=listbox],[role=dialog],[role=tooltip],[popover],.dropdown,.popover')]
  .map(e => { const s = getComputedStyle(e);
    return [e, s.backgroundColor, s.boxShadow, s.borderTopWidth]; })
  .filter(r => /rgba\(.*, 0\)|transparent/.test(r[1]) || r[1].startsWith('rgba'))
```

Any row returned has a see-through background. Open the layer first, because
a closed one is not in the page.

## C2. Sibling controls at mismatched scale

- **Looks like**: a select beside a button, or inputs in one row, at different
  font sizes, heights or border tones. The row reads sloppy.
- **Tests miss it** because each control works alone.
- **Check**: compare computed font size, height, border color, text color and
  background across every adjacent group. A mismatch is a finding, not a taste.

```js
const g = new Map();
document.querySelectorAll('button,input,select,textarea').forEach(e => {
  (g.get(e.parentElement) || g.set(e.parentElement, []).get(e.parentElement)).push(e); });
[...g].filter(([p, l]) => l.length > 1).map(([p, l]) => {
  const v = k => [...new Set(l.map(e => getComputedStyle(e)[k]))];
  return { p, fontSize: v('fontSize'), height: v('height'), border: v('borderTopColor') }; })
  .filter(r => r.fontSize.length > 1 || r.height.length > 1 || r.border.length > 1)
```

Each row returned is a group whose members differ. Decide per group whether
the difference was meant.

## C3. Broken height chain, wrong scroller

- **Looks like**: the whole page scrolls when a table, lane or panel was meant
  to scroll inside a fixed frame. A `height: 100%` chain has no definite
  ancestor, or `min-height: 100vh` lets every child grow to content size.
- **Tests miss it** because all content is present and reachable.
- **Check**: compare `scrollHeight` and `clientHeight` on the page, the card
  and the intended scroller. When lanes are meant to scroll, the page must not.

```js
[document.scrollingElement, ...document.querySelectorAll('main,section,[class*=scroll]')]
  .map(e => [e, e.scrollHeight, e.clientHeight, getComputedStyle(e).overflowY])
```

If the first row has `scrollHeight` above `clientHeight` and an inner panel
you expected to scroll does not, the chain is broken.

## C4. Silent mutation

- **Looks like**: the user clicks save or delete and nothing visible happens.
- **Tests miss it** because the data changed correctly.
- **Check**: every action that changes data must show feedback on start, on
  success and on error. Read each handler for all three paths, then exercise
  the error path by forcing a failure.

```js
const real = window.fetch;
window.fetch = () => Promise.resolve(new Response('{}', { status: 500 }));
// perform the action, look at the screen, then:
window.fetch = real;
```

If nothing on screen says it failed, the class is present.

## C5. Skim info blocked behind an interaction

- **Looks like**: information people need at a glance (state, why something is
  blocked, progress, what needs them, what is unread) sits behind a click or a
  hover. The user who reported it said it
  broke "the core smoothness expectation".
- **Tests miss it** because the info exists and is reachable.
- **Check**: list the skim set for the surface, then screenshot it with no
  hover and no click and tick each item as visible or not. The inverse is the
  same defect: rarely needed facts (ids, timestamps, references) must not
  compete at skim level, because overload is the other half of the complaint.

No snippet. This is a screenshot check at rest, at all four widths.

## C6. Horizontal clipping

- **Looks like**: the rightmost column or content is cut off by the viewport
  with no scroll affordance. A board's last lane vanished at 1200 pixels.
- **Tests miss it** because the test browser is wide.
- **Check**: at 1440, 1024, 820 and 390, every column's right edge fits the
  viewport, or the horizontal scroller really scrolls and shows that it can.

```js
const inScroller = e => { for (let p = e.parentElement; p; p = p.parentElement)
  if (['auto', 'scroll'].includes(getComputedStyle(p).overflowX)) return true; return false; };
[document.documentElement.scrollWidth - innerWidth,
 ...[...document.querySelectorAll('body *')]
  .filter(e => e.getBoundingClientRect().right > innerWidth + 1 && !inScroller(e))
  .map(e => [e, Math.round(e.getBoundingClientRect().right)])]
```

The first value above 0 means the page itself scrolls sideways. Later rows
are elements past the edge with no scroller around them.

## C7. Contrast below threshold

- **Looks like**: grey text on a grey surface, readable only on a good monitor.
- **Tests miss it** because the text is in the DOM.
- **Check**: compute the ratio for every new text and background pair. Under
  4.5:1 for body text, or 3:1 for large or decorative text, is a finding even
  when the user picked the colors. Say so once, then it is their call.

```js
const lum = c => { const [r, g, b] = c.match(/[\d.]+/g).slice(0, 3).map(v => {
  v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; });
  return .2126 * r + .7152 * g + .0722 * b; };
const bg = e => { for (; e; e = e.parentElement) { const c = getComputedStyle(e).backgroundColor;
  if (!/rgba\(.*, 0\)|transparent/.test(c)) return c; } return 'rgb(255,255,255)'; };
[...document.querySelectorAll('body *')]
  .filter(e => [...e.childNodes].some(n => n.nodeType == 3 && n.textContent.trim()))
  .map(e => { const a = lum(getComputedStyle(e).color), b = lum(bg(e));
    return [e, ((Math.max(a, b) + .05) / (Math.min(a, b) + .05)).toFixed(2)]; })
  .filter(r => r[1] < 4.5)
```

It ignores background images and gradients, and fails on colors written in
modern syntax such as `oklch(...)`. For those, sample pixels from a screenshot.

## C8. Raw id where a name exists

- **Looks like**: a UUID, a long hex key or a slug shown where a human name is
  available.
- **Tests miss it** because the value is correct.
- **Check**: scan the rendered text for id-shaped strings. Each hit must be
  deliberate (for example a copy button for support) and sit beside the name.

```js
document.body.innerText.match(/\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b|\b[0-9a-f]{12,}\b/gi)
```

## C9. Truncation integrity

- **Looks like**: a cell or label silently ellipsized where it had to fit, or
  cut at the part that tells rows apart (the head of a path shared by every
  row, with the distinguishing tail gone).
- **Tests miss it** because the element renders.
- **Check**: `scrollWidth > clientWidth` on a text element means it is cut.
  Then read what was kept and ask whether it is the distinguishing part.

```js
[...document.querySelectorAll('td,th,label,span,a,button')]
  .filter(e => e.scrollWidth > e.clientWidth).map(e => [e, e.textContent.trim()])
```

## C10. Undiscoverable syntax

- **Looks like**: a typed grammar (tags, filters, shortcuts) with nothing in
  the surface that teaches it. The user said "I'll not remember the syntax".
- **Tests miss it** because the grammar parses correctly.
- **Check**: every place a syntax is accepted must offer it in the surface:
  insert chips, a legend, a placeholder example or a help table. Recall must
  never be required. Look at the input with nothing typed and at the empty
  results, and ask how a first-time user would learn the grammar.

## C11. Loading and empty identity

- **Looks like**: a screen fades or goes blank instead of showing its own
  skeleton or empty state at real sizes. Loading, empty and error look alike.
- **Tests miss it** because the data arrives.
- **Check**: cold-load with the API slow, then failed, then returning nothing.
  Each state must be an identifiable surface, not a blank.

```js
window.fetch = () => new Promise(() => {});
// reload the view and screenshot; then try a failing fetch, then an empty list
```

Use devtools Network throttling set to Offline as the second case.

## C12. Inline style freezes the theme

- **Looks like**: script writes a theme-derived color as an inline style at
  render time, and a "payload unchanged" guard skips the re-render when the
  theme toggles. The value freezes at the load-time theme and the other
  theme's variables become dead code.
- **Tests miss it** because static review cannot see it and each theme looks
  right on a fresh load.
- **Check**: toggle the theme with no data change and diff every themable
  computed value. Anything unchanged that should follow a theme variable is
  frozen.

```js
const snap = () => [...document.querySelectorAll('body *')].map(e => {
  const s = getComputedStyle(e); return s.backgroundColor + '|' + s.color + '|' + s.borderTopColor; });
window.__a = snap();
// toggle the theme by hand, change no data, then run:
const b = snap(), els = [...document.querySelectorAll('body *')];
els.filter((e, i) => window.__a[i] === b[i] && /#|rgb|hsl|oklch/.test(e.getAttribute('style') || ''))
```

Rows returned carry an inline color that did not move with the theme.

## C13. Recovery renders as failure

- **Looks like**: one failed fetch either latches (the error text stays through
  later good polls) or destroys (rows vanish and never return). Both lie about
  current truth.
- **Tests miss it** because tests fail once and stop, or never fail at all.
- **Check**: fail one poll, restore the API, and watch the surface return to
  the truthful state, in both directions: the error display clears and the
  data display comes back.

```js
const real = window.fetch; let n = 0;
window.fetch = (...a) => n++ === 0 ? Promise.resolve(new Response('', { status: 500 })) : real(...a);
// wait for two polls, then screenshot: error gone, rows present
```

## C14. Size step collapses the layout

- **Looks like**: text grows at the medium or large size step while the page
  width stays fixed, so an `em` breakpoint fires on a wide screen and columns
  vanish. A control that lets the user pick a text size is where this hides.
- **Tests miss it** because every size works alone.
- **Check**: render the medium and large steps at 1440 wide. The visible
  columns must match the small step.

```js
[...document.querySelectorAll('th')].filter(e => e.offsetParent !== null).map(e => e.textContent.trim())
```

Run it once per size step and compare the lists. They must match.

## C15. Words run into the next control

- **Looks like**: a label overruns its own control and sits under its
  neighbour at one width only. A page-level overflow check passes because
  nothing leaves the page.
- **Tests miss it** because the check runs at one width.
- **Check**: at 1440, 1024, 820 and 390, every control's `scrollWidth` is at
  most its `clientWidth`, and the render shows no text under a neighbour.

```js
[...document.querySelectorAll('button,a,label,select,input,th,td,[role=tab]')]
  .filter(e => e.scrollWidth > e.clientWidth).map(e => [e, innerWidth, e.textContent.trim()])
```

Run it at each width, then read the screenshot at each as well. Words wrap
rather than clip.

## C16. Value with no name

- **Looks like**: a row shows "Never" or ":5106" with nothing saying what it
  is, so it only makes sense to the person who built it.
- **Tests miss it** because assertions read the value and never its meaning.
- **Check**: cover the markup and name every value on screen from the page
  alone. Every column needs a heading, or the cell carries its own label, at
  every width (a stacked mobile layout often drops the headings).

```js
[...document.querySelectorAll('table')].filter(t => !t.querySelector('th')).map(t => [t, 'no headings'])
```

At 390 wide, also read each row and check that each value still has a label.

## C17. Ignores the OS theme

- **Looks like**: the page stays on one theme until someone clicks the switch.
- **Tests miss it** because tests that click the switch pass.
- **Check**: load fresh with nothing stored, once under OS light and once under
  OS dark. The backgrounds must differ. Use a private window, or the devtools
  Rendering panel's "emulate prefers-color-scheme".

```js
[matchMedia('(prefers-color-scheme: dark)').matches, getComputedStyle(document.body).backgroundColor,
 Object.keys(localStorage)]
```

If the emulated scheme changes and the background does not, the class is
present. Clear any stored choice first or the stored value will win.

## C18. Restores a rejected look

- **Looks like**: a fix for one complaint brings back a look the user already
  rejected on that surface. A "this looks like plain text" fix reintroduced
  boxed dropdowns and a button on every row, the exact thing refused earlier.
- **Tests miss it** because no check knows the history.
- **Check**: before changing how a control looks, read the surface's record:
  the user's earlier notes and rulings (see the `design-reference` skill's
  rulings reference), past review comments, the change log if connected. Name
  the earlier ruling in the plan. If no record exists, ask the user what was
  tried and refused before.

## C19. Next action slides under the pointer

- **Looks like**: an action moves its row out of the list, so the next row's
  same action lands under the pointer and one extra click hits a different
  item.
- **Tests miss it** because each click works as designed.
- **Check**: click a destructive control twice at the same spot, with a
  stand-in API so nothing real is touched. Exactly one item must be acted on.
  Anything that stops or deletes should also take two presses.

No snippet. Ask the user to try it, or reason from the layout and say that
you did not run it.

## C20. Warning contradicts its words

- **Looks like**: a warning is computed per row as a share of that row's own
  limit, so the row closer to the event looks safer. Every row is right alone.
- **Tests miss it** because tests check one row at a time.
- **Check**: compare two rows with different limits and the same time left.
  The warning must follow what the reader would feel (minutes left), not a
  ratio. The row nearer the event never looks safer.

No snippet. Pick two rows from the real data or a stand-in, and read them
side by side.
