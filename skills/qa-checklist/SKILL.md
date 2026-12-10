---
name: qa-checklist
description: Writes a cited QA checklist (test plan) for a feature or PR from its diff, spec, plans, owner feedback and guides, with rows a person or an agent can run and record. Use before a merge or team review, or for "what should I test". Not for a PR body or a done verdict.
allowed-tools: Read, Grep, Glob, Bash, Write, Agent
user-invocable: true
argument-hint: "<pr number | branch | feature name> [--for human|agent|all|pm] [--out <path>] [--run] [--publish]"
---

## Brief

A QA checklist is one markdown file of test rows for a single feature or pull
request. Each row says what to do, what should happen, who can run it, how, and
which document or line of code the expectation comes from. It exists because the
checks an owner ends up doing by hand are usually written down somewhere already
(a spec, a review comment, a ruling, a deferred item) and nobody gathered them into
one list before the work was called ready.

## Step 0

Read `~/.claude/skills/GUIDELINES.md` (or the project's `.claude/skills/GUIDELINES.md`
when one exists). Read the `## qa-checklist:` entries in the project's
`.claude/skills/runtime-notes.md` when it exists, otherwise in
`~/.claude/skills/runtime-notes.md`: that is the file the ledger step writes to.

## Usage

```
/qa-checklist 125                      a PR in the current repo
/qa-checklist feat/export-builder      a branch, compared with the default branch
/qa-checklist "load sheets"            a feature by name, located by search
/qa-checklist 125 --for agent          only rows an agent can run and prove
/qa-checklist 125 --run                write the file, then run the agent rows and fill their results
/qa-checklist 125 --for pm             the short product checklist a product manager runs (see Product checklist)
/qa-checklist 125 --for pm --publish   also publish it as a Google Doc
```

| Argument    | Meaning                                                                                  |
| ----------- | ---------------------------------------------------------------------------------------- |
| target      | PR number, branch, or a feature name                                                     |
| `--for`     | `human`, `agent`, `all` (default) or `pm`                                                |
| `--out`     | where to write; default is the repo's own place for test docs (see Output)               |
| `--run`     | after writing, execute the rows an agent can run and record evidence                     |
| `--publish` | with `--for pm`: publish the file as a Google Doc through `/gdoc` (see Product checklist) |

The full checklist (`all`) is the engineer's record, with a source for every row. The
product checklist (`pm`) is a second, much shorter file written from it for someone
who will click through the feature. When the owner asks for a checklist "for the PM",
"for the team" or "to share", that is `--for pm`; write the full one first, or reuse
it when it exists.

## Sources

Gather before writing a row. Record each source in the file's Sources table with its
path or link, and record the kinds looked for and not found.

| Source                          | Where to look                                                                                                                                                                                                                                   |
| ------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| The change                      | `gh pr view <n> --json title,body,files,baseRefName,headRefOid`; `git diff --stat <base>...<head>`; the routes, pages and migrations it adds                                                                                                    |
| What was asked                  | a PRD or spec under the repo's docs; the issue or ticket; the PR body; the goal line and acceptance rows the work started from                                                                                                                  |
| How it was planned              | plans and audits the agent wrote (`.claude/output/`, plan files, the build log)                                                                                                                                                                 |
| What the owner said             | feedback ledgers; callout rows (`<project>/.claude/callouts.jsonl`, read with `~/.claude/scripts/callouts/callouts.sh`); `gh pr view <n> --comments`; the project's memory files; rulings quoted in checkpoints                                 |
| Review findings                 | `gcc-gh review <n>` for findings and their answers; adversarial or skeptical review reports under `.claude/output/`                                                                                                                             |
| What the agent promised or left | checkpoints (`_*.claude.md`): standing constraints, caveats, lines marked UNCONFIRMED, deferred findings                                                                                                                                        |
| Accepted surfaces               | parity ledgers and "must survive" lists; frames named in checkpoint constraints; frame folders under `.claude/output/` or the session's screenshot folder                                                                                       |
| Guides                          | the repo's CLAUDE.md and its UI or code standard; then `~/.claude/rules/00-index.md` and `~/.claude/conventions/`, picked by what the change touches. For Versable UI: `versable-builder/docs/ui-categorical/patterns.md` and the kit's exports |
| Existing tests and test docs    | a how-to-test file for the feature, e2e and smoke scripts, the test names in the module's test file                                                                                                                                             |
| Environments                    | the repo's CLAUDE.md for how to run it, where previews live, and which migrations are pending                                                                                                                                                   |

For a large change (more than about 40 files), read sources through at most three
read-only seats split by source kind, following `/subagent`. Each returns facts with
citations, never rows. Row writing stays with the main agent.

## Areas

