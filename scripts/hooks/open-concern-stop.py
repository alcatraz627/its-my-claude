#!/usr/bin/env python3
"""Holds a reply that calls work ready while something the owner said about its screens
goes unmentioned.

The case it stops: the owner says a screen is messy, the agent fixes the four items it
was given, and the next reply calls the PR release ready. The complaint was typed in an
earlier session of the same project, so nothing in the conversation showed it
(mist-20261204-110612-e7).

Stop hook. When the final reply says something is ready to merge, release, ship, try or
review, it reads what the owner typed about this project in the last 36 hours (Claude
Code's own prompt history) and picks the sentences that complain about a screen. Those
the reply does not speak to are quoted back, at most three, each once a session. The
agent answers by saying how each was settled or that it is still open; a complaint about
something else takes one short line.

Sibling: ui-callouts-gate.sh holds a done claim on complaints an agent saved as rows.
This one needs nobody to have saved them. Replayed over three weeks: 26 holds in 2,091 turn endings,
about one a day.
Owner off-switch: hook-snooze.sh add open-concern. Test: open-concern-stop.test.py
"""
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hookpop  # noqa: E402

HOME = os.path.expanduser("~")
TYPED = os.environ.get("OPEN_CONCERN_TYPED", os.path.join(HOME, ".claude", "history.jsonl"))
STATE = os.environ.get("OPEN_CONCERN_STATE", "/tmp")
LOOK_BACK_H = 36
SHOW = 3
# Folders that hold many projects: words typed there are not about the one in hand.
SHARED = {os.path.join(HOME, p).rstrip("/") for p in ("", "Code", "Code/Versable", "Code/Claude", ".claude")}

COMPLAINT = re.compile(
    r"\b(mess(?:y)?|overwhelm\w*|confus\w*|cramped|ugly|novice|clunky|clutter\w*|smelly|weird|unusable|unclear|noisy|barren|bland|simplistic"
    r"|incomplete|misleading|inconsistent|half.?(?:baked|done)|hard to (?:read|use|find|follow|see|tell)"
    r"|(?:can.?t|cannot) (?:find|see|tell|understand)|needs? (?:\w+ )?(?:improvement|improving|polish)|standardi[sz]e"
    r"|doesn.?t (?:feel|look|work)|not (?:at all|usable|useful|intuitive|complete|clear|fixed|fixes|implemented|properly|done)"
    r"|still (?:not|broken|wrong|works? weird|don.?t|doesn.?t)|too (?:many|much|long|dense|busy|small|big)|spacing"
    r"|(?:feels?|looks?) (?:off|dated|wrong|bad|weird|broken|so))\b", re.I)
SCREEN = re.compile(r"\b(ui|ux|screens?|pages?|layout|dashboard|menu|table|form|dialog|modal|panel|wizard|button|view|sidebar"
                    r"|header|card|flow|setup|widget|tabs?|popup|dropdowns?|settings|chips?)\b", re.I)
READY = re.compile(
    r"\b(?:release[- ]ready|ready (?:to|for) (?:you to )?(?:be )?(?:merged?|release|ship|deploy|use|try)\b"
    r"|ready for (?:your |a |the )?(?:final )?(?:review|merge|release)\b|ready for \w+ to (?:merge|review|try|use)\b"
    r"|good to (?:merge|ship)\b)", re.I)
# "Not ready", "once it is ready", "I withdraw ready": no claim.
UNSAID = re.compile(r"\b(not|isn.?t|aren.?t|never|until|once|when|if|before|nothing|after|will be|to be|withdraw|called?)\b", re.I)
COMMON = set("""this that with from have what when your just also like need needs does dont doesn were they them there then
than would should could about which make made more some still very only into page pages screen screens please thing things look
looks these those want wanna table show because even much being know image the and""".split())


def words(text):
    return {w for w in re.findall(r"[a-z]{4,}", text.lower())} - COMMON


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def ready_claim(reply):
    """The sentence that calls something ready, or None. Quoted and code text describes, so it is left out."""
    prose = re.sub(r"```.*?```|`[^`\n]*`|^\s*>.*$", "", reply, flags=re.S | re.M)
    for s in sentences(prose):
        m = READY.search(s)
        if m and not UNSAID.search(s[:m.start()][-60:]) and not s.endswith("?"):
            return s
    return None


