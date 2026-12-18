#!/usr/bin/env python3
"""Sends back a hand-typed pending list the owner would struggle to read or answer.

The owner answers a list by pointing at a row, so a row needs a number, holds one task,
and the rows waiting on them come first. On 2026-12-18 an agent typed about forty tasks
with no numbers, up to six to a row, wrapped over several lines, with the owner's own
rows third from the top.

Fires only on a pending list of 8 or more rows with two or more of these faults, so an
ordinary bullet list passes. Lists drawn by the goal views (boxes) are left alone. Blocks
once per turn: the reply that follows a block only gets a note, so a session cannot wedge.

Runs from stop-gates.txt. Mute: touch ~/.claude/.no-list-shape-gate
Try it on a file: list-shape-stop.py --check FILE · Test: list-shape-stop.test.py
"""
import hashlib
import json
import os
import re
import subprocess
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hookpop  # noqa: E402

MUTE = os.path.expanduser("~/.claude/.no-list-shape-gate")
STATE = os.environ.get("LIST_SHAPE_STATE", "/tmp")
MIN_ROWS = 8
MAX_ROWS = 20

# Words that say the rows under a heading are work still to do. They count at the start of a heading
# or in a short one; "Files changed for the three tasks:" only mentions tasks.
PENDING_WORDS = re.compile(
    r"\b(pending|to-?dos?|task list|tasks|open (?:items|work|rows)|still open|what'?s left|left to do|remaining|"
    r"not (?:done|started)|backlog|queued?|next up|next, mine|in review|waiting on|parked|snoozed)\b", re.I)
SHORT_HEADING = 4
OWNER = re.compile(r"\b(waiting on you|needs? you|your (?:move|turn|call|side)|blocked on you|for you|yours)\b", re.I)
DONE = re.compile(r"^\W*(done|shipped|finished|completed|merged|landed)\b", re.I)
BOX = re.compile(r"[│┌┐└┘├┤╭╮╰╯━┃]")
BULLET = re.compile(r"^(\s*)(?:[-*•◻☐▢✓✗○●▶]|\[[ x]\])\s+(.*)$")
NUMBERED = re.compile(r"^\s*(?:[-*•]\s+)?[*_`]*(?:#?\d{1,4}[.):]?|[A-Z]{1,3}-?\d{1,4}[a-z]?[.):]?)[*_`]*(?:\s|$)")
FENCE = re.compile(r"^\s*```(.*)$")
TABLE = re.compile(r"^\s*\|(.+)\|\s*$")
RULE = re.compile(r"^[\s|:=─-]+$")


def pending(title):
    words = re.sub(r"\([^)]*\)|[^\w\s'-]", " ", title).split()
    m = PENDING_WORDS.search(" ".join(words))
    return bool(m) and (len(words) <= SHORT_HEADING or len(" ".join(words)[:m.start()].split()) <= 1)


def blocks(text):
    """The reply cut into fenced blocks and plain stretches: (fenced, lines)."""
    out, cur, fenced, lang = [], [], False, ""
    for line in text.split("\n"):
        m = FENCE.match(line)
        if not m:
            cur.append(line)
            continue
        # A fence with a language is code, not a list.
        if cur and not (fenced and lang and lang not in ("text", "txt", "md", "markdown")):
            out.append((fenced, cur))
        cur, lang, fenced = [], m.group(1).strip().lower(), not fenced
    if cur and not fenced:
        out.append((False, cur))
    return out


def indent(line):
    return len(line) - len(line.lstrip())


def heading(line, following, fenced):
    s = line.strip()
    if BULLET.match(line) or NUMBERED.match(line) or TABLE.match(line):
        return False
    if s.startswith("#") or re.fullmatch(r"\*\*.+\*\*:?", s) or s.endswith(":"):
        return True
    if not fenced:
        return False
    lead = re.match(r"[^a-z]*", re.sub(r"\(.*", "", s)).group(0)
    if len(re.findall(r"[A-Z]", lead)) >= 4:
        return True
    return bool(following) and indent(following) > indent(line) == 0


def groups(fenced, lines):
    """Rows under each heading: [(heading, [row, ...], wrapped line count)]."""
    out, title, rows, wrapped, last, header_cells = [], "", [], 0, None, True
    live = [ln for ln in lines if ln.strip()]
    for i, line in enumerate(live):
        if RULE.match(line):
            continue
        if heading(line, live[i + 1] if i + 1 < len(live) else "", fenced):
            out.append((title, rows, wrapped))
            title, rows, wrapped, last, header_cells = line.strip(), [], 0, None, True
            continue
        if TABLE.match(line):
            if header_cells:
                header_cells = False  # the table's own column names
                continue
            rows.append(line.strip().strip("|").strip())
            last = None
            continue
        item = BULLET.match(line) or NUMBERED.match(line)
        if last is not None and indent(line) > indent(last) + 1:
            # A sub-point explains its row and is not a task of its own.
            if not item:
                # "→ what to do" under a row is the second line /tasks prints, not a wrap.
                if not line.strip().startswith("→"):
                    rows[-1] += " " + line.strip()
                    wrapped += fenced
            continue
        if item or fenced:
            rows.append(line.strip())
            last = line
        else:
            # Prose between lists ends the group.
            out.append((title, rows, wrapped))
            title, rows, wrapped, last = line.strip() if line.strip().endswith(":") else "", [], 0, None
    out.append((title, rows, wrapped))
    return [g for g in out if g[0] or g[1]]


