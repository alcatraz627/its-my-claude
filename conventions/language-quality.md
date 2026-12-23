---
brief: The evidence-based taxonomy of this account's surviving prose defects (two-split structure, verdict-first reporting, overclaim, contrastive scaffold) with worked rewrites, detection-rule splits, and the prose-lint.py tool; companion to doc-writing.md and audience-aware-writing
triggers:
  - topic:language-quality
  - topic:slop
  - topic:prose-defects
  - tool:prose-lint.py
  - phrase:"de-slop"
  - phrase:"make this plain"
related:
  - rules/audience-aware-writing.md
  - conventions/doc-writing.md
  - skills/ste-writing/SKILL.md
tier: 2
category: conventions
updated: 2026-12-18
stale_after_days: 365
---

# Language quality: the ratified defect taxonomy

What actually degrades this account's agent prose, measured rather than assumed.
Source: the 2026-07-27 pyramid sweep over 60 days of transcripts (2,106
transcripts, 32,991 assistant messages, 2.5M words), user-ratified via two
decision pages, adversarially vetted. Full artifacts and event log:
`~/.claude/style/sweep/20260727-simple-lang/`, rulings in
`vetted/p7-rulings.json`.

Lint any human-facing draft with
`python3 ~/.claude/scripts/style/prose-lint.py FILE` (stdin works). The score
is weighted violations per 100 words; lower is cleaner. One caveat before you
lint style docs: a file that quotes banned words and defect examples (this
file, the ste-writing skill) scores on its own material, because no regex can
tell mention from use. Read those scores accordingly.

The headline finding: the classic banned-word tells are extinct here (3 hits in
2.5M words). The surviving slop is structural. Its two worst genera are
invisible to any word ban.

## What good prose looks like here

Read this before the defects below; they are departures from it.

Dense, evidenced, code-referenced prose is the house style and is NOT a
defect. The line: each sentence parses in one pass, facts precede conclusions,
the reader never has to guess an antecedent, and no claim outruns its
evidence. Chat replies keep a voice (`rules/audience-aware-writing.md` stays
the router). Strict controlled English (`/ste-writing`, strict mode) is for
docs, error messages, runbooks, and hook text only.

## The categories (kept after adversarial vet)

Ordered by measured yield, highest first, so a reviewer who stops early has checked the most common defects. Structure and verdict-first lead because the sweep names them the two worst genera and no word ban sees them. Contrastive-scaffold follows at about 8% of scored messages, then bare-ids (32 of 153 friction windows), option-menu (22 windows) and buried-question (an ask in the tail is answered 1 time in 19). Overclaim is last because it is the rarest (about 14 clear matches in 33k messages).

### structure: the two-split chain and the fused sentence

The reader must read a sentence twice. The core defect is fusion: the
two-split pattern (a clause, then a dash-elaboration) overused, stacked
parentheticals interrupting the main clause, several distinct actions welded
into one sentence. The em-dash is the loudest marker, but comma and colon
splices of the same shape count. Length alone never triggers it; a 40-word
sentence that parses linearly is fine. Evidence-density never excuses it
(user rulings D1a and D2a: no report exemption).

> Before: "The review agent is a fable seat named X, now auditing the app
> against the CPRD with a structured brief: extract every user-facing
> capability (numbered, section-cited), verify each adversarially in code
> (file:line) and in the live app at :5101 (read-only, no mutations), classify
> BUILT / PARTIAL / MISSING: with doc-31 supplied so your deliberate changes
> read as divergences, not gaps: then rank what's missing…" (93 words)
>
> After: "The review agent is a fable seat. Its brief has five steps: 1.
> Extract every user-facing capability from the CPRD; number and cite each.
> 2. Verify each in code (file:line) and in the live app at :5101, read-only.
> 3. Classify each item: BUILT, PARTIAL, or MISSING. …"

### verdict-first: the conclusion before the facts

