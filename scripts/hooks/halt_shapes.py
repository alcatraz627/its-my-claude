#!/usr/bin/env python3
"""Names the way a reply stops when its writer could have gone on, or prints nothing.

Read by named-next-work-stop.sh, which holds such a reply once. Each shape comes from
replies the owner answered with "why did you stop": they looked like fair waiting, since
they held a question or gave a reason, and the reason was only a go already given.

  goahead   holds for the owner's go, word or review, for a step that is not theirs alone
  answered  holds on a question the reply itself recommends an answer to
  ownwork   asks one thing, and leaves work the answer does not touch for "if no reply"
  parked    leaves the next or remaining pieces of work until a running job reports
  lookask   asks whether to read, check or look something up
  saysnow   ends the turn on "I'm finishing it now", with nothing running
  nextstep  names its own next step and waits for a word to take it

usage: halt_shapes.py KIND ACTION BUSY < reply
KIND is hold, act or empty, as keepwarm.py reads the reply's "If no reply:" line, ACTION is
the rest of that line, and BUSY is 1 while a job of the session's own runs.
"""
import re
import sys

GO = re.compile(r"\b(?:your|the owner.s|you to give (?:a|the)) (?:own |explicit )?(?:go|go-ahead|word|yes|ok|okay|approval|review|sign-?off|say-?so)\b", re.I)
# A production change, a deletion, the owner's screen, work nobody asked for: the owner's to give.
# A merge is not (they said so).
THEIRS = re.compile(r"\b(?:production|deploy\w*|delet\w+|remov\w+|screen|password|sign-?in|publish\w*|new task|new scope|you asked)\b", re.I)
CHOICE = re.compile(r"\b(?:choice|decisions?|pick|which)\b", re.I)
NOW = re.compile(r"\bI.m (?:now )?(?!waiting|holding|done|sorry|not)\w+ing\b[^\n?]*\b(?:now|next)\b[^\n?]*[.:]?\s*$|\bI.m \w+ing\b[^\n?.]*:\s*$", re.I)
NEXT = re.compile(r"\bnext (?:is|up is) (?:step|part|item|slice|phase)\b|\b(?:the )?next agent-side (?:work|step)\b|\bsay .{0,3}(?:keep going|continue|go on).{0,3} and I", re.I)
OWN_ANSWER = re.compile(r"\bI(?:.d| would)? recommend\b|\(recommended\)|\bmy recommendation\b|\bI.d (?:keep|go with|pick|choose|merge|take|leave|say yes)\b", re.I)
START = r"(?:start|begin|build|carry on|continue|move on|keep going|pick up|finish|write|fix|merge|implement|proceed|work on)"
BEGINS = re.compile(r"^(?:I.ll |I will |I.m going to |I )?(?:now |then )?" + START + r"\b", re.I)
GOES_ON = re.compile(r"(?:\band |, |\bthen )(?:then )?(?:I.ll |I )?(?:carry on|continue|move on)\b(.*)", re.I | re.S)
THEN_STARTS = re.compile(r"(?:\band |, |\bthen )(?:then )?(?:I.ll |I )?(?:start|begin)\b[^.]*\b(?:next|remaining|rest)\b", re.I)
RESULT = re.compile(r"\bwhat (?:it|they|the|codex|\w+) (?:\w+ )?(?:finds?|proves?|reports?|says?)\b", re.I)
WAITS = re.compile(r"\b(?:once|when|after|if|until|unless|as soon as)\b", re.I)
LOOK = re.compile(r"\b(?:want me to|should I|shall I|would you like me to) (?:also |now |go and )?(?:read|check|look|open|list|search|verify|see|find out|investigate)\b[^?\n]*\?", re.I)
WORD = re.compile(r"[a-z0-9][a-z0-9.-]{3,}", re.I)
COMMON = {"that", "this", "them", "then", "with", "from", "when", "once", "what", "which", "will", "have", "should", "would", "keep", "want",
          "your", "yours", "next", "start", "begin", "build", "work", "carry", "move", "same", "main", "into", "over", "each", "both", "rest"}


def words(text):
    return {w.lower().strip(".-") for w in WORD.findall(text)} - COMMON


def shape(kind, action, busy, reply):
    body = re.sub(r"```.*?```", "", re.split(r"(?i)if no reply:", reply)[0], flags=re.S)
    if kind == "hold":
        if OWN_ANSWER.search(body[-1500:]) and not CHOICE.search(action):
            return "answered"
        # What the go is for is often said above the line: "I need your go for steps 2 to 9 on production".
        asks = " ".join(x for x in re.split(r"(?<=[.!?])\s|\n", body[-1500:]) if GO.search(x))
        theirs = THEIRS.search(asks) or THEIRS.search(action) and not re.search(r"\bmerge\b", action, re.I)
        return "goahead" if GO.search(action) and not theirs else ""
    if LOOK.search(body[-500:]):
        return "lookask"
    if kind != "act":
        last = [p for p in re.split(r"\n\s*\n", body.strip()) if not p.startswith((">", "/goal", "`"))][-1:]
        if last and not busy and any(NOW.search(s) for s in re.split(r"(?<=[.!])\s", last[0].strip())):
            return "saysnow"
        return "nextstep" if last and NEXT.search(last[0]) else ""
    asked = words(" ".join(re.findall(r"[^.?!\n]*\?", body)))
    first = re.split(r",\s|(?<=[.;])\s", action)[0]
    # A default that answers the question ("build on schema A", "I build C") is fair.
    if re.search(r"\b(?-i:[A-H])\b(?!')", first):
        return ""
    if BEGINS.match(first) and not WAITS.search(first) and not RESULT.search(first) and not words(first) & asked:
        return "ownwork"
    for sentence in re.split(r"(?<=[.;])\s", action):
        later = GOES_ON.search(sentence)
        if later and not WAITS.match(sentence) and not words(later.group(1)) & asked:
            return "ownwork"
    return "parked" if busy and THEN_STARTS.search(action) else ""


if __name__ == "__main__":
    print(shape(sys.argv[1], sys.argv[2], sys.argv[3] == "1", sys.stdin.read()))