def packed(row):
    """Three or more separate tasks joined by commas or semicolons in one row."""
    body = re.sub(r"\([^)]*\)|`[^`]*`|https?://\S+", " ", row)
    # "quiet 20 days, 2 open, 1 on you" counts things about one row; it lists no tasks.
    parts = [p for p in re.split(r"[,;]\s+", body) if len(p.split()) >= 2 and not re.match(r"\d+ (?!\S*\d)", p)]
    return len(parts) >= 3


def faults(text):
    """What is wrong with the pending list in this reply: (row count, [fault, ...])."""
    worst = (0, [])
    for fenced, lines in blocks(text):
        if any(BOX.search(ln) for ln in lines):
            continue
        found = groups(fenced, lines)
        if fenced and not any(pending(t) for t, _, _ in found):
            continue
        # In a fenced list one pending title covers its groups; in prose each list speaks for itself.
        work = [g for g in found if not DONE.match(g[0]) and (fenced or pending(g[0]) or OWNER.search(g[0]))]
        rows = [r for _, rs, _ in work for r in rs]
        if len(rows) < MIN_ROWS:
            continue
        bad = []
        if sum(1 for r in rows if NUMBERED.match(r)) < len(rows) / 2:
            bad.append("rows have no number, so the owner cannot answer by pointing at one")
        many = [r for r in rows if packed(r)]
        if len(many) >= 2:
            bad.append("%d rows hold several tasks each (\"%s\")" % (len(many), many[0][:70]))
        if sum(w for _, _, w in work) >= 2:
            bad.append("rows wrap over several lines")
        titled = [t for t, rs, _ in work if rs]
        owners = [i for i, t in enumerate(titled) if OWNER.search(t)]
        if owners and owners[0] > 0:
            bad.append("the rows waiting on the owner come after other groups")
        if len(rows) > MAX_ROWS:
            bad.append("%d rows at once; show about %d and link the rest" % (len(rows), MAX_ROWS))
        if len(bad) > len(worst[1]):
            worst = (len(rows), bad)
    return worst


SHAPE = """NEEDS YOU (2)
 1  Run `vg login`. It expired, and the audit (3) waits on it
 2  Merge vg #71 once its review clears
MINE, NEXT (1)
 3  Audit the infrastructure and rewrite its plan docs
PARKED (31)  /absolute/path/to/the/full/list.md"""


def warn_log(action):
    """Record this fire in the hook ledger. Telemetry never gets to break the hook."""
    try:
        subprocess.run(["bash", os.path.expanduser("~/.claude/scripts/hooks/warn-log.sh"),
                        "--hook", "list-shape", "--action", action], capture_output=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        pass


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--check":
        with open(sys.argv[2]) as f:
            count, bad = faults(f.read())
        print("%d rows, %d faults" % (count, len(bad)))
        for b in bad:
            print("  " + b)
        return 1 if len(bad) >= 2 else 0
    if os.path.exists(MUTE) or not hookpop.should_run():
        return 0
    try:
        inp = json.load(sys.stdin)
    except ValueError:
        return 0
    reply = inp.get("last_assistant_message") or ""
    _, bad = faults(reply)
    if len(bad) < 2:
        return 0
    mark = os.path.join(STATE, "list-shape-%s-%s" % (
        str(inp.get("session_id"))[:8], hashlib.sha1(reply.encode()).hexdigest()[:16]))
    if inp.get("stop_hook_active") or os.path.exists(mark):
        warn_log("soft")
        print(json.dumps({"systemMessage": "List check: the pending list is still hard to read (%s)." % "; ".join(bad)}))
        return 0
    try:
        open(mark, "w").close()
    except OSError:
        pass
    warn_log("block")
    print(json.dumps({"decision": "block", "reason": (
        "The pending list in your reply is hard to read: " + "; ".join(bad) + ".\n"
        "Send the list again in this shape: what waits on the owner first with the thing to do, one task per row, "
        "one line per row, one run of numbers through the whole list, and parked work as a count with a file link. "
        "Split a packed row into its tasks or move it to the file; never drop one silently.\n\n" + SHAPE)},
        ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
