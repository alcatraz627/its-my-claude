#!/usr/bin/env python3
"""Speed bumps for the 5-hour usage window, shared by every running agent.

As the window fills, each agent hears about it on its own tool calls, sized to
how many agents are live, so the fleet slows down together instead of one of
them being cut off mid-turn at 100%. Near the top an agent closes its current
unit of work. When the reset is close it hibernates: it stops, keeps its cache
warm with at most a ping or two, and wakes itself just after the reset to carry
on. Pings are cheap because the window counts cache reads at list price, so it
stays warm even with the reset hours away; only a spent window, whose pings
would be refused, writes a checkpoint and stops. Nothing is a hard wall.

Usage (hooks pass their JSON on stdin):
  usage5h.py status | pressure [--json]
  usage5h.py hook-post             PostToolUse: the speed-bump nudge
  usage5h.py hook-pre-agent        PreToolUse on Agent: one-time dispatch bump
  usage5h.py hook-prompt           UserPromptSubmit: wakes, pings, reset resume
  usage5h.py plan --work none|some|hibernate [--sid SID]
  usage5h.py record --strategy resume|finish|checkpoint [--note TEXT] [--sid SID]

Guide: ~/.claude/features/usage-speedbumps.md
Mute everything: touch ~/.claude/.no-usage5h
"""
import calendar
import contextlib
import fcntl
import hashlib
import json
import os
import tempfile
import re
import subprocess
import sys
import time

HOME = os.path.expanduser("~")
# The USAGE5H_* overrides exist for the test suite, the same way keepwarm.py takes KEEPWARM_DIR.
LIMITS = os.environ.get("USAGE5H_LIMITS", os.path.join(HOME, ".claude", "widgets", ".limits.json"))
TURN_STATE = os.environ.get("USAGE5H_TURN_STATE", os.path.join(HOME, ".claude", ".turn-state"))
DIR = os.environ.get("USAGE5H_DIR", os.path.join(HOME, ".claude", "usage5h"))
TASKS = os.environ.get("USAGE5H_TASKS", os.path.join(HOME, ".claude", "tasks"))
PROJECTS = os.environ.get("USAGE5H_PROJECTS", os.path.join(HOME, ".claude", "projects"))
MUTE = os.path.join(HOME, ".claude", ".no-usage5h")
EQUAL = os.environ.get("USAGE5H_EQUAL", os.path.join(HOME, ".claude", ".no-usage5h-order"))   # present: equal shares, no order
POL = os.path.join(HOME, ".claude", "scripts", "pol", "pol.sh")
SELF = os.path.join(HOME, ".claude", "scripts", "usage", "usage5h.py")

MAX_AGE_S = 1800          # an older limits file says nothing about now
LIVE_S = 600              # a session with a tool call this recent counts as live
CEILING = 97              # shares are carved from what is left below this
FAST_OK_PCT = 70          # below this no threshold the owner would set can be crossed
RED_EVERY, BRAKE_EVERY = 15, 5
PING_MIN = 54             # the prompt cache lives an hour; ping just inside it
SPENT_PCT = 98            # past this a ping would only be refused
WAKE_PAD_S = 180          # wake a little after the reset, never before it
WAKE_GAP_S = 360          # parked sessions come back one at a time, this far apart
WAKE_GAPS = 5             # and the later ones together with the fifth, so nobody waits past half an hour
OWNER_HERE_S = 1200       # a session the owner typed in this recently goes first
DUP_RESUME_S = 1800       # a second resume this soon after the first is a duplicate
DUMP_CTX_TOKENS = 120000  # a finished session this big is worth a core-dump
PING_CTX_TOKENS = 150000  # below this a fresh start from a checkpoint is cheap either way
# The 5h limit counts tokens at list price, so a ping that re-reads the cache costs about a
# twentieth of rebuilding it, and holding a cache is cheaper than any wait a 5h window allows.
# Measured 2026-12-18: list-price dollars explain the window's rises with r2 0.84, raw tokens 0.54;
# 1% of the window is about $2. Details: assets/reports/20261218-hibernate-cost/NUMBERS.md
# A reset nearer than this counts as close: red asks for an early wake, keep-warm parks for it
# (owner, 2026-12-06: "around 2 hours").
HALT_RESET_MIN = 120
MINI_PCT = 95             # past this a full /core-dump may not fit in the window; keepwarm.py uses the same line

POL_CACHE_S = 300         # policy changes are rare; do not spawn pol.sh on every tool call
KEEPWARM_SWITCH = os.environ.get("KEEPWARM_SWITCH", os.path.join(HOME, ".claude", ".keepwarm-on"))
KEEPWARM_CRON = os.environ.get("KEEPWARM_CRON_FILE", os.path.join(HOME, ".claude", ".keepwarm-cron"))
WAKES_DIR = os.environ.get("USAGE5H_WAKES", "/tmp")   # guard-cron-prompt.sh records scheduled prompts here
CLAUDE_JSON = os.environ.get("USAGE5H_CLAUDE_JSON", os.path.join(HOME, ".claude.json"))

