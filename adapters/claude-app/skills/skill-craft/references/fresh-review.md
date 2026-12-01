# The fresh-chat review: a reader who did not write the draft

The author of a draft is the worst judge of whether the author pasted. A model
rereading its own skill "as someone who did not write it" is still the same
model with the same memory of the user's request, so it passes what it should
catch. The control is a reader that never saw the request.

claude.ai chat has no sub-agents, so the reader is a fresh chat the user opens.
Offer it for every new skill and every large rewrite. For a small edit, a
careful reread is enough, and say that it is a reread.

## What Claude hands the user

One block to paste into a new chat, with nothing else from this conversation:

```
Review the draft SKILL.md below against the user's original words. Do not
rewrite it. Answer these five questions, quoting the lines you mean.

1. Which sentences of the draft are the user's words pasted in? Which named
   instance was kept as an instance when it stood for a class?
2. Does the description alone say what the skill does, on what, and when to
   reach for it, in 200 characters or fewer?
3. Is the body procedure and heuristics, or an essay? Which emphasis words
   carry no real gate?
4. Does the Validation section measure what this skill is for, and could
   someone run its checks?
5. Is anything missing that a house-style skill needs (the opening paragraph,
   when to use with a Not-for line, the reply shape, boundaries, Validation)?

USER'S ORIGINAL WORDS:
<verbatim, from the conversation>

DRAFT:
<the full SKILL.md>
```

The user pastes the reviewer's answer back. Claude fixes what it found, or says
in one line why not, then finishes. The verdict is data to act on. Claude does
not discount a finding because the draft is its own.

## When no fresh chat is possible

Say so, run the five questions in this chat, and mark the result "self-review,
not independent". Never report a self-review as a passed review.
