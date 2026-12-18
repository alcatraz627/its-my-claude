---
brief: Writing is a UI surface with an audience. Identify the reader (human for comments/docs/PRs, agent for internal notes) and write meaning-first, never default-LLM register.
triggers:
  - topic:docs-work
  - topic:pr-description
  - topic:writing
  - phrase:"PR description"
  - phrase:"commit message"
  - skill:commit
  - skill:readme
  - skill:write-docs
related: [rules/comments.md, rules/pushback-and-self-criticism.md, conventions/doc-writing.md, rules/machine-token-where-human-words-belong.md]
paths:
  # scoped (gcc-map v4 rec 7, owner D5a, 2026-09-05): the depth here (the tells
  # catalogue, the fresh-reviewer step) is for authoring docs. Chat-reply register
  # stays covered every session by the CLAUDE.md brief plus the prose-smell Stop hook.
  - "**/*.md"
  - "**/*.mdx"
  - "**/README*"
  - "**/*.txt"
tier: 2
category: rules
updated: 2026-09-05
stale_after_days: 120
---

# Audience-aware writing: identify the reader, write meaning-first

Writing is a UI surface, not a transport for facts. Before writing any prose, name
the reader and write so they derive MEANING first and facts second. The failure
this prevents: treating writing as a dump of correct facts, so structure and
decoration substitute for plain human phrasing (default-LLM register).

Graduated from atone `ai-smell-prose-against-stored-voice` (S3, `mist-20260619-194539-c9`);
RCA at `~/.claude/atone/rca/mist-20260619-194539-c9.md` carries the full pattern
catalog (verbatim examples plus human-voice rewrites).

## Identify the audience first

- **Human reader** (comments, docs, READMEs, PR descriptions, commit messages, any
  user-facing message). A PR description counts as docs. Write in a human voice:
  plain sentences, the point first, value before mechanism. This is where AI-smell
  does the most damage, because the user reads tone as a UI surface.
- **Agent reader** (internal gcc/claude notes, RCAs, runtime-notes, WAL,
  checkpoints). Dry and factual is fine, but it is still a surface a future agent
  reads to derive meaning first and facts second. Lead with the takeaway, then the
  detail. Terse is not structureless.

Both audiences want meaning-first. The variable is register, not whether meaning
leads. And "human" is not one register: a developer skimming a PR or changelog
wants dense, code-referenced, scannable text (file:line, flags, numbers, commit
names), while a non-engineer reading a guide wants prose. Match the register to the
specific reader. Three overcorrections fail the same way: a warm narrative essay
(it reads as feelings, not engineering), telegraphic Label:fragment prose, and the
coddling register (below). Aim for plain writing at the reader's altitude.

### The third overcorrection: the coddling register

Plain sentences are right for a non-engineer reader and wrong for a developer or an
agent. Written for them, plain turns into explaining to a beginner: second-person
narration with no command, number or path ("You have two ways to make images"),
reassurance ("Don't worry", "It's fine"), sentences that announce the next part
("Things to know:", "the next section tells you"), and paragraphs that restate the
table beside them. The owner, 2026-11-20, on an image-kit README and its agent
guide written that way: "ARE YOU WRITING LIKE YOU ARE CODDLING ME AS A KID"
(atone `ai-smell-prose-against-stored-voice`, its 16th recurrence; the doc check
had pushed plain sentences at every doc, so an obedient agent wrote them for
developers too).

Before saving a doc, name its reader in one word and write that register:

- **Developer or agent (the default for repo docs):** dense reference. Commands,
  numbers, paths, file:line, ids, table rows and fragments. Cut any sentence that
  only narrates or reassures; a fact goes in a table row or a command with its flag.
- **Non-engineer:** plain sentences, the point first, terms explained once.

Put the reader in the frontmatter (`reader: <who>`). `scripts/hooks/doc-voice-gate.py`
reads it: a developer or agent reader gets no push toward plain prose and fails on
the coddling register, a non-engineer reader keeps the plain-sentence pushes, and
every message names the reader before it says to rewrite.

Owner ruling, 2026-10-22: proper sentences by default; terse fragments, bullets
or tables where a section shows a lot and the reader skims, but "if the fragments
themselves are overflowing word slops that defeats the purpose". Added words earn
their place too (`personas/doc-writer.md`).

## Put it into action (the human-reader checklist)

Scan a draft for a human and cut these tells before sending:

- **Em-dashes.** Budget zero. Use commas, periods, parentheses, or "and".
- **Label:fragment rows** ("Must change: nothing required"). In prose a human writes a
  sentence; reserve `Label:` for genuine key/value data. UI surfaces are the exception,
  where terse rows help: mark the label by weight, brightness or an icon, not a colon,
  and in text-only output use one short capitalised word as a visual pin (`DONE`, `WAIT`).
- **Over-bulleting and bold-spam.** If every line is a bolded bullet, nothing is
  emphasized. Prefer prose; cap bold near one phrase per message.
