#!/usr/bin/env python3
"""The owner's leans: what they would like more or less of, told to agents before they choose.

A lean is one row the owner writes: what it is about (a model, a family of models, handing over work),
which way (ask, less, usual, more), a sentence in their own words, and when it applies. "ask" is less of it,
and a word with the owner before using it. Agents hear the rows,
weigh them against the work and decide for themselves. Nothing is blocked, counted or scored.

  leans.py list                         the rows, and whether each applies now
  leans.py say                          the exact words agents hear now (nothing when no row applies)
  leans.py json                         everything the Switchboard needs
  leans.py add ABOUT ask|less|usual|more [WORDS] [--while week|5h|codex:80] [--for 4h | --until EPOCH]
  leans.py set ID [--about A] [--way W] [--words TEXT] [--always | --while M:N | --for 4h | --until EPOCH]
  leans.py remove ID                    (the last five versions of the list are kept beside it)
  leans.py hook-start | hook-prompt     what a session hears at its start, and after a change

Only the owner changes the list: add, set and remove refuse to run from an agent's shell.
Guide: ~/.claude/features/leans.md. Tests: leans.test.py
Test overrides: POL_ROOT, LEANS_STATE, POLICY_LIMITS, POLICY_CODEX, POL_NOW.
"""
import contextlib
import fcntl
import hashlib
import json
import os
import re
import shutil
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "."))
import when_on  # noqa: E402

HOME = os.path.expanduser("~")
REAL_ROOT = os.path.join(HOME, ".claude", "policy")
ROOT = os.environ.get("POL_ROOT", REAL_ROOT)
STORE = os.path.join(ROOT, "leans.json")
STATE = os.environ.get("LEANS_STATE", os.path.join(HOME, ".claude", ".leans-heard"))
LIMITS = os.environ.get("POLICY_LIMITS", os.path.join(HOME, ".claude", "widgets", ".limits.json"))
CODEX = os.environ.get("POLICY_CODEX", os.path.join(HOME, ".claude", "adapters", "codex", "state", "limits.json"))
MUTE = os.path.join(HOME, ".claude", ".no-leans")

WAYS = ("ask", "less", "usual", "more")
METERS = {"week": "the weekly meter", "5h": "the 5-hour meter", "codex": "the Codex weekly meter"}
MAX_AGE_S = 1800          # an older meter reading says nothing about now
MAX_ABOUT, MAX_WORDS, MAX_ROWS = 60, 240, 20
KEPT = 5

HEAD = "[leans] The owner's leans, for choosing models and handing over work."
TAIL = ("Weigh these together with what the work needs, and decide yourself. They are there to cut waste, and they are "
        "not a target: do not split a job, pick a weaker model or skip a check to follow one. What the owner says in "
        "the conversation wins.")
ASK = ("Before using one named under Ask first, ask the owner in one line that says what it buys, and carry on with the "
       "rest of the work while you wait. An owner who already named it for this job has been asked.")


class Refused(Exception):
    """A change that cannot be made, with the reason in the owner's words."""


def now():
    return float(os.environ.get("POL_NOW") or time.time())


def clean(text, limit, what, backslash="/"):
    text = re.sub(r"\s+", " ", str(text or "").replace("\\", backslash)).strip()
    if len(text) > limit:
        raise Refused("%s is too long: %d of %d characters" % (what, len(text), limit))
    return text


def read():
    """The rows, skipping any that a hand edit left unreadable."""
    try:
        with open(STORE) as f:
            rows = json.load(f)["leans"]
    except (OSError, ValueError, KeyError, TypeError):
        return []
    return [r for r in rows if isinstance(r, dict) and r.get("id") and r.get("about") and r.get("way") in WAYS] if isinstance(rows, list) else []


