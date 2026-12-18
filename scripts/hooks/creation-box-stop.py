#!/usr/bin/env python3
"""Refuses to end a turn that recorded something for the owner without showing it.

An atone, affirm, pin or proposal created this turn prints its record into the
tool output, which the owner never sees: an "atone recorded" box went unseen on
2026-10-23. The owner asked (2026-10-24) that the reply show the standard box with
the details every time, and that skipping it block the turn.

Stop hook. A turn whose Bash calls created one of these (the command ran
atone.sh/affirm.sh/propose.sh add or i-dream pin add, and its output carries the
new id) must end on a reply that shows a box (a ┌ line) and names each new id.
Blocks once per distinct reply, then becomes a note so a session never wedges.
With gcc-mods loaded the agent is not sent back: the mod runs `--show` before this
gate, draws each box on the owner's screen, then runs `--mark <session> <ids>` for the boxes it
drew, and a record marked that way is not asked for.
Telemetry: ~/.claude/logs/creation-box-gate.jsonl. Mute: touch ~/.claude/.no-creation-box-gate, or set CREATION_BOX_GATE_OFF=1; either also silences --show
Replay over real transcripts: creation-box-stop.py --replay <dir> [--days N]
"""
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hookpop  # noqa: E402

MUTE = os.environ.get("CREATION_BOX_MUTE") or os.path.expanduser("~/.claude/.no-creation-box-gate")
RECORD_BOX = os.path.expanduser("~/.claude/scripts/box/record-box.py")
STATE = os.environ.get("CREATION_BOX_STATE", "/tmp")
# The log feeds two weekly reviews, so it lives where a reboot does not clear it.
LOG = os.path.join(os.environ.get("CREATION_BOX_STATE") or os.path.expanduser("~/.claude/logs"),
                   "creation-box-gate.jsonl")

# command shape -> the id its output carries, and the box kind to show it in
CREATORS = [
    (re.compile(r"\batone\.sh\s+add\b"), re.compile(r"\bmist-\d{8}-\d{6}-[0-9a-z]+"), "atone"),
    (re.compile(r"\baffirm\.sh\s+add\b"), re.compile(r"\baff-\d{8}-\d{6}-[0-9a-z]+"), "affirm"),
    (re.compile(r"\bpropose\.sh\s+add\b"), re.compile(r"\bprop-\d{8}-\d{6}-[0-9a-z]+"), "proposal"),
    (re.compile(r"\bi-dream\s+pin\s+add\b"), re.compile(r"\bpin-\d{14}-[0-9a-z]+"), "pin"),
]
BOX = re.compile(r"^\s*┌", re.M)
# User-role text nobody typed. It arrives in the middle of a turn (a skill's body, a task
# notification, a reminder), so it must not hide what the turn recorded before it.
MID_TURN = tuple(hookpop.PREFIXES) + ("Base directory for this skill:", "<system-reminder>", "<teammate-message",
                                      "<task-notification>", "[Request interrupted")


def starts_turn(parts):
    """Does this user message open a new turn? Only text the owner typed does."""
    texts = [parts] if isinstance(parts, str) else [p.get("text", "") for p in parts or []
                                                    if isinstance(p, dict) and p.get("type") == "text"]
    return any(t.strip() and not t.lstrip().startswith(MID_TURN) for t in texts)


def turns(tp):
    """Yield (tool_pairs, final_reply) per user turn: tool_pairs is [(command, output)]."""
    pending, pairs, reply = {}, [], ""
    with open(tp, errors="replace") as f:
        for line in f:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            msg = d.get("message") or {}
            parts = msg.get("content")
            if d.get("type") == "user":
                if starts_turn(parts):
                    if pairs or reply:
                        yield pairs, reply
                    pending, pairs, reply = {}, [], ""
                    continue
                for p in parts if isinstance(parts, list) else []:
                    if isinstance(p, dict) and p.get("type") == "tool_result" and p.get("tool_use_id") in pending:
                        c = p.get("content")
                        text = c if isinstance(c, str) else " ".join(
                            x.get("text", "") for x in (c or []) if isinstance(x, dict))
                        pairs.append((pending.pop(p["tool_use_id"]), text))
            elif d.get("type") == "assistant":
                for p in parts or []:
                    if not isinstance(p, dict):
                        continue
                    if p.get("type") == "tool_use" and p.get("name") == "Bash":
                        pending[p.get("id")] = (p.get("input") or {}).get("command", "")
                    elif p.get("type") == "text" and p.get("text", "").strip():
                        reply = p["text"]
    if pairs or reply:
        yield pairs, reply


def created(pairs):
    out = []
    for cmd, text in pairs:
        for verb, idre, kind in CREATORS:
            if verb.search(cmd):
                out += [(kind, i) for i in dict.fromkeys(idre.findall(text))]
    return out


def missing(made, reply):
    if not made:
        return []
    has_box = bool(BOX.search(reply))
    return [(k, i) for k, i in made if not (has_box and i in reply)]


def replay(root, days):
    cut = time.time() - days * 86400
    stats = {"transcripts": 0, "turns_with_creations": 0, "would_block": 0, "examples": []}
    for tp in glob.glob(os.path.join(root, "**", "*.jsonl"), recursive=True):
        if os.path.getmtime(tp) < cut:
            continue
        stats["transcripts"] += 1
        try:
            for pairs, reply in turns(tp):
                made = created(pairs)
                if not made:
                    continue
                stats["turns_with_creations"] += 1
                miss = missing(made, reply)
                if miss:
                    stats["would_block"] += 1
                    if len(stats["examples"]) < 8:
                        stats["examples"].append({"file": tp, "missing": miss, "reply_head": reply[:160]})
        except OSError:
            continue
    print(json.dumps(stats, indent=1, ensure_ascii=False))


