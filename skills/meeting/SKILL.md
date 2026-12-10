---
name: meeting
description: Answers a question about a recorded call, or writes its brief and week plan, from the meeting pack that lm hear meeting build makes; checks every quote and has a second seat review. Use when asked what someone said about a topic in a call, or for a call summary or week plan.
allowed-tools: Read, Write, Edit, Bash, Grep, Agent
user-invocable: true
argument-hint: "brief <meeting-dir> | ask <meeting-dir> \"<question>\" [--terms FILE]"
---

## Brief

Turns a recorded call into a brief and week plan, or into an answer to one question,
written from the raw turns and checked before anyone reads it. Local tools have
already named the speakers and marked candidate spans. This skill judges what each
span is, who it concerns and whether a plan was committed. A script checks every
quote against its turn, and a second seat argues with the draft before delivery.

## Step 0

Read `~/.claude/skills/GUIDELINES.md` and the `## meeting:` entries in
`~/.claude/skills/runtime-notes.md` and `~/Code/local-models/.claude/skills/runtime-notes.md`
(where a run inside local-models writes them), if any. Then read
`~/Code/local-models/docs/11-speech-lane.md`, section "Names on a recorded Meet call",
for what the pack holds and how names were bound.

Resolve `<meeting-dir>` to an absolute path and use that form everywhere below,
including the reviewer's brief and the reply.

## Usage

```
/meeting brief <meeting-dir>                       brief + week plan
/meeting ask <meeting-dir> "<question>"            one answer, quotes first
/meeting ask <meeting-dir> "<question>" --terms F  with a names-and-terms list
```

| Argument | Meaning |
|---|---|
| `<meeting-dir>` | an lm hear run's `meeting/` folder, still beside the run's `audio.wav` (relisten reads it) |
| `--terms` | a word list or call-notes ontology, for heard-as spellings. Default: `~/Code/local-models/outputs/hear/inbox/calls/ontology.md` when it exists |

No pack yet? Build one from the recording first. It takes about a third of the
recording's length and prints the folder:

```
lm hear meeting build <video> --context "<attendee names and project terms>"
```

## The verbs

Everything you read comes through these. All run locally.

```
lm hear meeting turns DIR [--name NAME] [--grep "word|other"] [--from SEC --to SEC]
lm hear meeting around DIR t0412 -n 6
lm hear meeting relisten DIR 23:00 23:40
lm hear meeting verify DIR DRAFT.md
```

- `turns` prints matching turns as `t0412 [23:14] Name: text`. `--grep` splits on a
  bare `|`. `--from` and `--to` take seconds. `--name` matches bound names only.
- `around` shows a turn with its neighbours, the target marked `>`.
- `relisten` hears one stretch again with an unrelated speech model and changes nothing.
- `verify` checks every quote against the turn its line cites (see "Quote format").

The pack's other files:

| File | Holds |
|---|---|
| `names.json` | `report.roster` (the people in the call) and, per voice, the name, its votes and the reason when it stayed a number |
| `layer2/candidates.jsonl` | the small model's leads: `kind`, `turns`, `who`, `about`, `quote` |
| `layer2/candidates.meta.json` | `failed_chunks`: turn ranges with no leads at all |
| `layer2/sections.json` | the topic map, with cited notes |

Leads are never evidence. They over-include on purpose, and their `kind` is a guess.

## Reading the call

1. Read `sections.json` for the shape of the call and `names.json` for who is in it.
   If `failed_chunks` is not empty, read those turn ranges raw, since no lead covers them.
2. Take the call's date from the trailing `YYYYMMDD` in the run folder's name (the
   folder above `meeting/`). Without one, relative dates go to Doubts unresolved.
3. Expand every project or term the terms file lists into its heard-as spellings
   before grepping.
4. For each lead or grep hit, read it with `around -n 6`, and judge it from the raw
   turns, not from the lead's label:
   - **kind:** feedback, commitment, decision, status, question, or discussion;
   - **target:** who it is about or for, which may differ from who said it;
   - **plan status:** committed (the person said they would), assigned (someone else
     told them to, and they did not confirm), or tentative (a hedge or an estimate).
5. An unbound voice ("Speaker N") stays that way in the output. To read its turns,
   take its reason from `names.json`, then pull a time window with `--from` and `--to`.
6. Where the words are garbled, numbers disagree, or a name is unclear, `relisten` that
   stretch before writing. A failed relisten (missing audio, model error) is retried
   up to three times. A stretch still unclear goes to Doubts, not into a point.
7. Fold mentions of one thing scattered across the call into one item that cites every turn.

## Writing a brief

Write `DIR/brief.md`. If that name exists, write `brief-2.md`, `brief-3.md` and so on.
Never overwrite a file this run did not create.

- A front block naming the call, its date and length, and what made the brief.
- **Points worth knowing**, most consequential first. Each point gives the claim, the
  quote that carries it, and its turn ids. Leave out the parts with no decision or
  commitment in them (check-in rounds, small talk, scheduling chatter), and say once
  how much was left out and where, as turn ranges.