def meter(name):
    """A usage meter in percent, or None when there is no fresh reading."""
    path = CODEX if name == "codex" else LIMITS
    try:
        if time.time() - os.path.getmtime(path) > MAX_AGE_S:
            return None
        with open(path) as f:
            d = json.load(f)
        if name == "codex":
            # Codex sends its week as "secondary" beside a 5-hour window, and as "primary" when it is alone.
            r = d["rateLimits"]
            week = next((w for w in (r.get("secondary"), r.get("primary"))
                         if w and (w.get("windowDurationMins") or 10080) >= 10080), None)
            return int(float(week["usedPercent"]))
        if name == "5h" and 0 < float(d.get("resets_at") or 0) <= now():
            return None   # it describes a window that is over
        return int(float(d[name]["pct"]))
    except (OSError, ValueError, KeyError, TypeError):
        return None


def applies(row):
    when = row.get("when") or {}
    if "until" in when:
        return now() < when["until"]
    if "meter" in when:
        pct = meter(when["meter"])
        return pct is not None and pct > when["above"]
    return True


def spoken(row):
    when = row.get("when") or {}
    notes = []
    if row.get("reason"):
        notes.append(row["reason"])
    elif "meter" in when:
        notes.append("while %s is above %d%%" % (METERS.get(when["meter"], when["meter"]), when["above"]))
    if row.get("words"):
        notes.append('"%s"' % row["words"])
    return row["about"] + (" (%s)" % ", ".join(notes) if notes else "")


def unread():
    """Whether a lean hangs on a meter with no fresh reading, so it cannot be said to apply or not."""
    return any("meter" in (r.get("when") or {}) and r["way"] != "usual" and meter(r["when"]["meter"]) is None for r in read())


def evaluated_rows():
    rows = read()
    if not when_on.on():
        return [dict(r, applies=applies(r)) for r in rows]
    import when
    try:
        configured = {r["target"]: r for r in when.document(when.root())["rows"]
                      if r["target"].startswith("appetite.") and r.get("scope", "global") == "global"}
    except (when.Invalid, KeyError, TypeError):
        configured = {}
    if not configured:
        return [dict(r, applies=applies(r)) for r in rows]
    snapshot, trusted = when.read_answers(at=now())
    emitted = set()
    output = []
    for row in rows:
        target = "appetite." + row["id"]
        entry = configured.get(target)
        if entry is None:
            output.append(dict(row, applies=applies(row)))
            continue
        plain = row["way"] if applies(row) else "usual"
        answer = when.select(snapshot, target, "global", plain, None, trusted)
        output.append(dict(row, way=answer["value"], applies=answer["value"] != "usual",
                           reason=answer["reason"] if answer["rule"] else None))
        emitted.add(target)
    for target, row in configured.items():
        if target in emitted:
            continue
        answer = when.select(snapshot, target, "global", "usual", None, trusted)
        output.append({"id": row["id"], "about": row.get("about") or target.removeprefix("appetite."),
                       "words": row.get("words"), "way": answer["value"], "applies": answer["value"] != "usual",
                       "reason": answer["reason"] if answer["rule"] else None})
    return output


def say():
    """What agents hear now, or nothing when every row is as usual or out of its time."""
    if when_on.on():
        live = [r for r in evaluated_rows() if r["way"] != "usual" and r["applies"]]
    else:
        live = [r for r in read() if r["way"] != "usual" and applies(r)]
    parts = ["%s: %s." % (word, "; ".join(spoken(r) for r in live if r["way"] == way))
             for way, word in (("ask", "Ask first"), ("less", "Less"), ("more", "More")) if any(r["way"] == way for r in live)]
    asks = [ASK] if any(r["way"] == "ask" for r in live) else []
    return " ".join([HEAD] + parts + [TAIL] + asks) if parts else ""


# changing the list

def owner_only():
    agent = any(os.environ.get(k) for k in ("CLAUDECODE", "AI_AGENT", "CODEX_SANDBOX", "CODEX_THREAD_ID", "GCC_DISPATCH"))
    if agent and os.path.realpath(ROOT) == os.path.realpath(REAL_ROOT):
        raise Refused("the leans are the owner's to set, in Switchboard or their own terminal")


