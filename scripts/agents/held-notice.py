#!/usr/bin/env python3
"""Tells the owner's phone that an agent is standing on a permission question nobody at the Mac has answered.

permission-notify.sh runs this with the PermissionRequest hook's input. It sends one notice as soon
as the owner is away, or after nine minutes if they are here and it still stands, and sends nothing
once the question is answered. The csync agent on this Mac carries the notice to the phone.

HELD_NOTICE_URL, HELD_NOTICE_S4S, HELD_NOTICE_EVERY and HELD_NOTICE_FOR are for the tests.
"""
import json
import os
import subprocess
import sys
import time
import urllib.request

URL = os.environ.get("HELD_NOTICE_URL") or "http://127.0.0.1:8790/notify"
S4S = os.environ.get("HELD_NOTICE_S4S") or os.path.expanduser("~/.claude/scripts/s4s/s4s")
EVERY = float(os.environ.get("HELD_NOTICE_EVERY") or 15)
# Under the ten minutes Claude Code gives a hook.
STANDS_FOR = float(os.environ.get("HELD_NOTICE_FOR") or 540)
# These already reach the phone as questions of their own.
OWN_ROAD = {"AskUserQuestion"}


def transcript_of(req):
    """A sub-agent's own transcript, or the session's when the main agent asks."""
    main = req.get("transcript_path") or ""
    if not req.get("agent_id"):
        return main
    return os.path.join(main[:-len(".jsonl")], "subagents", "agent-%s.jsonl" % req["agent_id"])


def answered(path, tool, given):
    """True when the newest call like this one has its result. A call that cannot be found counts as unanswered."""
    call = None
    results = set()
    try:
        with open(path, errors="replace") as f:
            for line in f:
                if '"tool_use' not in line and '"tool_result"' not in line:
                    continue
                try:
                    content = json.loads(line).get("message", {}).get("content")
                except (ValueError, AttributeError):
                    continue
                for block in content if isinstance(content, list) else []:
                    if not isinstance(block, dict):
                        continue
                    if block.get("type") == "tool_use" and block.get("name") == tool and block.get("input") == given:
                        call = block.get("id")
                    elif block.get("type") == "tool_result":
                        results.add(block.get("tool_use_id"))
    except OSError:
        return False
    return call in results


def owner_here():
    """Only a listener that is running can say the owner is here."""
    try:
        said = json.loads(subprocess.run([S4S, "status", "--json"], capture_output=True, text=True, timeout=20).stdout)
        return bool(said["watching"] and said["owner"]["here"])
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return False


def asker(req):
    if not req.get("agent_id"):
        return "Claude"
    try:
        with open(transcript_of(req)[:-len(".jsonl")] + ".meta.json") as f:
            meta = json.load(f)
        return meta.get("name") or meta.get("description") or "An agent"
    except (OSError, ValueError):
        return "An agent"


def notice(req):
    given = req.get("tool_input") if isinstance(req.get("tool_input"), dict) else {}
    what = next((given[k] for k in ("command", "file_path", "url", "query", "description") if isinstance(given.get(k), str)), "")
    project = os.path.basename(req.get("cwd") or "")
    return {"app": "gcc", "title": ("%s waits for approval" % asker(req))[:190],
            "text": ("%s\n%s: %s" % (project, req.get("tool_name", "Tool"), what))[:2000]}


def main():
    try:
        req = json.load(sys.stdin)
    except ValueError:
        return 0
    if req.get("tool_name") in OWN_ROAD:
        return 0
    path, end = transcript_of(req), time.time() + STANDS_FOR
    while time.time() < end and owner_here():
        time.sleep(EVERY)
        if answered(path, req.get("tool_name"), req.get("tool_input")):
            return 0
    if answered(path, req.get("tool_name"), req.get("tool_input")):
        return 0
    post = urllib.request.Request(URL, json.dumps(notice(req)).encode(), {"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(post, timeout=5).close()
    except OSError as e:
        print("held-notice: the phone notice was not taken: %s" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