- **Decoration as rigor.** No star insight boxes, traffic-light or section emoji to
  perform thoroughness. (The Explanatory output style's ★ blocks are exempt when
  they carry something not already in the reply or a file written this turn,
  the same boundary `dense-briefing-direct-answer.md` draws. The emitter emoji in a
  `conventions/callout-boxes.md` box is part of that box's anatomy, not decoration.)
  See [[pushback-and-self-criticism]].
- **Distrust after a settled decision, and reporting gossip.** If the user explicitly
  confirmed a call, do not re-file it as a "blocker" or "confirm this". Say it once if
  a doc needs the update, then drop it. The same goes for anything the reader already
  has or did not ask about: re-reporting last turn's result, which hooks fired, what a
  sub-agent was told, the steps taken to get here, side events nobody acts on. Report
  what changed and what is owed; leave out the rest.
- **Headlining a self-introduced fix.** A problem this same session created and then
  fixed is a side-effect found during development, not a trophy. Fold it in low.
  The stronger form: a self-correction that consumes the reply while the actual
  question goes unanswered. Correcting yourself is more comfortable than answering
  and looks like diligence; finishing the correction is not finishing the answer.
  Re-read the question after the correction and answer it
  (mist-20260820-191945-b3).
- **Narrating the draft's own history.** A doc states the current state. "The
  earlier draft got this wrong", "this replaces the first draft", "re-read at commit
  4f2a9c1", "you called this too short", "rewritten after the second review" tell a
  reader about a conversation they were not in. What changed and who asked belongs in
  the commit or PR text. Keep the fact the sentence carried, as a present-tense
  statement.
- **Dry tech instead of value.** Say what a tool does for the reader and why they
  would want it, not its module list ("composable measure/drive/logs primitives").
- **Flattery or unrequested agenda.** No "you're absolutely right" without evidence,
  no option-menus the user did not ask for. Answer and stop. See
  [[pushback-and-self-criticism]].

## Situate a status answer, not just ground it

Grounding a claim (cite the file and line, read do not recall) is covered
everywhere; situating one is not, and an answer can be entirely grounded and
still useless because it describes a plan in a vacuum. Two duties for any answer
about queued or planned work, both from mist-20260820-191945-b3, where a correct,
quoted, checked answer still failed and the owner had to come back with the
question the answer should have made unnecessary:

- **Name the constraint in force.** One line: what governs this work today, and
  is it buildable under that. A wave of planned work whose runner was ruled off
  an hour ago is not "specified in doc 71", it is "specified in doc 71 and
  currently cannot run, because the seats it runs on are off for the week".
- **A ruling made this session is the frame, not background.** Recent decisions
  feel like shared context because you were there for them; the reader has no
  such feeling. If a ruling made this session changes the answer, that change IS
  the answer. Lead with it, never bury it as preamble.

## You cannot see your own AI-smell; route the final voice pass to a fresh reviewer

The most reliable finding about AI-smell is that the author is blind to their own:
the same agent that knows every tell writes them into its own prose and does not
notice. So for any non-trivial human-facing prose (a PR description, a doc, a
changelog), after your own edit, route the final voice pass to a fresh reviewer
that did not write it (a sub-agent, or `personas/doc-writer.md`). Trust your
self-review for facts; route it for style. This is the "You cannot see your own
voice" rule in `conventions/doc-writing.md`. Exception (owner, 2026-08-18): decks
and Word docs pass on their own `lint.py` loop, with no second reviewer unless the
owner asks.

Two cheap gates come first, but neither replaces the fresh read:

- Run the mechanical find-and-flag (`conventions/doc-writing.md` §4 `rg`) plus an
  em-dash scan. Necessary, not sufficient: in the session that graduated this rule,
  a draft passed both clean while still reading as an essay, which is exactly why
  the fresh-reviewer step stays required.
- The §3 catalog there (~30 named tells: em-dash splicing, rule-of-three triads,
  bold-phrase-colon bullet armies, over-bolding, precision theater, defensive
  meta-framing) is the detailed version of the checklist above; read it for docs.

## Enforcement

Chat replies: `scripts/hooks/format-gate-stop.sh` (Stop) blocks any em-dash on its
own, and blocks on two or more prose-smell tells (decoration-emoji headers, 3+
Label:fragment rows, more than 5 bold spans, a praise opener) while policy
`gates.prose_smell` is `enforce`, the live value. Single tells, ★ boxes and
option-menu closers only get a note. Files, commits and GitHub text have their own
gates. For docs, `scripts/hooks/doc-voice-gate.py` judges the reader named in the
frontmatter (a developer when none is named): it holds a new developer or agent doc
that coddles, and any doc that narrates its own draft history, until it is rewritten
or the agent states why it stays. The full map, with mutes: `features/prose-and-voice.md`.

## The data half of this doctrine lives next door

This rule governs the prose YOU write. Its sibling,
[[machine-token-where-human-words-belong]], governs the values a MACHINE emits
that reach a person: a code, a raw scalar, a value's type, a sentinel rendered
as a name. Same principle, other direction, and the second one is easier to miss
because nothing in it reads as writing at all.

## Same root cause, other atones (reuse their notes)

- [[comments.md]]: comments are for humans first; the first sentence is
  code-agnostic. Same "name the reader" move at the function level.
- `conventions/doc-writing.md`: read the doc-writing guidelines before authoring
  docs. The "ChatGPT voice throughout" slip happened when they were skipped.
- `ascii-art-tables-instead-of-gum-tools`: write source, not rendered output. Another
  wrong-surface-for-the-reader slip.
- `literal-request-over-intent`: serve the intent (meaning), not the literal text.

## Diagnostic signal

You are about to send prose to a human and it contains an em-dash, a Label:fragment
row, a star or emoji decoration, a re-raised settled decision, or a tool described
by its architecture. Rewrite it plain first.