@contextlib.contextmanager
def editing():
    """The rows, held for a change and then written whole, with the last few versions kept beside them."""
    owner_only()
    os.makedirs(ROOT, exist_ok=True)
    with open(os.path.join(ROOT, ".leans.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if os.path.exists(STORE):
            try:
                with open(STORE) as f:
                    json.load(f)
            except ValueError:
                raise Refused("the list at %s cannot be read, so nothing was changed" % STORE)
        rows = read()
        yield rows
        tmp = STORE + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"leans": rows}, f, indent=1, ensure_ascii=False)
        if os.path.exists(STORE):
            for i in range(KEPT, 1, -1):
                if os.path.exists("%s.bak.%d" % (STORE, i - 1)):
                    os.replace("%s.bak.%d" % (STORE, i - 1), "%s.bak.%d" % (STORE, i))
            shutil.copy2(STORE, STORE + ".bak.1")
        os.replace(tmp, STORE)


def when_from(opts):
    """The time or meter condition the options ask for; an empty one means always, None means leave it."""
    if opts.get("always"):
        return {}
    if opts.get("while"):
        m = re.match(r"^(week|5h|codex):(\d{1,3})$", opts["while"])
        if not m or int(m.group(2)) > 100:
            raise Refused("--while takes week, 5h or codex and a percent, such as week:80")
        return {"meter": m.group(1), "above": int(m.group(2))}
    if opts.get("for"):
        m = re.match(r"^(\d+)([mhd])$", opts["for"])
        if not m or int(m.group(1)) == 0:
            raise Refused("--for takes a time such as 30m, 4h or 2d")
        return {"until": int(now()) + int(m.group(1)) * {"m": 60, "h": 3600, "d": 86400}[m.group(2)]}
    if opts.get("until"):
        if not opts["until"].isdigit() or int(opts["until"]) <= now():
            raise Refused("--until takes a time in the future, in epoch seconds")
        return {"until": int(opts["until"])}
    return None


def way_of(word):
    if word not in WAYS:
        raise Refused("which way is ask, less, usual or more, not %r" % word)
    return word


def parse(argv, flags):
    """Plain words and --name VALUE options. An option this command does not know is refused."""
    words, opts, i = [], {}, 0
    while i < len(argv):
        a = argv[i]
        if a == "--always" and "always" in flags:
            opts["always"] = True
        elif a.startswith("--"):
            if a[2:] not in flags or i + 1 >= len(argv):
                raise Refused("unknown or unfinished option: %s" % a)
            opts[a[2:]] = argv[i + 1]
            i += 1
        else:
            words.append(a)
        i += 1
    if len([k for k in ("always", "while", "for", "until") if k in opts]) > 1:
        raise Refused("pick one of always, while, for and until")
    return words, opts


def add(argv):
    words, opts = parse(argv, ("while", "for", "until"))
    if len(words) not in (2, 3):
        raise Refused("usage: leans.py add ABOUT ask|less|usual|more [WORDS]")
    about = clean(words[0], MAX_ABOUT, "What it is about")
    if not about:
        raise Refused("say what the lean is about")
    row = {"about": about, "way": way_of(words[1]), "words": clean(words[2] if len(words) == 3 else "", MAX_WORDS, "The sentence"),
           "when": when_from(opts) or {}}
    with editing() as rows:
        if len(rows) >= MAX_ROWS:
            raise Refused("there are already %d leans; remove one first" % MAX_ROWS)
        if any(r["about"].lower() == about.lower() for r in rows):
            raise Refused("there is already a lean about %s" % about)
        base = re.sub(r"[^a-z0-9]+", "-", about.lower()).strip("-") or "lean"
        row["id"] = next(i for i in [base] + ["%s-%d" % (base, n) for n in range(2, 99)] if i not in {r["id"] for r in rows})
        rows.append(row)
    return row["id"]


