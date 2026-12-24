#!/usr/bin/env python3
"""Tells the owner's phone that an agent is standing on a permission question nobody at the Mac has answered.

permission-notify.sh runs this with the PermissionRequest hook's input. It sends one notice as soon
as the owner is away, or after nine minutes if they are here and it still stands, and sends nothing
once the question is answered. The csync agent on this Mac carries the notice to the phone.

This is the second road. While Switchboard's hook holds the question and Frontdesk runs, Frontdesk puts
it on the phone as a card with Approve and Reject, and this stays silent.

HELD_NOTICE_URL, HELD_NOTICE_DESK, HELD_NOTICE_ASKS, HELD_NOTICE_S4S, HELD_NOTICE_EVERY and HELD_NOTICE_FOR are for the tests.
"""
import glob
import json
import os
import subprocess
import sys
import time
import urllib.request

URL = os.environ.get("HELD_NOTICE_URL") or "http://127.0.0.1:8790/notify"
S4S = os.environ.get("HELD_NOTICE_S4S") or os.path.expanduser("~/.claude/scripts/s4s/s4s")
DESK = os.environ.get("HELD_NOTICE_DESK") or "http://127.0.0.1:5127/api/health"
ASKS = os.environ.get("HELD_NOTICE_ASKS") or os.path.expanduser("~/.claude/.permission-ask")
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


class Answer:
    """Reads the agent's transcript as it grows. The same call may have run before, so only a result from now on counts."""

    def __init__(self, path, tool, given):
        self.path, self.tool, self.given = path, tool, given
        self.asked = time.strftime("%Y-%m-%dT%H:%M:%S.", time.gmtime())
        self.calls, self.rest = set(), b""
        try:
            self.at = max(0, os.path.getsize(path) - 4_000_000)
        except OSError:
            self.at = 0

    def given_yet(self):
        try:
            with open(self.path, "rb") as f:
                f.seek(self.at)
                new = f.read()
        except OSError:
            return False
        self.at += len(new)
        lines = (self.rest + new).split(b"\n")
        self.rest = lines.pop()
        for line in lines:
            if b'"tool_use' not in line and b'"tool_result"' not in line:
                continue
            try:
                step = json.loads(line)
                content = (step.get("message") or {}).get("content")
            except (ValueError, AttributeError):
                continue
            for block in content if isinstance(content, list) else []:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use" and block.get("name") == self.tool and block.get("input") == self.given:
                    self.calls.add(block.get("id"))
                elif block.get("type") == "tool_result" and block.get("tool_use_id") in self.calls and str(step.get("timestamp")) >= self.asked:
                    return True
        return False


def owner_here():
    """Only a listener that is running can say the owner is here."""
    try:
        said = json.loads(subprocess.run([S4S, "status", "--json"], capture_output=True, text=True, timeout=20).stdout)
        return bool(said["watching"] and said["owner"]["here"])
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return False


def on_the_desk(req):
    """True when Frontdesk is up and this very question is among those it lists."""
    for path in glob.glob(os.path.join(ASKS, glob.escape(str(req.get("session_id"))) + "--*.json")):
        try:
            with open(path) as f:
                held = json.load(f)
            if (held.get("tool"), held.get("agent") or "") == (req.get("tool_name"), req.get("agent_id") or ""):
                with urllib.request.urlopen(DESK, timeout=5) as said:
                    return said.status == 200
        except (OSError, ValueError):
            continue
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
    answer, end = Answer(transcript_of(req), req.get("tool_name"), req.get("tool_input")), time.time() + STANDS_FOR
    while time.time() < end and owner_here():
        time.sleep(EVERY)
        if answer.given_yet():
            return 0
    if answer.given_yet():
        return 0
    if on_the_desk(req):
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
