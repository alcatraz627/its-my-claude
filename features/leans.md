---
brief: "The owner's leans: rows they write saying what they want more or less of (a model, a family of models, handing over work), heard by agents at session start and when the list changes. Advice the agent weighs, never a block, a count or a target."
triggers:
  - tool:leans.py
  - topic:leans
  - topic:sub-agent-appetite
  - phrase:"[leans]"
related: [features/agent-policy.md, rules/model-tier-routing.md]
tier: 2
category: features
updated: 2026-12-15
stale_after_days: 90
---

# Leans

A lean is one row the owner writes: what it is about, which way (ask first, less, as
usual or more), a sentence in their own words, and when it applies. The list is in
`~/.claude/policy/leans.json` and stays out of git, like the policy values.

## If you hear a `[leans]` line

Weigh the leans together with what the work needs, then decide. They are not a
target: do not split a job, pick a weaker model or skip a check to follow one.
What the owner says in the conversation wins. You cannot change the list.

"Ask first" is less of it, plus one line to the owner before you use it that says what it
buys. Carry on with the rest while you wait. It is a question, not a block.

## When agents hear it

| Moment | Through |
|---|---|
| A session starts, or has just been compacted | `sessionstart-inject.sh` runs `scripts/pol/leans-inject.sh` |
| The owner's next message, if the list or a meter changed what applies | `hinters/26-leans.sh` |

It is never said when a sub-agent is sent, because a hook's note at that moment
arrives after the sub-agent has started. Rows set to usual are left out, and an
empty list says nothing. Sub-agents do not hear it.

## Changing it (the owner)

In a terminal, until the Switchboard screen is built:

```bash
python3 ~/.claude/scripts/pol/leans.py add "Handing over work" less "Do the main work yourself."
python3 ~/.claude/scripts/pol/leans.py add "Fable" less "Say what it buys over Opus." --while week:80
python3 ~/.claude/scripts/pol/leans.py add "Gemini Neon" more "For reading large piles." --for 2d
python3 ~/.claude/scripts/pol/leans.py list
```

`say` prints the exact words agents hear now. Mute: `touch ~/.claude/.no-leans`

Why it has this shape, and what was tried first:
`~/.claude/assets/reports/20261215-appetite/SPEC.md`
Tests: `python3 ~/.claude/scripts/pol/leans.test.py`