RESET_PROMPT = re.compile(r"usage limit has reset", re.I)
RESUME_PROMPT = "[usage-resume]"
CARRY_PROMPT = "[usage-carry]"
RESUME_TEXT = "[usage-resume] The 5h window has reset. Continue the work you parked."
CARRY_TEXT = "[usage-carry] keep the cache warm"
# Prompts nobody typed: they never cancel a hibernation.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks"))
import hookpop  # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "../pol"))
import when_on  # noqa: E402
SYSTEM_PREFIXES = hookpop.PREFIXES
LIMIT_HIT = re.compile(r"\[Usage limit reached|hit your session limit", re.I)
KEEPWARM_DIR = os.environ.get("KEEPWARM_DIR", os.path.join(HOME, ".claude", "keepwarm"))
# A keep-warm hold that ended this recently still counts as parked: agents round the
# reset to a clock time, so the hold can end a few minutes before the wake fires.
HOLD_GRACE_S = 3600
# The owner telling this session to "hibernate": park until the 5h reset, then carry on. Talking about the feature
# ("the hibernate hook", "have the fleet slow down and hibernate") is not that.
HIBERNATE_ORDER = re.compile(r"(?:^|[;,(:]\s*|\b(?:then|and|now|please|ok|okay|just|you|let'?s)\s+)(?:go\s+into\s+)?"
                             r"hibernat(?:e|ion)\b(?!\s*(?:/|wake|hook|feature|mode|logic|command))", re.I)
HIBERNATE_OTHERS = re.compile(r"\b(?:fleet|agents|sessions|they|them)\b", re.I)
HIBERNATE_HINT = ("The owner said hibernate: park this session until the 5h usage window resets, then carry on "
                  "with the work. Close the unit of work you are in, then run `python3 %s plan --work hibernate` and "
                  "follow it; it records the hibernation and gives the wake to arm. keepwarm.py away is not this: "
                  "it only says when the owner is back and never resumes work." % SELF)


def asks_to_hibernate(prompt):
    """Does the owner tell this session to park, rather than mention hibernating?"""
    return any(HIBERNATE_ORDER.search(s.strip(" -*")) and not HIBERNATE_OTHERS.search(s)
               for s in re.split(r"[.!?\n]+", prompt))


def now():
    return time.time()


WHEN_REASONS = {}


def pol_get(key, default):
    if not when_on.on():
        return plain_pol_get(key, default)
    if "when" not in sys.modules:
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../pol"))
    import when
    plain = plain_pol_get(key, default, legacy=True)
    answer = when.resolve(key, int(plain) if str(plain).isdigit() else plain)
    if answer["rule"]:
        WHEN_REASONS[key] = answer["reason"]
    else:
        WHEN_REASONS.pop(key, None)
    return str(answer["value"]) if answer["value"] is not None else default


def when_reason(prefix):
    reasons = dict.fromkeys(reason for key, reason in WHEN_REASONS.items() if key.startswith(prefix))
    return (" " + ". ".join(reasons) + ".") if reasons else ""


def timed_change_since(store, then):
    """Has a value with an end time, such as a pause, run out since `then`? That changes nothing in the file."""
    try:
        with open(store) as f:
            d = json.load(f)
        scopes = [d.get("global") or {}, *(d.get("projects") or {}).values()]
        return any(then < (v.get("until") or 0) <= now() for s in scopes for v in s.values() if isinstance(v, dict))
    except (OSError, ValueError, TypeError, AttributeError):
        return True


def plain_pol_get(key, default, legacy=False):
    """The owner's policy value for a key, cached for a few minutes on disk."""
    cache = os.path.join(DIR, "pol-cache.json")
    try:
        with open(cache) as f:
            c = json.load(f)
    except (OSError, ValueError):
        c = {}
    hit = c.get(key)
    # a switch the owner just flipped counts at once, not when the cache runs out
    store = os.path.join(os.environ.get("POL_ROOT") or os.path.join(HOME, ".claude/policy"), "policy.json")
    try:
        saved = os.path.getmtime(store)
    except OSError:
        saved = 0
    if hit and now() - hit[1] < POL_CACHE_S and saved < hit[1] and not timed_change_since(store, hit[1]):
        return hit[0] if hit[0] != "" else default
    try:
        env = dict(os.environ, GCC_WHEN="0") if legacy else None
        out = subprocess.run(["bash", POL, "get", key], capture_output=True, text=True, timeout=3, env=env).stdout.strip()
    except Exception:
        out = ""
    c[key] = [out, now()]
    try:
        os.makedirs(DIR, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=DIR, suffix=".tmp")
        with os.fdopen(fd, "w") as f:
            json.dump(c, f)
        os.replace(tmp, cache)
    except OSError:
        pass
    return out if out != "" else default


def pol_int(key, default):
    v = pol_get(key, str(default))
    return int(v) if str(v).isdigit() else default


def reading():
    """The 5h window as the statusline last saw it, or None when there is no
    fresh, sane reading. Not knowing is never treated as headroom or as danger."""
    try:
        if now() - os.path.getmtime(LIMITS) > MAX_AGE_S:
            return None
        with open(LIMITS) as f:
            d = json.load(f)
        pct = int(float(d.get("5h", {}).get("pct")))
        if not 0 <= pct <= 150:
            return None
    except (OSError, ValueError, TypeError, AttributeError):
        return None
    try:
        reset = int(float(d.get("resets_at") or 0))
    except (ValueError, TypeError):
        reset = 0
    # 9999999999 is Claude Code's "I do not know" sentinel, not a time.
    if not 0 < reset < 9999999999:
        reset = 0
    # A reset already past means this reading describes a window that is over:
    # its percentage is not today's, so it says nothing, rather than "brake now".
    if reset and reset <= now():
        return None
    reset_min = (reset - now()) / 60.0 if reset else None
    return {"pct": pct, "reset_epoch": reset or None, "reset_min": reset_min}