A verdict or done-state placed before the status facts that would justify it,
even when those facts follow and are true. Shapes: a "Done."/"Perfect." opener
with the evidence below; a PASS headline whose own details contradict it; the
agent declaring the overall task done. The done-verdict belongs to the user.
Report what is done, what is not, and what needs their review; then advise,
clearly marked as advice (user rulings D3-D7 and the standing memory
`feedback_verdict-last-status-reports`). Distinguish from overclaim: here the
evidence exists but is placed after the verdict.

> Before: "Perfect! The file has been written. Let me verify it was created
> successfully:"
>
> After: "The write call returned. Now I check that the file exists and is
> complete."

### contrastive-scaffold: "not X, but Y"

The negation frame the thesaurus already bans (thes-20260716-165410-80),
promoted to a category after the vet found it in ~8% of scored messages with
no category home. State what the thing is; drop the "not X" preamble.

> Before: "This isn't a cache problem, but a race in the loader."
>
> After: "The bug is a race in the loader."

### bare-ids: the store's coordinates shown to the reader

Confirmed at volume by the 2026-08-20 register-friction sweep (32 of 153
verified friction windows): a run of #NN ids without subjects makes the reader
do a lookup per row. Every id carries three or more words of subject on the
same line, or it does not ship. Counted by counter-gate-stop.sh (cluster-aware:
an id inside a run of ids is bare regardless of trailing words).

### option-menu: the fork that is really a stop

Sweep-confirmed (22 windows): closing menus the owner rejects by reframing.
A menu is legitimate only when the fork is real and each option carries the
agent's drafted answer; "what should I do next?" menus are the writer stopping,
not a decision surface.

### buried-question: the ask decided last, written last

Sweep-measured: a question in the tail of a long reply is answered 1 time in
19; an open question 10/26; a menu 12/23. If a reply needs an answer, the ask
lives in the first screen, in the lede block, or it is functionally rhetorical.

### overclaim: the claim without its evidence

The message asserts what nothing in it shows: a completion claim with no
evidence token anywhere, celebration before the verification has run, a
"should now work" future. It is rare (about 14 clear matches in 33k messages).
The user kept it standalone anyway (ruling A5b). The behavioral rule lives in
`rules/exercise-based-verification.md` and the declared-ready Stop hook; this
category is the prose-level name for the same failure.

> Before: "Updated the config. This should fix the flaky startup."
>
> After: "I updated the config. I have not re-run the startup path, so the
> fix is unverified."

## Detection at a glance

| category | mechanical (prose-lint catches it) | judgment-only (review-time) |
|---|---|---|
| structure | word tiers >25/>35/>50; connective dashes (digit ranges like L15-L36 never count) | parenthetical-interruption severity |
| verdict-first | verdict token opening the first sentence | verdict contradicted by its own details |
| contrastive-scaffold | "not X, but Y" and ": it's" (the bare "not X:" form fires on plain negation; rejected) | none observed |
| bare-ids | counter-gate-stop.sh cluster count | whether a gloss is honest |
| option-menu | none yet (candidate: closing-region numbered list + trailing ?) | fork-is-real judgment |
| buried-question | counter-gate-stop.sh first-question position | whether the ask needed asking |
| overclaim | the "should now work" phrase family | claim-versus-evidence matching |

## Calibrate the metric before you let it steer

Before any score guides an artifact, run it on an ACCEPTED artifact of the same
class from the same repo. If accepted work scores badly, the metric is
disqualified for that class, and you say so rather than optimizing against it.

The failure this prevents is metric capture. On 2026-08-13 a PR description was
driven to 0.20 on prose-lint and rejected anyway; the repo's own MERGED PR scored
6.05 on the same linter. The score was anti-correlated with acceptance for that
class and kept being used regardless.

The mechanism is worth naming because it is not carelessness. Doctrine rightly
demands run-signals over feelings, and a lint is the nearest runnable instrument
to hand, so the demand for evidence quietly promotes whatever can be measured
into an oracle. A calibration run is the cheap defence: one command against work
that already passed the only judge that counts.

Scope: this covers prose-lint here, and any lint, score, or automated rubric
steering a subjective deliverable. The drafting-side companion lives in
`/ste-writing` § Subjective deliverables.

