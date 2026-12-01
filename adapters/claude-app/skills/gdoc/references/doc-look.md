# House document look

One look for a Google Doc and for a Word file made through the built-in Word
skill. Apply these values through whichever built-in tool builds the file. Pick
the nearest available font if one is missing, and say so.

## Type

| Role | Font | Size (pt) | Weight | Color |
|---|---|---|---|---|
| Title | Comfortaa | 28 | bold | 18181B |
| Subtitle | Comfortaa | 12 | regular | 71717A |
| Heading 1 | Inter | 20 | bold | 18181B |
| Heading 2 | Inter | 16 | semibold | 18181B |
| Heading 3 and 4 | Inter | 12 and 11 | semibold | 3F3F46 |
| Heading 5 and 6 | Inter | 10.5 | medium | 71717A |
| Body | Inter | 10.5 | regular | 27272A |
| Code | JetBrains Mono | 9 | regular | per token, see below |
| Links | Inter | body size | regular | 1155CC |

Title and subtitle are left-aligned, tight leading on them and on every heading
(108 percent). Space before and after, in points: title 0 and 4, subtitle 0 and
18, H1 28 and 8, H2 24 and 6, H3 14 and 4, H4 12 and 4, H5 and H6 10 and 2.

## Body rhythm

- Body text at 145 percent line spacing with 8 pt below each paragraph, widow
  and orphan control on.
- The first heading of a tab or page has no space above it.
- A paragraph after a list gets the body gap.
- Lists at 115 percent line spacing with no gaps between items, nested by
  indentation. Task items are checkbox bullets.
- Inline code gets a thin space either side and a light tint (F6F8FA).

## Tables

- Header row: bold, fill F4F4F5, text 3F3F46, Open Sans 9.5 pt, row pinned.
- Grid: thin solid lines, E4E4E7, 1 pt. Cell text 27272A, padding 5 pt.
- Columns sized like a browser table: each keeps its longest word whole, a short
  label or status column stays on one line, prose columns share the rest.
- Shrink the empty lines the editor leaves around a table to 4 pt.
- A table with an empty header row is a header-less card table.
- Light variant for lighter concerns: no fill, no vertical lines, a D4D4D8 rule
  under the header and thin E4E4E7 separators between rows.

## Code and diagrams

- One box per block with 8 pt padding on all four sides and a 2 pt bar on the
  left in D0D7DE, on a F6F8FA fill.
- Token colors, GitHub light palette: comment 6E7781 in italic, keyword CF222E,
  constant and builtin and number 0550AE, string 0A3069, function and
  decorator 8250DF, class and variable 953800, tag 116329.
- Two boxed blocks in a row get a small spacer, because the editor fuses
  matching borders.
- A diagram sits in the same box without the bar, strokes drawn lighter (A1A1AA).
  A plain-text diagram stays in monospace, 78 columns at most.

## Mermaid diagrams

Render to an image in the base theme: Inter labels at 15 px, node fill F4F4F5,
node border A1A1AA, text 18181B, lines 71717A, cluster fill FAFAFA with border
E4E4E7, white edge-label background. Insert it at the text width, no wider than
468 pt on a paged Doc and 516 pt on a pageless one.

## Callouts

One box, two lines. The key line is a glyph and an uppercase label in Comfortaa
bold 8.5 pt. The text sits under it in Open Sans 9.5 pt, 27272A, at the same
indent, with 8 pt of air above the key line and below the text. A 3 pt bar on
the left and a 12 pt indent.

| Kind | Glyph | Bar | Fill |
|---|---|---|---|
| Note | ◈ | 4F6EF0 | EEF1FE |
| Tip | ✦ | 0D9488 | E6F5F3 |
| Warning | ▲ | E08A00 | FDF3E0 |
| Important | ● | D4487A | FDEDF3 |
| Caution | ■ | C62828 | FDECEC |

Use at most one callout per page. See the rule in `SKILL.md` for when one is
justified.

## Quotes, rules, notes

- Quote: Inter 10 pt, 3F3F46, fill FAFAFA, a 3 pt bar in D4D4D8, a 12 pt indent
  and a light opening mark in Georgia 22 pt, A1A1AA.
- Horizontal rule: a thin E4E4E7 line with 8 pt of space.
- Footnotes for side facts, person chips for people, date chips for dates and
  rich-link chips for Drive links, where the tool supports them.
- A Word file uses half-inch to one-inch margins and a footer with the title on
  the left and page N of M on the right.

## Pageless Docs

A pageless Google Doc draws text in a column set by each reader's own Text
width setting, narrow by default at about 516 pt. Size tables and images to
that width so they sit flush with the text. Never change the user's own Text
width setting and leave it changed.
