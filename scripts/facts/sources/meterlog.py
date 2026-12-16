"""Past readings of Claude's weekly meter, from the log the status line keeps. Shared by the sources here."""
import glob
import gzip
import os
import re
import time

LOG = os.environ.get("FACTS_METER_LOG", os.path.expanduser("~/.claude/logs/statusline-ratelimit.log"))
ROW = re.compile(r"^\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\].*rate_7d=(\d+) rate_7d_resets=(\d+)")


def climbs(days):
    """{reset: [(time, percent)]}, keeping only the moments the meter rose. Each reset is one week of one
    account, so two accounts used on the same day stay apart."""
    out, oldest = {}, time.time() - days * 86400
    files = [f for f in glob.glob(LOG + ".*.gz") if os.path.getmtime(f) > oldest] + [LOG]
    for f in sorted(files, key=lambda p: (p == LOG, p)):
        if not os.path.exists(f):
            continue
        with (gzip.open(f, "rt", errors="replace") if f.endswith(".gz") else open(f, errors="replace")) as lines:
            for line in lines:
                m = ROW.match(line)
                if not m:
                    continue
                week, pct = out.setdefault(int(m.group(3)), []), int(m.group(2))
                # a session that has been idle reports an old, lower figure
                if not week or pct > week[-1][1]:
                    week.append((time.mktime(time.strptime(m.group(1), "%Y-%m-%d %H:%M:%S")), pct))
    return out
