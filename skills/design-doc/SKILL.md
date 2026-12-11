---
name: design-doc
description: Writes a multi-tab design doc (Cover, standalone Proposal, deep-dive tabs) for a system or change a mixed team must decide, from a problem or a rough draft, with ideation, cross-family review and publishing. Use when asked for a design doc, RFC or proposal. Not for PR text or a build plan.
allowed-tools: Read, Write, Edit, Bash, Grep, Glob, Agent, Skill, mcp__claude-in-chrome__*
user-invocable: true
argument-hint: "<topic | draft path> [--publish gdoc,portal,pdf] [--from <stage>] [--review-first]"
---

## Brief

`/design-doc` produces one markdown design doc in a fixed shape: a Cover anyone reads in
5 minutes, a Proposal that stands alone in 15, and deep-dive tabs an engineer builds from.
It works bottom-up. It answers a question bank first, drafts the deep dives, then distils
the Proposal and Cover from them, with review seats between rounds and a closing pass over
every round's record so no decision is lost. Markdown is the deliverable; a Google Doc,
the docs portal and a PDF are publish options.

## Step 0

Read `~/.claude/skills/GUIDELINES.md` (or the project's `.claude/skills/GUIDELINES.md`
when one exists) and the `## design-doc:` entries in `~/.claude/skills/runtime-notes.md`.
Read `~/.claude/skills/design-doc/template.md` (the doc's shape and writing rules),
`~/.claude/skills/design-doc/questions.md` (the ideation bank) and
`~/.claude/conventions/doc-writing.md`.

Related skills: `/decision-wizard` and `/gated-plan` carry owner decisions, `/subagent`
dispatches every seat, `/gdoc` and `/generate-pdf` publish. `/plan` and `/build-change`
plan a change that is already decided; this skill is for deciding it.

## Usage

```
/design-doc "<topic>"                       start from a problem statement
/design-doc <draft.md>                      restructure and finish an existing draft
/design-doc <doc.md> --from <stage>         resume: ideation, deep-dives, rounds, converge, history, checks, publish
/design-doc <doc.md> --publish gdoc,portal  publish targets, once the checks pass
/design-doc "<topic>" --review-first        show each round's changes in a file and apply them on the owner's go
```

**Files.** The run folder is the newest `<project root>/.claude/output/*-design-doc-<slug>/`,
or a new `<YYYYMMDD>-design-doc-<slug>/` there (from `~/.claude`, use
`~/.claude/assets/reports/` instead). Every stage writes its record into it. The doc goes
where the owner names, else `<project root>/notes/<slug>.md`, resolved to an absolute path
first. A draft passed in is never edited: the run copies it to the doc path, and asks
before replacing a doc that already exists there.

## Ideation

Know enough to design before writing any tab. Work through `questions.md` and answer every
question yourself in `ideation.md`, one row each: the answer, its source (file:line, doc,
run, or the owner's words), a confidence and a state.

| State | Meaning | Goes to |
|---|---|---|
| answered | Evidence in hand | The tab it informs |
| assumed | The design needs it to hold | "What must be confirmed", with its check and fallback |
| owner | Only the owner can decide it | One decision surface for the round |

Ground every answer about today's system in the system itself. Batch the owner rows onto
one surface with a drafted answer each (`/decision-wizard`, or `/gated-plan` when work
cannot go on without the ruling); default the rest and list the defaults. Where an owner
row would change the design's shape, draft around it and mark the gap.

Seed tab 2 now: draft the Proposal's Premise, Goals and non-goals, and Principles from
`ideation.md`. They frame the deep dives and are finished at convergence.

## Deep dives

Write tabs 3 and up from `ideation.md`, in the shape `template.md` gives. Choose topic tabs
by what the design has. Each claim about today's system carries its source. Code examples
are complete and commented, in each language the system supports, with setup apart from use.

## Review rounds

At least two rounds, at least one of them by another model family. Each round reads the
doc and `ideation.md`, writes `round-<n>-review.md` (it names its model), and you triage it
into `round-<n>-dispositions.md`: fixed, deferred with the owner, or rejected with a reason.
Verify every finding against its file:line before acting on it.

| Round | Seat | Asks |
|---|---|---|
| 1 | Sonnet seat via `/subagent`, read-only | Contradictions across tabs, terms used two ways, gaps against `ideation.md`, readability |
| 2 | Codex, smart tier (below) | System design, failure modes, scaling, security, overengineering, the build plan, and alternatives the design did not weigh |
| 3+ | Opus seat or Codex again, as round 2's findings warrant | What round 2 left open; a fresh ideation pass when it found a missing option |

Round 2 runs Codex on the run folder, which needs no git range. Write the brief to
`round-2-task.md` (the questions above, the doc's path, `ideation.md`, the output path
`round-2-review.md`, read-only, no sub-agents), then run it in the background:

```
~/.claude/adapters/codex/bin/codex-gcc exec --no-brief --model gpt-6.2-astra -c model_reasoning_effort="high" -C <run folder> "Read <run folder>/round-2-task.md and do what it says. Write the report before you finish."
```

`gpt-6.2-astra` is today's smart tier; `python3 ~/.claude/scripts/review-lane/review-lane.py pick --tier smart`
names the current one and the fallback when Codex is held.

Before each seat, print its price line (calls × model × estimate). Over $20, ask and offer
a cheaper shape; over $50, offer to defer (`rules/contain-subagent-token-sprawl.md`).
Findings that need the owner go onto one decision surface per round.

Apply each round's decisions before the next round runs. With `--review-first`, or when
the owner asked to see a round, write the proposed changes to `round-<n>-proposal.md` and
apply them on the owner's go.

## Converging the Proposal and Cover

With the deep dives settled, finish tab 2 from them: every section in `template.md` the
design has, readable with no other tab open. A fact a reader needs to discuss the design
lives in the Proposal, linked to its detail. Then write tab 1, the Cover, from the
Proposal. When converging changes a decision, run another review round.

## History review

One Opus seat reads the run folder in order (`ideation.md`, every review, dispositions and
proposal file) plus the final doc and `template.md` "Writing", and writes
`history-review.md` with:
- a table of every disposition and owner ruling, with a found or missing column against the final doc;
- owner rulings, in the owner's words, that a later round undid;
- drift between tabs in terms, numbering or voice;
- owner formats a pass flattened (bold lead-ins, `Key:` labels, labelled bullets).

Apply its findings as targeted edits. Prose suggestions are applied one by one, never as a
rewrite of the doc.

## Checks

Run the transform first, then the checks. All checks pass before publishing.

| Step | Command | Pass |
|---|---|---|
| Transform: numbering, section lists, `[[Tab › Title]]` links | `python3 ~/.claude/skills/design-doc/tools/renumber.py <doc>` | prints `unresolved: []` |
| Doc voice | `python3 ~/.claude/scripts/hooks/doc-voice-gate.py --check <doc>` | "passes" |
| Prose | `python3 ~/.claude/scripts/style/prose-lint.py <doc>` | no new findings from this run |
| Anchors | `npx --prefix ~/Code/better-file-browser tsx ~/.claude/skills/design-doc/tools/viewer-links.mts <doc>` | exit 0 |
| Lists and tables run into text | `python3 ~/.claude/skills/design-doc/tools/check-blocks.py <doc>` | exit 0 |
| Standalone read | Cut tabs 1 and 2 (everything before `# 3.`) into `cold-read.md`; a Sonnet seat reads only that file and writes `cold-read-answers.md`: what is proposed, why, how, what it costs, what is undecided | You mark each of the five answered or a gap; a gap goes back into the Proposal |

Prettier is not run on the doc: it reflows tables and the owner's formats.

## Publishing

Markdown is the deliverable. Each other target runs only when it is in `--publish` or the
owner approves it in one line; the agent never picks one on its own.

| Target | Use when | How |
|---|---|---|
| Google Doc | People comment or read outside the repo | A `/gdoc` config with `"source": "<doc>"`, `"profile": "design"` (skips the house title and Notes checks) and tabs 3 and up in a `Deep-Dive` group. Run `--plan`, `--confirm`, `--verify`. Then read the Cover, the Proposal and one table-heavy tab in Chrome: tables flush with the text, chips shown, links open in place. On later runs, `--diff` first and carry reviewers' edits into the markdown |
| Docs portal | The team reads it beside other plans | Write `summaries.json` (tab title to one line), then `python3 ~/.claude/skills/design-doc/tools/portal_split.py <doc> ~/Code/Versable/slack-automation/docs/atlas/plans/<slug> --slug <slug> --title "<cover title>" --summaries summaries.json`. Run `uv run --no-project --with pyyaml python docs-sync/portal_test.py` and `... docs-site/scripts/assemble_test.py` in that checkout, then open a PR with the agent marker |
| PDF | It is attached or printed | `/generate-pdf <doc>` |
| Hosted Artifact | Only when the owner asks for a hosted page | `rules/no-unasked-artifact-publish.md` |

## Boundaries

- The draft passed in is never edited, and an existing doc at the target path is replaced only after asking.
- No publish target the owner did not name or approve.
- No prose rewrite of the whole doc in one pass.
- Edits made in a published Google Doc are carried back into the markdown, never overwritten unseen.

## Validation

Efficacy dimension: a teammate who reads only the Cover and Proposal can discuss the design,
and nothing decided in any round is lost. Checks:
1. **Standalone read**: `cold-read-answers.md` answers all five questions from tabs 1 and 2 alone.
2. **Carried decisions**: `history-review.md` lists no disposition or owner ruling as missing from the final doc.
3. **Mechanical**: every row in Checks passes and, when published, `/gdoc --verify` reports 0 problems.

Close the run with GUIDELINES' completion box, its `covered … skipped …` row naming the
rounds run and any publish target skipped.

## Runtime notes and ledger

Prepend a `## design-doc:` entry via `bash ~/.claude/skills/shared/prepend-runtime-note.sh design-doc <entry.md>`
when the run taught something. Then
`bash ~/.claude/scripts/skill-log.sh record design-doc --task "…" --outcome unknown --corrections 0 --note "rounds=<n> families=<list>"`.