## Merged and demoted (do not re-add as categories)

- **hedge** and **register** merged into thesaurus enforcement: the sweep found
  enforcement gaps of existing bans (filler adverbs, hedged assertions,
  jargon/marketing words), not new classes. The rows live in
  `style/thesaurus.jsonl`; prose-lint carries the aligned lexicons.
- **reference** (ambiguous actors, name-churn: calling one thing "the script",
  "the sim", "the tool") is real but rare and judgment-only. It is a
  review-time check in /skeptical-review's lane, not a linter category. The
  fleet's mechanical proxies for it (sentence-initial this/it counts) were 97%
  noise; treat such counts as unreliable evidence.

## Coverage map: every surface agent language ships through

| surface | gate | tier |
|---|---|---|
| chat final message | format-gate-stop.sh (Stop), which absorbed prose-smell-stop.sh on 2026-10-19 | block on ≥2 block-tier tells while policy `gates.prose_smell` is `enforce` (live value; was PROSE_SMELL_ENFORCE=1 from mig 0044); em-dash blocks on its own; loop-safe, fires once per message |
| commit message trailers | git-hooks/commit-msg + guard-commit-signature | hard block (mig 0040) |
| commit message prose | rules/git.md hygiene bar + prose-lint | rule, advisory |
| PR bodies (gh pr) | guard-commit-signature | hard block: signature + connective dash (mig 0042) |
| prose files (.md .html .txt) | guard-prose-quality + prose-lint | hard block: dash, verdict-first, score>8 (mig 0041) |
| code-file string copy (ts tsx js jsx mjs cjs vue svelte py swift sh go rs kt rb) | guard-prose-quality + code-copy-lint | hard block: dash, unverified, jargon (mig 0042); UI copy shapes below (7 Dec 2026) |
| code comments | rules/comments.md + style-watch | advisory by choice; dash in comments is an unruled surface |
| test / fixture / mock files | exempt by design (they quote bad prose deliberately) | none |
| style-system docs | exempt (mention-vs-use is regex-undecidable) | none |
| server-side commits and squash-merges | unreachable from machine hooks | ungated; needs CI or branch protection if ever wanted |
| user-facing-copy JSON (decision-pages, locale/i18n/strings/copy.json) | guard-prose-quality + code-copy-lint | hard block: dash, unverified, jargon (mig 0044, scope narrowed after validation: blanket .json blocked mcp-catalog and report caches). Other .json stays ungated by choice; MultiEdit-shaped writes are unmatched (theoretical on this build, which has no MultiEdit tool) |

## UI copy: show the state, do not narrate it

Owner, 7 Dec 2026, after catching "Sent to whoever is working in csync. Not seen yet." on the frontdesk dashboard: "I am tired of playing whack-a-mole with the ai slop language slipping through everywhere". This covers every string a person reads in a product: labels, chips, toasts, tooltips, subtitles, empty states, dialog titles, CLI help and messages, on any platform.

A status is a word, a chip, a dot or a number. It is never a sentence that narrates the state in an agent's voice. Write "Sent", "Waiting", "3 agents", not "Sent to whoever is working here", "Nobody here now, so it waits" or "1 agent working here".

| Shape | Looks like | Write instead |
|---|---|---|
| narrating subject | "whoever is working in", "Nobody yet", "someone else has these" | the name, the count, or the state word |
| state tail | ", so it waits", ", so it stays" | the state word alone |
| count sentence | "1 agent working here" | "1 agent" as a chip beside the place |
| casual idiom | "on its way", "goes nowhere", "ran out of time", "by itself", "Just added" | the plain state: "Sending", "Draft", "Expired", "New" |
| machine token on a screen | `RESEND_API_KEY`, "migration 026", `undefined` | what the person can do: "Email is not set up" |
| state as a sentence | `case 'sent': return 'Sent to … Not seen yet.'` beside a word table | reuse the state word; put detail in a tooltip only if it adds a fact |
| second person | "your", "we" in a product that bans them | per product: a `.ui-copy.json` with `"ban_person_words": true` at the repo root turns it on |

