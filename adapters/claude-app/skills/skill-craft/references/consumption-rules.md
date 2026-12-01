# Writing for Claude: how a skill gets read

A skill is not a document for a person. It is instruction material that Claude
loads into its working context and follows. These rules say what changes when
the reader is Claude. They apply when writing a new skill and as the "house
rules" check when improving one.

They were worked out against earlier model versions and have held on later
ones. If one stops holding in the user's chats, say so and drop it.

## The eight rules

1. **Behavior, not intelligence.** A persona or a role line steers tone, format,
   discipline and guardrails. It does not make Claude reason better. The lift
   comes from the attached procedure: a checklist, a refinement loop, an output
   contract. Cut flavor, keep procedure. A skill that is 80 percent character and
   20 percent procedure is optimizing the wrong half.
2. **Right altitude.** Aim for a tight operating procedure, not an essay and not
   a bare label. Replace a list of edge cases with a few canonical examples and a
   heuristic. A good body runs from a one-line identity, to a numbered workflow, to
   a checklist, to a fixed output contract. Cut every line that is not high
   signal.
3. **Dial back capitals and "must".** Words like ALWAYS, NEVER, MUST and CRITICAL
   make later models over-apply a rule. Write plain declaratives ("Read the file
   before claiming X"). Keep emphasis for the two or three guardrails that carry
   real weight, such as "return only JSON" or "this step is read only".
4. **Positive framing, with the reason.** "Cite a file and line" works better than
   "do not make ungrounded claims". Give the motivation behind a rule, because
   Claude generalizes from the explanation.
5. **State the scope.** Later models follow an instruction literally and do not
   stretch it to a neighbouring case. If a rule applies to every connector write,
   or to every file in the folder, say so. If it applies to one case only, say
   that too.
6. **Make the output contract the load-bearing section.** What the skill returns
   is what the user, or the next step, consumes. Make it concrete and structured,
   and put it where it cannot be missed. Give it more care than the character.
7. **Action-oriented role and description.** Say what job is done and what
   triggers it ("inspect the changed code and report every weakness"), not who
   Claude is pretending to be ("a grizzled engineer"). This also drives routing.
8. **Avoid a bare "think".** When describing reasoning, prefer "consider",
   "evaluate" or "reason through". Some models react to "think" in unintended
   ways when extended thinking is off.

## Review skills report coverage first

A skill that reviews work should not tell Claude to be harsh and drop the trivia.
That framing suppresses findings. Investigate ruthlessly, report every in-scope
finding including low-severity and uncertain ones, tag each with a confidence and
a severity, and get focus from a ranking (the lowest severity sinks to the
bottom, or sits in an explicit low-priority bucket), not from dropping things
during the investigation.

## Cross-links worth adding

Point a skill at the neighbours its domain leans on, so it does not rebuild them:
build and fix skills point to the review skill and to the run-it-before-done
rules, review skills to `council` and `arch-qa`, document skills to
`plain-writing`, research skills to a verification pass. A skill that names no
neighbour is often duplicating one.

## Roster budget

Every skill's name and description share one listing budget in claude.ai. When it
overflows, the least used skills lose their descriptions first, and a skill with
no visible description cannot be routed to. To measure it, sum the name plus
description lengths across the plugin in the sandbox, rank them longest first,
and cut. Before lengthening any description, ask what it will push out. Short and
specific beats long and complete.
