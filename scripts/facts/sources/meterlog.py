"""Past readings of Claude's weekly meter, from the log the status line keeps. Shared by the sources here."""
import glob
import gzip
import json
import os
import re
import time

LOG = os.environ.get("FACTS_METER_LOG", os.path.expanduser("~/.claude/logs/statusline-ratelimit.log"))
LIMITS = os.path.join(os.environ.get("FACTS_WIDGETS", os.path.expanduser("~/.claude/widgets")), ".limits.json")
WEEK = 7 * 86400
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


def live_reset(weeks):
    """When the week of the signed-in account resets, or None. After a switch the other account's week is still
    open and can be the last one that rose, so the meter's own reading decides, and the log only without one."""
    try:
        with open(LIMITS) as f:
            reset = int(float(json.load(f).get("resets_at_weekly") or 0))
    except (OSError, ValueError, TypeError, AttributeError):
        reset = 0
    now = time.time()
    if now < reset < now + 2 * WEEK:
        return reset if reset in weeks else None
    live = [r for r in weeks if r > now]
    return max(live, key=lambda r: weeks[r][-1][0]) if live else None


def same_account(weeks, reset):
    """The weeks that reset at the same hour of the week as this one. Another account resets at another hour,
    and its plan can be a different size, so its days say nothing about this one."""
    return {r: w for r, w in weeks.items() if min((r - reset) % WEEK, (reset - r) % WEEK) <= 3600}
