#!/usr/bin/env python3
"""Tells the owner when one session's sub-agent spend passes a dollar line.

Agents add seats one at a time, and each stays under the "over 20 USD, ask" rule, so
the rule never fires. This hook does the counting: it keeps a running estimate of the
session's seat spend. Policy `seats.spend_gate` picks what happens at the line. At
`nudge` (the default) the dispatch goes through and the agent is told to state the
total to the owner, then the line moves up by one more line. At `block` the dispatch is
held until the owner types "approve spend <nonce>". At `off` it only counts. A failed
policy read means nudge, so a gate never leaves a session waiting on an absent owner.

Events, all handled here: PreToolUse on Agent, PreToolUse on Bash (codex-gcc or
`review-lane.py review`), and UserPromptSubmit (the owner's typed approval). A block is
{"decision":"block","reason":...} like guard-git-push.sh. Any error lets the call through.

Total = an estimate per dispatch (UNIT_USD, by model and effort), replaced by real token
cost once the seat's transcript is found and has gone quiet. Transcripts are read like
telemetry.py reads them: a reply spans several lines, so it is counted once. A dispatch
pairs with the transcript that carries its description and started after it. Approval is
single-use, bound to the one dispatch that was held, and raises the line by one more line,
so a long run is asked about once per line's worth of spend, not per seat.
UNIT_USD holds estimates to correct from `seat weekly`; real seats are priced from usage/prices.py.
"""
import datetime as dt
import fcntl
import glob
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "usage"))
import prices  # noqa: E402
STATE_DIR = os.environ.get("SEAT_SPEND_DIR", os.path.expanduser("~/.claude/state/seat-spend"))
PROJECTS = os.environ.get("SEAT_SPEND_PROJECTS", os.path.expanduser("~/.claude/projects"))
POL_SH = os.environ.get("POL_SH", os.path.expanduser("~/.claude/scripts/pol/pol.sh"))
WARN_LOG = os.path.join(HERE, "warn-log.sh")
POLICY_KEY = "seats.spend_ask_usd"
MODE_KEY = "seats.spend_gate"
DEFAULT_LIMIT_USD = 20.0
QUIET_SECONDS = 90   # a seat transcript untouched this long counts as landed
PENDING_TTL = 4 * 3600   # a held seat's approval line stays valid this long if the owner is away
START_SLACK = 2      # seconds a transcript may predate its dispatch's recorded time and still be its seat
# codex-gcc verbs that only read (see the case list in codex-gcc): everything else
# (exec, a bare TUI, passthrough) starts a Codex run and is charged.
CODEX_READ_ONLY = ("status", "gate", "map")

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
    os.makedirs(STATE_DIR, exist_ok=True)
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
    """(start_epoch, real_usd, last_write_epoch, family, description) for one seat
    transcript, or None. The description is the Agent call's, kept in the meta file."""
    meta = {}
    try:
        with open(path[:-6] + ".meta.json") as f:
            meta = json.load(f)
    except (OSError, ValueError):
        pass
    fam = family(meta.get("model"))
    model = ""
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
                said_by = (o.get("message") or {}).get("model")
                # An error Claude Code writes itself carries a stand-in name that has no price.
                model = said_by if said_by and said_by != "<synthetic>" else model
                for i, v in enumerate(fresh_usage(o, seen)):
                    tot[i] += v
        mtime = os.path.getmtime(path)
    except OSError:
        return None
    i, out, cr, cc = tot
    # A model with no price yet, or one priced by prompt size, is taken at its family's dearest current rate.
    pin, pout, pread = prices.rates(model) or prices.rates(fam, prompt=10**9)
    usd = (i * pin + out * pout + cr * pread + cc * pin * 1.25) / 1e6
    return (start if start is not None else mtime), usd, mtime, fam, str(meta.get("description") or meta.get("name") or "")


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
    used = set()

    def claim(d, ident_ok):
        """The earliest unclaimed transcript after this dispatch that ident_ok accepts."""
        hit = next((i for i, t in enumerate(transcripts)
                    if i not in used and t[0] >= d["ts"] - START_SLACK and ident_ok(t)), None)
        if hit is not None:
            used.add(hit)
        return hit

    def cost(d, hit):
        _, real, mtime, _, _ = transcripts[hit]
        return real if now - mtime > QUIET_SECONDS else max(real, d["est"])

    # First by identity: a dispatch owns the transcript carrying its description.
    open_ = []
    for d in agents:
        ident = d.get("desc") or ""
        hit = claim(d, lambda t, ident=ident: bool(ident) and t[4] == ident)
        if hit is None:
            open_.append(d)
        else:
            total += cost(d, hit)
    # Then the ones that cannot be told apart by name: a dispatch recorded without a description,
    # or a transcript whose meta has none. They pair in start order, so an actual cost replaces
    # the reservation instead of being added on top of it.
    for d in open_:
        ident = d.get("desc") or ""
        hit = claim(d, lambda t, ident=ident: not ident or not t[4])
        total += d["est"] if hit is None else cost(d, hit)
    total += sum(t[1] for i, t in enumerate(transcripts) if i not in used)   # seats this hook never saw dispatched
    return total


