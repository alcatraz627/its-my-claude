"""The card an agent shows the owner before it starts several sub-agents.

It prices the planned seats and picks one of three endings. A cheap setup is shown and
starts. A dear one asks, and starts its stated default when no reply comes. One that a rule
says to ask about (extra-high effort, or --must-ask) waits for a yes however long it takes.

`seat setup` prints the card, `seat setup-answer` records the owner's word, and
`seat setup-wait`, run in the background, ends when there is an answer or the time is up,
which wakes the session. Prices are the spend counter's own (scripts/hooks/guard-seat-spend.py).
"""
import datetime as dt
import importlib.util
import json
import os
import secrets
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WAIT_MIN = 20
DEFER_USD = 50.0      # past this, or unattended, the default is never the full setup
OUTSIDE = ("gemini", "gpt", "opencode", "local")
ENDINGS = ("go", "cheaper", "hold")


class SetupError(ValueError):
    """A setup the owner could not judge as given."""


def spend_table():
    spec = importlib.util.spec_from_file_location("seat_spend", os.path.join(HERE, "..", "hooks", "guard-seat-spend.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def parse_row(text, units):
    """One stage from "stage|model|effort|count|why"."""
    parts = [p.strip() for p in text.split("|")]
    if len(parts) != 5 or not all(parts):
        raise SetupError('a row is "stage|model|effort|count|why", got: %s' % text)
    stage, model, effort, count, why = parts
    model, effort = model.lower(), effort.lower()
    if not count.isdigit() or int(count) < 1:
        raise SetupError("count must be 1 or more in: %s" % text)
    if model in OUTSIDE:
        unit = 0.0
    elif model not in units:
        raise SetupError("model must be one of %s" % ", ".join(sorted(units) + list(OUTSIDE)))
    elif effort not in units[model]:
        raise SetupError("effort must be one of %s" % ", ".join(units[model]))
    else:
        unit = units[model][effort]
    return {"stage": stage, "model": model, "effort": effort, "count": int(count), "why": why, "usd": unit * int(count)}


def total(rows):
    return sum(r["usd"] for r in rows)


def extra_high(rows):
    return any(r["effort"] == "xhigh" and r["model"] not in OUTSIDE for r in rows)


def decide(rows, cheaper, ask_usd, unattended=False, must_ask="", default=""):
    """(show | ask | must, the default ending, why)."""
    usd = total(rows)
    if must_ask:
        return "must", "hold", must_ask
    if extra_high(rows) or extra_high(cheaper):
        return "must", "hold", "extra-high effort needs your yes"
    if usd <= ask_usd and not unattended:
        return "show", "go", ""
    why = "it runs unattended" if unattended and usd <= ask_usd else "it is past the $%.0f line" % ask_usd
    if usd > DEFER_USD or unattended:
        ending = default or ("cheaper" if cheaper else "hold")
        if ending == "go":
            raise SetupError("over $%.0f or unattended, the default is cheaper or hold, never the full setup" % DEFER_USD)
    else:
        ending = default or "go"
    if ending == "cheaper" and not cheaper:
        raise SetupError("a cheaper default needs --cheaper rows")
    return "ask", ending, why


def table(rows):
    cells = [(r["stage"], "%d x %s %s" % (r["count"], r["model"], r["effort"]),
              "$%.0f" % r["usd"] if r["usd"] >= 1 else ("under $1" if r["usd"] else "no Claude use"), r["why"]) for r in rows]
    w = [max(len(c[i]) for c in cells) for i in range(3)]
    return ["%2d  %s  %s  %s  %s" % (n, c[0].ljust(w[0]), c[1].ljust(w[1]), c[2].rjust(w[2]), c[3])
            for n, c in enumerate(cells, 1)]


NO_REPLY = {"go": "I start it as shown", "cheaper": "I start the cheaper one", "hold": "I leave it and do other work"}


def card(rec):
    """The text the owner reads."""
    lines = ["SUB-AGENTS FOR: %s" % rec["goal"]] + table(rec["rows"])
    lines.append("Total about $%.0f." % total(rec["rows"]) + (" Starting now." if rec["mode"] == "show" else ""))
    if rec["mode"] == "show":
        return "\n".join(lines)
    if rec["cheaper"]:
        lines += ["", "CHEAPER, about $%.0f%s" % (total(rec["cheaper"]), ". You lose " + rec["loses"] if rec["loses"] else "")] + table(rec["cheaper"])
    words = "go, cheaper or hold" if rec["cheaper"] else "go or hold"
    lines += ["", "Asking because %s. Reply %s." % (rec["why"], words)]
    if rec["mode"] == "must":
        lines.append("This one waits for your yes.")
    else:
        lines.append("No reply by %s: %s." % (dt.datetime.fromtimestamp(rec["due"]).strftime("%H:%M"), NO_REPLY[rec["default"]]))
    return "\n".join(lines)


def path(folder, sid):
    return os.path.join(folder, "setups", sid + ".json")


def save(folder, rec):
    p = path(folder, rec["id"])
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp%d" % os.getpid()
    with open(tmp, "w") as f:
        json.dump(rec, f, indent=1)
    os.replace(tmp, p)


def load(folder, sid):
    try:
        with open(path(folder, sid)) as f:
            return json.load(f)
    except (OSError, ValueError):
        raise SetupError("no setup %s" % sid)


def create(folder, goal, rows, cheaper=(), loses="", unattended=False, must_ask="", default="", wait_min=WAIT_MIN, cwd=""):
    spend = spend_table()
    rows = [parse_row(r, spend.UNIT_USD) for r in rows]
    cheaper = [parse_row(r, spend.UNIT_USD) for r in cheaper]
    if cheaper and total(cheaper) >= total(rows):
        raise SetupError("the cheaper setup costs as much as the first")
    mode, ending, why = decide(rows, cheaper, spend.spend_limit(cwd), unattended, must_ask, default)
    now = time.time()
    rec = {"id": "p-" + secrets.token_hex(3), "goal": goal, "rows": rows, "cheaper": cheaper, "loses": loses, "mode": mode,
           "default": ending, "why": why, "at": now, "due": now + wait_min * 60, "answer": "go" if mode == "show" else ""}
    save(folder, rec)
    return rec


def answer(folder, sid, word):
    rec = load(folder, sid)
    if word == "cheaper" and not rec["cheaper"]:
        raise SetupError("setup %s has no cheaper version" % sid)
    rec["answer"] = word
    save(folder, rec)
    return rec


def settle(folder, sid, now=None):
    """The ending to act on, or "" while the owner still has time. A rule that says ask never times out."""
    rec = load(folder, sid)
    if rec["answer"]:
        return rec["answer"]
    if rec["mode"] == "ask" and (now or time.time()) >= rec["due"]:
        rec.update(answer=rec["default"], by="no reply")
        save(folder, rec)
        return rec["answer"]
    return ""


def wait(folder, sid, poll=5.0):
    rec = load(folder, sid)
    if rec["mode"] == "must" and not rec["answer"]:
        raise SetupError("setup %s waits for the owner's yes, so there is nothing to time" % sid)
    while True:
        ending = settle(folder, sid)
        if ending:
            return ending
        time.sleep(min(poll, max(0.05, rec["due"] - time.time())))
