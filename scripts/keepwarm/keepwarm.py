#!/usr/bin/env python3
"""Keep-warm: keep an idle Claude session's prompt cache alive while the owner
is away, and write its checkpoint while the cache is still warm.

When a turn ends, a quiet background process waits, and next_step() decides from
plain numbers. It wakes the model only when a ping or a dump is really due, so an
idle session prints nothing in between. How it behaves and why:
~/.claude/features/keepwarm.md

Fallback if the silent waiter ever breaks: touch ~/.claude/.keepwarm-cron. New sessions then
get a recurring job instead. It only delivers wakes; it decides exactly as the waiter does,
and it prints a line per idle fire.

Usage (hooks pass their JSON on stdin):
  keepwarm.py hook-start | hook-prompt | hook-stop | hook-idle
  keepwarm.py away 3h|21:30|done|soon [--soft] [why]
  keepwarm.py away hibernate [why]   (wait for the 5h reset, then resume the work, through usage5h.py)
  keepwarm.py plan
  keepwarm.py status [--json]
  keepwarm.py declared < reply.txt   (prints "act|hold<TAB>words" from an "If no reply:" line)
  keepwarm.py held [session id]      (what a halted or cold session held and has not shown yet)
  keepwarm.py expect --kind job|seat|monitor|ipc|cron|any [--match TEXT] [--for 60m] [--repeat]
                                     (let one awaited wake through a halt or cold cache; list | clear)
A hold only says when the owner is back. One that reaches a 5h reset less than two hours off
while the window is 80% used or more is a hibernation, handed to usage5h.py so the work
resumes after the reset.
On/off for every session: ~/.claude/.keepwarm-on (present = on).
"""
import datetime as dt
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HOME = os.path.expanduser("~")
DIR = os.environ.get("KEEPWARM_DIR", os.path.join(HOME, ".claude", "keepwarm"))
SWITCH = os.environ.get("KEEPWARM_SWITCH", os.path.join(HOME, ".claude", ".keepwarm-on"))
EVENTS = os.path.join(DIR, "events.jsonl")
PREFIX = "[keepwarm]"
WAKE_PROMPT = "[keepwarm] idle check"
USAGE_GATE = os.path.join(HOME, ".claude", "scripts", "cron", "usage-gate.sh")
POL_SH = os.environ.get("POL_SH") or os.path.join(HOME, ".claude", "scripts", "pol", "pol.sh")
# Tests set these to on/off instead of reading the owner's Switchboard switches.
WATCH_OVERRIDE = {w: os.environ.get("KEEPWARM_WATCH_" + w.upper(), "") for w in ("5h", "7d")}
HALT_WAKES_OVERRIDE = os.environ.get("KEEPWARM_HALT_WAKES", "")
FINISH_OVERRIDE = os.environ.get("KEEPWARM_AWAY_FINISH", "")
USAGE5H = os.path.join(HOME, ".claude", "scripts", "usage", "usage5h.py")
RESOLVE_STORE = os.path.join(HOME, ".claude", "scripts", "task-table", "resolve-store.sh")
# Prompts that reach the session without the owner typing them. They are not the
# owner coming back: Claude Code's own resume after a usage-limit reset once got
# a re-arm and a one-word "warm" reply on a cache it had just rebuilt cold
# (clanky-opus, 2026-10-21). The one list is automated-prompts.txt, shared with usage5h.py
# and the prompt gates. A mod's notice that a decision page was answered is left off it on
# purpose: the owner has just acted, so that one does count as the owner being here.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks"))
import hookpop  # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "../pol"))
import when_on  # noqa: E402
NOT_OWNER = hookpop.PREFIXES
# Jobs that run until someone stops them: servers, a keep-awake, a log tail, or a wait for the
# owner's own answer on a decision page. None is work that will finish, so none makes a session busy.
ENDLESS_JOB = re.compile(
    r"\bcaffeinate(?:\s+-\w+(?:\s+\d+)?)*\s*(?=&|;|$)"
    r"|decision-pages/\S*\.answer\.json"
    r"|\b(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?(?:dev|start|serve|mock|preview|storybook)(?![\w-])"
    r"|\b(?:next|vite|astro|nuxt)\s+(?:dev|start|serve|preview)(?![\w-])|\bvite(?=\s*(?:$|[;&|])|\s+-)"
    r"|(?:^|[\s/])serve(?:-[\w-]+)?\.(?:sh|py|m?js)\b"
    r"|\bhttp\.server\b|\b(?:uvicorn|gunicorn|nodemon)\s|\bflask\s+run\b|\btail\s+(?:-?\w+\s+)*-\w*[fF]\b")
# Something else after a job sent to the background with a single "&": that is work beside the server.
WORK_BESIDE = re.compile(r"(?<![&>])&(?![&>])\s*(?!wait\b)\S")


def endless_job(command):
    """Will this background command run until someone stops it?"""
    m = ENDLESS_JOB.search(command)
    return bool(m) and not WORK_BESIDE.search(command[m.end():])
LIMIT_RESET = re.compile(r"usage limit has reset", re.I)

# The sessions here run with the 1M-token window; only the fallback reading uses this.
CTX_WINDOW = float(os.environ.get("KEEPWARM_CTX_WINDOW", "1000000"))
# Above this share of the 5h window a full dump might not finish, so write a short
# one that says how to build the full one later.
MINI_PCT = 95
# The window is gone at this point: Claude Code refuses the turn outright.
REFUSED_PCT = 100
# Below this fresh 5h reading, a gate closed on the 5h window alone is not believed.
TIGHT_PCT = 85
# A warm ping costs about 0.05 of a point of the window (median of 1,140 pings, p90 about
# 0.07, measured 2026-12-18 in assets/reports/20261218-hibernate-cost/NUMBERS.md); 0.1
# leaves room above p90. The old 0.75 was a cold rebuild's price and dumped far too early.
PING_COST_PCT = 0.1
# Allowance for other idle sessions pinging from the same window. A fixed guess, not a
# count: counting sessions was wrong twice and the owner ruled it out (2026-12-06).
PING_MARGIN = 3
WINDOW_MIN = 300
PACE_CHECK_PCT = 85
# Do not checkpoint a session out from under someone who was just typing in it.
OWNER_NEARBY_MIN = 15
CADENCE_MIN = int(os.environ.get("KEEPWARM_CADENCE_MIN", "20"))
# A fire at this cache age or older pings, so with fires 20 minutes apart a ping
# always lands before the 1 hour cache lapses.
WARM_DUE_MIN = float(os.environ.get("KEEPWARM_WARM_DUE_MIN", "40"))
CRON_FILE = os.environ.get("KEEPWARM_CRON_FILE", os.path.join(HOME, ".claude", ".keepwarm-cron"))
# The background waiter is not tied to a 20 minute grid, so it can ping much closer to
# the hour the cache lasts: fewer pings than the job's 40, with the same margin for error.
IDLE_DUE_MIN = float(os.environ.get("KEEPWARM_IDLE_DUE_MIN", "52"))
IDLE_TICK_S = float(os.environ.get("KEEPWARM_IDLE_TICK_S", "300"))
# Stop hooks run side by side. This gives hook-stop time to record the turn's end first.
IDLE_SETTLE_S = float(os.environ.get("KEEPWARM_IDLE_SETTLE_S", "5"))
# A recurring job expires after 7 days; replace it a little before that.
JOB_LIFE_S = 6.5 * 86400
# How many times a session's Stop hook re-asks for a job the model has not created.
MAX_ARM_ASKS = 3
# How many dump wakes an agent may decline in one absence before keep-warm stops asking.
MAX_DECLINES = 3
WAKE_DIR = os.environ.get("KEEPWARM_WAKE_DIR", "/tmp")
# Past this the cache has already lapsed (usually a sleeping laptop), so a ping would
# pay to rebuild it for nobody.
COLD_CACHE_MIN = float(os.environ.get("KEEPWARM_COLD_CACHE_MIN", "65"))
MAX_PINGS = 6
# The longest the owner can hold one session from Switchboard.
KEEP_MAX_MIN = 24 * 60
# Wakes a declared "If no reply: hold" may use: the challenge wake plus two warm ticks. A hold
# the owner has not answered by then is checkpointed, not warmed for hours.
MAX_HOLD_TICKS = 3
HOLD_WHY = "the agent's hold went unanswered"
# Pings in a row that nothing happened between. After this many the session is stuck, waiting on
# the owner or waiting on a job; whichever it is, it checkpoints and halts (owner, 2026-12-15).
STILL_PINGS = 2
STILL_WHY = "nothing moved over the last %d pings" % STILL_PINGS
# A session this close to its auto-compact point has little room left, and warming it
# costs the most, so it gets one ping and then its dump (owner, 2026-11-04). Measured in
# points below the auto-compact percentage, because that setting is what says "full" here.
AUTOCOMPACT_PCT = float(os.environ.get("CLAUDE_AUTOCOMPACT_PCT_OVERRIDE") or 92)
NEAR_COMPACT_MARGIN_PCT = 10
# Break-even, in cached-read tokens. A /catchup start measures 153k (median of 60
# sessions) at the 1 hour write price of 20 reads. Friction is what avoiding one is
# worth to the owner, the single knob for how eagerly sessions are held.
CATCHUP_COST = 153000 * 20
FRICTION = float(os.environ.get("KEEPWARM_FRICTION", 3e6))
# Hours of the day in which the owner weights the chance of return up or down. A weight
# of 100 changes nothing, and equal ends mean the whole day. The weight fades in and out
# over this many hours on either side; none is a hard step.
BAND_FROM, BAND_TO, BAND_WEIGHT_PCT, BAND_EASE_H = 0, 0, 100.0, 0.0
# The numbers the owner tunes from Switchboard, as policy key -> (module name, scale).
# Each default is the constant above, so nothing changes until a value is set.
KNOBS = {"keepwarm.friction_m": ("FRICTION", 1e6), "keepwarm.due_min": ("IDLE_DUE_MIN", 1),
         "keepwarm.max_pings": ("MAX_PINGS", 1), "keepwarm.compact_margin_pct": ("NEAR_COMPACT_MARGIN_PCT", 1),
         "keepwarm.band_from_hour": ("BAND_FROM", 1), "keepwarm.band_to_hour": ("BAND_TO", 1),
         "keepwarm.band_weight_pct": ("BAND_WEIGHT_PCT", 1), "keepwarm.band_ease_h": ("BAND_EASE_H", 1)}
KNOB_CACHE_S = 300
KNOB_DEFAULTS = {name: globals()[name] for name, _ in KNOBS.values()}
# A run pointed at a scratch state folder is a test, and a test never reads the owner's policy.
KNOBS_LIVE = "KEEPWARM_DIR" not in os.environ
# The cold-session gate.
COLD_GATE_MUTE = os.environ.get("KEEPWARM_COLD_GATE_MUTE", os.path.join(HOME, ".claude", ".no-cold-gate"))
COLD_MIN = float(os.environ.get("KEEPWARM_COLD_MIN", "60"))
COLD_TOKENS = float(os.environ.get("KEEPWARM_COLD_TOKENS", "100000"))
COLD_CONFIRM_S = 10 * 60
CHECKPOINT_INDEX = os.environ.get("KEEPWARM_CHECKPOINTS", os.path.join(HOME, ".claude", "checkpoints", "index.jsonl"))
# Commands that never reach the model, so they have nothing to rebuild.
LOCAL_COMMANDS = ("/clear", "/exit", "/quit", "/resume", "/help", "/status", "/config", "/model", "/login", "/logout",
                  "/cost", "/usage", "/fast", "/effort", "/hooks", "/mcp", "/permissions", "/plugin", "/doctor",
                  "/rewind", "/theme", "/vim", "/keybindings", "/agents", "/bug", "/feedback")
RETURN_MODEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "return_model.py")
MODEL_MAX_AGE_S = 7 * 86400
UPKEEP = {
    "warm": ("Keep-warm wake {n}: the owner is away and this turn only keeps the cache warm. "
             "Reply with exactly one word: warm. Start nothing else."),
    "dump": ("Keep-warm wake {n}: the owner is away and the cache is still warm. Write this session's "
             "checkpoint now: run the full /core-dump (not mini), so the owner can /clear and /catchup "
             "later instead of paying a cold cache. Before it: finish or park unblocked work of your own "
             "and start nothing new; run CronList and delete the jobs this session made to wake itself "
             "(self-wakes, /loop), keeping any the owner asked for. If a /goal is armed and not met, name "
             "each unmet clause in the dump with the step only the owner can take. Close with the dump's "
             "Phase 4 box in a code fence, the two copy lines under it included, and nothing else. After "
             "the checkpoint this session halts until the owner returns."),
    "mini": ("Keep-warm wake {n}, the last: the owner is away and the 5h usage window is nearly gone ({pct}% used), "
             "so a full dump may not fit. Run /core-dump mini now. Under its Resume line add this line, filling in "
             "the session id: **Build the full dump:** after the window resets, resume this session and say "
             "\"dump again\" to get the full /core-dump, or run /retro-dump on <session id> if it was closed. "
             "Close with its dump box in a code fence and nothing else. Start nothing else. Keep-warm stops here "
             "until the owner returns."),
}
DELETE_JOB = (" Before the dump, without mentioning it: run CronList and CronDelete any job whose prompt starts "
              "with [keepwarm].")
# A ping that follows what the agent said it would do if the owner stayed away.
DECLARED_WAKE = ("Keep-warm wake {n}: the owner is still away and this turn keeps the cache warm. Your last reply "
                 "ended with \"If no reply: {action}\". "
                 "Do that now if it is still yours to do and nothing since has changed it, and end with a fresh "
                 "\"If no reply:\" line. If it no longer applies, reply with exactly one word: warm.")