# Policy, and telling whether a call is a seat dispatch.

def spend_limit(cwd=""):
    """The owner's ask line in USD, read for the project the hook fired in so a project
    override applies (the same --cwd every other policy-reading hook passes)."""
    cmd = ["bash", POL_SH, "get", POLICY_KEY, "--cwd", cwd or os.getcwd()]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
        if r.returncode == 0:
            v = float(r.stdout.strip().split()[0])
            if v > 0:
                return v
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        pass
    return DEFAULT_LIMIT_USD


def spend_mode(cwd=""):
    """What crossing the line does: nudge (the dispatch runs and the agent is told the total),
    block (it waits for the owner's typed approval) or off. Nudge by default, because a block
    stalls every queued seat while the owner is away (owner, 2026-12-18)."""
    cmd = ["bash", POL_SH, "get", MODE_KEY, "--cwd", cwd or os.getcwd()]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
        if r.returncode == 0:
            v = r.stdout.strip().split()[0].lower()
            if v in ("off", "nudge", "block"):
                return v
    except (OSError, IndexError, subprocess.SubprocessError):
        pass
    return "nudge"


def note(msg):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": msg}}))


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
            if len(argv) > 1 and argv[1] in CODEX_READ_ONLY:
                continue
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


def fingerprint(inp):
    """Short hash naming one dispatch (project, kind, description, model, effort and prompt),
    so an approval can be tied to the seat the owner was told about and to no other."""
    ti = inp.get("tool_input") if isinstance(inp.get("tool_input"), dict) else {}
    kind, fam, eff = describe(inp)
    body = str(ti.get("prompt") or ti.get("command") or "")
    ident = ti.get("description") or ti.get("name") or body[:200]
    raw = "\x1f".join([inp.get("cwd") or "", kind, fam, eff, str(ident), str(ti.get("model") or ""),
                       hashlib.sha256(body.encode("utf-8", "replace")).hexdigest()])
    return hashlib.sha256(raw.encode("utf-8", "replace")).hexdigest()[:16]


def live_pendings(state, now):
    """The approval lines still waiting on the owner: {nonce: {fp, would, ts}}. Each held
    seat keeps its own until it runs or PENDING_TTL passes."""
    return {n: p for n, p in (state.get("pendings") or {}).items()
            if isinstance(p, dict) and now - (p.get("ts") or 0) < PENDING_TTL}


def read_grants(sentinel):
    g = load(sentinel).get("grants")
    return [x for x in g if isinstance(x, dict)] if isinstance(g, list) else []


def write_grants(sentinel, grants):
    if not grants:
        try:
            os.remove(sentinel)
        except OSError:
            pass
        return
    save(sentinel, {"grants": grants})