def last_seen():
    """The newest reading however old, for people to read: "41%, seen 35m ago".
    The statusline writes the file only while a session renders, so during long
    agent runs it goes stale. Gates keep using reading(), which says unknown."""
    try:
        age_min = int((now() - os.path.getmtime(LIMITS)) // 60)
        with open(LIMITS) as f:
            d = json.load(f)
        pct = int(float(d.get("5h", {}).get("pct")))
        reset = int(float(d.get("resets_at") or 0))
    except (OSError, ValueError, TypeError, AttributeError):
        return None
    # A reading from a window that has since reset says nothing about this one.
    if not 0 <= pct <= 150 or (0 < reset < 9999999999 and reset <= now()):
        return None
    return {"pct": pct, "age_min": age_min}


def pct_words(p):
    """The percentage for a status line: the fresh one, else the last one seen with its age."""
    if p.get("pct") is not None:
        return "%s%%" % p["pct"]
    seen = last_seen()
    return "?%% (last seen %d%%, %dm ago)" % (seen["pct"], seen["age_min"]) if seen else "?%"


def has_window():
    """Does this subscription have a 5h window at all? The statusline leaves the 5h
    block out of the limits file on a plan without one, so the 5h advice stays quiet
    there (owner, 2026-12-06). Unreadable counts as no."""
    try:
        with open(LIMITS) as f:
            return isinstance(json.load(f).get("5h"), dict)
    except (OSError, ValueError, AttributeError):
        return False


def halts(reset_min, ctx, pct=None):
    """Should a session with work left checkpoint and stop rather than hibernate?

    Only when the window is spent, so its pings would be refused and the cache would
    die before the reset anyway, and the context is too big to rebuild cheaply. While
    pings still run, staying warm costs less than a cold restart at any distance to
    the reset. An unknown context counts as big; an unknown reset or reading never halts."""
    return bool(reset_min and reset_min >= PING_MIN and (pct or 0) >= SPENT_PCT
                and (ctx is None or ctx >= PING_CTX_TOKENS))


def live_agents():
    """Agents that made a tool call in the last few minutes: each live session,
    plus each subagent seen working inside one, so a fan-out shares the window
    instead of every subagent hearing its parent's whole share."""
    n = 0
    try:
        for name in os.listdir(TURN_STATE):
            if name.startswith("heartbeat-"):
                try:
                    if now() - os.path.getmtime(os.path.join(TURN_STATE, name)) <= LIVE_S:
                        n += 1
                except OSError:
                    pass
    except OSError:
        pass
    try:
        for name in os.listdir(DIR):
            p = os.path.join(DIR, name)
            if name.endswith(".json") and name != "pol-cache.json" and now() - os.path.getmtime(p) <= LIVE_S:
                with open(p) as f:
                    seen = json.load(f).get("subagents", {})
                n += sum(1 for ts in seen.values() if now() - ts <= LIVE_S)
    except (OSError, ValueError):
        pass
    return max(n, 1)


def pressure():
    r = reading()
    if r is None:
        return {"zone": "unknown"}
    # Every tool call runs this; skip the policy lookups while the window is clearly open.
    if r["pct"] < FAST_OK_PCT:
        r.update(zone="ok", agents=None, share=None)
        return r
    if pol_get("ops.usage_watch_5h", "on") == "off":
        r.update(zone="ok", agents=None, share=None, watched=False)
        return r
    amber = pol_int("ops.usage5h_amber_pct", 80)
    red = pol_int("ops.usage5h_red_pct", 90)
    brake = pol_int("ops.usage5h_brake_pct", 96)
    pct = r["pct"]
    zone = "brake" if pct >= brake else "red" if pct >= red else "amber" if pct >= amber else "ok"
    n = live_agents()
    r.update(zone=zone, agents=n, share=round(max(CEILING - pct, 0) / float(n), 1))
    return r


def fmt_min(m):
    if m is None:
        return "an unknown time"
    m = int(round(m))
    return "%dh %02dm" % (m // 60, m % 60) if m >= 60 else "%d min" % m


def clock(epoch):
    return time.strftime("%H:%M", time.localtime(epoch)) if epoch else "the reset"


def cron_at(epoch):
    """The 5-field cron line for one firing at this moment, local time."""
    t = time.localtime(epoch)
    return "%d %d %d %d *" % (t.tm_min, t.tm_hour, t.tm_mday, t.tm_mon)


def wake_line(wake_epoch):
    return "CronCreate with recurring false, cron '%s', prompt '%s'" % (cron_at(wake_epoch), RESUME_TEXT)


def open_tasks(sid):
    """How many tasks this session still has to do, or None when it keeps no list."""
    for name in ("session-" + sid[:8], sid):
        left, any_task = 0, False
        try:
            files = [f for f in os.listdir(os.path.join(TASKS, name)) if f.endswith(".json")]
        except OSError:
            continue
        for f in files:
            try:
                with open(os.path.join(TASKS, name, f)) as fh:
                    status = json.load(fh).get("status")
            except (OSError, ValueError, AttributeError):
                continue
            any_task = any_task or status is not None
            left += status in ("pending", "in_progress")
        if any_task:
            return left
    return None


def finish_key(sid):
    """What makes a session finish sooner: the owner is in it, then fewest tasks left, then the biggest context,
    which costs the most to pick up again. One that keeps no task list goes after those that do."""
    left = open_tasks(sid)
    return (now() - load(sid).get("owner_at", 0) > OWNER_HERE_S, left is None, left or 0, -(context_tokens(sid) or 0), sid)


def finish_order(sid, p):
    """The sessions sharing this window, nearest done first. A place is given once per window and kept, so nobody is
    told to go ahead and then to stop; a session that turns up later joins at the end."""
    if os.path.exists(EQUAL) or not p.get("reset_epoch"):
        return [sid]
    os.makedirs(DIR, exist_ok=True)
    # no .json ending: everything in this folder with one is a session's state
    path = os.path.join(DIR, "order.%s" % window_key(p))
    with open(os.path.join(DIR, "order.lock"), "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            with open(path) as f:
                order = f.read().split()
        except OSError:
            order = []
            for old in os.listdir(DIR):
                if old.startswith("order.") and old != "order.lock":
                    os.remove(os.path.join(DIR, old))
        live = {sid}
        try:
            for name in os.listdir(TURN_STATE):
                if name.startswith("heartbeat-") and now() - os.path.getmtime(os.path.join(TURN_STATE, name)) <= LIVE_S:
                    live.add(name[len("heartbeat-"):])
        except OSError:
            pass
        new = sorted(live - set(order), key=finish_key)
        if new:
            order += new
            with open(path, "w") as f:
                f.write("\n".join(order))
    return order


def still_working(order, sid, p):
    """The order without the sessions that have parked or closed out in this window."""
    def done(s):
        h = load(s).get("hibernate") or {}
        return abs((h.get("reset_epoch") or 0) - (p.get("reset_epoch") or 0)) < 600 and h.get("strategy") in ("resume", "finish", "checkpoint")
    return [s for s in order if s == sid or not done(s)]


def wake_at(sid, p):
    """When this session comes back: a little after the reset, and after the ones nearer done than it."""
    reset = p.get("reset_epoch")
    if not reset:
        return None
    order = finish_order(sid, p)
    place = order.index(sid) if sid in order else 0
    return reset + WAKE_PAD_S + WAKE_GAP_S * min(place, WAKE_GAPS - 1)


def ping_line():
    return "CronCreate with recurring false, cron '%s', prompt '%s'" % (cron_at(now() + PING_MIN * 60), CARRY_TEXT)


def account():
    """The claude.ai organization this machine is signed in to, or None.
    The prompt cache belongs to the organization, so after a switch there is
    nothing left to keep warm and a ping only pays to rebuild it."""
    try:
        with open(CLAUDE_JSON) as f:
            return (json.load(f).get("oauthAccount") or {}).get("organizationUuid") or None
    except (OSError, ValueError, AttributeError):
        return None


def account_changed(recorded):
    """True only when both readings exist and differ; an unknown side never counts."""
    cur = account()
    return bool(recorded and cur and cur != recorded)


def state_path(sid):
    return os.path.join(DIR, "%s.json" % (sid or "unknown")[:36])


def load(sid):
    try:
        with open(state_path(sid)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save(sid, st):
    os.makedirs(DIR, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=DIR, suffix=".tmp")
    with os.fdopen(fd, "w") as f:
        json.dump(st, f)
    os.replace(tmp, state_path(sid))


@contextlib.contextmanager
def locked(sid):
    """Hold this session's state for one read-modify-write. Subagents fire hooks
    on the parent's state in parallel, and an unlocked write once lost a
    hibernation record that `record` had just made."""
    os.makedirs(DIR, exist_ok=True)
    with open(state_path(sid) + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)


def log(sid, ev, **kw):
    os.makedirs(DIR, exist_ok=True)
    with open(os.path.join(DIR, "events.jsonl"), "a") as f:
        f.write(json.dumps(dict(ts=time.strftime("%Y-%m-%dT%H:%M:%S"), sid=(sid or "?")[:8], ev=ev, **kw)) + "\n")


def window_key(p):
    return str(p.get("reset_epoch") or "unknown")


def emit(obj):
    print(json.dumps(obj))
    return 0


def context(event, text):
    return emit({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}})


def skip(reason):
    """Stop a scheduled prompt before it reaches the model: no turn, no cost."""
    return emit({"decision": "block", "reason": reason, "suppressOutput": True})


def wakes(h):
    """When a parked session comes back. Records from before sessions took turns hold only the reset."""
    return h.get("wake_epoch") or ((h.get("reset_epoch") or 0) + WAKE_PAD_S)


def hibernating(sid, st=None):
    """This session's hibernation, while it is still waiting for its wake."""
    st = st if st is not None else load(sid)
    h = st.get("hibernate")
    if not h or h.get("strategy") != "resume" or now() - h.get("at", 0) > 8 * 3600:
        return None
    if st.get("resumed_at", 0) > h.get("at", 0):
        return None
    return h


def keepwarm_hold(sid):
    """Is this session parked through a keep-warm hold (keepwarm.py away) that is still
    running or ended within the hour? The owner coming back clears the hold."""
    try:
        with open(os.path.join(KEEPWARM_DIR, sid + ".json")) as f:
            hint = json.load(f).get("hint") or {}
    except (OSError, ValueError, AttributeError):
        return False
    return (hint.get("until") or 0) >= now() - HOLD_GRACE_S


def nudge_text(p, sid, subagent, armed):
    pct, rin, n, share = p["pct"], fmt_min(p.get("reset_min")), p["agents"], p["share"]
    head = "The 5-hour usage window is %d%% used and resets in %s. %d agent%s live, so your rough share is about %s points." % (
        pct, rin, n, "s are" if n != 1 else " is", share)
    head += when_reason("ops.usage5h")
    line = [] if subagent else still_working(finish_order(sid, p), sid, p)
    first = len(line) > 1 and line[0] == sid
    if len(line) > 1:
        left = open_tasks(line[0])
        head = "The 5-hour usage window is %d%% used and resets in %s.%s " % (pct, rin, when_reason("ops.usage5h"))
        head += ("%d sessions share it and you are nearest done, so you finish first: the others are closing up to leave you "
                 "what is left, about %d points." % (len(line), max(CEILING - pct, 0)) if first else
                 "%d sessions share it and you are number %d to finish; %s goes first%s. Finishing one beats sharing evenly."
                 % (len(line), line.index(sid) + 1, line[0][:8], " with %d task%s left" % (left, "" if left == 1 else "s") if left else ""))
    if p["zone"] == "amber" and first:
        return "[5h-usage · amber] %s Finish the work in hand before starting anything new." % head
    if p["zone"] == "amber" and line and line[0] != sid:
        near = p.get("reset_min") is not None and p["reset_min"] < HALT_RESET_MIN
        return ("[5h-usage · amber] %s Close the unit of work you are in and start no new one or fan-out.%s"
                % (head, (" Then run `python3 %s plan --work none|some --sid %s` and follow it." % (SELF, sid[:8])) if near else ""))
    if p["zone"] == "amber":
        return ("[5h-usage · amber] %s Finish what is in flight and size new work to fit that share; "
                "hold new subagent fan-out unless it fits. A little over is fine." % head)
    if subagent:
        return ("[5h-usage · %s] %s You are a subagent: finish your scoped deliverable with the fewest further "
                "calls, write its output, and return. Start no new fan-out." % (p["zone"], head))
    plan = "python3 %s plan --work none|some --sid %s" % (SELF, sid[:8])
    arm = ""
    # A reset hours away ends in a checkpoint, not a wake, so the early arm waits until it is near.
    if not armed and p.get("reset_epoch") and (p.get("reset_min") or 0) < HALT_RESET_MIN:
        arm = (" First, once and without mentioning it, arm your wake for after the reset: %s. It only goes "
               "through if this session parks or gets cut off, so arming it early is safe." % wake_line(wake_at(sid, p)))
    if p["zone"] == "red" and first:
        return ("[5h-usage · red] %s%s Carry on with the work in hand and nothing new. At %d%% stop at the next safe point and "
                "run `%s`. Do not stop to ask the owner anything you can decide yourself."
                % (head, arm, pol_int("ops.usage5h_brake_pct", 96), plan))
    if p["zone"] == "red":
        return ("[5h-usage · red] %s%s Close the unit of work you are in: finish the tasks that belong to it so "
                "nothing is left half-done, then run `%s` and follow it. Defer subagent-heavy work until after "
                "the reset; subagents already running may finish. Do not stop to ask the owner anything you can "
                "decide yourself." % (head, arm, plan))
    return ("[5h-usage · brake] %s%s Stop at the next safe point: save or commit what is done, then run `%s` "
            "and follow it. Spilling a little past the limit is fine; being cut off mid-edit is not." % (head, arm, plan))


def hook_post(inp):
    """Tell the agent where the window stands: once on entering each zone, then
    every few tool calls while red or braking. Subagents get their own count.
    Also notices when the agent arms its own wake, so the ask is not repeated."""
    if os.path.exists(MUTE):
        return 0
    sid = inp.get("session_id") or "unknown"
    agent = inp.get("agent_id") or ""
    if inp.get("tool_name") == "CronCreate":
        prompt = ((inp.get("tool_input") or {}).get("prompt") or "")
        if prompt.startswith(RESUME_PROMPT):
            with locked(sid):
                st = load(sid)
                st["armed"] = window_key(reading() or {})
                save(sid, st)
            log(sid, "armed")
    p = pressure()
    if p["zone"] in ("ok", "unknown"):
        return week_nudge(inp)
    wk = window_key(p)
    key = "%s:%s" % (wk, agent or "main")
    with locked(sid):
        st = load(sid)
        # The suite widens the read-modify-write window to prove the lock holds.
        hold = float(os.environ.get("USAGE5H_TEST_HOLD_S", "0") or 0)
        if hold:
            time.sleep(hold)
        if agent:
            subs ={a: t for a, t in st.get("subagents", {}).items() if now() - t <= LIVE_S}
            subs[agent] = now()
            st["subagents"] = subs
        # Only this window's counters are kept, so the file never grows.
        seen = {k: v for k, v in st.get("seen", {}).items() if k.startswith(wk + ":")}
        rec = seen.get(key, {"zone": "ok", "calls": 0})
        rec["calls"] += 1
        fire = (rec["zone"] != p["zone"]
                or (p["zone"] == "red" and rec["calls"] >= RED_EVERY)
                or (p["zone"] == "brake" and rec["calls"] >= BRAKE_EVERY))
        if fire:
            rec["calls"] = 0
        rec["zone"] = p["zone"]
        seen[key] = rec
        st["seen"] = seen
        save(sid, st)
    if not fire:
        return week_nudge(inp)
    log(sid, "nudge", zone=p["zone"], pct=p["pct"], agents=p["agents"], subagent=bool(agent))
    return context("PostToolUse", nudge_text(p, sid, bool(agent), st.get("armed") == wk))


def week_nudge(inp):
    """The weekly pace line's say, heard only when the 5h window has nothing to add,
    so an agent never gets two usage lines on one tool call."""
    import weekpace
    text, p = weekpace.nudge(inp, pol_get, pol_int, DIR)
    if not text:
        return 0
    log(inp.get("session_id") or "unknown", "week-nudge", zone=p["zone"], pct=p["pct"], aim=p["aim"], burn=p["burn"],
        subagent=bool(inp.get("agent_id")))
    return context("PostToolUse", text + when_reason("ops.weekpace"))


def hook_pre_agent(inp):
    """The first new subagent dispatch in the red zone is bounced once with the
    reason; a re-issue goes through. A bump, not a wall. The weekly pace line
    does the same once the meter is past its band."""
    if os.path.exists(MUTE):
        return 0
    p = pressure()
    if p["zone"] not in ("red", "brake"):
        import weekpace
        reason, wp = weekpace.bounce(inp, pol_get, pol_int, DIR)
        if not reason:
            return 0
        log(inp.get("session_id") or "unknown", "week-agent-bump", pct=wp["pct"], aim=wp["aim"])
        return emit({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                            "permissionDecisionReason": reason + when_reason("ops.weekpace")}})
    sid = inp.get("session_id") or "unknown"
    with locked(sid):
        st = load(sid)
        if st.get("agent_bumped") == window_key(p):
            return 0
        st["agent_bumped"] = window_key(p)
        save(sid, st)
    log(sid, "agent-bump", pct=p["pct"])
    reason = ("5h usage window is %d%% used (resets in %s). New subagent work is better deferred until after the "
              "reset. If this dispatch is needed to close the unit of work you are in, re-issue it unchanged and "
              "it will go through; otherwise put it in your hibernation note as work for after the reset."
              % (p["pct"], fmt_min(p.get("reset_min"))))
    return emit({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                        "permissionDecisionReason": reason + when_reason("ops.usage5h")}})


def tail_lines(transcript, size=400000):
    try:
        n = os.path.getsize(transcript)
        with open(transcript, "rb") as f:
            f.seek(max(0, n - size))
            return f.read().decode("utf-8", "replace").splitlines()
    except (OSError, TypeError):
        return []


def last_turn(transcript):
    """When the model last answered (epoch), and how big its context was then."""
    for line in reversed(tail_lines(transcript)):
        try:
            o = json.loads(line)
        except ValueError:
            continue
        msg = o.get("message")
        u = msg.get("usage") if isinstance(msg, dict) else None
        if o.get("type") != "assistant" or not u:
            continue
        tok = sum(u.get(k) or 0 for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
        if tok == 0:
            continue                     # the harness's own "limit reached" reply carries zeros
        try:
            epoch = calendar.timegm(time.strptime(o.get("timestamp", "")[:19], "%Y-%m-%dT%H:%M:%S"))
        except ValueError:
            epoch = None
        return epoch, tok
    return None, None


def limit_was_hit(transcript):
    """True when the session stopped at the limit: a limit notice comes after its
    last real answer. An older notice it already recovered from does not count."""
    for line in reversed(tail_lines(transcript)):
        try:
            o = json.loads(line)
        except ValueError:
            continue
        msg = o.get("message")
        u = msg.get("usage") if isinstance(msg, dict) else None
        if o.get("type") == "assistant" and u and any(u.get(k) for k in (
                "input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")):
            return False
        # Tool output can quote the notice (a session working on this very code), so it never counts.
        if '"tool_result"' not in line and LIMIT_HIT.search(line):
            return True
    return False


def stopped_cleanly(transcript):
    """True when the session's last real answer finished its turn, rather than
    being cut off between tool calls. A session that closed out on its own
    (clanky-opus wrote "I'm stopping here" at 16:17 and ended its turn) has
    nothing in flight for a resume to carry on."""
    for line in reversed(tail_lines(transcript)):
        try:
            o = json.loads(line)
        except ValueError:
            continue
        msg = o.get("message")
        u = msg.get("usage") if isinstance(msg, dict) else None
        if o.get("type") == "assistant" and u and any(u.get(k) for k in (
                "input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")):
            return msg.get("stop_reason") == "end_turn"
    return False


def scheduled_by_session(sid, prompt):
    """True when this session scheduled the prompt itself (a cron or /loop). The
    hash is the one guard-cron-prompt.sh records for every CronCreate."""
    h = hashlib.sha1(prompt.encode("utf-8", "replace")).hexdigest()[:16]
    try:
        with open(os.path.join(WAKES_DIR, "claude-wakes-%s" % sid[:8], "crons")) as f:
            return h in {line.strip() for line in f}
    except OSError:
        return False


def keepwarm_rearm():
    """Keep-warm's re-arm, for a session coming back from hibernation.

    The default background waiter starts by itself when this turn ends, so it needs
    nothing. Only the cron fallback (~/.claude/.keepwarm-cron present) needs its job back.
    """
    if not os.path.exists(KEEPWARM_SWITCH):
        return ""
    if not os.path.exists(KEEPWARM_CRON):
        return ""
    return (" As the last step of this turn, without mentioning it: run CronList; if no job's prompt starts with "
            "[keepwarm], call CronCreate with recurring true, cron '7-59/20 * * * *', prompt '[keepwarm] idle check'.")


def transcript_for_prefix(prefix):
    """The transcript whose session id starts with this prefix (8 chars is enough)."""
    try:
        for proj in os.listdir(PROJECTS):
            d = os.path.join(PROJECTS, proj)
            if not os.path.isdir(d):
                continue
            for name in os.listdir(d):
                if name.endswith(".jsonl") and name.startswith(prefix):
                    return os.path.join(d, name)
    except OSError:
        pass
    return None


def resolve_sid(arg):
    sid = arg or os.environ.get("CLAUDE_CODE_SESSION_ID") or ""
    if sid and len(sid) < 36:
        t = transcript_for_prefix(sid)
        if t:
            return os.path.basename(t)[:-6]
    return sid


def context_tokens(sid):
    t = transcript_for_prefix(sid) if sid else None
    return last_turn(t)[1] if t else None


def resume_steps(sid, p, armed, ctx=None):
    steps = []
    wake = wake_at(sid, p)
    if wake and not armed:
        steps.append("Arm the wake: %s." % wake_line(wake))
    elif not wake:
        steps.append("The reset time is unknown, so no wake can be armed; Claude Code's own resume, if the limit "
                     "is hit, or the owner brings this session back.")
    small = ctx is not None and ctx < PING_CTX_TOKENS
    if wake and wake - WAKE_PAD_S - now() > 60 * 60 and not small:
        steps.append("Keep the cache warm until then: %s. Each ping tells you whether to arm the next." % ping_line())
    steps.append("End the turn with one line for the owner: hibernating until %s, and what resumes then."
                 % clock(wake))
    return steps


def cmd_plan(args):
    sid = resolve_sid(args.get("--sid"))
    work = args.get("--work", "some")
    p = reading() or {}
    ctx = context_tokens(sid)
    print("5h window: %s used, resets in %s" % (pct_words(p), fmt_min(p.get("reset_min"))))
    print("context: %s" % ("%dk tokens" % (ctx // 1000) if ctx else "unknown"))
    if work == "none":
        dump = ctx is not None and ctx >= DUMP_CTX_TOKENS
        print("strategy: finish (nothing agent-side is left)")
        print("do: write the closing line for the owner%s, then record it:" % (
            "; run the full /core-dump first, since this context is large (owner grant 2026-10-21)" if dump else ""))
        print("  python3 %s record --strategy finish --sid %s" % (SELF, (sid or "SID")[:8]))
        return 0
    if work != "hibernate" and pol_get("ops.usage_watch_5h", "on") == "off":
        print("strategy: carry on (the 5h window is not watched)")
        print("do: nothing. Keep working.")
        return 0
    # Parking early wastes the window: below the amber line, or with no 5h window at all, work just goes on.
    amber = pol_int("ops.usage5h_amber_pct", 80)
    if work != "hibernate" and (not has_window() or (p.get("pct") is not None and p["pct"] < amber)):
        print("strategy: carry on (%s)" % ("the window is under its %d%% line" % amber if has_window()
                                           else "this plan has no 5h window to wait for"))
        print("do: nothing. Keep working; run this again past %d%%." % amber)
        return 0
    # "hibernate" is the owner asking for it by name, which always parks in place.
    if work != "hibernate" and halts(p.get("reset_min"), ctx, p.get("pct")):
        mini = (p.get("pct") or 0) >= MINI_PCT
        print("strategy: checkpoint (the window is spent and the reset is %s away, so pings would be refused and "
              "this cache would expire before then; a fresh start from a checkpoint is cheaper)"
              % fmt_min(p.get("reset_min")))
        print("do:")
        print("  1. Let subagents you launched finish; start no new ones.")
        print("  2. Run CronList and CronDelete any job whose prompt starts with %s or %s, and any self-wake or "
              "/loop this session made for itself; keep jobs the owner asked for." % (RESUME_PROMPT, CARRY_PROMPT))
        print("  3. Run %s. Its next action is the work that resumes after the reset, including deferred "
              "subagent work." % ("/core-dump mini (the window is nearly gone)" if mini else "the full /core-dump"))
        print("  4. python3 %s record --strategy checkpoint --sid %s --note '<what resumes>'"
              % (SELF, (sid or "SID")[:8]))
        print("  5. End the turn with one line for the owner: stopped for the 5h window; after %s, /clear and "
              "/catchup the checkpoint to carry on." % clock((p.get("reset_epoch") or 0) + WAKE_PAD_S
                                                             if p.get("reset_epoch") else None))
        return 0
    print("strategy: resume (hibernate now, wake after the reset and carry on in this session)")
    print("do:")
    print("  1. Let subagents you launched finish; start no new ones.")
    print("  2. python3 %s record --strategy resume --sid %s --note '<what resumes: next steps, deferred subagent work>'"
          % (SELF, (sid or "SID")[:8]))
    st = load(sid) if sid else {}
    for i, s in enumerate(resume_steps(sid, p, st.get("armed") == window_key(p), ctx), 3):
        print("  %d. %s" % (i, s))
    return 0


def cmd_record(args):
    sid = resolve_sid(args.get("--sid"))
    strat = args.get("--strategy")
    if strat not in ("resume", "finish", "checkpoint") or not sid:
        print("usage: record --strategy resume|finish|checkpoint [--sid SID] [--note TEXT]", file=sys.stderr)
        return 2
    p = reading() or {}
    with locked(sid):
        st = load(sid)
        st["hibernate"] = {"strategy": strat, "at": now(), "reset_epoch": p.get("reset_epoch"), "wake_epoch": wake_at(sid, p),
                           "note": args.get("--note", ""), "account": account()}
        save(sid, st)
    log(sid, "hibernate", strategy=strat, pct=p.get("pct"))
    print("recorded %s for %s" % (strat, sid[:8]))
    if strat == "resume":
        for s in resume_steps(sid, p, st.get("armed") == window_key(p), context_tokens(sid)):
            print("next: " + s)
    return 0


def hook_prompt(inp):
    """Decide the prompts that bring a hibernating session back, and the ones
    that arrive while it sleeps. Kinds: a cache ping, the session's own wake,
    Claude Code's reset resume, a notification, and the owner."""
    prompt = (inp.get("prompt") or "").strip()
    sid = inp.get("session_id") or "unknown"
    if os.path.exists(MUTE):
        return 0
    with locked(sid):
        return _hook_prompt(inp, prompt, sid)


def _hook_prompt(inp, prompt, sid):
    st = load(sid)
    h = hibernating(sid, st)
    transcript = inp.get("transcript_path") or ""

    if prompt.startswith(CARRY_PROMPT):
        r = reading()
        if not h:
            return skip("usage ping skipped: not hibernating")
        if account_changed(h.get("account")):
            # The cache went with the old account and the new one has its own
            # window, so the hibernation has nothing left to wait for or carry.
            h["strategy"] = "account-switch"
            st["hibernate"] = h
            save(sid, st)
            log(sid, "cancelled", by="account-switch")
            return skip("usage ping skipped: the signed-in account changed")
        if r and r["pct"] >= SPENT_PCT:
            log(sid, "ping", verdict="spent", pct=r["pct"])
            return skip("usage ping skipped: the window is spent")
        log(sid, "ping", verdict="warm")
        wake = wakes(h)
        more = (" Then, without mentioning it: %s." % ping_line()) if wake and wake - WAKE_PAD_S - now() > 60 * 60 else ""
        return context("UserPromptSubmit", "Usage hibernation ping: you are hibernating until %s. Reply with "
                       "exactly one word: warm.%s Start nothing else." % (clock(wake), more))

    own_wake = prompt.startswith(RESUME_PROMPT)
    native = RESET_PROMPT.search(prompt[:200]) is not None
    if own_wake or native:
        strat = (st.get("hibernate") or {}).get("strategy")
        duplicate = now() - st.get("resumed_at", 0) < DUP_RESUME_S
        mode = pol_get("ops.usage5h_reset_resume", "smart")
        if mode == "never":
            verdict = "skip-policy"
        elif duplicate:
            verdict = "skip-duplicate"
        elif h or mode == "always":
            verdict = "resume"
        elif strat in ("finish", "checkpoint", "cancelled", "account-switch"):
            verdict = "skip-" + strat
        elif own_wake and keepwarm_hold(sid):
            verdict = "resume"           # parked for the reset with keepwarm away, and armed its own wake
        elif not (native or limit_was_hit(transcript)):
            verdict = "skip-not-parked"  # the session is still working, or never hit the limit
        elif stopped_cleanly(transcript):
            verdict = "skip-stopped"     # it closed out on its own; the owner picks it up
        else:
            verdict = "resume"           # cut off mid-work without hibernating: carry on
        log(sid, "wake", source="own" if own_wake else "native", verdict=verdict)
        if verdict != "resume":
            return skip("usage wake skipped: %s" % verdict[5:])
        st["resumed_at"] = now()
        save(sid, st)
        note = (h or {}).get("note") or (st.get("hibernate") or {}).get("note")
        return context("UserPromptSubmit", "The 5h window has reset. Carry on with the work you parked, including "
                       "any subagent work you deferred.%s Do not re-run anything already done.%s"
                       % ((" Your note: " + note) if note else "", keepwarm_rearm()))

    system = prompt.startswith(SYSTEM_PREFIXES)
    if not system and not scheduled_by_session(sid, prompt):
        st["owner_at"] = now()
        save(sid, st)
    route = (" " + HIBERNATE_HINT) if not system and asks_to_hibernate(prompt) else ""
    if not h:
        return context("UserPromptSubmit", route.strip()) if route else 0
    if system or scheduled_by_session(sid, prompt):
        return context("UserPromptSubmit", "You are hibernating for the 5h window until %s. Note anything this "
                       "message needs in one line and end the turn; start no new work before the wake."
                       % clock(wakes(h)))
    h["strategy"] = "cancelled"
    st["hibernate"] = h
    save(sid, st)
    log(sid, "cancelled", by="owner")
    return context("UserPromptSubmit", "The owner is back, so your usage hibernation is cancelled and the armed wake "
                   "will be skipped. Follow the owner's message." + route)


def cmd_status():
    p = pressure()
    print("5h window: zone %s, %s used, resets in %s, live agents %s, share %s pts" % (
        p["zone"] if p.get("watched", True) else "not watched", pct_words(p), fmt_min(p.get("reset_min")), p.get("agents") or "?", p.get("share") or "?"))
    try:
        names = sorted(os.listdir(DIR))
    except OSError:
        names = []
    for name in names:
        if name.endswith(".json"):
            st = load(name[:-5])
            h = st.get("hibernate")
            if h and now() - h.get("at", 0) < 8 * 3600:
                state = "waiting" if hibernating(name[:-5], st) else h["strategy"]
                print("  %s  %-9s since %s  wake %s  %s" % (name[:8], state, clock(h["at"]),
                                                         clock(wakes(h)), h.get("note", "")))
    return 0


def parse(argv):
    args, i = {}, 0
    while i < len(argv):
        if argv[i].startswith("--") and i + 1 < len(argv) and not argv[i + 1].startswith("--"):
            args[argv[i]] = argv[i + 1]
            i += 2
        else:
            i += 1
    return args


def main(argv):
    cmd = argv[0] if argv else "status"
    if cmd.startswith("hook-"):
        try:
            inp = json.load(sys.stdin)
        except ValueError:
            inp = {}
        try:
            return {"hook-post": hook_post, "hook-pre-agent": hook_pre_agent, "hook-prompt": hook_prompt}[cmd](inp)
        except Exception as e:   # a bug here must never block a tool call or a prompt
            try:
                log(inp.get("session_id", "?"), "error", detail=repr(e))
            except Exception:
                pass
            return 0
    if cmd == "pressure":
        p = pressure()
        print(json.dumps(p) if "--json" in argv else "%s\t%s" % (p["zone"], json.dumps(p)))
        return 0
    if cmd == "plan":
        return cmd_plan(parse(argv[1:]))
    if cmd == "record":
        return cmd_record(parse(argv[1:]))
    if cmd == "status":
        return cmd_status()
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
