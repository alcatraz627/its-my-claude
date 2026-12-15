---
name: acceptance
description: Writes strict acceptance criteria from a plan or stated conditions before a build, audits whether they cover what people will care about, or tries to break built work against them, UI and flows above all. Use before any large build and again once it runs. Not a tester's list (/qa-checklist).
allowed-tools: Read, Grep, Glob, Bash, Write, Edit, Agent
user-invocable: true
argument-hint: "write <plan file or conditions> · validate <criteria file> · check <criteria file> [url] [--out path]"
---

## Brief

Acceptance criteria are statements that must be true of finished work, each with a way
to prove it false, kept in one file. They are written before the build by someone other
than the builder, so "done" is judged against the plan and people's standards instead
of against whatever got built. `write` makes the file, `validate` looks for what it
forgot, and `check` tries to break the built work with it.

## Step 0

Read the project's `.claude/skills/GUIDELINES.md` when one exists, otherwise
`~/.claude/skills/GUIDELINES.md`, and say which in one line. Read the `## acceptance:`
entries in the runtime notes beside it (project first, else global), because that is
the file the ledger step writes to.

## Usage

```
/acceptance write docs/plan/portal-spec.md          criteria from a plan or spec
/acceptance write "exports must never lose a row"   criteria from conditions in words
/acceptance validate docs/plan/portal-acceptance.md audit the criteria, not the work
/acceptance check docs/plan/portal-acceptance.md http://localhost:4100
```

The usual order is write, validate, build, check. Auditing before the build is the
cheap moment to find a missing row.

## Who runs each mode

The builder does not write, audit or check its own criteria. Dispatch seats through
`/subagent`'s Compose and Land sections. A seat that was itself given this skill as its
brief does the work directly and dispatches nobody.

| Seat | Model | Effort | Reason |
|---|---|---|---|
| write | opus | high | Seeing what a plan leaves unsaid is judgment, and a missed row costs a build round |
| validate | opus | high | The same judgment, from a seat that did not write the file |
| check, the rows | sonnet | high | The rows say what to try. The work is running many of them patiently |
| check, the unscripted walk | opus | medium | Noticing what no row covers is judgment again. Skip this seat when the work has no screens or flows |

Split the rows into parallel seats only when the groups do not share data, and give
each seat its own browser context.

## Writing the criteria

**Gather.** Read the plan in full, then what surrounds it: the owner's own words about
this work (the request, review comments, callout rows, project memory, rejected earlier
versions), the design it must agree with, what it replaces, and the house and repo
rules for this kind of work. For screens that means `~/.claude/conventions/ui-brief.md`
and the project catalogue that `/ui-categorical-check` names.

**Ask only when an answer changes the rows.** If two readings of the plan would give
different criteria and neither is a safe default, ask in one message, at most three
questions, each with a drafted answer. For everything else take the reading that would
fail more builds, and mark the row's source `assumed`.

**Write from general to specific**, in four sections:

1. **Overall.** Each job the work exists for can be finished from its real starting
   point. Nothing that worked before was lost. It runs from a clean start. The owner's
   stated dislikes do not appear.
2. **Promises.** At least one row for each thing the plan says will be true. A plan
   sentence with no row is either untestable, and the file says so, or forgotten.
3. **Checks by form.** What this kind of work needs, from the table below. One plan
   often has several forms.
4. **Edge cases.** What the plan does not mention, from the list below the table.

| Form | Questions to walk |
|---|---|
| Screen | What can a first reader say in ten seconds? Does hierarchy hold with real data? What does each region show in every state, theme and width? What does each control do when pressed? Cite the defect catalogue rather than copying it |
| Flow | Where does it start, finish, and prove it finished? What happens on back, cancel, reload, deep link and second tab at each step? What is kept after a failure? |
| API or service | What is the shape and status of each outcome? Who may call? What of invalid, repeated and concurrent calls? What is recorded? What if a dependency is slow or down? |
| Data or migration | Do counts and totals agree before and after? Which rows fit no rule? Is it safe twice? Can it be undone? Does old code work on new data? |
| Command or script | What are the exit codes, the output to a pipe, and the result of bad arguments, a stop halfway, and nothing to do? |
| Agent or model behaviour | Is the instruction obeyed on inputs it was not tuned on? Does it refuse too much or too little? Do repeated runs agree? |
| Document | Who can act on it alone? Is every claim traceable? Does it contradict its sources? |

Edge cases to walk: none, one, many, the largest real case; wrong type, person or
order; the same action twice, and two people at once; stopped halfway; out of date; a
limit exactly reached and just passed; time zones and expiry; hostile input; a
dependency that is slow, down or wrong. Write a row only where this work has the case,
and name in one line the cases that do not apply.

## Row format

| Column | Content |
|---|---|
| ID | Section letter and number |
| Requirement | One observable statement, with a number or a named thing wherever "good", "fast" or "clear" would otherwise sit |
| Procedure | The steps, command or frame a stranger would use, including how to bring about a state today's data lacks |
| Failure | The specific result that counts as broken, so a near miss is not argued into a pass |
| Level | `must` blocks done. `should` is reported, and blocks only when the owner says so |
| Source | Plan section, the owner's words, a rule, or `assumed` |

A row earns its place by these tests:

- **Lazy build.** Picture the cheapest build that passes this row and would still annoy
  the people it is for. If one exists, tighten the row until that build fails. "The
  list has filters" passes with a menu that does nothing.
- **Two strangers.** Two people running it would reach the same verdict.
- **It can fail.** Something nameable would turn it red.
- **One fact.** Two facts joined by "and" hide which one failed, so split them.
- **Taste gets a row too**, as a comparison, a measurement, or a question to a reader
  with a stated pass ("someone who has not seen the page names its purpose from the
  frame alone").

Merge rows that differ only by a value. Cut a row whose failure nobody would mind. Past
about 120 rows, cut by risk and list what was cut.

**The file.** Read `~/.claude/conventions/doc-writing.md` first; the reader is whoever
runs the rows without having seen the plan. Write it beside the plan as
`<plan name>-acceptance.md`, where the repo keeps such files, or at `--out`. If the
file exists and this run did not create it, confirm before replacing it. It opens with
what is being accepted, the sources read, the assumptions made, and what was left out
with the reason. Then run `python3 ~/.claude/scripts/style/prose-lint.py <file>` and
`npx prettier --write <file>`, and print its absolute path.

**Once the build starts the file is frozen.** The builder may say a row is wrong. A row
is changed or dropped only with the reason written in the file, and a `must` only on
the owner's word.

## Auditing the criteria

The question is whether these rows would catch what people will be unhappy about.

1. **Before opening the file,** read the request, the plan, and past complaints about
   this work and work like it. For the owner, and for each kind of person who will use
   the result, write down what they would check first, what would anger them, and what
   they would assume without saying.
2. Open the file and match that list against it. Each unmatched item is a gap.
3. Run the lazy build test over all `must` rows together: describe the worst product
   that passes every one. Whatever is wrong with that product is a gap.
4. Mark rows that cannot fail, that two people would judge differently, or that nobody
   would care about.

Report gaps first, each with a row ready to paste, then weak rows with a replacement,
then rows to cut. Say plainly whether the criteria are good enough to build against.
The main agent applies the changes and notes them in the file.

## Checking the work

The seat's job is to break the work, so a pass is what is left after trying.

1. Start from a clean run of the real thing. Record the commit, address, data and
   account used. Never run a row that writes against production or data that cannot be
   thrown away; record it `blocked` with that reason.
2. Take `must` rows first. Follow the procedure, then try two nearby variations that
   could make the statement false: another record, another size, the other theme, a
   second press, a reload.
3. Use what fits the form: whichever browser tool the session has for screens and
   flows, requests for a service, queries and counts for data, the command itself for a
   script, repeated runs for a model. With no browser tool, screen rows are `blocked`.
4. For screens, capture frames named for their state, width and theme, and write what
   is on each one before judging it. Run the mechanical checks of the project's
   `/ui-categorical-check` catalogue as well, and cite findings by class.
5. The unscripted walk: go through each flow end to end as a person with that job in
   mind, without the rows in view, and note every hesitation, dead end and surprise.
   Anything broken that no row covers is reported under "Not covered", with the row
   that would have caught it.

Verdicts are `pass`, `broken`, `blocked` (with what is missing) or `bad row` (with the
reason). Each carries its evidence: a frame path, a command with its output, a file and
line. A row that was not run is never a pass.

Results go in a separate file beside the criteria, `<name>-check-<YYYYMMDD-HHMM>.md`,
broken `must` rows first, so the criteria stay unchanged between runs. Frames go in the
project's `.claude/output/` by absolute path, or `~/.claude/assets/reports/` when the
project is the gcc.

## Boundaries

- `check` and `validate` change nothing in the product. Fixing is separate work.
- `/acceptance validate` audits the criteria. Whether the work is ready is `/validate`.
- `/qa-checklist` is written after a change, from its diff, for testers. The two share
  the edge vocabulary, so a change to one list is made in both.
- A broken row stays in the check file. A complaint the owner makes goes to `/callouts`,
  and into the criteria as a new row.

## Validation

Efficacy dimension: how little people find wrong after a build that met its criteria.

1. Each run, structure: every row has six filled cells, no ID repeats, at least one row
   is `must`, and no Requirement cell rests on "good", "fast", "clear", "intuitive",
   "properly" or "as expected". Read the hits of
   `rg -n -i "good|fast|clear|intuitive|properly|as expected" <file>` by column.
2. Each run, the rows can fail: in a throwaway copy of the work, break three `must`
   rows on purpose and run them. Pass is three `broken` verdicts.
3. At the owner's next review: sort each complaint into caught by a row, missed by
   `check`, or had no row. Pass is none missed, and at most one in five with no row.

## Runtime notes and ledger

Print the completion box from GUIDELINES with its `covered` and `skipped` row, naming
the rows that were not run. Print two to six insights, and prepend a `## acceptance:`
entry via `bash ~/.claude/skills/shared/prepend-runtime-note.sh acceptance <entry.md>`
when the run taught something (a complaint no row foresaw, a form missing from the
table). Then
`bash ~/.claude/scripts/skill-log.sh record acceptance --task "<mode> <target>" --outcome unknown --corrections 0 --note "rows=<n> must=<n> gaps=<n> broken=<n>"`.