Walk every area. An area yields rows only when this feature has something for it;
an area with no rows is named in the coverage table with the reason. The middle
column is what to look for, not rows to copy.

| Area                     | What to look for                                                                                                                                                                                | Usual runner                 |
| ------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------- |
| Happy paths              | every route from entry to the outcome the feature exists for, one row group per path, walked end to end                                                                                         | either                       |
| Deviations               | back, cancel, close and reopen, change an earlier value mid-flow, reload, a second tab                                                                                                          | either                       |
| Edge inputs              | none, one, many, the largest real case, malformed or wrong-type input, missing data, duplicates, very long text                                                                                 | agent                        |
| States                   | loading, empty, error, saving, read-only, each disabled control and the reason it shows                                                                                                         | either                       |
| Roles and views          | each role or permission level; each alternate view or language the app has                                                                                                                      | either                       |
| Data integrity           | what is written and where, undo or rollback, concurrent edits, a file's round trip through the feature and its native app                                                                       | agent, human for native apps |
| Accepted surfaces        | everything the owner already approved, checked against its last accepted frame                                                                                                                  | agent                        |
| Visual defects           | wrap, clip, overflow, spacing, cursor, transitions, both themes, each breakpoint, siblings that should match. Take the catalogue from `/ui-categorical-check`; cite it rather than restating it | agent, human for motion      |
| Patterns and conventions | a hand-built control where the kit or a sibling has one, a rule in the repo's or the house's guides that the change touches, leftovers from earlier rounds                                      | agent                        |
| Copy                     | short, a state and not a sentence about it, no internal codes or raw values, one name per concept                                                                                               | either                       |
| Keyboard and access      | tab order, focus, Escape, labels, contrast                                                                                                                                                      | agent                        |
| Deploy and migration     | order of code and migrations, what the page does before a migration is applied, rollback                                                                                                        | human                        |
| Open and deferred        | each UNCONFIRMED line, deferred finding and known caveat, as a row that would settle it                                                                                                         | either                       |
| Not built                | what was asked or discussed and left out, so a reviewer does not hunt for it                                                                                                                    | none, listed only            |
| Agent's suggestions      | checks no source asks for; kept apart and labelled                                                                                                                                              | either                       |

## Rows

One table per area, rows numbered within it (`HP-3`, `ST-2`).

| Column      | Content                                                                                                        |
| ----------- | -------------------------------------------------------------------------------------------------------------- |
| ID          | area prefix and number                                                                                         |
| Step        | what to do, in plain words, one action or one short sequence                                                   |
| Expected    | the observable result, specific enough that two people would agree whether it happened                         |
| Who runs it | `human`, `agent` or `either`; add `writes` when the step changes stored data                                   |
| How         | the URL, command, file or account to use; a command here has been run once or is marked `UNCONFIRMED: not run` |
| Source      | a citation that resolves: `path:line`, a PR comment link, a ledger row, a spec section                         |
| Result      | left empty; filled with pass, fail or blocked, the evidence, and the environment it ran in                     |

Rules for rows:

- A row with no source is dropped, or moved to Agent's suggestions. An invented
  expectation is never presented as a requirement.
- An owner complaint becomes a row in the owner's terms, citing where they said it.
  When the same complaint was raised more than once, the row says so.
- A row for an agent names the evidence a run must leave: a frame path with state,
  width and theme in its name, a command's exit and summary line, a row count. "Looks
  right" is not an expected result.
- A row for a person takes under two minutes and needs no setup the file does not give.
- A row that needs a state today's data lacks says how to induce it.
- Rows that differ only by a value merge into one row with the values listed.
- Past about 120 rows, cut within areas by risk and list what was cut.

## Output

The reader is a teammate or the owner running the rows before a merge, who has not
seen this skill. Read `~/.claude/conventions/doc-writing.md` before writing the file.

Find the repo's convention first: an existing how-to-test file, a numbered docs
series, a `docs/features/<name>/` folder. Follow the nearest sibling's name and front
matter, and add the new file to the docs index its siblings are listed in. Without a
convention, write `docs/qa/<feature>-qa-checklist.md`. Outside a repo, or when `--out`
is given, write there.

Order of the file:

1. Front matter matching the repo's docs, with the target, the commit it was written
   against and the date.
2. Two or three sentences: what the file is, what the feature is, where to open it,
   and what a tester needs (account, preview link, sample file).
3. Sources table.
4. One table per area.
5. Coverage: area, row count, how many each kind of runner can take, and for an area
   with no rows the reason.
6. Could not derive or left out.

Links are relative inside the repo and absolute outside it. After writing: read each
citation's target to confirm it resolves, run
`python3 ~/.claude/scripts/style/prose-lint.py <file>` and
`npx prettier --write <file>`, and render it once (`glow <file>` or `bat -l md <file>`).