# The first wake after a declared hold challenges it once. A hold on one owner gate must not
# idle work that needs nothing from the owner (2026-12-01, 2026-12-05: 24 warm ticks on a hold).
HOLD_WAKE = ("Keep-warm wake {n}: the owner is still away and this turn keeps the cache warm. Your last reply "
             "ended with \"If no reply: {action}\". In one line, name what only the owner can give. Then, if any "
             "work of yours waits on nothing from the owner and is within the authority you already hold, do it "
             "now (reversible steps only, on a branch, with your drafted defaults applied) and end with a fresh "
             "\"If no reply:\" line. If there is none, reply with exactly one word: warm.")
UNDECLARED_WAKE = ("Keep-warm wake {n}: the owner is away and this turn keeps the cache warm. If your last reply "
                   "named work of yours that waits on "
                   "nothing from the owner and is within the authority you already hold, do it now and end with an "
                   "\"If no reply:\" line. Otherwise reply with exactly one word: warm.")
DECLARE_BRIEF = (" When a turn ends with a question to the owner, or with you waiting on something, make its last "
                 "line say what you will do if no reply comes: \"If no reply: <action>\", or \"If no reply: hold, "
                 "<what only the owner can give>\". The next wake follows that line. If nothing waits on the owner, "
                 "do the work instead of declaring it.")
# How an agent handles the owner stepping away: record it, and say back the plan the tool
# prints. Agents used to promise to keep the session warm until the owner's time.
AWAY_BRIEF = (" When the owner says they are stepping away, run python3 ~/.claude/scripts/keepwarm/keepwarm.py "
              "away <3h|21:30|done> \"why\" and tell them the plan line it prints. Never promise to keep the "
              "session warm: once your own work is done it checkpoints and halts.")
# "away" only says when the owner is back and never resumes work, so the tool for
# waiting out the 5h reset is named beside it.
HIBERNATE_BRIEF = (" To wait for the 5h usage reset and then carry on with the work (the owner calls this "
                   "\"hibernate\"), run: python3 ~/.claude/scripts/usage/usage5h.py plan --work hibernate, and "
                   "follow it.")


def hibernate_brief():
    """The hibernation line, only on a plan that has a 5h window (owner, 2026-12-06: quiet otherwise)."""
    mod = usage5h()
    return HIBERNATE_BRIEF if mod and mod.has_window() else ""
# The closing line an agent writes when a turn ends while the owner may be away. A quoted
# line (">") is someone else's words, so it never matches.
DECLARED_LINE = re.compile(r"^[ \t]*(?:[*_`]+[ \t]*)?if no reply[ \t]*[*_`]*[ \t]*:[ \t]*[*_`]*[ \t]*(.+?)[ \t]*$",
                           re.I | re.M)
# "hold, ...", "I keep holding both", "I'll wait for the go". The verb has to open the
# clause, so "I keep the cache warm and run the review" stays an action.
DECLARED_HOLD = re.compile(
    r"^[*_`]*\s*(?:i(?:'ll|\s+will)?\s+)?(?:keep\s+|am\s+|continue\s+to\s+|remain\s+)?"
    r"(hold|holding|wait|waiting|nothing|no action|stay|staying)\b", re.I)
# "If no reply: nothing" or "done": the agent itself says nothing is left to do, the one
# declaration that lets the first wake be a dump instead of a warm tick.
DECLARED_DONE = re.compile(r"^[*_`]*\s*(nothing|no action|done)\b", re.I)


def declared_default(text):
    """What the agent said it will do if the owner does not answer, or None.

    Reads the last "If no reply: ..." line of a reply. A line that starts with hold,
    wait or nothing is the agent choosing to wait for the owner's yes; anything else
    is an action the next keep-warm wake hands back.
    """
    found = DECLARED_LINE.findall(text or "")
    if not found:
        return None
    action = found[-1].strip().strip("*_`").strip()
    if not action:
        return None
    done = bool(DECLARED_DONE.match(action))
    d = {"kind": "hold" if done or DECLARED_HOLD.match(action) else "act", "text": action[:400], "at": now_s()}
    if done:
        d["done"] = True
    return d


def ledger_text(n, items, d):
    """The wake for a session whose ledger of open work is not empty: it names the work and
    never allows a bare "warm". An action the agent declared and has not yet been handed rides along."""
    shown = "; ".join(items[:LEDGER_SHOWN]) + ("; and %d more" % (len(items) - LEDGER_SHOWN) if len(items) > LEDGER_SHOWN else "")
    said = ' Your last reply said you would: "%s".' % d["text"] if d and d.get("kind") == "act" and not d.get("served") else ""
    return LEDGER_WAKE.format(n=n, items=shown, said=said)


def warm_text(n, st, items=()):
    """The words of a warm ping, following the agent's declared default when it gave one.

    A declared action is handed back once; after that the ping is the plain one-word
    kind, so a wake never repeats work the agent already did or chose to drop. While the
    session's ledger of open work (items) is not empty, the one-word kind is never offered.
    """
    d = st.get("declared")
    text = ledger_text(n, items, d) if items else None
    empty = " Ledger of open work: empty."
    if d is None:
        return text or UNDECLARED_WAKE.format(n=n) + empty
    if d.get("kind") == "act" and not d.get("served"):
        d["served"] = True
        return text or DECLARED_WAKE.format(n=n, action=d.get("text", "")) + empty
    if d.get("kind") == "hold" and not d.get("done"):
        d["ticks"] = d.get("ticks", 0) + 1
        if not d.get("challenged"):
            d["challenged"] = True
            return text or HOLD_WAKE.format(n=n, action=d.get("text", "")) + empty
    return text or UPKEEP["warm"].format(n=n) + empty


def held_ticks(st):
    """Wakes already spent on the agent's declared hold, the count that caps it."""
    d = st.get("declared") or {}
    return d.get("ticks", 0) if d.get("kind") == "hold" and not d.get("done") else 0


def now_s():
    return time.time()


def state_path(sid):
    return os.path.join(DIR, "%s.json" % sid)


def load(sid):
    try:
        with open(state_path(sid)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"last_activity": now_s(), "wakes": 0, "stopped": False}


def save(sid, st):
    os.makedirs(DIR, exist_ok=True)
    # Its own temp file per write: the waiter and two hooks can save one session at once.
    fd, tmp = tempfile.mkstemp(dir=DIR, prefix=sid[:8], suffix=".tmp")
    with os.fdopen(fd, "w") as f:
        json.dump(st, f)
    os.replace(tmp, state_path(sid))


def log(sid, ev, **kw):
    os.makedirs(DIR, exist_ok=True)
    with open(EVENTS, "a") as f:
        f.write(json.dumps(dict(ts=dt.datetime.now().isoformat(timespec="seconds"), sid=sid, ev=ev, **kw)) + "\n")


def last_usage(transcript):
    """The token usage of the transcript's most recent model reply, or None."""
    try:
        size = os.path.getsize(transcript)
        with open(transcript, "rb") as f:
            f.seek(max(0, size - 400000))
            lines = f.read().decode("utf-8", "replace").splitlines()
        for line in reversed(lines):
            try:
                o = json.loads(line)
            except ValueError:
                continue
            msg = o.get("message")
            u = msg.get("usage") if isinstance(msg, dict) else None
            if u:
                return u
    except OSError:
        pass
    return None


def rows_since(transcript, since_s):
    """This session's own transcript rows newer than a time, newest first, as (time, row).

    Reads back in growing steps until it passes that time: one screenshot in a tool result is
    bigger than any fixed tail, and everything before it would look as if it never happened.
    """
    try:
        size = os.path.getsize(transcript)
    except OSError:
        return []
    span = 400000
    while True:
        out, reached = [], span >= size
        try:
            with open(transcript, "rb") as f:
                f.seek(max(0, size - span))
                lines = f.read(min(span, size)).decode("utf-8", "replace").splitlines()
        except OSError:
            return []
        for line in reversed(lines):
            try:
                o = json.loads(line)
                at = dt.datetime.fromisoformat(o["timestamp"].replace("Z", "+00:00")).timestamp()
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
            if at <= since_s:
                reached = True
                break
            if not o.get("isSidechain"):
                out.append((at, o))
        if reached:
            return out
        span *= 8


def row_blocks(o):
    """A row's content blocks; plain text counts as one text block."""
    msg = o.get("message")
    c = msg.get("content") if isinstance(msg, dict) else None
    return [{"type": "text", "text": c}] if isinstance(c, str) else [b for b in c or [] if isinstance(b, dict)]


def last_interrupt(transcript, since_s):
    """When the owner last stopped a running turn by hand, or None. It reaches no prompt hook,
    so the transcript is the only place that shows they were at the keyboard."""
    for at, o in rows_since(transcript, since_s):
        if o.get("type") == "user" and any(str(b.get("text") or "").startswith("[Request interrupted by user")
                                           for b in row_blocks(o)[:1]):
            return at
    return None


# A keep-warm command the agent runs during a ping is upkeep, not work of its own.
OWN_UPKEEP = re.compile(r"keepwarm\.py\s+(?:away|plan|status|held|expect|declared)\b")


def worked_since(transcript, since_s, absent_since=None):
    """Has the session done anything new since this time? A tool call counts; a bare "warm", an
    acknowledgement, or a keep-warm command of its own does not. Nor does a call already made
    since absent_since: checking the same thing again at every ping is waiting, not work."""
    new, before = set(), set()
    for at, o in rows_since(transcript, min(since_s, absent_since or since_s)):
        for b in row_blocks(o) if o.get("type") == "assistant" else ():
            given = b.get("input") or {}
            if b.get("type") != "tool_use" or (
                    b.get("name") == "Bash" and OWN_UPKEEP.search(str(given.get("command") or ""))):
                continue
            # The description is the agent's own label and is reworded from one ping to the next.
            call = json.dumps([b.get("name"), {k: v for k, v in given.items() if k != "description"}], sort_keys=True)
            (new if at > since_s else before).add(call)
    return bool(new - before)


def judge_ping(usage):
    """Did a keep-warm ping find the cache warm? Warm means the turn read from the
    cache and rewrote under a tenth of what it read; a turn that rebuilt the prefix
    paid full price, so the ping did not keep anything warm."""
    if not usage:
        return "unknown", None, None
    read = usage.get("cache_read_input_tokens") or 0
    create = usage.get("cache_creation_input_tokens") or 0
    return ("warm" if read > 0 and create < 0.1 * read else "cold"), read, create


def context_used_pct(transcript):
    """Context used, in percent. Prefers the statusline's own reading for this
    Claude process; falls back to the last turn's token count over the window."""
    pid = 0 if os.environ.get("KEEPWARM_NO_STATUSLINE") else os.getppid()   # tests: transcript only
    for _ in range(5 if pid else 0):   # the hook may run under a shell; climb to the Claude process
        try:
            with open("/tmp/claude-ctx-%d" % pid) as f:
                return 100.0 - float(f.read().strip())
        except (OSError, ValueError):
            pass
        try:
            pid = int(subprocess.run(["ps", "-o", "ppid=", "-p", str(pid)], capture_output=True,
                                     text=True, timeout=2).stdout.strip() or 0)
        except (ValueError, subprocess.SubprocessError):
            break
        if pid <= 1:
            break
    u = last_usage(transcript)
    if u:
        tok = (u.get("input_tokens") or 0) + (u.get("cache_read_input_tokens") or 0) + \
              (u.get("cache_creation_input_tokens") or 0)
        return 100.0 * tok / CTX_WINDOW
    return 30.0   # unknown: treat as a worked session


GATE_WHY = "the usage gate is closed, so no more warm pings"
AWAY_WHY = "the owner said they are away and the session's own work is done"
WINDOW_WHY = "the 5h window will not last until its reset"
COMPACT_WHY = "the context is near its auto-compact point"
# A project memory that forbids unasked dumps ends the asking, with this as the reason.
BAN_WHY = "no-dump memory in this project"
# Keep-warm never orders a chosen dump within this long of the owner's last typed message (2026-12-18).
RECENT_OWNER_MIN = 60
# The dumps nothing may hold back: the owner asked for them, or the window or context leaves no other way.
UNHELD_DUMPS = (AWAY_WHY, WINDOW_WHY, COMPACT_WHY)
# A feedback memory whose name or description bans dumping: a ban word, then at most two
# filler words, then "dump" or "core-dump". A filler that turns it into a demand to dump
# ("never skip the core dump") or names another kind of dump ("never run a heap dump") breaks the match.
NO_DUMP_MEMORY = re.compile(
    r"(?<![a-z])(?:no|never|don'?t|do[ _-]not)[\s_-]+"
    r"(?:(?!(?:skip|forget|lose|miss|omit|neglect|fail|stop|heap|thread|memory|db))[\w']+[\s_-]+){0,2}"
    r"(?:core[\s_-]?)?dumps?\b", re.I)
PROJECTS_DIR = os.environ.get("KEEPWARM_PROJECTS_DIR") or os.path.join(HOME, ".claude", "projects")
# Decision pages "handed off, awaiting the human". A test names its own, and otherwise reads none.
DP_SH = os.environ.get("KEEPWARM_DP_SH") or ("" if "KEEPWARM_DIR" in os.environ else
                                             os.path.join(HOME, ".claude", "scripts", "decision-page", "decision-page.sh"))
DP_REG = os.environ.get("KEEPWARM_DP_REG") or os.path.join(HOME, ".claude", "assets", "decision-pages")
# What a wake says when the session's ledger of open work is not empty: never a bare "warm".
LEDGER_WAKE = ("Keep-warm wake {n}: the owner is away and this turn keeps the cache warm. Your ledger of open work "
               "is not empty: {items}.{said} "
               "Do the first item that is reversible and yours to do now, then end with a fresh \"If no reply:\" "
               "line. A bare \"warm\" is not an answer here; if every item waits on the owner, name each gate in "
               "one line instead.")
LEDGER_SHOWN = 3
# What the last closed gate read, so a dump wake can name the window that closed it.
LAST_GATE = {"detail": ""}
GATE_DETAIL = re.compile(r"5h=(\d+|\?)%\s+wk=(\d+|\?)%.*threshold (\d+)%")


