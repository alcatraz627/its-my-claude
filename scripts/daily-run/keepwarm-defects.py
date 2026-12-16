#!/usr/bin/env python3
"""Looks at how keep-warm did for each session lately, and writes down only what went wrong.

  keepwarm-defects.py [--days N] [--dry-run]

Reads keep-warm's own log and the telemetry rows; no model is called. Each defect is one line in
~/.claude/keepwarm/defects.jsonl, filed once, which i-dream's weekly page can read. The four kinds:

  cold-ping     a ping was paid for and the cache was already gone
  cold-return   the owner came back to a cold session that had no checkpoint either
  still-pings   four or more paid pings in one absence, with nothing new in between
  missed-ping   keep-warm was holding a session, never said it stopped, and the next ping did not come
"""
import argparse
import datetime as dt
import json
import os
import sys
from collections import defaultdict

G = os.path.expanduser("~/.claude")
EVENTS = os.environ.get("KW_EVENTS", G + "/keepwarm/events.jsonl")
ROWS = os.environ.get("KW_TELEMETRY", G + "/telemetry/sessions.jsonl")
OUT = os.environ.get("KW_DEFECTS", G + "/keepwarm/defects.jsonl")
STILL = 4
# A ping lands at 52 minutes and the cache is gone at 60, so a longer silence between pings means one was missed.
GONE_MIN = 65
CHECKPOINT = {"dumped"}
DUMP_STOPS = {"dump-in-turn", "owner-dump"}


def lines(path):
    try:
        with open(path, errors="replace") as f:
            for line in f:
                try:
                    yield json.loads(line)
                except ValueError:
                    continue
    except OSError:
        return


def when(e):
    return dt.datetime.fromisoformat(e["ts"])


def checkpointed(evs, start, end):
    return any(start <= when(e) <= end and (e["ev"] in CHECKPOINT or (e["ev"] == "stop" and e.get("why") in DUMP_STOPS)) for e in evs)


def find(evs_by_sid, returns, since, now):
    out = []
    for sid, evs in evs_by_sid.items():
        streak, last_warm = [], None
        for e in evs:
            at = when(e)
            if e["ev"] == "ping-health" and e.get("verdict") not in ("warm", None, "unknown"):
                out.append((sid, at, "cold-ping", "the cache was already gone, %s tokens written again" % e.get("cache_creation", "?")))
            if e["ev"] == "wake" and e.get("action") == "warm":
                streak.append(e)
                last_warm = at
                if len(streak) == STILL:
                    out.append((sid, at, "still-pings", "%d pings on %sk of context, reason given: %s" % (len(streak), e.get("ctx_k", "?"), e.get("why", "?"))))
            elif e["ev"] == "not-owner" and last_warm:
                last_warm = at      # a job's report uses the cache too, so the clock restarts
            elif e["ev"] in ("owner-return", "expected", "held-replayed", "stop", "dumped", "compact", "away"):
                streak, last_warm = [], None
        if last_warm and (now - last_warm).total_seconds() / 60 > GONE_MIN:
            out.append((sid, last_warm, "missed-ping", "pinged %d times, then nothing more and no checkpoint" % len(streak)))
    for sid, end, idle in returns:
        if sid in evs_by_sid and not checkpointed(evs_by_sid[sid], end - dt.timedelta(minutes=idle + 5), end):
            out.append((sid, end, "cold-return", "back after %d minutes to a cold session with no checkpoint" % idle))
    return [d for d in out if d[1] >= since]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--days", type=int, default=1)
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args()
    if not os.path.exists(EVENTS):
        print("keepwarm-defects: no log at %s" % EVENTS, file=sys.stderr)
        return 1
    fixed = os.environ.get("DAILY_RUN_NOW")
    now = dt.datetime.fromisoformat(fixed) if fixed else dt.datetime.now()
    since = now - dt.timedelta(days=a.days)
    by = defaultdict(list)
    for e in lines(EVENTS):
        # Two days earlier than asked, so an absence that began before the window is seen whole.
        if e.get("sid") and e.get("ev") and e.get("ts", "") >= (since - dt.timedelta(days=2)).isoformat():
            by[e["sid"]].append(e)
    returns = [(r["session"], dt.datetime.fromisoformat("%sT%s" % (r["day"], x["at"])), x["idle_min"])
               for r in lines(ROWS) for x in r.get("returns", []) if not x.get("warm")]
    seen = {sid for sid, evs in by.items() if any(when(e) >= since for e in evs)}
    judged = {sid for sid in seen if any(e["ev"] in ("wake", "ping-health", "owner-return", "stop") for e in by[sid])}
    known = {(d.get("session"), d.get("at"), d.get("slug")) for d in lines(OUT)}
    new = []
    for sid, at, kind, what in sorted(find(by, returns, since, now), key=lambda d: d[1]):
        row = {"id": "kw-%s-%s-%s" % (at.strftime("%m%d%H%M"), sid[:8], kind), "ts": now.astimezone().isoformat(timespec="seconds"),
               "at": at.isoformat(timespec="minutes"), "session": sid, "slug": kind, "text": what}
        if (sid, row["at"], kind) not in known:
            new.append(row)
    if not a.dry_run and new:
        with open(OUT, "a") as f:
            f.writelines(json.dumps(r) + "\n" for r in new)
    said = "%d sessions, %s" % (len(judged), "no defects" if not new else "%d defect%s" % (len(new), "" if len(new) == 1 else "s"))
    if len(seen) > len(judged):
        said += ", %d with too little to judge" % (len(seen) - len(judged))
    print(said)
    for r in new:
        print("  %s  %s  %s: %s" % (r["at"], r["session"][:8], r["slug"], r["text"]))
    if os.environ.get("GCC_SCHED_META"):
        with open(os.environ["GCC_SCHED_META"], "w") as f:
            f.write("outcome=ok\ndetail=%s\n" % said)
    return 0


if __name__ == "__main__":
    sys.exit(main())