- **Week plan**, a table with one row per person or project: what, plan status, when,
  and turn ids. Resolve a relative date ("tomorrow", "by Friday") against the call's
  date and show both forms.
- **Doubts**: what relisten did not settle, misheard terms, unbound voices.

## Answering a question

Write `DIR/ask-<slug>.md`, with the same rule for an existing name. Put the question
in the front block as plain text, not in double quotes, or the quote check reads it as
an uncited quote.

1. Parse the question: the people, the projects (with heard-as spellings), and the
   kind of thing asked for.
2. Resolve the people against `report.roster`. Someone not in the call gets a refusal
   that names the roster, plus anything others said about them. A voice that might be
   them but is unbound is said so, with its reason.
3. Gather: grep the spellings, filter to the people, and add the leads in those
   sections. Judge each span as in "Reading the call".
4. Answer in this order: what was said that answers the question, as quotes with times
   and turn ids; then the surrounding context, kept apart; then how sure the
   attribution is. When nothing in the call answers it, the answer says nothing was
   said and lists what was searched.

## Quote format

`verify` reads a quote in double quotes, four characters or longer, and turn ids
`tNNNN` on the same line. Write a range as "t0247 to t0252". Mark a cut inside a quote
with "...". A note inside a quote goes in square brackets.

Run `lm hear meeting verify DIR <draft>` after every write. Its JSON lists
`not_in_cited_turn` and `quoted_without_a_turn` by line number. Fix each line by
re-reading the turn and quoting it exactly, or by citing the right turn. A line you
cannot fix gets `(quote not verified)` in front and moves to Doubts. It is never shown
as a plain point.

## The review loop

After `verify` is clean, dispatch one reviewer seat. Follow `/subagent`'s Compose and
Land sections, and build the brief with
`~/.claude/scripts/seats/seat compose BRIEF --role reviewer --model sonnet`. The brief asks:

- Read the draft against `DIR/turns.jsonl` (absolute path), using the verbs above.
- Check meaning, not quoting: attribution, kind, target, plan status, dates against
  the call's date.
- Return at most 5 findings, each a pointed question tied to a turn id, written to
  `DIR/review-<n>.md` before returning.
- Do not edit the draft. Do not spawn sub-agents. One command per Bash call.

Read the review file, revise, and run `verify` again. Repeat for at most 3 rounds, and
stop early when a round changes no claim. After round 3, open findings go under
"Unresolved" in the draft.

## Delivering

The reply gives the draft's absolute path, then the answer or the top points. Keep
the full draft in the file. End with the completion box from GUIDELINES §2 Output:

```
┌─ 🏁 done · meeting run ──────────────────────── <brief|ask> · <call> ──
│ did       <one line>
│ modified  0 files                created  <n files>
│ errors    <issues, or none>       stats    <quotes ok · rounds · unresolved>
│ covered   <what was read and checked>   skipped  <what was not, and why>
│ ▸ <absolute path of the draft>
│ → <what the reader should do next, or: nothing needs you>
└─ ✅ verify clean · <n> review rounds ──────────────────────────────────
```

## Boundaries

- A pack and everything written from it stay on this machine: never in a git commit,
  a hosted page, a GitHub issue, a Slack message or a chat outside this session.
- Meeting text goes to local models and Claude only. A non-Claude cloud lane
  (`lm gemini`, `lm gpt`, WebSearch) needs the owner's yes for that run.
- Leave out personnel facts about a named person (tenure, departure, performance,
  standing) unless the question asks for them and the call says them.
- Looking a project up outside the call (its repo, its tickets) is out of scope.

## Validation

Efficacy dimension: answers a person can act on without re-listening, with nothing
stated that the call does not support.

1. **Quotes hold.** `lm hear meeting verify DIR <draft>` on the delivered file exits 0
   with an empty `quoted_without_a_turn`. Any line it flags carries
   `(quote not verified)` under Doubts; cross-check the JSON's line numbers by hand.
2. **The reviewer catches planted errors.** Fixture:
   `~/Code/local-models/outputs/hear/20261208T181021-team-weekly-20261207/meeting/planted/brief-planted.md`,
   five planted errors (a wrong speaker, a wrong kind, a wrong date, a made-up quote,
   feedback aimed at the wrong person). Run `verify` and one review round on it. Pass:
   `verify` flags the made-up quote and the reviewer flags at least 3 of the other 4.
   Report the catch rate.
3. **Edge answers.** A question whose true answer is "nothing was said" gets that
   answer and what was searched. A question about someone not in the call is refused
   with the roster as evidence.
4. **Gold facts**, when the owner gives them: each fact appears in the brief with a
   turn that supports it.

## Runtime notes and ledger

Prepend a `## meeting:` entry via
`bash ~/.claude/skills/shared/prepend-runtime-note.sh meeting <entry.md>` when the run
taught something (a verb that was missing, a judgment the reviewer kept overturning).
Then `bash ~/.claude/scripts/skill-log.sh record meeting --task "<brief|ask> <call>" --outcome unknown --corrections 0 --note "quotes=<n ok> rounds=<n> unresolved=<n>"`.
