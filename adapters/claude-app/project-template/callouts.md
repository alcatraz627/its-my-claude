# Callouts: defects you called out, and whether they are still fixed

This file is append only. Every defect you point out in a review becomes a row,
in your words, with a check anyone could run. Before Claude says "done" on a
surface it re-runs every open row and appends the result to the log. Only you
retire a row. Claude cannot edit this file, so it hands back lines and you
paste them at the bottom of the matching table.

## Format: a row

One table row per defect, grouped under a `## <surface>` heading. A surface is a
page, file, document or feature. Ids continue across surfaces (C1, C2, C3).

| id | category | your words (verbatim) | check a stranger could run |
|---|---|---|---|

Categories: `visual`, `literary`, `technical`, `behavior`.

## Format: a log line

One line per event, under the surface's log. The current status of a row is its
last log line. No line for a row means `open`.

```
YYYY-MM-DD | C<n> | claimed | what Claude changed
YYYY-MM-DD | C<n> | pass | the evidence: what was run or looked at, and the result
YYYY-MM-DD | C<n> | fail | the evidence
YYYY-MM-DD | C<n> | unconfirmed | why Claude could not run it, and what you can do to
YYYY-MM-DD | C<n> | retired | your words, verbatim
```

`claimed` is not `pass`. A row is only clear when its last line is a `pass` that
came after the last `claimed`. Only a line you authorized can say `retired`.

---

## Example surface (delete this section when you add your first)

| id | category | your words (verbatim) | check a stranger could run |
|---|---|---|---|
| C1 | visual | "the status chips are too loud" | Open the page in dark and light, look at the chips: none should use a filled color |

Log

```
2000-01-01 | C1 | claimed | chips changed to outline style
2000-01-01 | C1 | pass | opened both themes, chips are outline only
```
