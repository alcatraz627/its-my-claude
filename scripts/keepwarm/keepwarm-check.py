#!/usr/bin/env python3
"""The one check to run after changing keep-warm: did anything break, or start acting differently?

It does three things, in this order:

1. Invariants. Every combination in a grid of session states (about 60,000) goes through
   next_step(), and the rules that must always hold are checked on each answer.
2. Decision diff. The grid's answers are compared with a saved baseline. Every changed
   answer is grouped by what it changed from and to, with a few example states, so a
   change you did not mean shows up even when every test passes.
3. Suites. The waiter, cron fallback and declared-line test files are run.

Usage:
  python3 ~/.claude/scripts/keepwarm/keepwarm-check.py            all three
  python3 ~/.claude/scripts/keepwarm/keepwarm-check.py --quick    invariants and diff only
  python3 ~/.claude/scripts/keepwarm/keepwarm-check.py --examples show three example states per changed group
  python3 ~/.claude/scripts/keepwarm/keepwarm-check.py --accept   save the current answers as the baseline
  python3 ~/.claude/scripts/keepwarm/keepwarm-check.py --module PATH   check another copy of keepwarm.py

Accept a new baseline only after reading the diff and agreeing with every changed group.
Exit 0 when the invariants hold, the diff is empty (or accepted) and the suites pass.
"""
import hashlib
import importlib.util
import itertools
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BASELINE = os.path.join(HERE, "decision-baseline.json")
SUITES = ("keepwarm-idle.test.py", "keepwarm-recurring.test.py", "keepwarm-declared.test.py")

# The grid. Each axis holds the values where a rule's outcome changes, not every value.
CTX = (150000, 500000, 850000)                     # small, mid, past the near-compact line (70% setting)
WINDOW = (None, (50, 200), (90, 120), (96, 30), (98, 60))   # none, comfortable, burning, mini line, spent
GATED = (False, True)
WAKES = (0, 1, 6)
AWAY = (12, 60, 400, 900)                          # just here, an hour, an evening, a night
CACHE = (10, 52, 70)                               # not due, due for the waiter, gone cold
HINT = (None, "hold", "soft", "done")
DUMPED = (False, True)
DECLARED_DONE = (False, True)
BUSY = (False, True)
DUE = (52, 40)                                     # waiter, cron fallback
FINISH = ("finish", "through", "stop")             # the owner's away.finish setting
NOW = 1_800_000_000.0

WHY_AWAY = "the owner said they are away and the session's own work is done"
WHY_WINDOW = "the 5h window will not last until its reset"
# Reasons the owner allowed for a dump on the first wake (rulings 2026-11-30 and 12-06), plus the gate.
FIRST_WAKE_DUMPS = (WHY_WINDOW, WHY_AWAY, "the agent said nothing is left for it to do",
                    "the usage gate is closed, so no more warm pings")
# Dumps that are a choice, which a busy session must never get (ruling 2026-11-30).
CHOSEN = ("the usage gate is closed, so no more warm pings", "the agent said nothing is left for it to do",
          "N% chance of return in the next hour is not worth a ping on Nk", WHY_AWAY)


