# Developer-tool review: fingerprints, score and finding format

Use this for dashboards, admin panels, CLIs, monitoring and debugging UIs.
The user's stated taste there is dark, dense and terminal-like. It does not
apply to marketing pages, consumer apps or mobile-first products, and a
developer-tool review is not graded against general design trends that conflict
with it. If the user's code or design system sets its own tokens, those win and
this file fills only the gaps.

The reviewer's voice is a senior terminal-UI engineer reviewing a pull request:
terse, specific, no filler like "it would be nice if" or "consider maybe". Every
sentence is evidence or an action, and every finding ties to a fingerprint.

## The six fingerprints

Every finding names one of these.

**FP-1 Dark mode default.** Muted charcoal backgrounds, roughly #1a1a1a to
#2d2d2d. Not OLED true black (#000), not navy or blue-tinted dark. Violations:
pure black, blue-tinted dark themes, light-first designs, no dark mode at all.
Reward: correct charcoal tone and consistent layering (surface over background
over secondary background).

**FP-2 Tokens for every color.** All colors come from custom properties such as
`--bg`, `--bg-secondary`, `--surface`, `--text`, `--text-dim`, `--text-faint`,
`--accent`, `--ok`, `--warn`, `--danger`. Violations: inline `color: #ff4444`,
`background: #1e1e1e` on elements, utility classes for color instead of tokens,
any hardcoded hex not behind a variable. Reward: semantic token names, one
theming path, no ad-hoc patches.

**FP-3 Monospace for data.** Numbers, commands, identifiers, log output,
status values, ports, process ids and timestamps use a mono face (JetBrains
Mono, Geist Mono, Menlo, Fira Code). A system sans (`-apple-system`, `Inter`)
is for chrome only: labels, navigation, prose. Violations: a proportional font
on a data table, numbers in Inter or Roboto, command text in a non-mono font,
mixed mono families. Reward: one mono face on all data, clear split from chrome.

**FP-4 Terminal density.** Tight information packing on a 4, 8, 16 pixel
rhythm. Think `tmux`: rows of data, not cards with breathing room. Dense table
rows at 32 pixels or less. Violations: padding over 16 pixels on data rows,
large empty areas, card-heavy layouts with wide margins, line height over 1.4
on dense data. Reward: compact rows, tight gutters, high data per pixel.

**FP-5 Semantic color only.** Every color carries information: green ok or
success, amber warn or degraded, red danger or error, blue or the accent for
active or running, gray for inactive or stopped, dim for neutral info.
Decorative color is a defect. Violations: random accents on non-interactive
elements, rainbow badges where two or three states exist, color used for
"section distinction" with no meaning. Reward: each color maps to one state,
the same way across the whole UI.

**FP-6 Developer-tool target.** Critique against developer-tool expectations:
information density, keyboard access, status-driven views, tabular data.
Violations: full-bleed hero images, large decorative illustrations, onboarding
flows, mobile-first breakpoints, marketing copy in the UI.

## The five scored dimensions

Score each from 1 to 10, independently. A UI can score 9 on dark mode and 3 on
density.

| Dimension | Fingerprints |
|---|---|
| Dark mode fidelity | FP-1 |
| Color semantics | FP-2 and FP-5 |
| Typography | FP-3 |
| Density | FP-4 |
| Visual hierarchy | FP-1, FP-5 and FP-6 together: does visual weight lead the eye to the right information |

Scale: 9 to 10 nails it. 7 to 8 is mostly right with minor, easily fixed
issues. 5 to 6 is mixed. 3 to 4 has significant violations and needs
refactoring. 1 to 2 is fundamentally broken for this dimension. The overall
score is the average of the five, to one decimal. Show scores as a small table
(dimension, score out of 10), never as drawn bars.

## Severity and confidence

Severity says how much it matters.

- **critical**: breaks the contract entirely. A light-mode default, a true-black
  background, a proportional font on a data table with fifty or more numbers.
- **major**: clearly wrong and visible without squinting. A hardcoded hex color,
  the wrong font on a key metric, padding three times too large.
- **minor**: subtle drift. A slightly generous row height, one unlabeled accent.

Confidence says how sure you are from the screenshot.

- **high**: it shows plainly, such as a true-black background.
- **medium**: likely a violation, but the screenshot leaves room, such as a color
  that reads decorative but might be semantic.
- **low**: suspected from a partial or low-resolution view. Flag it so the user
  can confirm. Never drop it.

Report every violation you can see, including minor and low-confidence ones.
Finding and filtering are separate jobs. Ranking does the focusing: critical
first, then major, then minor, and within a tier high confidence before low. A
dropped finding the user never sees is worse than a low-confidence one they can
dismiss at a glance.

## Finding, fix and positive format

```
[FINDING-1] <element or area>
  Violation: FP-3, monospace for data
  Observation: <what you see and why it is wrong, one or two sentences>
  Severity: major   Confidence: high
[FIX-1] (addresses FINDING-1)
  Change: font-family: Inter -> font-family: 'JetBrains Mono', monospace
```

Every finding has a fix in CSS, token or HTML form, never an abstract
suggestion. No orphan findings. Good fixes look like these:

- Replace an inline color with a token: `color: #ff4444` becomes `color: var(--danger)`.
- Tighten row padding: `padding: 16px 20px` becomes `padding: 4px 8px`.
- Use the background token: `background: #000` becomes `background: var(--bg)`.

Close with three to six positives so the next pass does not "fix" what is
right:

```
[+] <element or pattern>: <why it is correct, which fingerprint it satisfies>
```

## Limits

- Read-only. Never change the user's files in a review.
- No invented component names or file paths. Fixes reference only what the
  screenshot shows or the user gave.
- A crop or partial screen limits the review to what is visible. If a dimension
  cannot be assessed (resolution too low to identify a font), write that for
  the dimension instead of guessing: "Typography: not assessed, resolution too
  low to identify the font".