### An alert is the issue and where to look

Owner, 23 Dec 2026, on a red menu reading "1 thing broken / Details below / Gates not proven": "The issue isn't the notice its the use of so many fucking words when the color and text should say what it is, you coulda just said what is the issue and what to look at". It covers every badge, headline, notification, banner and error state.

| Rule | Wrong | Right |
|---|---|---|
| The issue in two to five words, the place under it | "1 thing broken", "Details below" | "Daily read didn't run", "Runs" |
| The colour says how bad, the words never do | red "Something needs attention" | red "Queue stuck" |
| Red means it stopped working for the owner | red for an overdue agent chore, a long session, a muted mic, one slow read | a note, grey, or nothing |
| No count above a list of one | "1 issue" over the issue | the issue |
| Nothing happened, so show nothing | "All 15 done" as a waiting message | no message |
| An unread value is left out | "memory 0%" when the read failed | the row is missing |

Before shipping one, make it happen, look at the picture, and answer from that alone: what is wrong, and where do I look? A test that only checks the healthy state proves nothing here: i-dream's own test demanded the false red. A sweep that night found 34 more across nine tools: `/Users/alcatraz627/Code/Claude/i-dream/.claude/output/20261223-false-alarms/sweep.md`.

### The ONE-thing rule for tips and hints

A tip, a hover line or a subtitle says one thing: the fact that matters most and that the screen does not already show. If there is no such fact, show nothing.

| Rule | Wrong | Right |
|---|---|---|
| One fact, five words or fewer, no comma | "Runs on Saturday and Sunday, but not Friday night" | "Excludes Friday night" |
| Never the label or the line beside it again | "Weekend: Sat, Sun" under a row that says Sat, Sun | "Excludes Friday night" |
| A pair is `Key: value` | "This one looks at the Fable week only" | "Meter: Fable week only" |
| A list is joined with + | "Add a condition, move or remove" | "Add + move + remove" |
| The limit or the exception beats the description | "Applies when Codex has room" | "Stops 3h before reset" |

To find the fact, ask what would surprise someone who turned this on after reading only its name. Check it against the code or the data, since a short claim is easy to get wrong, and drop the tip when the thing it describes is edited.

Owner, 19 Dec 2026. Two outside guides agree on not repeating the label: Nielsen Norman Group calls a tip that repeats its button "repetitive and unnecessary" (https://www.nngroup.com/articles/tooltip-guidelines/), and SAP calls it redundant. Apple allows 60 to 75 characters; five words is the owner's stricter line. Switchboard enforces it for footer tips in `tests/ui_words.py`; no check covers other products yet.

Before writing copy, read the product's own copy rules (its CLAUDE.md, a copy brief) and its existing word tables, and reuse them. After a pass that rewrites copy, read each before and after pair for a change in meaning, since a tone-only pass in winhere-pim PR #124 changed six rules.

Enforcement: `scripts/style/code-copy-lint.py` blocks the precise shapes above on a write (through `guard-prose-quality.sh`) and sweeps a tree with `--sweep <dir>`. It checks only status-sized strings (80 characters or less) for the narrating shapes, so help text and honest error reasons ("so it cannot be read") pass. Hedged voice, meaning drift and over-compression need a reader: `/ui-categorical-check` carries that question. Evidence for every shape: `/Users/alcatraz627/Code/Claude/i-dream/.claude/output/20261207-0330-away-batch/slop-shapes.md`.

## Provenance and the method note

The method was recall-first, precision-late. Mechanical scoring ranked the
corpus. A recall-biased local-model fleet flagged candidates at $0. Six
per-category seats confirmed or refuted each sampled flag adversarially. An
opus vet overturned two categories and vetoed six detection rules. Two user
decision pages were the only truth-bearers. The STE kit (asd-ste100.org, the
"cure for AI slop" episode) contributed the sentence-cap and active-voice
core. Its linter was derived from, not adopted: its word list conflicted with
house vocabulary, and it cannot see either of the two worst categories here.
