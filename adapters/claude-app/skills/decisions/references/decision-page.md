# Decision page

Used by the `decisions` skill when the questions are more than three, or have
images, groups or options that need a reason. The page is an artifact the user
skims, flips what is wrong, and copies one compact string from.

## Contract

- Every row is pre-answered. The recommended option is selected on load.
  Untouched means agreed, and the intro says so.
- Every row has two or more radio options and exactly one recommended.
- Every row has a one-line `read` (Claude's reasoning) and an optional note
  box. Say what a row blocks when it blocks work.
- Rows that belong together share a `group`, with a one-line context for the
  group.
- The page ends with a free-text box. The note is the ruling and the pick is
  shorthand, so note boxes are roomy (at least three lines) and never hidden.
- A visual choice shows the images first, above the options.
- Light and dark both work, and the layout holds at phone width.

## Answer string

The Copy answers button produces:

```
1b 2a
3 note: only if the vendor confirms in writing
notes: anything else, one line
```

First line: only the picks that differ from the recommendation, as row number
plus letter. If nothing changed it is `ok`. Then one `N note: ...` line per
noted row, then `notes: ...` for the end box. A bare `1b 2a 3 note: ...` typed
by the user is read the same way. Parse leniently, and if one row is
ambiguous, ask about that row alone.

## Build steps

1. Copy `references/decision-page-template.html`.
2. Replace only the `CONFIG` object: title, intro, groups, decisions. The rest
   of the file is behavior that was already checked.
3. Check before handing over: one `rec: true` per decision, no two options with
   the same code, row ids unique. Open the artifact and read it as the user
   would, in light and dark.
4. Tell the user what to do in one line: skim, flip what is wrong, press Copy
   answers, paste the string here.

## Limits

An artifact may not be allowed to post the answer back into the chat, so the
Copy button is the supported path. If the clipboard is blocked, the page
shows the string in a box to select and copy by hand. UNCONFIRMED: whether a
given chat surface lets the page message Claude directly.

## Applying the answer

Read the string, apply every changed row and every note, treat untouched rows
as agreed, and report item by item against what was ruled. A note that
contradicts its pick wins, because the note is what the user meant.