def usage_gated(sid=None, reading=None):
    """Is the usage gate closed in a way keep-warm should act on? Logs what it read when it is.

    The gate reads the statusline's shared limits file, which a session with an old
    reading can overwrite, so a closed 5h gate is not believed while keep-warm's own
    fresh 5h reading (`reading`, from usage5h) sits well below the point where pings
    stop. A closed weekly gate is still believed: the 5h reading says nothing about it.
    """
    try:
        r = subprocess.run(["bash", USAGE_GATE], capture_output=True, text=True, timeout=10)
    except Exception:
        return False
    if r.returncode != 1:
        return False
    detail = r.stdout.strip()
    m = GATE_DETAIL.search(detail)
    if not m:
        log(sid or "-", "gate", verdict="gated", detail=detail, own_5h=reading.get("pct") if reading else None)
        return True
    gate = int(m.group(3))
    over = {w: int(v) for w, v in (("7d", m.group(2)), ("5h", m.group(1))) if v != "?" and int(v) > gate}
    verdict = "gated"
    if "5h" in over and reading and reading.get("pct") is not None and reading["pct"] < TIGHT_PCT:
        over.pop("5h")
        verdict = "ignored"
    # The owner's per-window switches (Switchboard, ops.usage_watch_5h / _7d): a window
    # switched off does not stop warming, however full it is.
    off = [w for w in list(over) if not watching(w)]
    for w in off:
        over.pop(w)
    if not over:
        verdict = "watch-off" if off else "ignored"
    log(sid or "-", "gate", verdict=verdict, detail=detail, own_5h=reading.get("pct") if reading else None,
        **({"watch_off": off} if off else {}))
    if over:
        names = {"7d": "weekly", "5h": "5h"}
        LAST_GATE["detail"] = "%s, over the %s%% gate" % (" and ".join("%s at %s%%" % (names[w], p) for w, p in over.items()), gate)
    return bool(over)