def log(row):
    try:
        with open(LOG, "a") as f:
            f.write(json.dumps(row) + "\n")
    except OSError:
        pass


def warn_log(action):
    """Record this fire in the hook ledger. Telemetry never gets to break the hook."""
    try:
        subprocess.run(["bash", os.path.expanduser("~/.claude/scripts/hooks/warn-log.sh"), "--hook", "creation-box", "--action", action],
                       capture_output=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        pass


def muted():
    """Has the owner turned this check off, by the mute file or the env switch?"""
    return os.path.exists(MUTE) or os.environ.get("CREATION_BOX_GATE_OFF") == "1"


def seen_mark(sid, rid):
    """The marker that says the owner has already been shown this record in this session."""
    return os.path.join(STATE, f"creation-box-{sid}-shown-{rid}")


def last_turn(inp):
    """This turn's tool pairs and the reply just sent, or None when there is no turn."""
    tp = inp.get("transcript_path")
    last = None
    for last in turns(tp) if tp and os.path.exists(tp) else []:
        pass
    if not last:
        return None
    pairs, reply = last
    # The Stop input carries the reply just sent; the transcript lags one message
    # at Stop time, so its copy is only the fallback. The tool pairs still come from it.
    return pairs, inp.get("last_assistant_message") or reply


def show():
    """Draw the boxes this turn still owes the owner, for gcc-mods to put on screen.

    Reads the Stop input on stdin and prints {"boxes": [{"kind", "id", "text"}]}.
    Marks nothing: the mod calls `--mark` once a box is on screen, so a draw that
    fails leaves the box owed. A record record-box.py cannot draw is left out, and
    the gate still asks the agent for it. When the owner has muted the check,
    nothing is drawn.
    """
    boxes = []
    if muted():
        print(json.dumps({"boxes": boxes}))
        return
    try:
        inp = json.load(sys.stdin)
        turn = last_turn(inp) if hookpop.should_run() else None
    except (ValueError, OSError):
        turn = None
    if turn:
        pairs, reply = turn
        sid = str(inp.get("session_id"))[:8]
        for kind, rid in missing(created(pairs), reply):
            if os.path.exists(seen_mark(sid, rid)):
                continue
            try:
                r = subprocess.run(["python3", RECORD_BOX, rid], capture_output=True, text=True, timeout=10)
            except (OSError, subprocess.SubprocessError):
                continue
            if r.returncode != 0 or not r.stdout.strip():
                continue
            boxes.append({"kind": kind, "id": rid, "text": r.stdout.rstrip()})
    print(json.dumps({"boxes": boxes}, ensure_ascii=False))


def mark_shown(args):
    """Record that the owner has been shown these records: `--mark <session_id> <record_id>...`.

    The mod runs it after a box is on screen, and the gate then stops asking for it.
    An id that is not a plain record id is skipped, so it cannot name a path.
    """
    if len(args) < 2:
        return
    sid = str(args[0])[:8]
    shown = []
    for rid in args[1:]:
        if not re.fullmatch(r"[A-Za-z0-9-]+", rid):
            continue
        try:
            open(seen_mark(sid, rid), "w").close()
        except OSError:
            continue
        shown.append(rid)
    if shown:
        log({"ts": time.time(), "session": sid, "action": "shown", "ids": shown})


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--show":
        return show()
    if len(sys.argv) > 1 and sys.argv[1] == "--mark":
        return mark_shown(sys.argv[2:])
    if len(sys.argv) > 2 and sys.argv[1] == "--replay":
        days = int(sys.argv[sys.argv.index("--days") + 1]) if "--days" in sys.argv else 30
        return replay(sys.argv[2], days)
    if muted() or not hookpop.should_run():
        return
    try:
        inp = json.load(sys.stdin)
        turn = last_turn(inp)
    except (ValueError, OSError):
        return
    if not turn:
        return
    pairs, reply = turn
    sid = str(inp.get("session_id"))[:8]
    made = created(pairs)
    miss = missing(made, reply)
    # A background task's notice wakes the agent without opening a new turn, so the same
    # turn can end many times. A record the owner has already been shown, in the reply
    # or by gcc-mods on screen, is not asked for again.
    seen = lambda i: seen_mark(sid, i)
    for _, i in [m for m in made if m not in miss]:
        try:
            open(seen(i), "w").close()
        except OSError:
            pass
    miss = [m for m in miss if not os.path.exists(seen(m[1]))]
    if not miss:
        return
    sig = hashlib.sha1(reply.encode()).hexdigest()[:16]
    mark = os.path.join(STATE, f"creation-box-{sid}-{sig}")
    names = ", ".join(f"{k} {i}" for k, i in miss)
    if os.path.exists(mark):
        log({"ts": time.time(), "session": sid, "action": "note", "missing": miss})
        warn_log("soft")
        print(json.dumps({"systemMessage": f"Creation-box gate: the reply still does not show {names} in a box."}))
        return
    try:
        open(mark, "w").close()
    except OSError:
        pass
    log({"ts": time.time(), "session": sid, "action": "block", "missing": miss})
    # record-box.py draws every one of these kinds from the stored record, so
    # the fix is one command per id; the reason stays one line because the
    # harness clips a block reason.
    cmds = " ; ".join(f"python3 ~/.claude/scripts/box/record-box.py {i}" for _, i in miss)
    warn_log("block")
    print(json.dumps({"decision": "block", "reason": (
        f"This turn recorded {names}, but the reply does not show it (the owner never sees tool output). "
        f"Run {cmds}, then paste each box and the line under it into the reply.")},
        ensure_ascii=False))


if __name__ == "__main__":
    main()
