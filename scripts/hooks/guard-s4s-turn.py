#!/usr/bin/env python3
"""Tells an agent that uses the screen without a turn when that gets in another agent's way. It never blocks.

s4s hands out turns on the screen for the nights when several agents share this Mac. Most of the time nobody
else wants it, so an agent that skips the booking then hears nothing (owner, 23 December: "the booking should
not actually be a detriment"). Two cases speak:

  - Another agent has the desk, or is next for it: a note every time, with who and until when.
  - Nobody does, and this one presses keys or the mouse: one note in the whole session, with the command.

Pressing is cliclick, desktop.sh click|type|key|space|focus, and AppleScript that types, clicks or brings an app
forward. `open` and a picture of the whole screen only count in the first case. `open -g`, a picture of one
window (screencapture -l) and anything inside a script are left alone.

PreToolUse on Bash, started by bash-front.py. Turns: ~/.claude/state/s4s/state.json. Each note, and the first turn
the same session takes after one, goes to the warn log as `s4s-turn`. Mute: touch ~/.claude/.no-s4s-turn-note
Tests: guard-s4s-turn.test.py
"""
import importlib.util
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser("~")
S4S = os.environ.get("S4S_STATE", os.path.join(HOME, ".claude", "state", "s4s"))
MUTE = os.path.join(HOME, ".claude", ".no-s4s-turn-note")
DESK = {"screen", "still", "apps"}      # as in s4s: any two of these disturb each other
PRESSES = {"click", "type", "key", "space", "focus"}


def commands(cmd):
    spec = importlib.util.spec_from_file_location("shell_scan", os.path.join(HERE, "shell-scan.py"))
    scan = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(scan)
    return scan.scan_commands(cmd)


def use_of(argv):
    """How one command uses the desk: `press`, `show`, or None."""
    if argv and os.path.basename(argv[0]) in ("bash", "sh", "zsh"):
        argv = argv[1:]
    name, rest = os.path.basename(argv[0]) if argv else "", argv[1:]
    if name == "cliclick":
        return "press"
    if name == "desktop.sh":
        return "press" if rest[:1] and rest[0] in PRESSES else None
    if name == "osascript":
        return "press" if re.search(r"\b(keystroke|key code|click|activate|frontmost)\b", " ".join(rest)) else None
    flags = "".join(a[1:] for a in rest if re.fullmatch(r"-[A-Za-z]+\d*", a))
    if name == "screencapture":
        return None if "l" in flags else "show"
    if name == "open":
        return None if "g" in flags or "--background" in rest else "show"
    return None


def turns(now):
    """(everyone with the desk: name, session, end; the first one waiting for it)."""
    try:
        with open(os.path.join(S4S, "state.json")) as f:
            state = json.load(f)
        have = [(x["who"], x.get("sid"), x["end"]) for x in state.get("slots", []) if DESK & set(x["needs"]) and x["end"] > now]
        wait = [(x["who"], x.get("sid")) for x in state.get("queue", []) if DESK & set(x["needs"]) and (x.get("from") or 0) <= now]
        return have, wait[0] if wait else None
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return [], None


def log(*words):
    subprocess.run(["bash", os.path.join(HERE, "warn-log.sh"), "--hook", "s4s-turn", *words], capture_output=True, timeout=5)


def judge(cmd, sid, now, told):
    """The note for this command, or None. `told` is what this session has heard: `once`, and `open` until it takes a turn."""
    uses = [u for u in map(use_of, commands(cmd)) if u]
    if not uses or re.search(r"\bs4s\s+(run|holds)\b", cmd):
        return None
    have, wait = turns(now)
    if any(s == sid for _, s, _ in have):
        if told.pop("open", None):
            log("--heed-of", "s4s-turn:" + sid, "--heeded", "true")
        return None
    how = 's4s ask --for 5m --why "..."'
    if have:
        who, _, end = have[0]
        return "[s4s] %s has the screen until %s, and this can disturb it. Leave the screen alone until then, or join the queue: %s" % (
            who, time.strftime("%H:%M", time.localtime(end)), how)
    if wait and wait[1] != sid:
        return "[s4s] %s is next for the screen. Join the queue before you use it: %s" % (wait[0], how)
    if "press" in uses and not told.get("once"):
        return "[s4s] Nobody has the screen, so a turn is yours at once while the owner is away, and keeps the other agents off it: %s" % how
    return None


def main():
    inp = json.load(sys.stdin)
    cmd, sid = (inp.get("tool_input") or {}).get("command") or "", re.sub(r"[^\w-]", "_", inp.get("session_id") or "")
    if not cmd or not sid or os.path.exists(MUTE):
        return
    path = os.path.join(S4S, "told", sid)
    try:
        with open(path) as f:
            told = json.load(f)
    except (OSError, ValueError):
        told = {}
    was = dict(told)
    note = judge(cmd, sid, time.time(), told)
    if note:
        told.update(once=True, open=True)
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": note}}))
        log("--action", "nudge", "--heeded", "unknown", "--detail", "empty" if note.startswith("[s4s] Nobody") else "in the way")
    if told != was:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            json.dump(told, f)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass     # a note is never worth a failed command