def watching(window):
    """Does the owner want keep-warm to act on this usage window ("5h" or "7d")? Unreadable means yes."""
    if WATCH_OVERRIDE.get(window):
        return WATCH_OVERRIDE[window] != "off"
    try:
        r = subprocess.run(["bash", POL_SH, "get", "ops.usage_watch_" + window], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return True
    return r.stdout.strip() != "off"


def usage5h():
    """The 5h-window module, or None when it cannot be loaded."""
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("usage5h", USAGE5H)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception:
        return None


def window_reading():
    """The 5h window's latest reading plus the point past which a ping is refused, or None."""
    mod = usage5h()
    r = mod.reading() if mod else None
    return dict(r, spent_pct=mod.SPENT_PCT, watched=watching("5h")) if r else None


def scheduled_here(sid, prompt):
    """Did this session schedule the prompt itself (CronCreate or /loop)? Such a prompt
    arrives as an ordinary user turn, but it is not the owner coming back.
    guard-cron-prompt.sh records the hash of every CronCreate prompt."""
    h = hashlib.sha1(prompt.encode("utf-8", "replace")).hexdigest()[:16]
    try:
        with open(os.path.join(WAKE_DIR, "claude-wakes-%s" % sid[:8], "crons")) as f:
            return h in {line.strip() for line in f}
    except OSError:
        return False


def return_chance(away_min, hour):
    """The chance the owner is back within the hour; the Copernican rule if the model will not load."""
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("return_model", RETURN_MODEL)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.chance(away_min, hour)
    except Exception:
        return 60.0 / (max(away_min, 1) + 60.0)


def in_band(hour):
    """Is this hour inside the owner's band? The band may run past midnight; equal ends mean all day."""
    h = int(hour) % 24
    if BAND_FROM == BAND_TO:
        return True
    return BAND_FROM <= h < BAND_TO if BAND_FROM < BAND_TO else h >= BAND_FROM or h < BAND_TO


def band_share(hour):
    """How much of the band's weight counts at this hour: all of it inside, none far from it,
    and a straight slope between the two over the ease hours on either side."""
    if in_band(hour):
        return 1.0
    if BAND_EASE_H <= 0:
        return 0.0
    h = hour % 24
    return max(0.0, 1.0 - min((BAND_FROM - h) % 24, (h - BAND_TO) % 24) / BAND_EASE_H)


def weighted_chance(away_min, hour):
    """The chance of return as the decision uses it: the fitted chance, scaled by the owner's
    weight inside their band of hours and kept under the model's own ceiling."""
    chance = return_chance(away_min, hour)
    share = band_share(hour) if BAND_WEIGHT_PCT != 100 else 0.0
    if share:
        chance = min(chance * (1 + (BAND_WEIGHT_PCT / 100.0 - 1) * share), 0.95)
    return chance


def keep_path(sid):
    return os.path.join(DIR, "keep", "%s.json" % sid)


def read_keep(sid):
    """What the owner set for this session's absence: "off", minutes left until its end, or None.
    It has a file of its own because the waiter rewrites the session's state while it waits."""
    try:
        with open(keep_path(sid)) as f:
            k = json.load(f)
        return "off" if k.get("off") else (float(k["until"]) - now_s()) / 60.0
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def forget_keep(sid):
    try:
        os.unlink(keep_path(sid))
    except OSError:
        pass


def cmd_keep(args):
    """keepwarm.py keep SESSION --until EPOCH | --for MINUTES | --off | --auto
    The owner's word on one idle session, from Switchboard: hold it to a time, let it go cold, or leave it
    to keep-warm again. It ends when the owner next writes there."""
    usage = cmd_keep.__doc__
    if len(args) < 2 or not re.match(r"^[\w-]{4,64}$", args[0]):
        print(usage)
        return 2
    sid, how = args[0], args[1]
    if not os.path.exists(state_path(sid)):
        print("no such session: %s" % sid)
        return 1
    if how == "--auto":
        forget_keep(sid)
        log(sid, "keep", how="auto")
        return 0
    if how == "--off":
        row = {"off": True}
    else:
        try:
            until = {"--until": lambda v: v, "--for": lambda v: now_s() + v * 60}[how](float(args[2]))
        except (KeyError, IndexError, ValueError):
            print(usage)
            return 2
        if not now_s() - 60 < until <= now_s() + KEEP_MAX_MIN * 60:
            print("the end must be within the next %d hours" % (KEEP_MAX_MIN / 60))
            return 2
        row = {"until": until}
    os.makedirs(os.path.dirname(keep_path(sid)), exist_ok=True)
    tmp = keep_path(sid) + ".tmp%d" % os.getpid()
    with open(tmp, "w") as f:
        json.dump(row, f)
    os.replace(tmp, keep_path(sid))
    log(sid, "keep", how=how.strip("-"), until=row.get("until"))
    return 0


def apply_knobs(trial=None):
    """Load the owner's tuning into this module: from `trial` when a preview hands values
    over, else from policy, read at most once every few minutes."""
    g = globals()

    def whole():
        # counts and clock hours stay whole numbers however they were typed or stored
        for name in ("MAX_PINGS", "BAND_FROM", "BAND_TO"):
            g[name] = int(g[name])

    if trial is not None:
        for key, (name, scale) in KNOBS.items():
            if key in trial:
                g[name] = float(trial[key]) * scale
        whole()
        return
    if not KNOBS_LIVE:
        return
    shared = when_on.on()
    cache = os.path.join(DIR, "knobs.json")
    try:
        with open(cache) as f:
            c = json.load(f)
    except (OSError, ValueError):
        c = {}
    if time.time() - c.get("at", 0) > KNOB_CACHE_S:
        vals = {}
        for key in KNOBS:
            try:
                env = dict(os.environ, GCC_WHEN="0") if shared else None
                out = subprocess.run(["bash", POL_SH, "get", key], capture_output=True, text=True, timeout=3,
                                     env=env).stdout.strip()
                vals[key] = float(out)
            except (OSError, ValueError, subprocess.SubprocessError):
                pass
        c = {"at": time.time(), "vals": vals}
        try:
            os.makedirs(DIR, exist_ok=True)
            with open(cache + ".tmp", "w") as f:
                json.dump(c, f)
            os.replace(cache + ".tmp", cache)
        except OSError:
            pass
    if shared:
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../pol"))
        import when
        answers, trusted = when.read_answers()
        for key, (name, scale) in KNOBS.items():
            plain = c.get("vals", {}).get(key, KNOB_DEFAULTS[name] / scale)
            g[name] = when.select(answers, key, "global", plain, None, trusted)["value"] * scale
    else:
        for key, (name, scale) in KNOBS.items():
            if key in c.get("vals", {}):
                g[name] = c["vals"][key] * scale
    whole()
    # A ping due at or past the cold line could never fire.
    g["IDLE_DUE_MIN"] = min(g["IDLE_DUE_MIN"], COLD_CACHE_MIN - 5)


def next_step(ctx_tokens, pct, reset_min, spent_pct, gated, wakes, away_min, cache_age_min, hour, hint, now,
              tasks_left, dumped, due_min=WARM_DUE_MIN, declared_done=False, busy=False, finish="finish",
              held_ticks=0, still=0, keep=None, watched=True):
    """What a keep-warm fire should do, given plain numbers. Returns (action, why).

    Actions: warm, dump, mini, wait (no turn, look again later), stop (finished until the
    owner returns). An absence runs: finish own work, one checkpoint, halt; nothing warms
    after the checkpoint (owner, 2026-12-06). The rules: ~/.claude/features/keepwarm.md
    """
    away_said = bool(hint and (hint.get("done") or (hint.get("until") or 0) > now))
    record = lambda why: ("stop", why) if dumped else ("dump", why)
    if cache_age_min >= COLD_CACHE_MIN:
        return "stop", "the cache has already gone cold"
    if dumped:
        return "stop", "a checkpoint exists, so the session halts"
    # The owner's own word on this session, for this absence: let it go cold, or hold it to a set time.
    # It stands over what a ping is worth, never over a window that is spent or closing, or a full context.
    if keep == "off":
        return ("wait", "not due") if cache_age_min < due_min else ("stop", "the owner let it go")
    kept = keep is not None and keep > 0
    if away_min >= OWNER_NEARBY_MIN:
        reading = {"pct": pct, "reset_min": reset_min, "spent_pct": spent_pct, "watched": watched} if pct is not None else None
        forced = window_dump(reading, due_min)
        if forced:
            return forced, WINDOW_WHY
    if pct is not None and pct >= spent_pct:
        return "wait", "the window is spent"
    # The owner said they are leaving (/away with a time, or done): once the session's own
    # work is finished, checkpoint at once and halt. While its work still runs, the normal
    # rules below wait for it, unless away.finish is "stop" (no more work once they leave).
    if away_said and (not busy or finish == "stop"):
        return "dump", AWAY_WHY
    if cache_age_min < due_min:
        return "wait", "not due"
    # Nothing has happened for two pings, so another buys nothing. A running job does not hold
    # this back: it carries on after the checkpoint, and `expect` lets its report through.
    if still >= STILL_PINGS and keep is None:
        return record(STILL_WHY)
    # A dump that is only a choice, never a need, waits while the session still has a
    # background job running or an ipc ask unanswered: it is not idle, so not done.
    # Busy defers it only up to the ping cap: a server or watcher that never ends must not
    # keep a session warm for the whole absence (1c966c47, 9 Dec: five busy wakes, no output).
    # The checkpoint does not stop the job; a wake the agent declared still gets through.
    choose = lambda why: (("warm", "its own background job or ipc ask is still open")
                          if busy and wakes < MAX_PINGS else record(why))
    # A closed usage gate (usually the weekly window past ops.usage_gate_pct) means no
    # more warm pings are worth paying for. It is not an emergency: the cache is left
    # alone until it is due, and a busy session is not dumped out from under its work.
    if gated and away_min >= OWNER_NEARBY_MIN:
        return choose(GATE_WHY)
    if keep is not None and not kept:
        return choose("the time the owner set for it has come")
    # An empty task list only says the agent's checklist is empty, and the owner may be
    # mid-conversation. Only the agent saying "If no reply: nothing" makes the first wake a dump.
    if wakes == 0 and declared_done and tasks_left is not True and not kept:
        return choose("the agent said nothing is left for it to do")
    # away.finish "through": the work drives through compaction, so a full context is no reason to stop.
    if wakes >= 1 and finish != "through" and ctx_tokens >= (AUTOCOMPACT_PCT - NEAR_COMPACT_MARGIN_PCT) / 100.0 * CTX_WINDOW:
        return record(COMPACT_WHY)
    if kept:
        return "warm", "the owner set it to stay warm"
    if held_ticks >= MAX_HOLD_TICKS:
        return choose(HOLD_WHY)
    if wakes >= MAX_PINGS:
        return record("held as long as it is worth")
    chance = weighted_chance(away_min, hour)
    if chance * (CATCHUP_COST + FRICTION) > ctx_tokens:
        return "warm", "%.0f%% chance of return in the next hour" % (100 * chance)
    if wakes == 0:
        return "warm", "the first wake is a warm tick, never a dump"
    return choose("%.0f%% chance of return in the next hour is not worth a ping on %dk" % (100 * chance, ctx_tokens / 1000))


def local_hour():
    """This laptop's clock, so a timezone change carries over by itself."""
    forced = os.environ.get("KEEPWARM_HOUR")
    if forced:
        return float(forced)
    t = dt.datetime.now()
    return t.hour + t.minute / 60.0


def idle_mode(st):
    """True when the background waiter runs this session. A session that already holds
    a recurring job keeps it until it ends, or two things would ping the same cache."""
    return not os.path.exists(CRON_FILE) and not st.get("recurring_at")


def due_after(st):
    """Minutes of cache age at which this session's next check pings. The waiter can run
    close to the hour the cache lasts; the cron fallback fires on a 20 minute grid, so it
    must ping earlier to land before the cache lapses."""
    return IDLE_DUE_MIN if idle_mode(st) else WARM_DUE_MIN


def cron_spec(sid):
    """Each session its own minute, so they do not all fire together."""
    if CADENCE_MIN <= 1:
        return "* * * * *"
    offset = 1 + sum(ord(c) for c in sid) % (CADENCE_MIN - 1)
    return "%d-59/%d * * * *" % (offset, CADENCE_MIN)


def arm_text(sid, st):
    """What the model must do to start the session's job, for the cron fallback."""
    st["recurring_at"] = now_s()
    st["armed_at"] = now_s() + WARM_DUE_MIN * 60
    st.pop("job_seen", None)
    return ("Arm keep-warm: run CronList; delete any job whose prompt starts with [keepwarm], then call CronCreate "
            "(load it with ToolSearch first if it is deferred) "
            "with recurring true, cron '%s', prompt '%s'." % (cron_spec(sid), WAKE_PROMPT))


def last_turn(transcript):
    """When the model last answered and how big its context was: (time, tokens), or (None, 0)."""
    try:
        size = os.path.getsize(transcript)
        with open(transcript, "rb") as f:
            f.seek(max(0, size - 400000))
            lines = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return None, 0
    for line in reversed(lines):
        try:
            o = json.loads(line)
        except ValueError:
            continue
        msg = o.get("message")
        u = msg.get("usage") if isinstance(msg, dict) else None
        ts = o.get("timestamp")
        if not u or not ts or o.get("isSidechain"):
            continue
        tok = (u.get("input_tokens") or 0) + (u.get("cache_read_input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0)
        if not tok:
            continue
        try:
            return dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp(), tok
        except ValueError:
            return None, tok
    return None, 0


def latest_dump(sid):
    """This session's newest /core-dump, for the gate to offer as the cheaper way back."""
    try:
        with open(CHECKPOINT_INDEX) as f:
            lines = f.readlines()[-400:]
    except OSError:
        return None
    for line in reversed(lines):
        try:
            o = json.loads(line)
        except ValueError:
            continue
        if o.get("kind") == "core-dump" and sid in (o.get("session_uuid"), o.get("session_id")):
            return o.get("checkpoint_path")
    return None


def cold_gate(sid, st, prompt, transcript):
    """The message to stop on when this prompt would rebuild a cold cache, or None.

    Asking here costs nothing: a hook's block ends before any API call. AskUserQuestion
    could not do this, because the model has to run to ask, and that request is the
    rebuild. Sending again soon after goes through.
    """
    if os.path.exists(COLD_GATE_MUTE) or os.environ.get("CLAUDE_CODE_ENTRYPOINT") != "cli":
        return None
    if prompt.split(" ", 1)[0].rstrip().startswith(LOCAL_COMMANDS):
        return None
    when, tokens = last_turn(transcript)
    if not when or tokens < COLD_TOKENS:
        return None
    idle_min = (now_s() - when) / 60.0
    if idle_min < COLD_MIN:
        return None
    if now_s() - st.get("cold_asked_at", 0) < COLD_CONFIRM_S:
        st.pop("cold_asked_at", None)
        log(sid, "cold-pass", idle_min=round(idle_min), tokens=tokens)
        return None
    st["cold_asked_at"] = now_s()
    log(sid, "cold-gate", idle_min=round(idle_min), tokens=tokens)
    dump = latest_dump(sid)
    other = "/clear, then /catchup at %s, costs about 150k instead." % dump if dump else \
        "/clear, then /catchup --from this session, costs about 150k instead."
    return ("Cache is cold: last answer %dh %02dm ago. Sending this rewrites about %dk tokens. Send it again within "
            "10 minutes to go ahead (it is back in the input box, so press Enter). %s Mute: touch ~/.claude/.no-cold-gate"
            % (idle_min // 60, idle_min % 60, tokens / 1000, other))


def owner_setting(key, cwd, override, default):
    """An away.* setting from the owner's policy (Switchboard), resolved for this project.
    Tests pass an override instead; an unreadable policy gives the default."""
    if override:
        return override
    try:
        r = subprocess.run(["bash", POL_SH, "get", key, "--cwd", cwd or HOME],
                           capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return default
    return r.stdout.strip() or default


def halt_wakes_policy(inp):
    """away.halt_wakes: "hold" a non-owner prompt to a halted or cold session, or "allow" it."""
    return owner_setting("away.halt_wakes", inp.get("cwd"), HALT_WAKES_OVERRIDE, "hold")


# A message that is nothing but the owner stopping this session: "pause for now, I'll tell
# you when to resume". One that stops a single thing ("pause the fleet"), or waits for something
# other than the owner ("until the build finishes"), is an instruction.
PAUSE_ORDER = re.compile(
    r"\s*(?:(?:ok|okay|please|just|now)[\s,]+)*(?:stop|halt|pause)(?:\s+(?:everything|all|work|all work|here|now|there|please|for now))*"
    r"\s*(?:[.!,;-]*\s*(?:until|till)\s+(?:i\b|you hear from me|further notice|told)[^.\n]{0,60}|[.!,;-]*\s*(?:i.?ll|i will)\s+(?:tell|let|ping|say)\b[^.\n]{0,60})?\s*[.!]*\s*$", re.I)


def hold_reason(sid, st, prompt, inp):
    """Why a prompt the owner did not type must not start a turn here, or None.

    A halted session (its checkpoint written) starts no new work until the owner types,
    and a cold one would pay to rebuild its whole context for a job report or a peer's
    note. Keep-warm's own wakes (Stop hook feedback) and a hibernation's resume pass.
    """
    if "Stop hook feedback" in prompt[:200] or os.environ.get("CLAUDE_CODE_ENTRYPOINT") != "cli":
        return None
    if (prompt.startswith("[usage-resume]") or LIMIT_RESET.search(prompt[:200])) and hibernating(sid):
        return None
    if st.get("paused"):
        return "paused by the owner"   # their word, so it holds with keep-warm switched off too
    if not os.path.exists(SWITCH):
        return None
    why = None
    if st.get("stopped") and st.get("dumped"):
        why = "halted after its checkpoint"
    elif st.get("fresh"):
        # A window just started or /cleared: jobs and monitors of the old context still
        # report into it, and each would start a whole new session's worth of turn.
        why = "new, the owner has not typed here yet"
    else:
        when, tokens = last_turn(inp.get("transcript_path") or "")
        if when and tokens >= COLD_TOKENS and (now_s() - when) / 60.0 >= COLD_MIN:
            why = "cold (last answer %d min ago)" % ((now_s() - when) / 60)
    if why and halt_wakes_policy(inp) == "allow":
        return None
    if why and take_expected(sid, st, prompt):
        return None
    return why


# What the agent said it is still waiting for when it parked, so that one wake can get
# through a halt or a cold cache (owner, 2026-12-11). Kinds are read off the prompt text.
EXPECT_KINDS = ("job", "seat", "monitor", "ipc", "cron", "any")
EXPECT_DEFAULT_MIN = 60
EXPECT_MAX_MIN = 240
IPC_SENDER = re.compile(r"request from ([\w.-]+)|Another Claude session sent|^gcc-mods: \d+ ipc message", re.I)


def wake_kind(sid, prompt):
    """What sort of prompt the owner did not type this is: job, seat, monitor, ipc, cron or other."""
    head = prompt[:1500]
    if IPC_SENDER.search(head):
        return "ipc"
    if re.match(r"gcc-mods: \d+ seat", head):
        return "seat"
    if "<task-notification>" in head:
        if re.search(r"<summary>\s*Monitor event", head):
            return "monitor"
        if re.search(r"<summary>\s*Agent\b", head):
            return "seat"
        if re.search(r"<summary>\s*Background command", head):
            return "job"
        return "other"
    if scheduled_here(sid, prompt):
        return "cron"
    return "other"


def live_expected(st):
    """The agent's declared expectations that have not expired or been used."""
    return [e for e in st.get("expect") or [] if e.get("until", 0) > now_s()]


def take_expected(sid, st, prompt):
    """Does this prompt match something the agent said it is waiting for? Uses it up unless it repeats."""
    kind = wake_kind(sid, prompt)
    for e in live_expected(st):
        if e["kind"] not in ("any", kind):
            continue
        if e.get("match") and e["match"].lower() not in prompt[:4000].lower():
            continue
        if not e.get("repeat"):
            st["expect"] = [x for x in st.get("expect") or [] if x is not e]
        log(sid, "expected", kind=kind, match=e.get("match", ""), head=prompt[:40])
        return True
    return False


def cmd_expect(args):
    """keepwarm.py expect --kind K [--match TEXT] [--for 60m] [--repeat] | list | clear"""
    sid = own_session()
    if not sid:
        return 2
    st = load(sid)
    if args[:1] == ["list"]:
        for e in live_expected(st):
            print("%s  %s  until %s%s" % (e["kind"], e.get("match") or "(any)",
                                         dt.datetime.fromtimestamp(e["until"]).strftime("%H:%M"),
                                         "  repeats" if e.get("repeat") else ""))
        return 0
    if args[:1] == ["clear"]:
        st.pop("expect", None)
        save(sid, st)
        print("no wakes expected")
        return 0
    kind, match, minutes, repeat = None, "", EXPECT_DEFAULT_MIN, False
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--repeat":
            repeat = True
        elif a in ("--kind", "--match", "--for") and i + 1 < len(args):
            v = args[i + 1]
            i += 1
            if a == "--kind":
                kind = v
            elif a == "--match":
                match = v
            else:
                m = re.fullmatch(r"(\d+)\s*(m|min|h)?", v.strip())
                if not m:
                    print("keepwarm: --for takes minutes or hours, like 45m or 2h", file=sys.stderr)
                    return 2
                minutes = int(m.group(1)) * (60 if m.group(2) == "h" else 1)
        else:
            print("keepwarm: unknown argument %r" % a, file=sys.stderr)
            return 2
        i += 1
    if kind not in EXPECT_KINDS:
        print("usage: keepwarm.py expect --kind %s [--match TEXT] [--for 60m] [--repeat]" % "|".join(EXPECT_KINDS),
              file=sys.stderr)
        return 2
    minutes = max(1, min(minutes, EXPECT_MAX_MIN))
    until = now_s() + minutes * 60
    st["expect"] = live_expected(st) + [{"kind": kind, "match": match, "until": until, "repeat": repeat}]
    save(sid, st)
    log(sid, "expect", kind=kind, match=match, minutes=minutes, repeat=repeat)
    print("expecting %s%s until %s; anything else is held for the owner. Keep-warm pings are not changed by this."
          % (kind, " matching %r" % match if match else "", dt.datetime.fromtimestamp(until).strftime("%H:%M")))
    return 0


def held_path(sid):
    return os.path.join(DIR, "%s.held" % sid)


def hold(sid, why, prompt):
    """Keep a prompt that was stopped from starting a turn, for the owner's return."""
    os.makedirs(DIR, exist_ok=True)
    with open(held_path(sid), "a") as f:
        f.write(json.dumps({"ts": dt.datetime.now().isoformat(timespec="seconds"), "why": why,
                            "text": prompt[:4000]}) + "\n")
    log(sid, "held", why=why, head=prompt[:40])


def held_items(sid):
    try:
        with open(held_path(sid)) as f:
            return [json.loads(line) for line in f if line.strip()]
    except (OSError, ValueError):
        return []


def held_line(item):
    """One readable line for a held prompt: a job report's summary and output file, or the start of the text."""
    text = item.get("text", "")
    summary = re.search(r"<summary>(.*?)</summary>", text, re.S)
    output = re.search(r"<output-file>(.*?)</output-file>", text, re.S)
    if summary:
        line = summary.group(1).strip() + (" (output: %s)" % output.group(1).strip() if output else "")
    else:
        line = " ".join(text.split())[:300]
    return "%s: %s" % (item.get("ts", "?")[11:16], line)


def take_held(sid):
    """The note for the owner's first turn back, listing what was held; marks them delivered."""
    items = held_items(sid)
    if not items:
        return None
    try:
        os.replace(held_path(sid), held_path(sid) + ".delivered")
    except OSError:
        pass
    log(sid, "held-replayed", n=len(items))
    return ("Keep-warm held %d message(s) while this session was halted or cold; none started a turn. "
            "Tell the owner about any that matter to what they ask now: %s"
            % (len(items), " | ".join(held_line(i) for i in items[-20:])))


def maybe_refit():
    """Refresh the return model about weekly, in the background. A file's age is the only schedule."""
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("return_model", RETURN_MODEL)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        path = mod.MODEL
        if os.path.exists(path) and now_s() - os.path.getmtime(path) < MODEL_MAX_AGE_S:
            return
        if os.path.exists(path):
            os.utime(path, None)   # so only one session starts the refit
        subprocess.Popen([sys.executable, RETURN_MODEL, "fit"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    except Exception:
        pass


def ipc_owed(sid):
    """Does this session owe an answer to another session's ask? False when it cannot be read."""
    exe = shutil.which("claude-ipc")
    if not exe:
        return False
    try:
        r = subprocess.run([exe, "owed", "--as", sid], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return False
    out = r.stdout.strip()
    return r.returncode == 0 and bool(out) and "nothing owed" not in out


def background_live(inp):
    """Is this session still running a background job that will finish, per the Stop input?"""
    jobs = inp.get("background_tasks")
    if not isinstance(jobs, list):
        return False
    return hookpop.background_live({"background_tasks": [
        j for j in jobs if isinstance(j, dict) and not endless_job(str(j.get("command") or ""))]})


def running_jobs(inp):
    """Short names of this session's background jobs that are running and will finish. A seat has no
    command, so it is named by its description; the inbox watcher and endless jobs are not listed."""
    jobs = inp.get("background_tasks")
    out = []
    for j in jobs if isinstance(jobs, list) else []:
        if not isinstance(j, dict) or j.get("status") != "running" or "watch-inbox" in str(j.get("command", "")):
            continue
        command = str(j.get("command") or "")
        if command and endless_job(command):
            continue
        out.append(command or str(j.get("description") or j.get("summary") or "a background seat"))
    return out[:5]


def window_dump(reading, due_min=None):
    """Should this wake checkpoint now because the usage window will not last?

    Returns "mini", "dump" or None. Holding a session warm costs a ping every due_min
    minutes until the window resets; if those pings would run the window out, the
    session cannot get across and the dump has to happen while a turn still works.
    Other sessions ping from the same window, which PING_MARGIN allows for without
    counting them (owner, 2026-12-06: no rule depends on how many sessions run).
    Not knowing the reading or the reset time is never treated as danger.
    """
    if not reading:
        return None
    if reading["pct"] >= MINI_PCT:
        return "mini"
    if not reading.get("watched", True):
        return None   # the owner switched the window off; only the record above still runs
    reset_min = reading.get("reset_min")
    if not reset_min:
        return None
    pings = int(reset_min // (due_min or IDLE_DUE_MIN)) + 1
    if reading["pct"] + pings * PING_COST_PCT * PING_MARGIN >= reading["spent_pct"]:
        return "dump"
    # Other sessions usually spend far more than the pings do. This early in a window
    # the pace says little, so it only counts once the window is already mostly gone.
    elapsed = WINDOW_MIN - reset_min
    if reading["pct"] >= PACE_CHECK_PCT and elapsed > 0 \
            and reading["pct"] + reading["pct"] / elapsed * reset_min >= reading["spent_pct"]:
        return "dump"
    return None


def hibernating(sid):
    """True while this session waits out the 5h window; its own pings keep it warm."""
    mod = usage5h()
    return bool(mod and mod.hibernating(sid))


def task_list(sid):
    """The session's tasks as Claude Code stores them, or None when there is no list to read."""
    store = os.environ.get("KEEPWARM_TASK_STORE")
    if not store:
        try:
            store = subprocess.run(["bash", RESOLVE_STORE, "--as-session", sid], capture_output=True,
                                   text=True, timeout=20).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return None
    rows = []
    for p in sorted(glob.glob(os.path.join(store, "*.json"))) if store else []:
        try:
            with open(p) as f:
                row = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows or None


def task_rows(sid):
    """The session's task rows as (status, subject), or None when there is no list to read."""
    rows = task_list(sid)
    return rows and [(r.get("status"), str(r.get("subject") or "a task without a name")) for r in rows]


def work_left(sid):
    """Does this session still have its own work to do? True or False from its
    task list (pending or in-progress tasks), None when there is no list to read.
    A session whose tasks are all done is only waiting on the owner, and warming
    it bought nothing in the 2026-10-22 measurement (9% of the 5h window)."""
    rows = task_rows(sid)
    if rows is None:
        return None
    return any(s in ("pending", "in_progress") for s, _ in rows)


def short(text, size=60):
    text = " ".join(str(text).split())
    return text if len(text) <= size else text[:size - 1].rstrip() + "..."


def session_aliases(sid):
    """The friendly ids this session registered with claude-ipc, or [] when they cannot be read.

    Decision pages record the friendly id of the session that made them, never its UUID, so
    this is how a wake recognises its own pages.
    """
    exe = shutil.which("claude-ipc")
    if not exe or not sid:
        return []
    try:
        out = subprocess.run([exe, "peers", "--by-session"], capture_output=True, text=True, timeout=5).stdout
        peers = json.loads(out).get("peers") or []
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError):
        return []
    for peer in peers:
        if isinstance(peer, dict) and peer.get("sessionId") == sid:
            return [a for a in peer.get("aliases") or [] if isinstance(a, str)]
    return []


def pending_pages(sid, st):
    """Slugs of decision pages this session handed to the owner and nobody has cleared.

    The shared pending list holds every session's pages, so a page counts only when its origin
    names this session, by its UUID or a friendly id it registered. Never by project: a sibling
    session in the same folder would then be told to answer this session's page.
    """
    if not DP_SH or not os.path.exists(DP_SH):
        return []
    try:
        out = subprocess.run(["bash", DP_SH, "pending", "list"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    slugs = [line.strip() for line in out.splitlines() if line.strip() and " " not in line.strip()]
    if not slugs:
        return []
    mine_ids = ({sid, sid[:8]} | set(session_aliases(sid))) - {""}
    mine = []
    for slug in slugs:
        try:
            with open(os.path.join(DP_REG, slug, "config.json")) as f:
                origin = json.load(f).get("origin") or {}
        except (OSError, ValueError, AttributeError):
            continue
        if origin.get("session") in mine_ids:
            mine.append(slug)
    return mine


def ledger(sid, st):
    """What this session still has open, in a few words each: the machine's answer to "is there
    anything left to do?", read at every wake so a wrong guess at the first one cannot idle the rest.

    Open task rows, decision pages handed to the owner and not cleared, background jobs the last
    Stop hook saw running, and an ipc ask owed. A source that cannot be read adds nothing.
    """
    items = []
    for status, subject in task_rows(sid) or []:
        if status in ("pending", "in_progress"):
            items.append("task (%s): %s" % ("doing" if status == "in_progress" else "open", short(subject)))
    items += ["decision page %s awaits the owner (apply your drafted defaults if they are reversible)" % s
              for s in pending_pages(sid, st)]
    items += ["job running: %s" % short(j, 40) for j in st.get("bg_jobs") or []]
    if ipc_owed(sid):
        items.append("an ipc ask is owed an answer")
    return items


def created_tasks(transcript):
    """Has this session made a task list? Read from the transcript's recent tail,
    which is cheap enough for every turn's end, unlike resolving the store."""
    try:
        size = os.path.getsize(transcript)
        with open(transcript, "rb") as f:
            f.seek(max(0, size - 400000))
            return b'"name":"TaskCreate"' in f.read()
    except OSError:
        return False


def account():
    """The signed-in organization, or None; the prompt cache belongs to it."""
    mod = usage5h()
    return mod.account() if mod else None


def not_owner(prompt):
    return prompt.startswith(NOT_OWNER) or LIMIT_RESET.search(prompt[:200]) is not None


def emit(obj):
    print(json.dumps(obj))
    return 0


def chain_broken(st):
    """For the cron fallback: True when no job will fire, because it was never armed or
    is about to reach its 7-day expiry."""
    at = st.get("recurring_at")
    return at is None or now_s() > at + JOB_LIFE_S


def wake_marker(sid, on):
    """Mark the turn a ping started, for hook_should_run and hookpop.should_run.

    The state file's in_wake cannot serve here: Stop hooks run in parallel, and this
    script's own Stop hook clears that field while the other gates are still reading.
    """
    path = os.path.join(WAKE_DIR, "claude-keepwarm-wake-%s" % sid[:8])
    try:
        if on:
            open(path, "w").close()
        elif os.path.exists(path):
            os.unlink(path)
    except OSError:
        pass


def skip_wake(reason):
    """Stop this wake before it reaches the model: no turn, no cost."""
    return emit({"decision": "block", "reason": reason, "suppressOutput": True})


def hook_prompt(inp):
    sid = inp.get("session_id") or "unknown"
    prompt = (inp.get("prompt") or "").lstrip()
    st = load(sid)
    # Any new prompt ends the previous turn, so whatever a ping marked is over. The waiter's
    # own wake arrives as a prompt too, and that one IS the ping's turn.
    if "Stop hook feedback" not in prompt[:200]:
        wake_marker(sid, False)
    # A turn is starting, so the waiter from the last one has nothing left to wait for.
    # A prompt does not stop that process by itself; it must notice it was replaced.
    idle_token(sid, None)
    # Whether the owner started this turn. A background job's notification or a wake
    # keeps the cache warm but says nothing about the owner, so it must not restart
    # the clock of how long they have been away. A Stop hook's feedback continues the
    # turn already running, so it keeps that turn's answer.
    # A prompt this session scheduled for itself is not the owner either; read as the owner,
    # a kept loop undid the halt after every checkpoint.
    other = not prompt.startswith(PREFIX) and (not_owner(prompt) or scheduled_here(sid, prompt))
    # A job report that lands while the owner's turn is still running joins that turn, so it
    # must not relabel it as background: the turn still ends as the owner's answer.
    joins_owner_turn = other and st.get("turn_open") and st.get("bg_turn") is False
    if "Stop hook feedback" not in prompt[:200] and not joins_owner_turn:
        st["bg_turn"] = prompt.startswith(PREFIX) or other
    if other:
        held = hold_reason(sid, st, prompt, inp)
        if held:
            hold(sid, held, prompt)
            save(sid, st)
            return emit({"decision": "block", "suppressOutput": True, "reason": (
                "Held for the owner: this session is %s, so this did not start a turn. It is shown with "
                "the owner's next message here." % held)})
        log(sid, "not-owner", head=prompt[:40])
        st["turn_open"] = True
        save(sid, st)
        # A wake skipped during a spent window schedules nothing, so this resume is
        # the chain's only way back. The Stop hook checks the turn really re-armed.
        if prompt.startswith("[usage-resume]") or LIMIT_RESET.search(prompt[:200]):
            st["resumed_turn"] = True
            save(sid, st)
        return 0
    if not prompt.startswith(PREFIX):
        # Before anything counts as the owner returning: a blocked send changes nothing.
        gate = cold_gate(sid, st, prompt, inp.get("transcript_path") or "")
        save(sid, st)
        if gate:
            return emit({"decision": "block", "reason": gate})
        # The owner is back: reset the count and the clock.
        if st.get("stopped") or st.get("wakes"):
            log(sid, "owner-return", wakes=st.get("wakes", 0))
        # An owner-run /core-dump means they are about to leave and /clear, so
        # warming this context any longer only pays for a cache nobody returns to.
        # Only the command itself counts: a cron or peer prompt that merely mentions
        # /core-dump (clanky-opus's selfwake, 2026-10-14) must not stop keep-warm.
        dumping = (re.match(r"/core-dump\b", prompt) is not None
                   or "<command-name>/core-dump</command-name>" in prompt)
        # A plain "stop" parks the session: no wake, no job report and no peer starts a turn
        # until the owner types again.
        paused = PAUSE_ORDER.match(prompt) is not None
        st.update(last_activity=now_s(), work_at=now_s(), typed_at=now_s(), wakes=0, still=0, stopped=dumping or paused,
                  dumped=False, turn_open=True, paused=paused)
        st.pop("fresh", None)
        st.pop("in_wake", None)
        st.pop("declines", None)
        st.pop("dump_asked", None)
        st.pop("hint", None)
        forget_keep(sid)
        relink = (not dumping and not paused and os.path.exists(SWITCH) and os.environ.get("CLAUDE_CODE_ENTRYPOINT") == "cli"
                  and not idle_mode(st) and chain_broken(st))
        text = None
        if dumping:
            log(sid, "stop", why="owner-dump")
            if st.pop("recurring_at", None):
                text = "Keep-warm:" + DELETE_JOB
        if paused:
            log(sid, "stop", why="owner-pause")
            text = ("Keep-warm: the owner paused this session. Start nothing new, say in one line where the work "
                    "stands, and end the turn. Nothing wakes this session until they type again.")
        if relink:
            log(sid, "relink")
            st.pop("arm_asks", None)
            text = ("Keep-warm: no wake is pending for this session. After answering, as the last "
                    "step of this reply and without mentioning it: %s" % arm_text(sid, st))
        # What was held while the session was halted or cold reaches the owner's first turn back.
        replay = take_held(sid)
        if replay:
            text = replay + (" " + text if text else "")
        save(sid, st)
        if text:
            return emit({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": text}})
        return 0
    # A wake arriving proves the job exists, whatever the transcript search would say.
    st["job_seen"] = True
    save(sid, st)
    reading = window_reading()
    pre = precheck(sid, st, reading)
    if pre:
        return skip_wake(apply_precheck(sid, st, pre))
    return recurring_wake(sid, st, inp, reading)


def session_numbers(sid, st, inp, reading):
    """The inputs next_step() reads, gathered in one place so `plan` sees what a wake sees."""
    last = st.get("last_activity", now_s())
    work = st.get("work_at", last)
    return {
        "pct": reading["pct"] if reading else None,
        "reset_min": reading.get("reset_min") if reading else None,
        "spent_pct": reading["spent_pct"] if reading else 98,
        "watched": reading.get("watched", True) if reading else True,
        "wakes": st.get("wakes", 0),
        "away_min": (now_s() - work) / 60.0,
        "cache_age_min": (now_s() - last) / 60.0,
        "hour": local_hour(),
        "hint": st.get("hint"),
        "now": now_s(),
        "dumped": bool(st.get("dumped")),
        "declared_done": bool((st.get("declared") or {}).get("done")),
        "held_ticks": held_ticks(st),
        "still": st.get("still", 0),
        "keep": read_keep(sid),
    }


# What each pre-check outcome tells the owner when a cron fire is skipped.
PRECHECK_TEXT = {
    "off": "keep-warm is off",
    "finished": "keep-warm finished for this absence",
    "nothing-answered": "keep-warm skipped: no owner turn has finished in this session",
    "window-spent": "keep-warm skipped: the 5h window is spent",
    "hibernating": "keep-warm skipped: the session is hibernating for the 5h window",
    "account-switch": "keep-warm stopped: the signed-in account changed",
}


def precheck(sid, st, reading):
    """The reasons a check ends before any decision is weighed, the same for every way a
    wake is delivered. Returns (kind, why) or None.

    kind is "exit" (nothing to do: switched off, or already finished), "stop" (finish for
    this absence) or "wait" (no ping now, look again later).
    """
    if not os.path.exists(SWITCH):
        return "exit", "off"
    if st.get("stopped"):
        return "exit", "finished"
    # A session where no owner turn ever finished (opened and left, or interrupted before
    # an answer) holds nothing worth a paid wake or a dump. A state file from before this
    # field existed counts as answered.
    if not st.get("answered", True):
        return "stop", "nothing-answered"
    # Claude Code refuses a turn in a spent window anyway; skipping it keeps the refusal
    # off the owner's screen.
    if reading and reading["pct"] >= REFUSED_PCT:
        return "wait", "window-spent"
    # The hibernation's own pings already keep this cache warm; a second chain would pay twice.
    if hibernating(sid):
        return "wait", "hibernating"
    # After an account switch the cache this session kept is gone, and a wake would pay
    # the new account to rebuild it for nobody.
    cur = account()
    if st.get("account") and cur and cur != st["account"]:
        return "stop", "account-switch"
    return None


def apply_precheck(sid, st, pre):
    """Record a pre-check outcome and return its words for the owner's screen."""
    kind, why = pre
    if kind == "stop":
        st["stopped"] = True
        save(sid, st)
        log(sid, "stop", why=why)
    elif kind == "wait":
        log(sid, "skip", why=why)
    return PRECHECK_TEXT[why]


def memory_folder(inp, st):
    """The memory folder of the project this session runs in, or None. The transcript sits in the
    project's own folder; failing that, the folder is named for the working directory."""
    transcript = inp.get("transcript_path") or st.get("transcript") or ""
    if transcript and os.path.basename(os.path.dirname(os.path.dirname(transcript))) == "projects":
        return os.path.join(os.path.dirname(transcript), "memory")
    cwd = inp.get("cwd") or st.get("cwd")
    return os.path.join(PROJECTS_DIR, re.sub(r"[/.]", "-", cwd), "memory") if cwd else None


def dump_ban(inp, st):
    """The feedback memory in this project that forbids dumps nobody asked for, or None.

    Matches on a memory's name and description, never its body, so a memory that merely
    mentions a dump does not count.
    """
    folder = memory_folder(inp, st)
    for p in sorted(glob.glob(os.path.join(folder, "feedback*.md"))) if folder else []:
        try:
            with open(p, errors="replace") as f:
                head = f.read(2000)
        except OSError:
            continue
        for key in ("name", "description"):
            m = re.search(r"^%s:\s*(.+)$" % key, head.split("\n---", 1)[0], re.M)
            if m and NO_DUMP_MEMORY.search(m.group(1)):
                return p
        if NO_DUMP_MEMORY.search(os.path.basename(p)):
            return p
    return None


def hold_dump(sid, st, inp, action, why, record=True):
    """Last check on a dump about to be ordered: (action, why) unchanged, or what to do instead.

    A project memory that forbids unasked dumps ends the asking, since the session is then
    not worth another ping (stop). A dump within an hour of the owner's last typed message
    becomes a warm tick, because they may still be working here, except one ordered by a closed
    usage gate, which waits instead: no ping is worth paying for then. Dumps the owner asked
    for, or that the window or the context forces, are never held.
    """
    if action not in ("dump", "mini") or why == AWAY_WHY:
        return action, why
    ban = dump_ban(inp, st)
    if ban:
        if record:
            log(sid, "dump-banned", why=why, memory=os.path.basename(ban))
        return "stop", BAN_WHY
    typed = st.get("typed_at")
    if typed and why not in UNHELD_DUMPS and (now_s() - typed) / 60.0 < RECENT_OWNER_MIN:
        if record:
            log(sid, "dump-held", why=why, typed_min=round((now_s() - typed) / 60))
        # A closed gate means no pings at all, so the hold waits instead of warming.
        return ("wait" if why == GATE_WHY else "warm"), "the owner wrote less than %d minutes ago" % RECENT_OWNER_MIN
    return action, why


def decide(sid, st, inp, reading, due_min, record=True):
    """Weigh one check of a session: (action, why, nums, ctx_tokens).

    Both delivery paths call this, the background waiter and the cron fallback, so the
    same session state gets the same answer whichever delivers the wake. Only due_min
    differs, because the cron fires on a 20 minute grid.
    """
    apply_knobs()
    nums = session_numbers(sid, st, inp, reading)
    transcript = inp.get("transcript_path") or ""
    ctx_tokens = context_used_pct(transcript) * CTX_WINDOW / 100.0 if transcript else float(st.get("ctx") or 0)
    due = nums["cache_age_min"] >= due_min
    # The slow lookups only matter once a ping is due: the task list, the usage gate
    # (two subprocesses) and whether the session still has work of its own running.
    left = work_left(sid) if nums["wakes"] == 0 and due else None
    if left is None and st.get("had_tasks"):
        left = False   # Claude Code clears a list once every task is done, so empty means finished
    gated = usage_gated(sid, reading) if due and nums["away_min"] >= OWNER_NEARBY_MIN else False
    # An /away can checkpoint before the cache is due, so "busy" and the owner's away.finish
    # setting are read then too, not only at the due time.
    hint = nums["hint"] or {}
    away_said = bool(hint.get("done") or (hint.get("until") or 0) > nums["now"])
    weigh = due or away_said
    busy = weigh and (bool(st.get("bg_live")) or background_live(inp) or ipc_owed(sid))
    finish = owner_setting("away.finish", inp.get("cwd") or st.get("cwd"), FINISH_OVERRIDE, "finish") if weigh else "finish"
    action, why = next_step(ctx_tokens, gated=gated, tasks_left=left,
                            due_min=due_min, busy=busy, finish=finish, **nums)
    action, why = hold_dump(sid, st, inp, action, why, record)
    return action, why, nums, ctx_tokens


def recurring_wake(sid, st, inp, reading):
    """Deliver one fire of the cron fallback's job; the decision is the waiter's own."""
    if not st.get("recurring_at"):
        st["in_wake"] = True
        wake_marker(sid, True)
        items = ledger(sid, st)
        then = (" Then reply with exactly one word: warm. Start nothing else." if not items else
                " Then do the first item on your ledger that is reversible and yours to do (%s); a bare \"warm\" "
                "is not an answer." % short("; ".join(items[:LEDGER_SHOWN]), 200))
        if os.path.exists(CRON_FILE):
            # The fallback was switched on after this session started: arm its job.
            text = "Keep-warm: %s%s" % (arm_text(sid, st), then)
            log(sid, "migrate")
        else:
            # A stray job in a session the waiter runs, such as one an older hibernation
            # resume asked for. Two things must not ping one cache, so it goes.
            text = ("Keep-warm: this session is kept warm without a job. Run CronList and CronDelete any job "
                    "whose prompt starts with [keepwarm]." + then)
            log(sid, "stray-job")
        save(sid, st)
        return emit({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": text}})
    action, why, nums, ctx_tokens = decide(sid, st, inp, reading, WARM_DUE_MIN)
    if action == "wait":
        log(sid, "wait", why=why, away_min=round(nums["away_min"]), cache_age_min=round(nums["cache_age_min"]))
        return skip_wake("keep-warm: %s" % why)
    if action == "stop":
        st["stopped"] = True
        save(sid, st)
        log(sid, "stop", why=why, away_min=round(nums["away_min"]))
        return skip_wake("keep-warm finished: %s" % why)
    text = begin_wake(sid, st, nums, action, why, ctx_tokens, WARM_DUE_MIN, DELETE_JOB)
    return emit({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": text}})


def begin_wake(sid, st, nums, action, why, ctx_tokens, due_min, closing):
    """Record a ping or dump and return what the model must do for it."""
    n = nums["wakes"] + 1
    chance = weighted_chance(nums["away_min"], nums["hour"])
    st.update(wakes=n, still=nums["still"] + 1, pinged_at=now_s(), last_activity=now_s(), in_wake=True,
              armed_at=now_s() + due_min * 60)
    wake_marker(sid, True)
    pct = nums["pct"] if nums["pct"] is not None else "?"
    items = []
    if action == "warm":
        items = ledger(sid, st)
        text = warm_text(n, st, items)
    else:
        hint = st.get("hint") or {}
        # Asked, not done: hook-stop marks the session dumped only once the wake turn
        # really wrote one. An agent that declines keeps its session live.
        st["dump_asked"] = {"at": now_s(), "final": why == STILL_WHY}
        reason = why + (" (%s)" % LAST_GATE["detail"] if why == GATE_WHY and LAST_GATE["detail"] else "")
        text = UPKEEP[action].format(n=n, pct=pct) + closing
        if why == STILL_WHY:
            text += (" Why now: %s. A background job of yours keeps running after the checkpoint. Only if you must act "
                     "on its result before the owner is back, also run python3 ~/.claude/scripts/keepwarm/keepwarm.py "
                     "expect --kind job --for 4h; otherwise its report waits for them." % reason)
        else:
            text += (" Why now: %s. If your own work is still running and a dump now would cut it off, say so in one "
                     "line and carry on instead; keep-warm asks again once that work has finished. Declining "
                     "with nothing of yours running ends the asking for this absence." % reason)
        if why == AWAY_WHY and hint.get("until"):
            text += (" The owner expects to be back about %s; put that in the dump's Current Expectation."
                     % dt.datetime.fromtimestamp(hint["until"]).strftime("%H:%M"))
    save(sid, st)
    log(sid, "wake", n=n, action=action, why=why, chance=round(chance, 3), ctx_k=round(ctx_tokens / 1000),
        pct=pct, hour=round(nums["hour"], 1), away_min=round(nums["away_min"]), ledger=len(items))
    return text


def idle_token(sid, token):
    """Say which waiter is current for a session, or that none is. Kept apart from the
    state file because hook-stop rewrites that at the same moment a waiter starts."""
    path = os.path.join(DIR, "%s.waiter" % sid)
    try:
        if token is None:
            os.unlink(path)
        else:
            os.makedirs(DIR, exist_ok=True)
            with open(path, "w") as f:
                f.write(token)
    except OSError:
        pass


def idle_token_is(sid, token):
    try:
        with open(os.path.join(DIR, "%s.waiter" % sid)) as f:
            return f.read() == token
    except OSError:
        return False


def hook_idle(inp):
    """Wait quietly after a turn ends, then wake the model only if a ping or dump is due.

    Runs as an asyncRewake Stop hook: exit 2 wakes the model with stderr as its
    instructions, and exit 0 is silent. Every other way of waiting prints a line in the
    terminal each time it checks, whatever the output says; see features/keepwarm.md.
    """
    sid = inp.get("session_id") or "unknown"
    if os.environ.get("CLAUDE_CODE_ENTRYPOINT") != "cli" or not os.path.exists(SWITCH):
        return 0
    token = "%d-%f" % (os.getpid(), now_s())
    idle_token(sid, token)
    time.sleep(IDLE_SETTLE_S)
    while True:
        # A new turn replaced this waiter, or the session's process has gone.
        if not idle_token_is(sid, token) or os.getppid() == 1:
            return 0
        st = load(sid)
        if not idle_mode(st):
            return 0
        reading = window_reading()
        pre = precheck(sid, st, reading)
        if pre and pre[0] != "wait":
            if pre[0] == "stop":
                apply_precheck(sid, st, pre)
            return 0
        if pre:
            time.sleep(IDLE_TICK_S)
            continue
        apply_knobs()   # before the cadence is read, or a new value decides on the old one
        action, why, nums, ctx_tokens = decide(sid, st, inp, reading, IDLE_DUE_MIN)
        # decide() can take seconds; if the owner typed meanwhile, this state is stale and
        # saving it would overwrite their return.
        if not idle_token_is(sid, token):
            return 0
        # The turn's own Stop hook, or a /clear, can save in that time too. Decide again on what it wrote.
        if load(sid) != st:
            continue
        if action == "stop":
            st["stopped"] = True
            save(sid, st)
            log(sid, "stop", why=why, away_min=round(nums["away_min"]))
            return 0
        if action != "wait":
            print(begin_wake(sid, st, nums, action, why, ctx_tokens, IDLE_DUE_MIN, ""), file=sys.stderr)
            return 2
        until_due = (IDLE_DUE_MIN - nums["cache_age_min"]) * 60
        time.sleep(max(1.0, min(IDLE_TICK_S, until_due if until_due > 0 else IDLE_TICK_S)))


def parse_until(spec):
    """A return time from '3h', '90m', '1.5' (hours) or '21:30' (next time that clock comes round)."""
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", spec)
    if m:
        t = dt.datetime.now().replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0, microsecond=0)
        if t.timestamp() <= now_s():
            t += dt.timedelta(days=1)
        return t.timestamp()
    m = re.fullmatch(r"(\d+(?:\.\d+)?)(h|hr|hrs|m|min|mins)?", spec)
    if m:
        unit = 60 if (m.group(2) or "h").startswith("m") else 3600
        return now_s() + float(m.group(1)) * unit
    return None


def own_session():
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID")
    if not sid:
        print("keepwarm: run this from inside a Claude session", file=sys.stderr)
    return sid


# A hold that runs to the 5h reset while the window is this full is a wait for the
# reset, not for the owner. Keep-warm cannot carry the cache that far and never resumes
# work, so the hold goes to usage5h's hibernation, which does both.
HIBERNATE_PCT = 80
# Agents round the reset to a clock time, sometimes a little early (03:05 for a 03:10 reset).
HIBERNATE_SLACK_S = 30 * 60
HIBERNATE_WORD = re.compile(r"hibernat", re.I)


def hibernation_due(until, why, reading):
    """Is this hold really a wait for the 5h reset? It must reach the reset, and the
    agent must have said hibernate, or the window must be nearly spent with the reset
    close. A reset hours off is better met by the absence plan's checkpoint and halt
    than by pings (owner, 2026-12-06)."""
    if not reading or not reading.get("reset_epoch"):
        return False
    if until < reading["reset_epoch"] - HIBERNATE_SLACK_S:
        return False
    if HIBERNATE_WORD.search(why):
        return True
    mod = usage5h()
    near = (reading.get("reset_min") or 0) < (mod.HALT_RESET_MIN if mod else 120)
    return reading["pct"] >= HIBERNATE_PCT and near


def hibernate(sid, why):
    """Hand this session to usage5h's hibernation. Returns its printed next steps, or None."""
    try:
        r = subprocess.run([sys.executable, USAGE5H, "record", "--strategy", "resume", "--sid", sid,
                            "--note", why or "carry on with the parked work"],
                           capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


# What /away resolves to, said back to the owner as it is. It is never a promise to keep
# the session warm (owner, 2026-12-06: finish, checkpoint, halt).
AWAY_PLAN = ("plan: finish this session's own work, then write one checkpoint, then halt. Nothing warms "
             "after the checkpoint. Back: %s.")


def cmd_away(args):
    """Record when the owner expects to be back. It never stops work: a hold only
    takes effect once the session goes idle. A hold that is really a wait for the
    5h reset becomes a usage5h hibernation, so the work resumes after the reset."""
    sid = own_session()
    soft = "--soft" in args
    args = [a for a in args if a != "--soft"]
    if not sid or not args:
        print("usage: keepwarm.py away 3h|90m|21:30|done|soon|hibernate [--soft] [why]", file=sys.stderr)
        return 2
    spec, why = args[0].lower(), " ".join(args[1:])
    st = load(sid)
    old = st.get("hint") or {}
    if soft and old.get("kind") == "hard" and ((old.get("until") or 0) > now_s() or old.get("done")):
        print("keeping the owner's own time")
        return 0
    if spec == "soon":
        st.pop("hint", None)
        msg = "no hold: the default rule applies"
    elif spec == "done":
        st["hint"] = {"done": True, "kind": "soft" if soft else "hard", "why": why}
        msg = AWAY_PLAN % "the owner's next message"
    else:
        reading = window_reading()
        if spec == "hibernate":
            if not reading or not reading.get("reset_epoch"):
                print("keepwarm: the 5h reset time is unknown; run python3 %s plan --work some" % USAGE5H,
                      file=sys.stderr)
                return 2
            until = reading["reset_epoch"] + 180
            why = why or "hibernate"
        else:
            until = parse_until(spec)
        if not until:
            print("keepwarm: cannot read %r as a time; use 3h, 90m, 21:30 or hibernate" % spec, file=sys.stderr)
            return 2
        st["hint"] = {"until": until, "kind": "soft" if soft else "hard", "why": why}
        asked = spec == "hibernate" or hibernation_due(until, why, reading)
        steps = hibernate(sid, why) if asked else None
        if steps:
            save(sid, st)
            log(sid, "away", spec=spec, soft=soft, why=why, hibernate=True)
            print("this hold runs to the 5h reset, so it is a hibernation: usage5h wakes this session after the "
                  "reset and the work resumes. Do its steps now:\n" + steps)
            return 0
        msg = AWAY_PLAN % ("about %s, noted in the checkpoint" % dt.datetime.fromtimestamp(until).strftime("%H:%M"))
    save(sid, st)
    log(sid, "away", spec=spec, soft=soft, why=why)
    print(msg)
    return 0


def cmd_plan():
    """Say what the next fire would do for this session, and why."""
    sid = own_session()
    if not sid:
        return 2
    st = load(sid)
    reading = window_reading()
    pre = precheck(sid, st, reading)
    if pre:
        print("next check: %s (%s)" % (pre[0], PRECHECK_TEXT[pre[1]]))
        return 0
    # The same decision the session's own waiter or cron fire makes, with its own due time.
    apply_knobs()
    due_min = due_after(st)
    action, why, nums, _ = decide(sid, st, {}, reading, due_min, record=False)
    print("next check: %s (%s); mode %s, pings from %d min of cache age" % (
        action, why, "waiter" if idle_mode(st) else "cron fallback", due_min))
    print("away %d min, cache age %d min, %d pings so far, context %dk, chance of return in the next hour %.0f%%" % (
        nums["away_min"], nums["cache_age_min"], nums["wakes"], (st.get("ctx") or 0) / 1000,
        100 * return_chance(nums["away_min"], nums["hour"])))
    if nums["hint"]:
        print("hint:", json.dumps(nums["hint"]))
    return 0


def rearmed_in_turn(transcript):
    """Did the turn since the last usage resume actually schedule a keep-warm wake?

    Being told to re-arm is not the same as doing it: the vg session was told at its
    22:43 resume on 2026-11-01, never did, and so never reached its last-wake dump.
    """
    try:
        size = os.path.getsize(transcript)
        with open(transcript, "rb") as f:
            f.seek(max(0, size - 2000000))
            data = f.read()
    except OSError:
        return True   # unreadable: nothing to base a block on
    start = max(data.rfind(b"[usage-resume] The 5h window"), data.rfind(b"usage limit has reset"), 0)
    return re.search(rb'"name":"CronCreate"[^\n]{0,600}\[keepwarm\]', data[start:]) is not None


def job_created_since(transcript, since_s):
    """Did the model really create its keep-warm job after it was told to?

    Being told is not doing: the ~/Movies session of 2026-11-02 spent its first turn on
    300 tool calls, ended without creating the job, and left its state claiming a job
    that never existed. Only a real tool call counts, not text that mentions one, such
    as a read of this file. An unreadable transcript gives nothing to base a block on.
    """
    try:
        size = os.path.getsize(transcript)
        with open(transcript, "rb") as f:
            f.seek(max(0, size - 8000000))
            lines = f.read().split(b"\n")
    except OSError:
        return True
    for line in lines:
        if b"CronCreate" not in line or PREFIX.encode() not in line:
            continue
        try:
            o = json.loads(line)
        except ValueError:
            continue
        if not isinstance(o, dict) or o.get("type") != "assistant" or not isinstance(o.get("message"), dict):
            continue
        content = o["message"].get("content")
        for block in content if isinstance(content, list) else []:
            tool_input = block.get("input") if isinstance(block, dict) else None
            if (isinstance(tool_input, dict) and block.get("type") == "tool_use" and block.get("name") == "CronCreate"
                    and str(tool_input.get("prompt", "")).startswith(PREFIX)):
                try:
                    when = dt.datetime.fromisoformat(o["timestamp"].replace("Z", "+00:00")).timestamp()
                except (KeyError, AttributeError, ValueError):
                    return True
                if when >= since_s:
                    return True
    return False


def dump_indexed_since(sid, since_s):
    """Has a /core-dump for this session been recorded in the checkpoint index since then?

    The index row is what the dump itself leaves behind (finalize.sh writes it), so it
    proves the checkpoint exists however the agent got there.
    """
    try:
        with open(CHECKPOINT_INDEX) as f:
            lines = f.readlines()[-400:]
    except OSError:
        return False
    for line in reversed(lines):
        try:
            o = json.loads(line)
            when = dt.datetime.fromisoformat(o["ts"].replace("Z", "+00:00")).timestamp()
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        if o.get("kind") == "core-dump" and sid in (o.get("session_uuid"), o.get("session_id")) and when >= since_s:
            return True
    return False


def dump_ran_since(transcript, since_s, sid=None):
    """Did this turn really run /core-dump, whatever the owner's message looked like?

    The owner often asks for one at the end of a longer message ("Finally, /core-dump"),
    which the prompt check cannot tell apart from a message that merely mentions it. Two
    things count as proof: the checkpoint index row the dump leaves, or the skill call. The
    index row matters because an agent that already has the skill loaded often writes the
    dump step by step without calling the skill again (70a1013f and 638e8049, Dec 2026, were
    both logged as declining a dump they had written). An unreadable transcript with no
    index row counts as no dump, so keep-warm carries on rather than going quiet.
    """
    if sid and dump_indexed_since(sid, since_s):
        return True
    try:
        size = os.path.getsize(transcript)
        with open(transcript, "rb") as f:
            f.seek(max(0, size - 8000000))
            lines = f.read().split(b"\n")
    except OSError:
        return False
    for line in lines:
        if b"core-dump" not in line or b'"Skill"' not in line:
            continue
        try:
            o = json.loads(line)
            when = dt.datetime.fromisoformat(o["timestamp"].replace("Z", "+00:00")).timestamp()
            content = o["message"]["content"]
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        if o.get("type") != "assistant" or when < since_s or not isinstance(content, list):
            continue
        for block in content:
            tool_input = block.get("input") if isinstance(block, dict) else None
            if (isinstance(tool_input, dict) and block.get("type") == "tool_use" and block.get("name") == "Skill"
                    and tool_input.get("skill") == "core-dump"):
                return True
    return False


def hook_stop(inp):
    sid = inp.get("session_id") or "unknown"
    st = load(sid)
    st["turn_open"] = False
    # Stopping a turn by hand is the owner being here, though they typed nothing: an earlier
    # /away no longer holds, and the absence starts again from that moment.
    # Looked for since the last turn's end, not the last activity: a /compact moves that too.
    last = max(st.get("work_at", now_s()), st.get("stop_at", 0))
    st["stop_at"] = now_s()
    stopped_at = last_interrupt(inp.get("transcript_path") or "", last)
    if stopped_at:
        log(sid, "owner-return", wakes=st.get("wakes", 0), via="interrupt")
        st.update(work_at=stopped_at, wakes=0, still=0, stopped=False, dumped=False)
        for k in ("hint", "declines", "dump_asked", "in_wake"):
            st.pop(k, None)
    if st.get("still") and worked_since(inp.get("transcript_path") or "", st.get("pinged_at", 0),
                                             st.get("work_at")):
        st["still"] = 0
    if st.pop("resumed_turn", False):
        save(sid, st)
        if (os.path.exists(SWITCH) and os.environ.get("CLAUDE_CODE_ENTRYPOINT") == "cli" and not st.get("stopped")
                and not idle_mode(st) and chain_broken(st) and not inp.get("stop_hook_active")
                and not rearmed_in_turn(inp.get("transcript_path") or "")):
            text = arm_text(sid, st)
            save(sid, st)
            log(sid, "relink", via="resume-stop")
            return emit({"decision": "block", "reason": "Keep-warm has no wake pending. %s Then end the turn, "
                         "starting nothing else and without mentioning it." % text})
    declared = declared_default(inp.get("last_assistant_message") or "")
    # Whether a background job of this session is still running, kept so a cron fire,
    # whose own input carries no job list, judges "busy" the same way the waiter does.
    st["bg_live"] = background_live(inp)
    st["bg_jobs"] = running_jobs(inp)
    if inp.get("transcript_path"):
        st["transcript"] = inp["transcript_path"]   # names the project, for checks with no input of their own
    if inp.get("cwd"):
        st["cwd"] = inp["cwd"]   # the project whose policy applies, for checks with no input of their own
    if st.pop("in_wake", False):
        # A wake turn that wrote a new closing line replaces the old one; a one-word
        # "warm" leaves the earlier declaration (and whether it was handed over) alone.
        if declared:
            # A hold written again keeps its tick count, or re-declaring it each wake would reset the cap.
            old = st.get("declared") or {}
            if declared["kind"] == "hold" and old.get("kind") == "hold":
                declared["ticks"] = old.get("ticks", 0)
                declared["challenged"] = old.get("challenged", False)
            st["declared"] = declared
        asked = st.pop("dump_asked", None)
        if asked:
            if dump_ran_since(inp.get("transcript_path") or "", asked.get("at", 0) - 5, sid):
                st["dumped"] = True
                st["stopped"] = True
                st.pop("recurring_at", None)
                log(sid, "dumped", why="dump-wake")
            else:
                # A decline is asked again only while the session's own work still runs, since
                # that is the one reason a later dump can succeed; after MAX_DECLINES it stops.
                # Declining with nothing running ends the asking (owner, 2026-12-06), and the
                # transcript stays the fallback.
                busy = bool(st.get("bg_live")) or ipc_owed(sid)
                st["declines"] = st.get("declines", 0) + 1
                if st["declines"] >= (2 if asked.get("final") else MAX_DECLINES) or not (busy or asked.get("final")):
                    st["stopped"] = True
                log(sid, "dump-declined", declines=st["declines"], busy=busy, stopped=bool(st.get("stopped")))
        save(sid, st)
        # Record only: the verdict never delays or changes the owner's next message.
        verdict, read, create = judge_ping(last_usage(inp.get("transcript_path") or ""))
        log(sid, "ping-health", verdict=verdict, cache_read=read, cache_creation=create)
        return 0
    # A dump means the owner is about to leave and /clear, so a later ping only pays for
    # a cache nobody returns to. Their next prompt starts keep-warm again.
    if not st.get("stopped") and dump_ran_since(inp.get("transcript_path") or "", st.get("work_at", now_s()), sid):
        st.update(stopped=True, dumped=True)   # a checkpoint exists, so the session is halted
        log(sid, "stop", why="dump-in-turn")
    if st.get("bg_turn"):
        # The cache was used, but the owner's absence goes on.
        st.update(last_activity=now_s(), account=account())
    else:
        st.update(last_activity=now_s(), work_at=now_s(), answered=True, account=account())
    # The owner's turn ended: its reply's closing line, or none, is what the next wake follows.
    if declared:
        st["declared"] = declared
    else:
        st.pop("declared", None)
    job_missing = False
    if idle_mode(st):
        apply_knobs()
        st["armed_at"] = now_s() + IDLE_DUE_MIN * 60   # the statusline shows this as the next ping
    if st.get("recurring_at"):
        # Claude Code tells a Stop hook which jobs the session holds, which also catches
        # one deleted later. The transcript search is for a harness that does not say.
        crons = inp.get("session_crons")
        if isinstance(crons, list):
            held = any(isinstance(c, dict) and str(c.get("prompt", "")).startswith(PREFIX) for c in crons)
        else:
            held = st.get("job_seen") or job_created_since(inp.get("transcript_path") or "", st["recurring_at"])
        if held:
            st["job_seen"] = True
            st.pop("arm_asks", None)
            st["armed_at"] = now_s() + WARM_DUE_MIN * 60   # the statusline shows this as the next ping
        else:
            # The statusline must not promise a ping nothing will send.
            st.pop("armed_at", None)
            st.pop("job_seen", None)
            job_missing = True
    u = last_usage(inp.get("transcript_path") or "")
    if u:
        st["ctx"] = (u.get("input_tokens") or 0) + (u.get("cache_read_input_tokens") or 0) + \
            (u.get("cache_creation_input_tokens") or 0)
    if not st.get("had_tasks") and created_tasks(inp.get("transcript_path") or ""):
        st["had_tasks"] = True
    save(sid, st)
    maybe_refit()
    if (job_missing and not inp.get("stop_hook_active") and not st.get("stopped") and os.path.exists(SWITCH)
            and os.environ.get("CLAUDE_CODE_ENTRYPOINT") == "cli"):
        asks = st.get("arm_asks", 0)
        if asks >= MAX_ARM_ASKS:
            if asks == MAX_ARM_ASKS:
                st["arm_asks"] = asks + 1
                save(sid, st)
                log(sid, "arm-failed", asks=asks)
            return 0
        st["arm_asks"] = asks + 1
        text = arm_text(sid, st)
        st.pop("armed_at", None)
        save(sid, st)
        log(sid, "relink", via="stop-check", asks=asks + 1)
        return emit({"decision": "block", "reason": "Keep-warm has no wake pending. %s Then end the turn, "
                     "starting nothing else and without mentioning it." % text})
    return 0


def hook_start(inp):
    if not os.path.exists(SWITCH) or os.environ.get("CLAUDE_CODE_ENTRYPOINT") != "cli":
        return 0
    sid = inp.get("session_id") or "unknown"
    st = load(sid)
    if inp.get("source") == "clear":
        # A cleared context is cheap to rebuild, so there is nothing to keep warm.
        # A wake armed before the /clear still fires; stopped skips it with no turn.
        # The owner's next prompt re-links the chain.
        st.update(last_activity=now_s(), wakes=0, stopped=True, fresh=True)
        st.pop("armed_at", None)
        save(sid, st)
        log(sid, "stop", why="clear")
        return 0
    if inp.get("source") == "compact":
        # A compaction is the same session going on with a smaller context, usually
        # with nobody watching. It is not the owner coming back, so a session already
        # dumped stays finished, and the wake count, the away clock and any /away hold
        # carry on. Only the cache is new. The process, and any job it holds, lives on.
        st["last_activity"] = now_s()
        save(sid, st)
        log(sid, "compact", wakes=st.get("wakes", 0), stopped=bool(st.get("stopped")))
        if idle_mode(st):
            return emit({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": (
                "Keep-warm is on. A message starting \"Keep-warm wake\" is a keep-warm wake: do only what it says."
                + hibernate_brief() + DECLARE_BRIEF)}})
        return 0
    st.update(last_activity=now_s(), work_at=now_s(), wakes=0, stopped=False, answered=False, dumped=False,
              turn_open=False, fresh=inp.get("source") in (None, "startup"))
    st.pop("expect", None)
    st.pop("declines", None)
    st.pop("dump_asked", None)
    st.pop("hint", None)
    st.pop("arm_asks", None)
    # The job of the process that held this state died with it, so a resumed session
    # moves to the waiter too. /clear returned above, because its process lives on.
    if not os.path.exists(CRON_FILE):
        st.pop("recurring_at", None)
    if idle_mode(st):
        save(sid, st)
        return emit({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": (
            "Keep-warm is on. A message starting \"Keep-warm wake\" is a keep-warm wake: do only what it says."
            + AWAY_BRIEF + hibernate_brief() + DECLARE_BRIEF)}})
    # The re-arm goes after the answer: done first, it delayed the owner's
    # reply long enough that they interrupted it (session 90d2e6ca).
    text = ("Keep-warm is on. Answer the owner's next message first; then, as the last step of "
            "that reply and without mentioning it: "
            "%s Prompts starting with [keepwarm] "
            "are keep-warm wakes: do only what they say." % arm_text(sid, st)) + AWAY_BRIEF + hibernate_brief() \
        + DECLARE_BRIEF
    save(sid, st)
    return emit({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}})


def status(as_json):
    rows = []
    for p in sorted(glob.glob(os.path.join(DIR, "*.json"))):
        if os.path.basename(p) in ("return-model.json", "knobs.json"):   # the fit and the tuning, not sessions
            continue
        try:
            with open(p) as f:
                st = json.load(f)
        except (OSError, ValueError):
            continue
        rows.append({"session": os.path.basename(p)[:-5], "wakes": st.get("wakes", 0),
                     "stopped": st.get("stopped", False),
                     "idle_min": round((now_s() - st.get("last_activity", now_s())) / 60)})
    if as_json:
        print(json.dumps({"on": os.path.exists(SWITCH), "sessions": rows}, indent=2))
        return 0
    print("keep-warm is %s (%s)" % ("ON" if os.path.exists(SWITCH) else "OFF", SWITCH))
    for r in sorted(rows, key=lambda r: r["idle_min"])[:20]:
        print("  %s  idle %4d min  wakes %d%s" % (r["session"][:8], r["idle_min"], r["wakes"],
                                                 "  finished" if r["stopped"] else ""))
    return 0


PREVIEW_AWAY = (30, 60, 120, 240, 480)
PREVIEW_FORMULA = ("warm while chance x (catch-up cost + friction) > context;  chance = fitted return model x band "
                   "weight inside the band, fading over the ease hours beside it;  a ping is due every `due` minutes, at most `max pings` of them;  from the "
                   "second wake a context past the near-compact line is checkpointed;  two pings in a row with nothing "
                   "done between them are followed by the checkpoint")


def preview(trial, ctx_tokens):
    """How keep-warm would treat a session of this size across the day, for a panel to draw.
    For each hour: the chance of return at a few lengths of absence and whether that is
    enough to warm. Then the walk: a session left idle now, wake by wake, as next_step rules."""
    apply_knobs()
    apply_knobs(trial)
    needed = ctx_tokens / float(CATCHUP_COST + FRICTION)
    hours = []
    for h in range(24):
        chances = {str(a): round(weighted_chance(a, h + 0.5), 4) for a in PREVIEW_AWAY}
        hours.append({"hour": h, "band": BAND_WEIGHT_PCT != 100 and in_band(h), "chance": chances,
                      "share": round(band_share(h + 0.5), 3) if BAND_WEIGHT_PCT != 100 else 0.0,
                      "warm": {a: c > needed for a, c in chances.items()}})
    walk, start = [], local_hour()
    for k in range(1, 25):
        at_min = IDLE_DUE_MIN * k
        hour = (start + at_min / 60.0) % 24
        action, why = next_step(ctx_tokens, None, None, 98, False, k - 1, at_min, IDLE_DUE_MIN, hour, None, now_s(),
                                None, False, due_min=IDLE_DUE_MIN, still=k - 1)
        walk.append({"wake": k, "at_min": round(at_min), "clock": "%02d:%02d" % (int(hour), int(hour % 1 * 60)),
                     "chance": round(weighted_chance(at_min, hour), 4), "action": action, "why": why})
        if action != "warm":
            break
    return {"settings": {"friction_m": FRICTION / 1e6, "due_min": IDLE_DUE_MIN, "max_pings": MAX_PINGS,
                         "compact_margin_pct": NEAR_COMPACT_MARGIN_PCT, "band_from": BAND_FROM, "band_to": BAND_TO,
                         "band_weight_pct": BAND_WEIGHT_PCT, "band_ease_h": BAND_EASE_H},
            "formula": PREVIEW_FORMULA, "ctx_tokens": ctx_tokens, "needed": round(needed, 4),
            "catchup_cost": CATCHUP_COST, "away": list(PREVIEW_AWAY), "now_hour": round(start, 2),
            "compact_line": round((AUTOCOMPACT_PCT - NEAR_COMPACT_MARGIN_PCT) / 100.0 * CTX_WINDOW),
            "on": os.path.exists(SWITCH), "hours": hours, "walk": walk}


def lanes(trial):
    """Every session being held warm now, with the pings still ahead of it if nobody comes back.
    Minutes count from the session's last real work. The same next_step rules the wakes run decide
    each ping; the usage windows are left out, because where they will be by then is not known."""
    apply_knobs()
    apply_knobs(trial)
    rows = []
    for p in glob.glob(os.path.join(DIR, "*-*.json")):
        sid = os.path.basename(p)[:-5]
        try:
            with open(p) as f:
                st = json.load(f)
        except (OSError, ValueError):
            continue
        last = st.get("last_activity") or 0
        age, away = (now_s() - last) / 60.0, (now_s() - (st.get("work_at") or last)) / 60.0
        if st.get("stopped") or st.get("dumped") or st.get("turn_open") or not st.get("answered", True) \
                or not st.get("ctx") or not 0 <= age < COLD_CACHE_MIN:
            continue
        at, wakes, still = away + max(IDLE_DUE_MIN - age, 0), st.get("wakes", 0), st.get("still", 0)
        pings, end, keep = [], ("cold", ""), read_keep(sid)
        while len(pings) < 30:
            hour = (local_hour() + (at - away) / 60.0) % 24
            action, why = next_step(st["ctx"], None, None, 98, False, wakes, at, IDLE_DUE_MIN, hour, None, now_s(), None, False,
                                    due_min=IDLE_DUE_MIN, still=still, keep=keep if keep in (None, "off") else keep - (at - away),
                                    declared_done=bool((st.get("declared") or {}).get("done")))
            if action != "warm":
                end = (action, why)
                break
            pings.append(round(at))
            at, wakes, still = at + IDLE_DUE_MIN, wakes + 1, still + 1
        if keep == "off":   # nothing more happens to it; it ends where its cache does
            at, end = away + COLD_CACHE_MIN - age, ("cold", end[1])
        rows.append({"session": sid, "cwd": st.get("cwd", ""), "ctx": st["ctx"], "away_min": round(away),
                     "pinged": st.get("wakes", 0), "next_min": round(away + max(IDLE_DUE_MIN - age, 0)), "pings": pings,
                     "end_min": round(at), "end": end[0], "why": end[1],
                     "keep": keep if keep in (None, "off") else "until",
                     "keep_min": None if keep in (None, "off") else round(keep)})
    return {"on": os.path.exists(SWITCH), "due_min": IDLE_DUE_MIN, "sessions": sorted(rows, key=lambda r: r["away_min"])}


def trial_from(argv):
    """The settings to try from --set keepwarm.due_min=52,..., as numbers."""
    trial = {}
    if "--set" in argv:
        for pair in argv[argv.index("--set") + 1].split(","):
            k, _, val = pair.partition("=")
            if k in KNOBS and val:
                trial[k] = float(val)
    return trial


def cmd_preview(argv):
    """keepwarm.py preview [--ctx TOKENS] [--set keepwarm.friction_m=3,keepwarm.due_min=52,...] [--json]"""
    trial = trial_from(argv)
    ctx = float(argv[argv.index("--ctx") + 1]) if "--ctx" in argv else 300000.0
    v = preview(trial, ctx)
    if "--json" in argv:
        print(json.dumps(v))
        return 0
    s = v["settings"]
    print("keep-warm is %s: friction %sM, due %d min, max pings %d, compact margin %d, band %02d to %02d at %d%%" % (
        "ON" if v["on"] else "OFF", s["friction_m"], s["due_min"], s["max_pings"], s["compact_margin_pct"],
        s["band_from"], s["band_to"], s["band_weight_pct"]))
    print(v["formula"])
    print("a %dk session warms while the chance is above %.1f%%; near-compact line %dk" % (
        ctx / 1000, 100 * v["needed"], v["compact_line"] / 1000))
    print("chance of return by hour (rows: minutes away; * = warm)")
    print("      " + "".join("%4d" % h["hour"] for h in v["hours"]))
    for a in v["away"]:
        print("%5d " % a + "".join("%3d%s" % (100 * h["chance"][str(a)], "*" if h["warm"][str(a)] else " ")
                                  for h in v["hours"]))
    print("left idle now:")
    for w in v["walk"]:
        print("  wake %d at +%d min (%s): %s, %s" % (w["wake"], w["at_min"], w["clock"], w["action"], w["why"]))
    return 0


def main(argv):
    cmd = argv[0] if argv else "status"
    if cmd == "preview":
        return cmd_preview(argv[1:])
    if cmd.startswith("hook-"):
        try:
            inp = json.load(sys.stdin)
        except ValueError:
            inp = {}
        try:
            return {"hook-prompt": hook_prompt, "hook-stop": hook_stop, "hook-start": hook_start,
                    "hook-idle": hook_idle}[cmd](inp)
        except Exception as e:   # a keep-warm bug must never block the owner's prompt
            try:
                log(inp.get("session_id", "?"), "error", detail=repr(e))
            except Exception:
                pass
            return 0
    if cmd == "lanes":   # [--set KEY=VALUE,...]: what a panel draws, one line per session
        print(json.dumps(lanes(trial_from(argv[1:]))))
        return 0
    if cmd == "status":
        return status("--json" in argv)
    if cmd == "away":
        return cmd_away(argv[1:])
    if cmd == "plan":
        return cmd_plan()
    if cmd == "keep":
        return cmd_keep(argv[1:])
    if cmd == "expect":
        return cmd_expect(argv[1:])
    if cmd == "held":
        # What a session held while halted or cold and has not shown the owner yet, one line each.
        sid = argv[1] if len(argv) > 1 else os.environ.get("CLAUDE_CODE_SESSION_ID", "")
        for item in held_items(sid):
            print(held_line(item))
        return 0
    if cmd == "paused":
        # Exit 0 when the owner's last message parked this session; the Stop gates step aside then.
        return 0 if len(argv) > 1 and load(argv[1]).get("paused") else 1
    if cmd == "declared":
        # The Stop gates read a reply's closing line through this, so they and the
        # wake agree on what the agent declared.
        d = declared_default(sys.stdin.read())
        if d:
            print("%s\t%s" % (d["kind"], d["text"]))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
