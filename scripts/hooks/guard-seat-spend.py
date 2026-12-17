#!/usr/bin/env python3
"""Asks the owner before one session's sub-agent spend passes a dollar line.

Agents add seats one at a time, and each stays under the "over 20 USD, ask" rule, so
the rule never fires. This hook does the counting: it keeps a running estimate of the
session's seat spend and holds the dispatch that would pass the line until the owner
types "approve spend <nonce>". A speed ask or the agent's own price line never counts.

Events, all handled here: PreToolUse on Agent, PreToolUse on Bash (codex-gcc or
`review-lane.py review`), and UserPromptSubmit (the owner's typed approval). The block is
{"decision":"block","reason":...} like guard-git-push.sh. Any error lets the call through.

Total = an estimate per dispatch (UNIT_USD, by model and effort), replaced by real token
cost once the seat's transcript is found and has gone quiet. Transcripts are read like
telemetry.py reads them: a reply spans several lines, so it is counted once. Dispatches
pair with transcripts by start order. Approval is single-use and raises the line by one
more line, so a long run is asked about once per line's worth of spend, not per seat.
UNIT_USD and PRICE_PER_MTOK are estimates to correct from `seat weekly`.
"""
import datetime as dt
import fcntl
import glob
import importlib.util
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
STATE_DIR = os.environ.get("SEAT_SPEND_DIR", os.path.expanduser("~/.claude"))
PROJECTS = os.environ.get("SEAT_SPEND_PROJECTS", os.path.expanduser("~/.claude/projects"))
POL_SH = os.environ.get("POL_SH", os.path.expanduser("~/.claude/scripts/pol/pol.sh"))
WARN_LOG = os.path.join(HERE, "warn-log.sh")
POLICY_KEY = "seats.spend_ask_usd"
DEFAULT_LIMIT_USD = 20.0
QUIET_SECONDS = 90   # a seat transcript untouched this long counts as landed

# Estimated USD for one seat, by model family and reasoning effort. Tuned so the
# six-seat run that slipped past the rule (2 opus, 3 sonnet, 1 codex) lands near its
# printed 23 USD. A guess to be corrected from `seat weekly` numbers, not a price list.
UNIT_USD = {
    "haiku":  {"low": 0.3, "medium": 0.6, "high": 1.0, "xhigh": 1.5},
    "sonnet": {"low": 1.0, "medium": 2.0, "high": 3.5, "xhigh": 6.0},
    "opus":   {"low": 3.0, "medium": 6.0, "high": 10.0, "xhigh": 16.0},
    "fable":  {"low": 5.0, "medium": 9.0, "high": 15.0, "xhigh": 25.0},
    "codex":  {"low": 2.0, "medium": 4.0, "high": 6.0, "xhigh": 10.0},
}
# USD per million input and output tokens, used only for seats whose transcript is found.
PRICE_PER_MTOK = {"haiku": (1.0, 5.0), "sonnet": (3.0, 15.0), "opus": (5.0, 25.0), "fable": (15.0, 75.0)}
EFFORTS = ("low", "medium", "high", "xhigh")


def family(model):
    """haiku, sonnet, opus or fable from a model name; opus when unknown (an unpinned
    seat inherits the main model, so assume the dear end)."""
    m = (model or "").lower()
    for fam in ("haiku", "sonnet", "fable", "opus"):
        if fam in m:
            return fam
    return "opus"


def effort_of(text):
    m = re.search(r"effort\W{1,4}(low|medium|high|xhigh|max)\b", text or "", re.I)
    if not m:
        return "medium"
    e = m.group(1).lower()
    return "xhigh" if e == "max" else e


def safe_sid(sid):
    s = re.sub(r"[^A-Za-z0-9._-]", "_", sid or "")
    return s or "nosession"


def paths(sid):
    s = safe_sid(sid)
    return (os.path.join(STATE_DIR, ".seat-spend-%s.json" % s),
            os.path.join(STATE_DIR, ".seat-spend-approved-%s" % s))



# Reading what seats really cost.

def fresh_usage(o, seen):
    """What this transcript line adds to its reply's usage (same rule as telemetry.py)."""
    msg = o.get("message") or {}
    u = msg.get("usage") or {}
    cur = (u.get("input_tokens") or 0, u.get("output_tokens") or 0,
           u.get("cache_read_input_tokens") or 0, u.get("cache_creation_input_tokens") or 0)
    mid = msg.get("id")
    if not mid:
        return cur
    before = seen.get(mid)
    seen[mid] = cur if before is None else tuple(max(a, b) for a, b in zip(cur, before))
    if before is None:
        return cur
    return tuple(max(a - b, 0) for a, b in zip(cur, before))


