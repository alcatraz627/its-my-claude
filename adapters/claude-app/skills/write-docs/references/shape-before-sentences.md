# Shape before sentences

Fix a hard-to-read doc by changing its shape, not by trimming words. Pruning
word by word keeps the wrong shape and hides the symptom.

## Six habits

1. Name one reader and their first question. The opening two sentences answer
   it.
2. Write in three layers: what is true and what to do, then how it works, then
   a `## Sources` section for ids, file and line pointers, commit hashes and
   dates. In a Google Doc there is no Sources section, so those pointers go in
   the Notes links or beside the claim they support.
3. Say what a thing does, then where it lives.
4. One idea per unit. A paragraph makes one point, a bullet states one fact, a
   cell holds one value.
5. Translate agent codes (S3, A4, D2, CR-8) into what they mean. Keep a code
   only where a reader looks it up.
6. Pick the shape first: a table for items that share attributes, numbered
   steps for order, a section for anything over three sentences.

## Size signals

Restructure when one trips: a sentence over 35 words, a paragraph over 120
words, a bullet with two sentences, a cell with a full clause, a section over
500 words, a page over about 2,000 words. To check a draft in the sandbox,
count words per sentence and paragraph with a short script and list what trips.

## Symptom to move

| Symptom | Move |
|---|---|
| Dense paragraph | Split by layer: the claim stays, the mechanism becomes steps, evidence goes to Sources |
| Long table cell | Short value in the cell, explanation in a subsection named after the row |
| Semicolon or dash chain | One clause per sentence, or a list when the clauses are parallel |
| Sentences that only name code | One sentence on what it means, then a table: what it is, where it lives |
| History of rulings and dates | Today's rule, one "why" sentence, the history in Sources |
| Two readers on one page | Split the page, or give each reader a section that opens by naming them |

Never pass a check by deleting a fact, or by swapping one splice mark for
another.

## Worked examples

**A dense paragraph, split by layer.** Before:

> There is also a backend admin concept that lives on the Python side and is
> decoupled from the frontend concept. The backend treats any session whose
> `team_id == Config.ADMIN_TEAM_ID` as admin (`backend/api/auth.py:19`, config
> at `__init__.py:143`), which is not the same check as `@example.com`, so the
> two can drift if someone joins the admin team without a company email or
> vice versa.

After:

> The backend decides who is an admin differently from the frontend, so the two
> can disagree.
>
> - The frontend treats any `@example.com` email as an admin.
> - The backend treats any session in the admin team as an admin. That team is
>   set by `ADMIN_TEAM_ID`.
>
> Someone in the admin team without a company email is an admin to the backend
> only.

The file and line pointers move to Sources. Nothing was deleted: the paragraph
became a claim, a two-item comparison and a consequence.

**A long table cell, promoted to a section.** Before, one row of a five-column
table:

> `| MOD-03 | Module run gate | Run action passes the access and limit checks, and with a feature blocked the run refuses cleanly with a user-readable message, and credits are not deducted, and the chat card says skipped | P1 |`

After: the cell reads "Refuses cleanly when blocked", and a `### MOD-03: module
run gate` section below the table lists the three things to check, one per
bullet.

**A ledger paragraph, rewritten as today's rule.** Before:

> Per ruling D7 (2026-10-19), superseding the 2026-09-12 decision in PR #311,
> file paths are no longer followed by a period (found in 4 of 9 replies).

After:

> Never put a period right after a file path. The terminal links the path and
> swallows the period, so the link breaks.

The ruling id, both dates, the PR and the count go to Sources, where a reader
who wants the history can find them.
