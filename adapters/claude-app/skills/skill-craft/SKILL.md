---
name: skill-craft
description: Use only for skills in this plugin: writes or fixes a gcc-chat SKILL.md in house style. For any other skill, use the built-in skill creator.
---

# Skill craft

Writes or improves a skill for this plugin, so it routes when it should and
runs in chat when it does. A skill here is one `SKILL.md` (plus optional
reference files) that Claude loads when a conversation matches its
description. The run ends with the full file content, ready to paste into
claude.ai under Customize > Skills or to commit to the plugin's skills folder.

## When to use

- "Make a skill for X for this plugin", "turn this workflow into a skill"
- "This skill never triggers", "it does the wrong thing", "tighten this skill"
- Porting a skill written for a local setup into a chat-runnable one

Not for a skill outside this plugin, which claude.ai's built-in skill creator
covers. Not for a one-off task the user will not repeat. Just do the task.

## The house style

Every skill in this plugin meets these. They are the checklist for both
writing and improving.

**Frontmatter.** Only `name` and `description`. The name is lowercase with
hyphens and equal to the folder name. The description is 200 characters or
fewer, because claude.ai cuts longer ones. Count it in the sandbox, do not
estimate.

**Description shape.** What it does, on what, and when to reach for it, in the
words a user would type, then a "Not for" clause if a neighbor skill is easily
confused with it. The description is the only part Claude sees when deciding
whether to load the skill, so routing words go here, not in the body. Names and
descriptions share one listing budget, and the least used skills lose theirs
first (`references/consumption-rules.md`, "Roster budget").

**Body.** 50 to 160 lines. A title, an opening paragraph that says what the
thing is before why it exists, then "When to use" with a "Not for" line, the
procedure, the reply shape, boundaries, and a Validation section. Headings name
their contents, never "Phase 1" or "Step 3". Procedure and heuristics, not an
essay. Longer material goes in `references/<name>.md`, named from the body and
loaded on demand.

**Chat-runnable.** Only what chat has: the code sandbox, artifacts, web search,
reading images, and the user's connectors. No local file paths, no local
scripts, no hooks, no sub-agents, no scheduled jobs. Where the original used a
script, the skill describes the steps Claude takes, or bundles the script under
`scripts/` when it is standard-library only and runs in the sandbox. Where chat
cannot do something, the skill says so and gives the fallback.

**Writes are gated.** A skill that writes to an external service shows the
exact change first and waits for the user's go-ahead.

**Plain prose.** No em-dashes, no semicolons in prose, no marketing or filler
words. Say "the user". No vocabulary a chat user lacks. Define any term kept.
Follow `plain-writing` for the rest.

**Written for Claude to follow.** Behavior and procedure, not character. Plain
declaratives, emphasis only on the two or three guardrails that carry weight, a
reason with each rule, scope stated, and the output contract as the section that
matters most (`references/consumption-rules.md`).

**A Validation section.** What the skill is judged on, and two or three checks
someone could run, by skill class (`references/validation-rubric.md`).

**No duplicates.** Read the plugin's skill list first. If a skill already
covers most of the ask, improve that one instead, and say so.

## Writing a new skill

### 1. Gather what the skill must answer

The user usually hands over the answers in the request, a spec or an old
skill. Read those first, and ask only for what is truly missing, in one
numbered message: the name, what it does and when to reach for it, what it must
never do, what it produces and in what shape, which connectors or chat tools it
needs, which skills it hands off to or from, and what a good run looks like
(which becomes the Validation section).

### 2. Treat the user's words as intent

The user's words name a goal. A named instance stands for its class, and an
example is one sample, not the full set. Generalize the instance, size the
skill to what a good run needs, and write in the house voice. Never paste the
user's prompt into the skill. A sentence that is a near-verbatim run of their
input longer than a clause gets rewritten or cut.

### 3. Show the plan once

One block, one ask for a yes or changes:

```
<name>
  description  <the routing sentence, with its character count>
  sections     <one line each>
  hands off to <skills>
  boundaries   <what it never does>
  validation   <the efficacy dimension and the checks>
```

A terse "go" means write. Changes mean revise the block and show it once more,
not a question per line.

### 4. Draft, then have a reader who did not write it review it

Draft the full file. Measure the description and count the body lines in the
sandbox. Then offer the fresh-chat review in `references/fresh-review.md`: a
block the user pastes into a new chat with only the draft and their original
words, because rereading your own draft does not catch what you pasted. Fix
what the reviewer finds, or say in one line why not. When no fresh chat is
possible, run the questions here and call the result a self-review.

## Improving an existing skill

1. **Read it in full**, plus every skill it names and every skill that names
   it.
2. **Check it against the house style** above, line by line, including the
   consumption rules and the Validation section.
3. **Check routing** with six to ten requests, half that should load the skill
   and half that should go to a neighbor (`references/validation-rubric.md`,
   "The trigger test").
4. **Check contradictions.** Two places in the skill that disagree, or a
   neighbor that claims the same step. Quote both sides.
5. **Mine the user's evidence.** What the user said went wrong outranks any
   style finding. A defect named on three separate occasions is residue, a
   missing or wrong instruction. Count occasions, not lines. A skill that
   declares its own run a success is not evidence of success.
6. **Propose** every change in one numbered list, each with the before and
   after text and why. Ask once for the whole list.
7. **Apply** what the user approves, and nothing else.

## Reply shape

1. One line: what the skill is and where it goes.
2. The description and its measured length.
3. The full `SKILL.md` in one code block, and each reference file in its own
   block with its path.
4. For an improvement, the change list with what was applied.
5. Install: paste into Customize > Skills, or commit under
   `adapters/claude-app/skills/<name>/` and add a README table row.

## Boundaries

- Never silently replace an existing skill. If the name exists, ask:
  overwrite, rename, or improve the existing one.
- Never claim a skill triggers correctly without the routing check. Say
  `UNCONFIRMED` until the user has tried it in a fresh chat.
- Do not add sections, options or modes for a need nobody named.

## Validation

Efficacy dimension: the skill is used and kept without rework. Checks:

1. The fresh reviewer's count of pasted-input sentences on the first draft,
   which should fall across runs.
2. The description measured at 200 characters or fewer, and the body at 160
   lines or fewer, with the numbers in the reply.
3. The user's first real use in a fresh chat. A correction then is a missing
   instruction.
