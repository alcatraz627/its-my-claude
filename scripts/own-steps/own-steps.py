#!/usr/bin/env python3
"""Own steps: small changes an agent made to the owner's own things without asking first.

The owner allows these (22 December 2026) when one step undoes them. Each one is noted here with its
undo, and the Tuesday page lists the week's for the owner to look over in one go.

  own-steps.py add "Restarted the lm net service" --undo "gcc-schedule restart lm-net"
  own-steps.py list [--days 7]

The limits are in ~/.claude/rules/never-halt-on-authority-you-hold.md. Test override: OWN_STEPS_LOG.
"""
import datetime as dt
import json
import os
import re
import sys

HOME = os.path.expanduser("~")
LOG = os.environ.get("OWN_STEPS_LOG", os.path.join(HOME, ".claude", "logs", "own-steps.jsonl"))


def rows(since=""):
    """The noted steps from the day `since` on, oldest first. A line that cannot be read is skipped."""
    out = []
    try:
        with open(LOG) as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict) and row.get("what") and row.get("undo") and str(row.get("ts", ""))[:10] >= since:
                    out.append(row)
    except OSError:
        pass
    return out


def line(row):
    return "%s · %s · undo: %s" % (row["ts"][:10], row["what"], row["undo"])


def main(argv):
    cmd, rest = (argv[0] if argv else "list"), argv[1:]
    if cmd == "add":
        if len(rest) != 3 or rest[1] != "--undo" or not rest[0].strip() or not rest[2].strip():
            print('own-steps: say what changed and how to undo it: add "WHAT" --undo "HOW"', file=sys.stderr)
            return 2
        what, undo = (re.sub(r"\s+", " ", x).strip()[:240] for x in (rest[0], rest[2]))
        row = {"ts": dt.datetime.now().isoformat(timespec="seconds"), "what": what, "undo": undo,
               "project": os.path.basename(os.getcwd()), "session": os.environ.get("CLAUDE_CODE_SESSION_ID", "")[:8]}
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print("noted: " + line(row))
        return 0
    if cmd == "list":
        days = int(rest[1]) if rest[:1] == ["--days"] and len(rest) == 2 and rest[1].isdigit() else 7
        found = rows((dt.date.today() - dt.timedelta(days=days)).isoformat())
        print("\n".join(line(r) for r in found) or "None in the last %d days." % days)
        return 0
    print(__doc__.strip())
    return 0 if cmd in ("-h", "--help", "help") else 64


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