def read_transcript(path):
    """(start_epoch, real_usd, last_write_epoch, family) for one seat transcript, or None."""
    meta = {}
    try:
        with open(path[:-6] + ".meta.json") as f:
            meta = json.load(f)
    except (OSError, ValueError):
        pass
    fam = family(meta.get("model"))
    pin, pout = PRICE_PER_MTOK[fam]
    seen, tot, start = {}, [0, 0, 0, 0], None
    try:
        with open(path, errors="replace") as f:
            for line in f:
                try:
                    o = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(o, dict):
                    continue
                if start is None and o.get("timestamp"):
                    try:
                        start = dt.datetime.fromisoformat(str(o["timestamp"]).replace("Z", "+00:00")).timestamp()
                    except ValueError:
                        pass
                if o.get("type") != "assistant":
                    continue
                for i, v in enumerate(fresh_usage(o, seen)):
                    tot[i] += v
        mtime = os.path.getmtime(path)
    except OSError:
        return None
    i, out, cr, cc = tot
    usd = (i * pin + out * pout + cr * pin * 0.1 + cc * pin * 1.25) / 1e6
    return (start if start is not None else mtime), usd, mtime, fam


def session_transcripts(sid):
    rows = []
    if not sid:
        return rows
    for p in glob.glob(os.path.join(PROJECTS, "*", safe_sid(sid), "subagents", "agent-*.jsonl")):
        r = read_transcript(p)
        if r:
            rows.append(r)
    return sorted(rows)


def running_total(state, sid, now):
    """Estimated USD this session's seats have cost so far."""
    transcripts = session_transcripts(sid)
    agents = sorted((d for d in state.get("dispatches", []) if d.get("kind") == "agent"), key=lambda d: d["ts"])
    codex = [d for d in state.get("dispatches", []) if d.get("kind") != "agent"]
    total = sum(d["est"] for d in codex)
    for n, d in enumerate(agents):
        if n >= len(transcripts):
            total += d["est"]
            continue
        _, real, mtime, _ = transcripts[n]
        total += real if now - mtime > QUIET_SECONDS else max(real, d["est"])
    total += sum(t[1] for t in transcripts[len(agents):])   # seats this hook never saw dispatched
    return total



# Policy, and telling whether a call is a seat dispatch.

def spend_limit():
    try:
        r = subprocess.run(["bash", POL_SH, "get", POLICY_KEY], capture_output=True, text=True, timeout=5)
        if r.returncode == 0:
            v = float(r.stdout.strip().split()[0])
            if v > 0:
                return v
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        pass
    return DEFAULT_LIMIT_USD