def change(argv):
    words, opts = parse(argv, ("about", "way", "words", "always", "while", "for", "until"))
    if len(words) != 1 or not opts:
        raise Refused("usage: leans.py set ID [--about A] [--way W] [--words TEXT] [--always | --while M:N | --for 4h]")
    new = {}
    if "about" in opts:
        new["about"] = clean(opts["about"], MAX_ABOUT, "What it is about")
        if not new["about"]:
            raise Refused("say what the lean is about")
    if "way" in opts:
        new["way"] = way_of(opts["way"])
    if "words" in opts:
        new["words"] = clean(opts["words"], MAX_WORDS, "The sentence")
    when = when_from(opts)
    if when is not None:
        new["when"] = when
    with editing() as rows:
        row = next((r for r in rows if r["id"] == words[0]), None)
        if not row:
            raise Refused("there is no lean called %s" % words[0])
        if any(r is not row and r["about"].lower() == new.get("about", "").lower() for r in rows):
            raise Refused("there is already a lean about %s" % new["about"])
        row.update(new)
    return words[0]


def remove(argv):
    if len(argv) != 1:
        raise Refused("usage: leans.py remove ID")
    with editing() as rows:
        if not any(r["id"] == argv[0] for r in rows):
            raise Refused("there is no lean called %s" % argv[0])
        rows[:] = [r for r in rows if r["id"] != argv[0]]
    return argv[0]


# what a session hears

def heard_path(sid):
    return os.path.join(STATE, re.sub(r"[^A-Za-z0-9-]", "_", sid or "unknown")[:40])


def heard(sid):
    try:
        with open(heard_path(sid)) as f:
            return f.read().strip()
    except OSError:
        return ""


def mark(text):
    return hashlib.sha1(text.encode()).hexdigest()[:16] if text else ""


def remember(sid, text):
    os.makedirs(STATE, exist_ok=True)
    with open(heard_path(sid), "w") as f:
        f.write(mark(text))
    for name in os.listdir(STATE):       # sessions from past weeks
        p = os.path.join(STATE, name)
        with contextlib.suppress(OSError):
            if time.time() - os.path.getmtime(p) > 14 * 86400:
                os.remove(p)


def at_start(sid):
    """A session that is starting, or has just been compacted, hears the leans as they are."""
    text = say()
    if text or heard(sid):
        remember(sid, text)
    return text


def at_prompt(sid):
    """A running session hears them again only when they have changed since it last did."""
    text = say()
    before = heard(sid)
    # A meter that has gone quiet is not a change of mind; wait for a reading before saying anything.
    if mark(text) == before or (before and unread()):
        return ""
    remember(sid, text)
    if not text:
        return "[leans] The owner's leans no longer apply. Choose as you normally would."
    return text.replace(HEAD, HEAD[:-1] + " (changed).", 1) if before else text


def main(argv):
    cmd, rest = (argv[0] if argv else "list"), argv[1:]
    if cmd in ("hook-start", "hook-prompt"):
        if os.path.exists(MUTE):
            return 0
        try:
            payload = json.load(sys.stdin) if cmd == "hook-start" else {}
        except ValueError:
            payload = {}
        sid = payload.get("session_id") or os.environ.get("CLAUDE_HINT_SID") or ""
        if cmd == "hook-start":
            text = at_start(sid)
            if text:
                print(json.dumps({"additionalContext": text}))
        else:
            text = at_prompt(sid) if sid else ""
            if text:
                print(text)
        return 0
    if cmd == "say":
        text = say()
        if text:
            print(text)
        return 0
    if cmd == "json":
        print(json.dumps({"leans": evaluated_rows(), "says": say(),
                          "meters": {m: meter(m) for m in METERS}}, ensure_ascii=False))
        return 0
    if cmd == "list":
        rows = evaluated_rows()
        for r in rows:
            print("%-24s %-6s %-8s %s" % (r["id"], r["way"], "now" if r["applies"] else "not now", r.get("words") or ""))
        if not rows:
            print("No leans.")
        return 0
    if cmd in ("add", "set", "remove"):
        try:
            print({"add": add, "set": change, "remove": remove}[cmd](rest))
            return 0
        except Refused as e:
            print("leans: %s" % e, file=sys.stderr)
            return 2
    print(__doc__.strip())
    return 0 if cmd in ("-h", "--help", "help") else 64


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
