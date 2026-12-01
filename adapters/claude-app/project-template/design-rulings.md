# Design rulings: one section per app

This file is append only. A ruling is something you decided about how an app
looks or behaves: a width, a color rule, where a label sits, what a chip may not
do. Claude reads the section for an app before changing that app, and at the end
of a round it hands back the new rulings as lines to paste at the bottom of the
right section. Claude cannot edit this file.

The full template (disposition, category sections, anti-patterns table,
changelog) and the rules for when an app earns a section are in the
`design-reference` skill, in `references/design-rulings.md`. This file does not
repeat them. Follow that template inside each app's section.

## Format

- One `## <App name>` section per app. Add a section only when you have
  reviewed that app at least twice and your feedback keeps generalizing.
- Under it, one bullet per ruling: `- <ruling> (YYYY-MM-DD)`.
- A rule that applies to every app belongs in your profile, not here.
- Start a new section from what you have already said about the app (earlier
  chats, pasted notes, screenshots), not from taste.

---

## <App name>

### Disposition
<What this app is for, in a paragraph, and the two or three consequences everything else follows from.>

### Rulings
- <ruling> (YYYY-MM-DD)

### Changelog
- YYYY-MM-DD: <ruling added or changed>