def _scan_commands(cmd):
    spec = importlib.util.spec_from_file_location("shell_scan", os.path.join(HERE, "shell-scan.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.scan_commands(cmd)


def codex_dispatch(cmd):
    """True when the Bash command would run codex-gcc or `review-lane.py review`.
    A command that only mentions them (echo, rg, a commit message) does not count."""
    try:
        argvs = _scan_commands(cmd)
    except Exception:
        argvs = [re.split(r"\s+", s.strip()) for s in re.split(r"[;&|\n]+", cmd)]
    for argv in argvs:
        if not argv:
            continue
        names = [os.path.basename(a) for a in argv[:3]]
        if names[0] == "codex-gcc":
            return True
        if "review-lane.py" in names and "review" in argv[1:]:
            return True
    return False


def describe(inp):
    """(kind, model family, effort) for a dispatch call, or None if it is not one."""
    ti = inp.get("tool_input") or {}
    if not isinstance(ti, dict):
        return None
    tool = inp.get("tool_name")
    if tool == "Agent":
        prompt = ti.get("prompt") or ""
        header = re.search(r"\[seat s-[^\]]*\][^\n]*", prompt)
        head = header.group(0) if header else ""
        hm = re.search(r"model=(\S+)", head)
        model = ti.get("model") or (hm.group(1) if hm else "")
        eff = effort_of("effort=%s" % ti["effort"] if ti.get("effort") else head)
        return "agent", family(model), eff
    if tool == "Bash":
        cmd = ti.get("command") or ""
        if cmd and codex_dispatch(cmd):
            m = re.search(r"model_reasoning_effort\W{0,3}(low|medium|high|xhigh)", cmd) or \
                re.search(r"--effort[ =](low|medium|high|xhigh)", cmd)
            return "codex", "codex", m.group(1) if m else "high"
    return None



# Session state, the owner's approval, and the block itself.

def load(path):
    try:
        with open(path) as f:
            s = json.load(f)
        if isinstance(s, dict):
            return s
    except (OSError, ValueError):
        pass
    return {}


def save(path, state):
    tmp = path + ".tmp%d" % os.getpid()
    with open(tmp, "w") as f:
        json.dump(state, f)
    os.replace(tmp, path)


def log(action, sid, detail=""):
    try:
        subprocess.run(["bash", WARN_LOG, "--hook", "seat-spend-gate", "--action", action, "--heeded", "unknown",
                        "--detail", detail], capture_output=True, timeout=5,
                       env={**os.environ, "CLAUDE_CODE_SESSION_ID": sid or ""})
    except (OSError, subprocess.SubprocessError):
        pass


def block(reason):
    print(json.dumps({"decision": "block", "reason": reason}))


def gate_dispatch(inp):
    kind_model_effort = describe(inp)
    if not kind_model_effort:
        return
    kind, fam, eff = kind_model_effort
    sid = inp.get("session_id") or ""
    est = UNIT_USD[fam][eff]
    state_p, sentinel = paths(sid)
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(state_p + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)   # parallel dispatches count one after another
        state = load(state_p)
        now = time.time()
        limit = spend_limit()
        ceiling = float(state.get("ceiling") or limit)
        running = running_total(state, sid, now)
        would = running + est
        approved = False
        if would > ceiling:
            if os.path.exists(sentinel):
                os.remove(sentinel)
                state["ceiling"] = would + limit
                state.pop("nonce", None)
                approved = True
            else:
                nonce = state.get("nonce")
                if not nonce:
                    nonce = os.urandom(4).hex()
                    state["nonce"] = nonce
                    state["pending"] = {"would": round(would, 2)}
                    save(state_p, state)
                log("block", sid, "running %.2f + %.2f > %.2f" % (running, est, ceiling))
                block("SEAT SPEND GATE: this %s %s/%s seat takes the session's seat spend to about $%.2f "
                      "(running $%.2f + this ~$%.2f, ask line $%.2f). Tell the owner that total and print this "
                      "line once, bare: approve spend %s ; then keep working on other things. Their typed line is "
                      "the only approval: a speed ask (blitz, faster) or your own price line is not, and do not "
                      "create the sentinel yourself. If they would rather go cheaper, drop a seat or a model tier "
                      "and dispatch again." % (kind, fam, eff, would, running, est, ceiling, nonce))
                return
        state.setdefault("dispatches", []).append({"ts": now, "kind": kind, "model": fam, "effort": eff, "est": est})
        save(state_p, state)
        if approved:
            log("allow-approved", sid, "total %.2f" % would)


def approve_prompt(inp):
    """The owner's typed "approve spend <nonce>" writes the single-use sentinel."""
    prompt = inp.get("prompt") or inp.get("user_prompt") or ""
    if not isinstance(prompt, str):
        return
    if prompt.lstrip().startswith(("<system-reminder>", "<command-name>", "<local-command", "Caveat:",
                                   "Base directory for this skill:", "Stop hook feedback:",
                                   "<task-notification>", "Another Claude session sent")):
        return
    sid = inp.get("session_id") or ""
    state_p, sentinel = paths(sid)
    nonce = load(state_p).get("nonce")
    if not nonce:
        return
    low = prompt.lower()
    if "approve spend %s" % nonce in low:
        open(sentinel, "w").close()
        log("prompt-approved", sid)
        msg = ("[seat-spend-gate] the owner typed \"approve spend %s\"; the single-use approval is written. "
               "Dispatch the held seat again now." % nonce)
    elif "approve spend" in low:
        msg = ("[seat-spend-gate] the owner typed an approval whose nonce is not the pending one (%s). "
               "Show the line again, bare: approve spend %s" % (nonce, nonce))
    else:
        return
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": msg}}))


def main():
    try:
        inp = json.load(sys.stdin)
    except ValueError:
        return 0
    if not isinstance(inp, dict):
        return 0
    if inp.get("hook_event_name") == "UserPromptSubmit" or ("prompt" in inp and "tool_name" not in inp):
        approve_prompt(inp)
    else:
        gate_dispatch(inp)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