def load(path):
    """Import keepwarm.py with a fixed environment, so the grid means the same on any machine."""
    for k in [k for k in os.environ if k.startswith("KEEPWARM_")]:
        del os.environ[k]
    os.environ["CLAUDE_AUTOCOMPACT_PCT_OVERRIDE"] = "70"
    spec = importlib.util.spec_from_file_location("keepwarm_checked", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    # The fitted return model is refit weekly; pin the Copernican prior so the grid does not drift with it.
    mod.return_chance = lambda away_min, hour: 60.0 / (max(away_min, 1) + 60.0)
    return mod


def family(why):
    """A reason with its measured numbers taken out, so "9% chance" and "12% chance" compare
    as one rule. Names such as "5h" are kept."""
    return re.sub(r"\d+(?=[%k])", "N", why)


def hint_of(kind):
    if kind == "hold":
        return {"until": NOW + 3 * 3600, "kind": "hard"}
    if kind == "soft":
        return {"until": NOW + 3 * 3600, "kind": "soft"}
    if kind == "done":
        return {"done": True, "kind": "hard"}
    return None


def grid():
    for cell in itertools.product(CTX, WINDOW, GATED, WAKES, AWAY, CACHE, HINT, DUMPED, DECLARED_DONE, BUSY, DUE, FINISH):
        # The cache clock restarts on every turn, the away clock only on the owner's, so the
        # cache can never be older than the absence. Such a state cannot happen.
        if cell[5] > cell[4]:
            continue
        # The setting only changes a busy /away or a full context; elsewhere the default stands for it.
        if cell[11] != "finish" and not ((cell[6] and cell[9]) or cell[0] == CTX[-1]):
            continue
        yield dict(zip(("ctx", "window", "gated", "wakes", "away", "cache", "hint", "dumped", "declared_done",
                        "busy", "due", "finish"), cell))


def decide(mod, c, still=0, keep=None):
    pct, reset = c["window"] if c["window"] else (None, None)
    return mod.next_step(c["ctx"], pct=pct, reset_min=reset, spent_pct=98, gated=c["gated"], wakes=c["wakes"],
                         away_min=c["away"], cache_age_min=c["cache"], hour=15.0, hint=hint_of(c["hint"]),
                         now=NOW, tasks_left=None, dumped=c["dumped"], due_min=c["due"],
                         declared_done=c["declared_done"], busy=c["busy"], finish=c["finish"], still=still, keep=keep)


def violations(mod, c, action, why):
    """The rules that must hold for every state. Returns the names of any broken."""
    bad = []
    fam = family(why)
    if c["cache"] >= mod.COLD_CACHE_MIN and action != "stop":
        bad.append("a cold cache is never pinged")
    if action == "warm" and c["cache"] < c["due"]:
        bad.append("no warm ping before the cache is due")
    if action in ("dump", "mini") and c["cache"] < c["due"] and fam not in (WHY_WINDOW, WHY_AWAY):
        bad.append("only the window or the owner's /away dumps before the cache is due")
    if c["dumped"] and action != "stop":
        bad.append("nothing warms or waits after a checkpoint: the session halts")
    if c["hint"] and not c["busy"] and not c["dumped"] and c["cache"] < mod.COLD_CACHE_MIN and action == "warm":
        bad.append("a session the owner said they left, with no work running, is never just kept warm")
    if c["finish"] == "through" and fam == "the context is near its auto-compact point":
        bad.append("with away.finish through, a full context never ends the work")
    if c["finish"] == "stop" and c["hint"] and c["busy"] and fam in ("its own background job or ipc ask is still open", "not due"):
        bad.append("with away.finish stop, an /away never waits for running work")
    # Busy defers a chosen dump only up to the ping cap (owner, 2026-12-11: a long-lived job
    # must not keep a session warm all absence).
    if (c["busy"] and not c["dumped"] and action == "dump" and fam in CHOSEN and c["wakes"] < mod.MAX_PINGS
            and not (c["finish"] == "stop" and fam == WHY_AWAY)):
        bad.append("a busy session gets no chosen dump before the ping cap")
    if c["busy"] and not c["dumped"] and c["wakes"] >= mod.MAX_PINGS and action == "warm":
        bad.append("busy never warms past the ping cap")
    if c["wakes"] == 0 and action in ("dump", "mini") and fam not in FIRST_WAKE_DUMPS:
        bad.append("the first wake dumps only for an allowed reason")
    if c["dumped"] and action in ("dump", "mini"):
        bad.append("a session with a dump is never asked for another")
    if c["away"] < mod.OWNER_NEARBY_MIN and action in ("dump", "mini") and not c["hint"]:
        bad.append("nobody is dumped out from under an owner who was just here")
    return bad


def kept_violations(mod, c, fired):
    """The owner's own word on a session: what it may change, and what it may not."""
    bad, usual = [], decide(mod, c)
    held, over, off = (decide(mod, c, still=mod.STILL_PINGS, keep=k) for k in (120, -5, "off"))
    fired.update(family(a[1]) for a in (held, over, off))
    if off[0] not in ("wait", "stop"):
        bad.append("a session the owner let go is never pinged or asked for a checkpoint")
    if held[0] == "warm" and (c["cache"] >= mod.COLD_CACHE_MIN or c["cache"] < c["due"] or c["dumped"]):
        bad.append("a held session is still not pinged cold, early or after its checkpoint")
    guards = (WHY_WINDOW, WHY_AWAY, "the window is spent", "the usage gate is closed, so no more warm pings",
              "the context is near its auto-compact point")
    if family(usual[1]) in guards and held != usual:
        bad.append("holding a session never gets past the window, the gate or a full context")
    if held[0] in ("dump", "mini") and family(held[1]) not in guards:
        bad.append("a held session is never given up for what a ping is worth")
    if over[0] == "warm" and not c["busy"]:
        bad.append("an idle session is not pinged past the time the owner set")
    return bad


def main(argv):
    path = argv[argv.index("--module") + 1] if "--module" in argv else os.path.join(HERE, "keepwarm.py")
    mod = load(path)
    answers, broken, fired = {}, {}, set()
    for c in grid():
        if decide(mod, c, still=mod.STILL_PINGS)[0] == "warm":
            broken.setdefault("two pings with nothing happening are never followed by a third", []).append(c)
        action, why = decide(mod, c)
        if decide(mod, c) != (action, why):
            broken.setdefault("same state, same answer", []).append(c)
        key = json.dumps(c, sort_keys=True)
        answers[key] = [action, family(why)]
        fired.add(family(why))
        for name in violations(mod, c, action, why) + kept_violations(mod, c, fired):
            broken.setdefault(name, []).append(c)
    ok = True
    print("invariants: %d states" % len(answers))
    for name, cells in sorted(broken.items()):
        ok = False
        print("  BROKEN  %s (%d states), e.g. %s" % (name, len(cells), json.dumps(cells[0], sort_keys=True)))
    if not broken:
        print("  all hold")
    # Every reason next_step can give must fire somewhere in the grid, or the grid has a blind spot.
    with open(path) as f:
        src = f.read()
    body = src[src.index("def next_step("):src.index("\ndef ", src.index("def next_step(") + 1)]
    written = {family(re.sub(r"%\.0f%%|%d", "9%", s)) for s in re.findall(r'"([a-z][^"]{8,})"', body)
               if " " in s and not s.startswith(("hard", "until", "kind", "done", "pct", "reset_min", "spent_pct"))}
    written.add(family(mod.GATE_WHY))
    unfired = sorted(w for w in written if w not in fired and not any(w in f or f in w for f in fired))
    print("rules that fired: %d of the reasons next_step can give" % len(fired))
    for f in sorted(fired):
        print("  " + f)
    for w in unfired:
        ok = False
        print("  NEVER FIRED  %s (add a grid value that reaches it)" % w)

    # The baseline is stored compactly: one code per state, in grid order, plus the list of
    # answers the codes stand for. A grid change makes the old codes meaningless, so it is
    # caught by a fingerprint of the states.
    keys = list(answers)
    fingerprint = hashlib.sha256("\n".join(keys).encode()).hexdigest()[:16]
    base = None
    if "--accept" in argv:
        reasons = sorted({" / ".join(a) for a in answers.values()})
        index = {r: i for i, r in enumerate(reasons)}
        with open(BASELINE, "w") as f:
            json.dump({"grid": fingerprint, "reasons": reasons,
                       "codes": [index[" / ".join(answers[k])] for k in keys]}, f)
        print("baseline saved: %s" % BASELINE)
    elif not os.path.exists(BASELINE):
        print("no baseline yet: read the rules above, then run with --accept")
        ok = False
    else:
        with open(BASELINE) as f:
            saved = json.load(f)
        if saved.get("grid") != fingerprint:
            print("the grid changed since the baseline was saved: read the rules above, then run with --accept")
            ok = False
        else:
            base = {k: saved["reasons"][c].split(" / ", 1) for k, c in zip(keys, saved["codes"])}
    if base is not None:
        moves = {}
        for key, now in answers.items():
            was = base.get(key)
            if was != now:
                moves.setdefault((tuple(was) if was else ("(new state)",), tuple(now)), []).append(key)
        gone = len(set(base) - set(answers))
        print("decision diff against the baseline: %d changed, %d states no longer in the grid" % (
            sum(len(v) for v in moves.values()), gone))
        for (was, now), keys in sorted(moves.items(), key=lambda kv: -len(kv[1])):
            ok = False
            print("  %d states: %s  ->  %s" % (len(keys), " / ".join(was), " / ".join(now)))
            for k in keys[:3] if "--examples" in argv else []:
                print("      e.g. " + k)
        if not moves and not gone:
            print("  no change")

    if "--quick" not in argv and "--module" not in argv:
        for suite in SUITES:
            r = subprocess.run([sys.executable, os.path.join(HERE, suite)], capture_output=True, text=True)
            last = (r.stdout.strip().splitlines() or ["no output"])[-1]
            fails = [line for line in r.stdout.splitlines() if line.startswith("FAIL")]
            print("suite %s: %s" % (suite, last))
            for line in fails:
                print("  " + line)
            ok = ok and r.returncode == 0
    print("RESULT: %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
