# The fresh-chat review packet

A review by the chat that wrote the work, or that has watched it being
written, is anchored. Claude cannot start a second reader from inside this
chat. It can write one block the user pastes into a new chat, where a reader
with none of this context judges the work from evidence it gathers itself.
This is the closest chat gets to an independent seat.

## When to write it

- The user asks for a fresh read, a second opinion, or "check this somewhere
  else".
- Claude wrote or heavily shaped the work under review (say so, and offer it).
- The stakes are real: something will ship, merge, be sent or be built on.
- Adversarial mode ends with a verdict the user is about to accept.

## What goes in, and what stays out

In:

1. **The criteria**, in the user's own words, numbered. Quote the user's
   original ask and any acceptance conditions they stated. If the user never
   stated criteria, write the ones you inferred and mark them "inferred, edit
   these".
2. **The artifact**, complete and fenced: the diff plus the full text of each
   touched file, the document, the page source, the data. Name what was left
   out and why. Strip secrets, tokens and private names first.
3. **The claims**: each thing the work says it does or has verified, as a bare
   list ("dark mode works", "tests pass", "no other callers"). No supporting
   evidence and no explanation.
4. **The judge brief**, below.

Out, always: the author's reasoning, design rationale, "why I did it this
way", the author's own verdict or confidence, and any findings from this chat.
These anchor the reader and defeat the purpose. If a fact is needed to
understand the artifact (a constraint, a dependency), state the fact without
the justification.

## The packet template

Claude fills the brackets and writes the whole thing as one fenced block.

````
You are reviewing work you did not do, and you owe its author nothing. Below
are the criteria the user set, the artifact, and the claims made about it.
Gather your own evidence. Run it, render it, read the files. Do not rely on
the author's description of what was checked, because you have not been given
one.

Rules:
- Rule on each criterion first, pass or fail, in the user's own words, before
  anything else you noticed. A failing criterion leads the reply, even when
  something else is more interesting.
- A claim you cannot reproduce is a fail, with your attempt attached. Never
  pass a claim out of courtesy.
- Tag each finding EXECUTED (you ran it, show the command and output), CITED
  (file and line, or a quote) or REASONED (inference, at most two).
- Do not ratify a conclusion you were handed. Do not pad. If nothing is
  wrong, say "held under N checks" and list the checks.
- Flag, do not fix. One line of direction per finding at most.
[ADVERSARIAL ONLY: Presume the sign-off was premature. Attack the paths the
author is least likely to have run: the second theme, the empty state, the
error path, a repeat submit. Every finding must name the criterion or stated
goal it breaks. Findings that rest only on a generic virtue go in a short
appendix.]

CRITERIA
1. <the user's words>
2. <the user's words>

CLAIMS MADE
- <claim>
- <claim>

ARTIFACT
<the work, complete, with file names as headings>

NOT INCLUDED
<what was left out and why>

Reply shape: per-criterion verdicts, then ranked findings (evidence tag, where,
what is wrong, how to confirm), then a Coverage line (what you read and ran,
what you skipped) and a Not seen line.
````

## After it comes back

The user pastes the reply into this chat. Do not defend the work first.
Enter each finding in a dispositions table (fixed, deferred with a reason, or
rejected with a reason), check any finding that cites a line against the real
text before accepting or rejecting it, and say how many findings still have no
disposition when the review closes. Where the fresh reader and this chat
disagree, the disagreement goes to the user with both citations.

## Size

If the artifact will not fit in one paste, send the criteria, the claims and
the judge brief with the files most tied to the claims, and list the rest
under NOT INCLUDED. A reader that is told what it did not see reports it. A
reader that is silently handed a truncated file does not.