def project_of(path):
    """The repo a folder belongs to. A worktree in a `_wt` folder is named after its repo."""
    path = path.rstrip("/")
    m = re.match(r"(.*)/_wt/([^/]+)", path)
    return (m.group(1), m.group(2)) if m else (path, None)


def same_project(typed_in, cwd):
    if typed_in.rstrip("/") in SHARED:
        return False
    a, a_tree = project_of(typed_in)
    b, b_tree = project_of(cwd)
    if a_tree or b_tree:
        # `_wt/<repo>-<topic>` belongs to `<repo>` beside it.
        repo_a = os.path.basename(a) if not a_tree else a_tree
        repo_b = os.path.basename(b) if not b_tree else b_tree
        return repo_a.startswith(repo_b) or repo_b.startswith(repo_a)
    return a == b or a.startswith(b + "/") or b.startswith(a + "/")


def complaints(cwd, now):
    """(when, sentence) for each complaint about a screen the owner typed in this project lately, oldest first."""
    found = []
    try:
        with open(TYPED, errors="replace") as f:
            rows = f.readlines()[-int(os.environ.get("OPEN_CONCERN_ROWS", 4000)):]
    except OSError:
        return []
    for row in rows:
        try:
            r = json.loads(row)
            at, text, where = r["timestamp"] / 1000, r.get("display") or "", r.get("project") or ""
        except (ValueError, KeyError, TypeError):
            continue
        if not now - LOOK_BACK_H * 3600 < at < now or text.startswith("/goal") or not same_project(where, cwd):
            continue
        found += [(at, s) for s in sentences(text[:6000]) if len(s) < 1200 and COMPLAINT.search(s) and SCREEN.search(s)]
    return found


def speaks_to(reply_words, complaint):
    """Does the reply mention the complaint? A long one shares a few words with any reply, so it takes more."""
    own = words(complaint)
    return len(own & reply_words) >= max(2, round(len(own) * 0.2))


def main():
    if not hookpop.should_run():
        return 0
    try:
        inp = json.load(sys.stdin)
        reply, cwd, sid = inp.get("last_assistant_message") or "", inp.get("cwd") or "", inp.get("session_id") or ""
    except (ValueError, AttributeError):
        return 0
    if not (reply and cwd and sid) or inp.get("stop_hook_active"):
        return 0
    claim = ready_claim(reply)
    if not claim:
        return 0
    now = float(os.environ.get("OPEN_CONCERN_NOW") or time.time())
    asked_file = os.path.join(STATE, f"claude-open-concern-{sid[:8]}")
    try:
        asked = set(open(asked_file).read().split("\n"))
    except OSError:
        asked = set()
    said = words(reply)
    left = [(at, s) for at, s in complaints(cwd, now) if str(int(at)) + s[:40] not in asked and not speaks_to(said, s)][-SHOW:]
    if not left:
        return 0
    snooze = subprocess.run(["bash", os.path.join(HERE, "hook-snooze.sh"), "check", "open-concern"], capture_output=True, timeout=5)
    if snooze.returncode == 0:
        return 0
    with open(asked_file, "a") as f:
        f.write("".join(str(int(at)) + s[:40] + "\n" for at, s in left))
    subprocess.run(["bash", os.path.join(HERE, "warn-log.sh"), "--hook", "open-concern", "--action", "block", "--heeded", "unknown"],
                   capture_output=True, timeout=5)
    quoted = "\n".join(f"- {time.strftime('%d %b %H:%M', time.localtime(at))}: \"{' '.join(s.split())[:260]}\"" for at, s in left)
    print(json.dumps({"decision": "block", "reason": (
        f"[open-concern] The reply says \"{claim[:120]}\", and the owner said this about this project's screens, which the reply "
        f"does not mention:\n{quoted}\nA complaint about a screen is about the whole screen, not only the items it names. For each, say "
        "in the reply how it was settled and where to see it, or that it is still open and so this is not ready. If it is about "
        "something else, one short line is enough. Each is asked once a session. Owner off-switch: hook-snooze.sh add open-concern")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
