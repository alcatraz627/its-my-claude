#!/usr/bin/env python3
"""Owner signals: notices when the owner's own words mean something should be
captured now, and tells the agent what to record and where.

Each signal is one entry in signals.json: the phrases that mark it, the hint the
agent reads, how many times it may fire per session, and how heed is measured.
Adding a signal is adding an entry; this file does not change. The guide, with the
entry fields and how to add and retire one: ~/.claude/features/owner-signals.md

Usage:
  signals.py match < prompt.txt     print the hints that fire (at most one per signal)
  signals.py check "some text"      print which signals match, changing no state
  signals.py lint                   check every entry's fields and patterns

Runs from the hinter pipeline (hinters/39-owner-signals.sh). Never fails the prompt:
any error prints nothing.
"""
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser("~")
SIGNALS = os.environ.get("OWNER_SIGNALS_FILE", os.path.join(HERE, "signals.json"))
STATE_DIR = os.environ.get("OWNER_SIGNALS_STATE", os.path.join(HOME, ".claude", ".turn-state"))
LOG = os.environ.get("OWNER_SIGNALS_LOG", os.path.join(HOME, ".claude", "logs", "owner-signals.jsonl"))
HEED = os.path.join(HOME, ".claude", "scripts", "hooks", "heed-writeback.sh")
MUTE = os.path.join(HOME, ".claude", ".no-owner-signals")
REQUIRED = ("id", "why", "match", "hint", "per_session")
HOOK_ID = "owner-signals"   # the slug the hint injector logs this hinter's fires under


def load():
    with open(SIGNALS) as f:
        return json.load(f).get("signals", [])


# Text the owner did not type: a paste, a harness note, another agent's message.
NOT_TYPED = re.compile(r"<(system-reminder|pasted_content|task-notification|local-command-[a-z]+|command-[a-z]+|agent-message)[^>]*>.*?</\1[^>]*>|```.*?```", re.S)
POINT = re.compile(r"^[ \t]*(?:[-*•+]|\(?\d{1,2}[.):]|[a-z][.)]) *\S", re.M)
PICTURE = re.compile(r"\[image[ #:]")


def holds_points(want, low):
    """Is this message a list of points, by its shape: enough list lines, or enough pictures?"""
    return len(POINT.findall(low)) >= want.get("lines", 99) or len(PICTURE.findall(low)) >= want.get("pictures", 99)


def matches(sig, text):
    """Does this signal fire on this text? A skip pattern wins over any match."""
    low = NOT_TYPED.sub(" ", text).lower()
    if any(re.search(p, low, re.M) for p in sig.get("skip", [])):
        return False
    return holds_points(sig.get("points") or {}, low) or any(re.search(p, low) for p in sig["match"])


def fired_count(sid, sig_id):
    try:
        with open(os.path.join(STATE_DIR, "owner-signals-%s.json" % sid[:36])) as f:
            return json.load(f).get(sig_id, 0)
    except (OSError, ValueError):
        return 0


def note_fire(sid, sig, text):
    path = os.path.join(STATE_DIR, "owner-signals-%s.json" % sid[:36])
    try:
        with open(path) as f:
            st = json.load(f)
    except (OSError, ValueError):
        st = {}
    st[sig["id"]] = st.get(sig["id"], 0) + 1
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(path, "w") as f:
        json.dump(st, f)
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a") as f:
        f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "sid": sid[:8], "signal": sig["id"],
                            "head": " ".join(text.split())[:120]}) + "\n")
    heed = sig.get("heed") or {}
    if heed.get("check"):
        args = ["bash", HEED, "arm", HOOK_ID, heed["check"]] + ([heed["arg"]] if heed.get("arg") else []) + [sid]
        subprocess.run(args, capture_output=True, timeout=5)


def cmd_match(text):
    if os.path.exists(MUTE) or not text.strip():
        return 0
    sid = os.environ.get("CLAUDE_HINT_SID") or os.environ.get("CLAUDE_CODE_SESSION_ID") or ""
    hints = []
    for sig in load():
        if not matches(sig, text):
            continue
        if sid and fired_count(sid, sig["id"]) >= int(sig["per_session"]):
            continue
        if sid:
            note_fire(sid, sig, text)
        hints.append(sig["hint"])
    if hints:
        print(" ".join(hints))
    return 0


def cmd_lint():
    bad = []
    seen = set()
    for i, sig in enumerate(load()):
        name = sig.get("id", "#%d" % i)
        for k in REQUIRED:
            if k not in sig:
                bad.append("%s: missing %s" % (name, k))
        if name in seen:
            bad.append("%s: duplicate id" % name)
        seen.add(name)
        for p in sig.get("match", []) + sig.get("skip", []):
            try:
                re.compile(p)
            except re.error as e:
                bad.append("%s: bad pattern %r: %s" % (name, p, e))
        heed = sig.get("heed") or {}
        if heed and heed.get("check") not in ("skill-invoked", "persona-adopted", "task-store-nonempty"):
            bad.append("%s: heed check %r is not one heed-writeback.sh knows" % (name, heed.get("check")))
    print("\n".join(bad) if bad else "ok: %d signal(s)" % len(seen))
    return 1 if bad else 0


def main(argv):
    cmd = argv[0] if argv else "match"
    try:
        if cmd == "match":
            return cmd_match(sys.stdin.read())
        if cmd == "check":
            text = " ".join(argv[1:])
            print("\n".join(s["id"] for s in load() if matches(s, text)) or "none")
            return 0
        if cmd == "lint":
            return cmd_lint()
    except Exception:
        return 0 if cmd == "match" else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
