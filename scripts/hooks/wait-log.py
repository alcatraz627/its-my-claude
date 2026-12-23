#!/usr/bin/env python3
"""Records whether a session had other work it could have done each time it stopped to wait for a background job.

Runs at the end of every turn (hook-orchestrator/Stop.tasks) and never speaks. It writes a row only when a job is
still running. It stops by itself on END, once there is enough to decide whether waiting needs a guard.

  wait-log.py            the hook: reads the Stop input
  wait-log.py report     how much waiting there was, and how much of it had other work ready
"""
import datetime as dt
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "keepwarm"))

LOG = os.environ.get("WAIT_LOG") or os.path.expanduser("~/.claude/logs/waits.jsonl")
END = os.environ.get("WAIT_LOG_END") or "2027-01-05"
# A task that says itself that it waits: on the owner, on a date, or on somebody else.
HELD = re.compile(r"(?i)^\W*(?:owner\b|on hold\b|blocked\b|waiting\b|after\b|(?:on )?\d{1,2} (?:jan|feb|mar|apr|may|june?|july?|aug|sep|oct|nov|dec))"
                  r"|\bowner only\b|\bwith the owner\b|(?<!-)\bonce (?!and\b|a\b)|\bthe owner (?:picks|decides|answers|rules)\b"
                  r"|\bwhen (?:the |it |they )?\w* ?(?:lands?|arrives?|answers?|is back|is done)\b|(?<!what )\bwaits? (?:on|for)\b")


def now():
    return dt.datetime.now(dt.timezone.utc)


def ready(tasks):
    """Subjects of the tasks nobody has started and nothing holds back, by a link, a mark or their own words."""
    still_open = {str(t.get("id")) for t in tasks if t.get("status") != "completed"}
    return [str(t.get("subject") or "") for t in tasks
            if t.get("status") == "pending" and not still_open & {str(b) for b in t.get("blockedBy") or []}
            and not (t.get("metadata") or {}).get("blocked") and not HELD.search(str(t.get("subject") or ""))]


def record(inp):
    if now().date().isoformat() >= END:
        return
    import keepwarm
    if not keepwarm.background_live(inp):
        return
    sid = str(inp.get("session_id") or "")
    tasks = keepwarm.task_list(sid)
    names = ready(tasks) if tasks else []
    row = {"ts": now().isoformat(timespec="seconds"), "sid": sid[:8], "cwd": inp.get("cwd"), "transcript": inp.get("transcript_path"),
           "jobs": [keepwarm.short(j) for j in keepwarm.running_jobs(inp)],
           "label": "no list" if not tasks else "ready" if names else "nothing ready", "ready": names[:5]}
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a") as f:
        f.write(json.dumps(row) + "\n")


def when(text):
    return dt.datetime.fromisoformat(str(text).replace("Z", "+00:00"))


def waits_ended(path, starts):
    """{start: the time of the first thing that happened in the transcript after it}."""
    left, out = sorted(starts), {}
    try:
        with open(path) as f:
            for line in f:
                if not left:
                    break
                if '"type":"user"' not in line:
                    continue
                try:
                    at = when(json.loads(line)["timestamp"])
                except (ValueError, KeyError):
                    continue
                while left and at > left[0]:
                    out[left.pop(0)] = at
    except OSError:
        pass
    return out


def report():
    rows = []
    if os.path.exists(LOG):
        with open(LOG) as f:
            rows = [json.loads(line) for line in f if line.strip()]
    if not rows:
        print("No waits recorded yet.")
        return
    by_file = {}
    for r in rows:
        by_file.setdefault(r.get("transcript") or "", []).append(when(r["ts"]))
    ended = {f: waits_ended(f, starts) for f, starts in by_file.items()}
    total = {}
    for r in rows:
        start = when(r["ts"])
        end = ended[r.get("transcript") or ""].get(start)
        # Judged again here, so rows from before a task's own words counted are read the same way.
        label = "nothing ready" if r["label"] == "ready" and all(HELD.search(name) for name in r.get("ready") or [""]) else r["label"]
        n, hours = total.get(label, (0, 0.0))
        total[label] = (n + 1, hours + ((end - start).total_seconds() / 3600 if end else 0))
    print("Waits on background jobs since %s, by whether the session's own list had a task it could have started:" % rows[0]["ts"][:10])
    for label in ("ready", "nothing ready", "no list"):
        n, hours = total.get(label, (0, 0.0))
        print("  %-14s %4d waits  %6.1f h" % (label, n, hours))
    print("Labelled: %d%% of %d (the measure needs 95%%). Recording ends %s." % (
        100 * sum(total.get(x, (0,))[0] for x in ("ready", "nothing ready")) // len(rows), len(rows), END))


if __name__ == "__main__":
    if sys.argv[1:] == ["report"]:
        report()
    else:
        try:
            record(json.load(sys.stdin))
        except ValueError:
            pass