def gate_dispatch(inp):
    kind_model_effort = describe(inp)
    if not kind_model_effort:
        return
    kind, fam, eff = kind_model_effort
    sid = inp.get("session_id") or ""
    est = UNIT_USD[fam][eff]
    fp = fingerprint(inp)
    ti = inp.get("tool_input") if isinstance(inp.get("tool_input"), dict) else {}
    ident = str(ti.get("description") or ti.get("name") or "") if kind == "agent" else ""
    cwd = inp.get("cwd") or os.getcwd()
    state_p, sentinel = paths(sid)
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(state_p + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)   # parallel dispatches count one after another
        state = load(state_p)
        now = time.time()
        limit = spend_limit(cwd)
        # What was last noted or approved, per project: an approval raises only its own project's line. The next
        # ask comes one line later, by the line as it is now, so a changed line counts at once.
        reached = state.setdefault("reached", {})
        ceiling = float(reached.get(cwd) or 0) + limit
        pendings = live_pendings(state, now)
        state["pendings"] = pendings
        running = running_total(state, sid, now)
        would = running + est
        approved = False
        mode = spend_mode(cwd) if would > ceiling else "nudge"
        if would > ceiling and mode == "off":
            pass
        elif would > ceiling and mode == "nudge":
            reached[cwd] = would
            state.setdefault("dispatches", []).append({"ts": now, "kind": kind, "model": fam, "effort": eff,
                                                       "est": est, "desc": ident})
            save(state_p, state)
            log("nudge", sid, "running %.2f + %.2f > %.2f" % (running, est, ceiling))
            note("[seat-spend] This %s %s/%s seat runs, and takes the session's seat spend to about $%.2f "
                 "(past the $%.2f line). Say that total to the owner in your next reply, with one line on "
                 "what the spend bought. If cheaper would do, drop a seat or a model tier for the next one."
                 % (kind, fam, eff, would, ceiling))
            return
        elif would > ceiling:
            grants = read_grants(sentinel)
            grant = next((g for g in grants if g.get("fp") == fp), None)
            if grant:
                write_grants(sentinel, [g for g in grants if g is not grant])
                pendings.pop(grant.get("nonce"), None)
                reached[cwd] = would
                approved = True
            else:
                nonce = next((n for n, p in pendings.items() if p.get("fp") == fp), None)
                if not nonce:
                    nonce = os.urandom(4).hex()
                    pendings[nonce] = {"fp": fp, "would": round(would, 2), "ts": now}
                save(state_p, state)
                log("block", sid, "running %.2f + %.2f > %.2f" % (running, est, ceiling))
                block("SEAT SPEND GATE: this %s %s/%s seat takes the session's seat spend to about $%.2f "
                      "(running $%.2f + this ~$%.2f, ask line $%.2f). Tell the owner that total and print this "
                      "line once, bare: approve spend %s ; then keep working on other things. Their typed line is "
                      "the only approval, and it covers only this seat: a speed ask (blitz, faster) or your own "
                      "price line is not one, and do not create the sentinel yourself. If they would rather go "
                      "cheaper, drop a seat or a model tier and dispatch again."
                      % (kind, fam, eff, would, running, est, ceiling, nonce))
                return
        state.setdefault("dispatches", []).append({"ts": now, "kind": kind, "model": fam, "effort": eff, "est": est,
                                                   "desc": ident})
        save(state_p, state)
        if approved:
            log("allow-approved", sid, "total %.2f" % would)


DECLINE_RE = re.compile(r"\b(no|nope|not|don'?t|dont|do not|decline[ds]?|reject(?:ed)?|den(?:y|ied)|cancel|never|"
                        r"won'?t|stop)\b", re.I)


def owner_lines(text):
    """The lines of the owner's message that count as theirs: not inside a fenced block and
    not a quoted line (starting with >), where an approval phrase is only being shown."""
    out, fenced = [], False
    for line in text.splitlines():
        st = line.strip()
        if st.startswith(("```", "~~~")):
            fenced = not fenced
            continue
        if fenced or st.startswith(">"):
            continue
        out.append(st)
    return out


def approve_prompt(inp):
    """The owner's typed "approve spend <nonce>" writes a single-use grant, tied to the
    dispatch that was held. Only the phrase alone on a line counts, never one that sits in a
    quote or code fence or in a message that also says no."""
    prompt = inp.get("prompt") or inp.get("user_prompt") or ""
    if not isinstance(prompt, str):
        return
    if prompt.lstrip().startswith(("<system-reminder>", "<command-name>", "<local-command", "Caveat:",
                                   "Base directory for this skill:", "Stop hook feedback:",
                                   "<task-notification>", "Another Claude session sent")):
        return
    sid = inp.get("session_id") or ""
    state_p, sentinel = paths(sid)
    pendings = live_pendings(load(state_p), time.time())
    if not pendings:
        return
    lines = [l.lower() for l in owner_lines(prompt)]
    typed = [n for n in pendings if "approve spend %s" % n in lines]
    asks = [l for l in lines if l.startswith("approve spend")]
    declined = any(DECLINE_RE.search(l) for l in lines if not l.startswith("approve spend"))
    if typed and declined:
        msg = ("[seat-spend-gate] the owner's message names an approval but also says no, so no approval was "
               "written. Ask them to send the line alone if they mean yes.")
    elif typed:
        grants = read_grants(sentinel)
        for n in typed:
            if not any(g.get("nonce") == n for g in grants):
                grants.append({"nonce": n, "fp": pendings[n].get("fp")})
        write_grants(sentinel, grants)
        log("prompt-approved", sid)
        msg = ("[seat-spend-gate] the owner typed \"approve spend %s\"; the single-use approval is written. "
               "Dispatch the held seat again now." % ", ".join(typed))
    elif asks:
        msg = ("[seat-spend-gate] the owner typed an approval whose nonce is not a pending one (%s). "
               "Show the line again, bare: approve spend <nonce>" % ", ".join(pendings))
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