## Product checklist

Written for a product manager who runs the checks by hand and reads nothing else.
The test for every line: can they do it and know for certain whether it passed,
without asking anyone? A shorter copy of the engineer rows fails that test. Decide
what a product manager needs to learn from each area, then write the fewest checks
that prove it. Around 30 to 40 checks for a large feature.

Order of the file:

1. **Scope.** The feature name, the PR link, the PRD or spec link when one exists, and
   the address to test on. Nothing else.
2. **Contents.** The areas, each linked, with its check count. This is the only summary.
3. **Preflight Checklist.** The accounts needed and the test files, terse. Every file
   named is a link to the file itself (the shared drive the team tests from), never a
   bare name. A file with no link is left out, with the checks that needed it.
4. **One block per area.** Each opens with two labelled lines, `Account: <which login>`
   and `Prerequisite: <state or earlier check needed>`, then a table of ID, check,
   steps and expected. IDs are the area letter and a number (`A4`, `C3`).

What it never has: time estimates, a "not covered" list, known issues, how to record a
result, priorities, a Result column or any empty cell to fill in, a sign-off table,
"reporting a problem", citations or source ids, sentences that set a scene ("Start on
the Load sheets page"). Those belong in the engineer file or nowhere.

Rules for checks:

- Tie a check to a real file or record where one exists ("the Alliance file's header
  is found below its title rows"), so the expected result is a fact about that file.
- Quote on-screen text only after finding it in the code or on the page.
- Where the sources disagree on what should happen, leave the check out and tell the
  owner which two sources disagree. Never pick one silently.
- A check must not depend on a layout the owner has not settled. Describe the outcome,
  not the step order of a screen still under review.
- When one area's checks need another area's to run first, say so in `Prerequisite`.

Have a seat that did not write the full checklist draft it, given the owner's words and
this section, then read it as the product manager would and cut what still reads as
filler. Save it beside the full checklist, with the same naming.

`--publish`: publish through `/gdoc` into the Drive folder the project's memory names
for QA checklists (a `reference_*` memory). With no such memory, ask for the folder
once and offer to save it. After publishing, read the document back: headings in
order, each table's rows and columns equal to the source, links pointing at the same
targets, and a PDF export looked at for clipped or unreadable tables. Report the
link, and say plainly that in-document contents links do not jump in Google Docs
unless that was fixed. Publish only when the owner asked for it or passed `--publish`.

## Running the rows

With `--run`, execute the rows marked `agent` or `either` in order and write the
evidence into Result.

- Run only against a local server, staging or a PR preview. A row marked `writes`
  runs only where its data can be thrown away; anywhere else it stays unrun until the
  owner says so.
- Frames come from whichever browser tool the session has (Playwright or Chrome
  DevTools). Read each frame before recording a pass. With no browser tool, visual
  rows are recorded as blocked with that reason.
- Stop filling at the first failure that makes later rows meaningless, and report
  failed rows first.
- A failure is recorded and left; fixing it is separate work.

## Boundaries

- It writes the checklist file and, with `--run`, evidence files in scratch. It does
  not edit product code, commit, push or post to the PR. It sends a file off the
  machine only through `--publish`.
- It does not judge the feature ready (`/validate` routes that question). It lists
  what would show it.
- It does not record new owner findings (`/callouts` does); it reads them.

## Validation

Judged on whether the rows are the ones the owner would otherwise have had to think
of, and whether each can be run as written.

1. Source grounding: every row outside Agent's suggestions has a citation. A seat, or
   the author reading each cited path and line, finds none dead. Pass is zero dead
   citations.
2. Recall against the owner: sample ten owner complaints or rulings from the sources;
   each maps to a row. Pass is nine of ten, with the missing one listed under left out.
3. Runnable: pick five agent rows at random and run them exactly as written. Pass is
   five runs that end in pass or fail with the named evidence, none that end in "could
   not tell".
4. Product checklist only: `rg -n -i "result|sign-off|estimate|not covered|how to record|reporting a problem" <file>`
   finds no section or column of that kind, every file in Preflight is a link, and
   every area block opens with `Account:` and `Prerequisite:`.

## Runtime notes and ledger

Prepend an entry headed `## qa-checklist: <what was run> · <date time>` via
`bash ~/.claude/skills/shared/prepend-runtime-note.sh qa-checklist <entry.md>` when the
run taught something (a source kind that was missing, an area that never yields rows).
Then `bash ~/.claude/scripts/skill-log.sh record qa-checklist --task "<target>" --outcome unknown --corrections 0 --note "rows=<n> sources=<n> dead=<n> run=<yes|no>"`.
