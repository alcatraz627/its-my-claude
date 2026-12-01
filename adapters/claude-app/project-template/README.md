# Project template: your state, kept between chats

A chat starts from nothing, and the plugin's skills cannot hold what is yours:
the corrections you have made, the defects you called out, the rulings on an
app, where a long job stood last night. A claude.ai Project can. It loads its
files into every chat inside it, so one set of small files gives every chat the
same memory.

This folder holds five empty starter files. Each has a header that explains how
lines are added. Nothing in them is anyone's real data, and the filled-in
copies belong in your private Project, never in this repository.

## The limit to know first

Claude in chat cannot write to a Project's files. Every update is a block of
lines Claude hands back and you paste into the file. That costs you a paste per
round and buys a record that survives. The skills below are written for it:
they hand back lines to append, never a rewritten file, so a paste is a few
seconds.

## Set it up

1. In claude.ai, create a Project. Name it for what you do in it, for example
   "Workbench".
2. Add the five files in this folder as the Project's knowledge. Keep the file
   names, because the skills refer to them by name.
3. Open the Project's instructions and paste your profile text, then add this
   one line at the end:

   `At the end of a round, hand back the lines to append to the ledger files.`

4. Start a chat inside the Project. Ask Claude "which Project files can you
   see?" once, to confirm all five loaded.

## The files

| File | What it holds | How it changes | Skill that writes it |
|---|---|---|---|
| `ledger.md` | Corrections, good calls, standing directives | Append only | `ledger` |
| `callouts.md` | Defects you called out, per surface, and their re-check log | Append only | `callouts` |
| `design-rulings.md` | One section per app: the rulings you made on its look and behavior | Append only | `design-reference` (its `references/design-rulings.md` has the full template) |
| `handoff-latest.md` | The latest resume contract for a job in progress | Replaced whole each time | `handoff` |
| `glossary.md` | Your shorthand: words that mean more than they say | Append only | none, you add rows |

## The round routine

1. Work as usual. When you correct Claude hard, call out a defect or rule on a
   look, the matching skill fires and shows an entry in a code block.
2. At the end of the round, Claude hands back every entry from the round in
   one block per file.
3. Paste each block at the bottom of its file. For `handoff-latest.md`,
   select the old text and replace it.
4. Re-upload the file to the Project if your Project only accepts uploads.
   If it lets you edit a file in place, edit it there.

If you skip the paste, nothing breaks. The next chat just does not know. Claude
says "no ledger loaded, counts come from this chat only" rather than guessing.

## Keeping it small

- A ledger line that has graduated into your profile (the `ledger` skill drafts
  that line at the third repeat) can be marked `graduated` and moved to the end.
- Retire callouts only when you are satisfied. Claude never retires one.
- A glossary row earns its place when Claude misread the word once.

## What stays out

Anything confidential about a client, employer or customer. Use a separate,
private Project for work knowledge and keep these five files free of it.
