# Token census: find the system hiding in an existing codebase

For a surface that "has no design system" but has dozens of near-identical
values. The census counts the distinct font sizes, colors, spacing values,
radii and shadows in what the user shares, flags the ones that have sprawled,
and proposes one consolidated token file plus a plan for moving to it.

Input is CSS, SCSS, a Tailwind config, component files or HTML. Get it by paste,
an upload, or the GitHub connector (read the stylesheet and component folders at
the default branch).

## 1. Scan

Collect, in this order:

1. CSS custom properties (every `--name:` declaration).
2. The Tailwind config's extended theme values, when one exists.
3. CSS-in-JS theme references (`theme.` lookups).
4. Inline styles in components (`style={{` or `style=`). Count them and name
   them as debt, because an inline value cannot be changed from the token file.

With files in the sandbox, `scripts/token-census.py` (next to this skill's
`SKILL.md`) does the counting for CSS and markup:
`python3 scripts/token-census.py a.css b.tsx`. It skips any value already behind
`var(--token)`. For a pasted snippet, count by reading.

## 2. Analyze

Flag the sprawl, and say each number as a count with the values behind it:

| Measure | Flag when |
|---|---|
| Distinct font sizes | More than 8 |
| Distinct colors that carry no meaning (not a severity or status color) | More than 12 |
| Distinct spacing values | They do not follow one scale (4, 8, 12, 16, 24, 32, 48) |
| Distinct border radii | More than 3 |
| Distinct shadows | More than 4 |

A flag is a place to look. A product with a deliberate chart palette may
legitimately exceed the color count.

## 3. Generate the token file

One CSS custom-properties file, built from what the codebase already uses, with
near-duplicates merged to the nearest scale step:

```css
:root {
  /* Typography */
  --font-sans: system-ui, -apple-system, 'Segoe UI', sans-serif;
  --font-mono: ui-monospace, 'SF Mono', Consolas, monospace;
  --text-xs: 0.75rem;    /* 12px */
  --text-sm: 0.875rem;   /* 14px */
  --text-base: 1rem;     /* 16px */
  --text-lg: 1.125rem;   /* 18px */
  --text-xl: 1.25rem;    /* 20px */
  --text-2xl: 1.5rem;    /* 24px */

  /* Spacing */
  --space-1: 0.25rem;  --space-2: 0.5rem;  --space-3: 0.75rem;
  --space-4: 1rem;     --space-6: 1.5rem;  --space-8: 2rem;  --space-12: 3rem;

  /* Colors: extracted from the codebase, one entry per role */
  --color-primary: ...;
  --color-primary-hover: ...;

  /* Radii and shadows */
  --radius-sm: 4px;  --radius-md: 8px;  --radius-lg: 12px;
  --shadow-sm: 0 1px 2px rgb(0 0 0 / .05);
  --shadow-md: 0 4px 6px rgb(0 0 0 / .1);
  --shadow-lg: 0 10px 15px rgb(0 0 0 / .1);
}
```

Fill the color roles from the real values, then check them against the color
tiers and severity set in `visual-design.md`. Add the dark values (see
`html-pages.md`) so the token file is complete in both themes.

## 4. Migration plan

A table, one row per hard-coded value that should move:

| Where | Today | Becomes | Notes |
|---|---|---|---|
| `Card.tsx` (padding) | `14px` | `var(--space-3)` | 2px off the scale, accept the shift |

Order the plan by how many places each value appears, most first. State which
replacements change the rendered size, since those need a look before and after.
Do not rewrite the codebase in this run. Hand over the token file and the plan,
and edit files only when the user says to.
