#!/usr/bin/env python3
"""Several changes to the owner's settings, set up by an agent and applied by one pick of the owner's.

An agent cannot change the policy store. It can write the changes it recommends in a file and ask: `request` runs them on
a copy, so a change that would fail is found before anyone is asked, and says what they do in words made from the
result, never from the agent. The owner answers one question, and policy-approve-ask.sh runs `apply`.

  policy_plan.py request PLAN.json     try the changes on a copy, keep them under a one-use code, print the question
  policy_plan.py show PLAN.json        the same words, keeping nothing
  policy_plan.py apply REQUEST.json    what the approval hook runs; refuses from an agent's shell

PLAN.json is a list of commands, each a list of words:
  ["when", "add" | "change" | "remove" | "reorder" | "on" | "off" | "snooze" | "wake", ...]   a rule or an Appetite row
  ["set", KEY, VALUE]                                                                          a plain setting
Rows and rules are named by id: `when.py --json list`.

Nothing is applied when the settings changed after the question was written, and a step that fails puts everything back.
"""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
AGENT = ("CLAUDECODE", "AI_AGENT", "CODEX_SANDBOX", "CODEX_THREAD_ID", "GCC_DISPATCH")
VERBS = {"add", "change", "remove", "reorder", "on", "off", "snooze", "wake"}
FILES = ("policy.json", "when.json", "when.answers.json")
METERS = {"claude.week": "Claude week", "claude.five_hour": "Claude 5 hours", "codex.week": "Codex week",
          "codex.five_hour": "Codex 5 hours", "claude.week.fable": "Fable week", "codex.week.astra": "Astra week"}
SIGNS = {"gt": "above", "gte": "from", "lt": "below", "lte": "up to"}


class Refused(Exception):
    pass


def root():
    return Path(os.environ.get("POL_ROOT", str(Path.home() / ".claude" / "policy")))


def load(path, default):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return default


def clean_env(store):
    env = {k: v for k, v in os.environ.items() if k not in AGENT}
    env["POL_ROOT"] = str(store)
    return env


# ── words ──

def clock(at):
    d = dt.datetime.fromtimestamp(at)
    return "%d %s %s" % (d.day, d.strftime("%b %Y"), d.strftime("%H:%M"))


def condition(c):
    kind, spec = next(iter(c.items()))
    if kind in ("all", "any"):
        parts = [condition(x) for x in spec]
        return parts[0] if len(parts) == 1 else "(" + (" and " if kind == "all" else " or ").join(parts) + ")"
    if kind == "meter":
        sign = next(k for k in SIGNS if k in spec)
        return "%s %s %g%%" % (METERS.get(spec["id"], spec["id"]), SIGNS[sign], spec[sign])
    if kind in ("until", "from") and isinstance(spec, (int, float)):
        return kind + " " + clock(spec)
    # rarer kinds are shown as they are stored, rather than in words that could be wrong
    return kind + " " + json.dumps(spec, sort_keys=True)


def rule_words(rule):
    says = str(rule["value"])
    if rule.get("when"):
        says += " when " + condition(rule["when"]) if next(iter(rule["when"])) not in ("until", "from") else " " + condition(rule["when"])
    end = rule.get("end")
    if end:
        says += " until " + clock(end["until"]) if isinstance(end.get("until"), (int, float)) else " ending " + json.dumps(end, sort_keys=True)
    return says + ("" if rule.get("enabled", True) else " (off)")


def row_words(row):
    rules = [rule_words(r) for r in row["rules"]]
    base = row.get("base")
    text = "; ".join(rules + ([("otherwise " if rules else "") + str(base)] if base is not None else []))
    if row.get("words"):
        text += ', saying "%s"' % row["words"]
    if row.get("snooze"):
        text += ", asleep"
    return text or "no rules"


def state(store):
    """Every setting in words, by what it is about."""
    labels = {e["key"]: e["label"] for e in load(store / "registry.json", [])}
    out = {}
    for row in load(store / "when.json", {"rows": []})["rows"]:
        scope = row.get("scope", "global")
        name = row.get("about") or labels.get(row["target"], row["target"])
        out[name + ("" if scope == "global" else " in " + scope) + (" rules" if row["target"] in labels else "")] = row_words(row)
    policy = load(store / "policy.json", {})
    for scope, entries in {"global": policy.get("global", {}), **policy.get("projects", {})}.items():
        for key, e in entries.items():
            said = str(e.get("value"))
            if e.get("until") is not None:
                said += " until %s, then %s" % (clock(e["until"]), e.get("then"))
            out[labels.get(key, key) + ("" if scope == "global" else " in " + scope)] = said
    return out


def difference(before, after):
    lines = []
    for name in list(after) + [n for n in before if n not in after]:
        if before.get(name) == after.get(name):
            continue
        if name not in after:
            lines.append("%s: removed (was %s)" % (name, before[name]))
        elif name not in before:
            lines.append("%s: %s (new)" % (name, after[name]))
        else:
            lines.append("%s: %s (was %s)" % (name, after[name], before[name]))
    return lines


# ── running ──

def commands(plan):
    if not isinstance(plan, list) or not plan or len(plan) > 40:
        raise Refused("a plan is a list of 1 to 40 commands")
    out = []
    for step in plan:
        if not isinstance(step, list) or len(step) < 2 or not all(isinstance(w, str) for w in step):
            raise Refused("each command is a list of words: %r" % (step,))
        if step[0] == "when" and step[1] in VERBS:
            out.append([sys.executable, str(HERE / "when.py")] + step[1:])
        elif step[0] == "set" and len(step) == 3:
            out.append(["bash", str(HERE / "pol.sh"), "set", step[1], step[2], "--global"])
        else:
            raise Refused("unknown command: %s" % " ".join(step[:2]))
    return out


def run(plan, store):
    env = clean_env(store)
    for step, argv in zip(plan, commands(plan)):
        done = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=60)
        if done.returncode:
            raise Refused("%s: %s" % (" ".join(step[:3]), (done.stderr or done.stdout).strip()[:300]))


def fingerprint(store):
    """What the settings are, leaving out readings and the times a rule was last looked at."""
    seen = [load(store / "when.json", {"revision": 0}).get("revision"), load(store / "policy.json", {})]
    return hashlib.sha256(json.dumps(seen, sort_keys=True).encode()).hexdigest()


def rehearse(plan):
    store = root()
    with tempfile.TemporaryDirectory(prefix="policy-plan-") as d:
        copy = Path(d) / "policy"
        copy.mkdir()
        for name in FILES + ("registry.json", "leans.json"):
            if (store / name).exists():
                shutil.copy2(store / name, copy / name)
        before = state(copy)
        run(plan, copy)
        return difference(before, state(copy))


def request(path):
    plan = json.loads(Path(path).read_text())
    mark = fingerprint(root())
    lines = rehearse(plan)
    if not lines:
        raise Refused("these commands change nothing")
    sid = os.environ.get("POL_SESSION") or os.environ.get("CLAUDE_CODE_SESSION_ID")
    if not sid:
        raise Refused("the session id is needed (CLAUDE_CODE_SESSION_ID); the owner's pick is matched per session")
    nonce = secrets.token_hex(3)
    file = Path(os.environ.get("POL_REQUEST_DIR", str(Path.home() / ".claude"))) / (".policy-request-" + re.sub(r"[^A-Za-z0-9._-]", "_", sid))
    file.write_text(json.dumps({"nonce": nonce, "ts": int(time.time()), "plan": plan, "lines": lines, "fingerprint": mark}))
    print("Ask the owner with AskUserQuestion. The question holds these lines, word for word:")
    for line in lines:
        print("  " + line)
    print("One option is labelled exactly:\n  Approve policy %s: %d change%s" % (nonce, len(lines), "" if len(lines) == 1 else "s"))
    print("and a second one declines. Their pick applies all of it; nothing changes until then.")


def apply(path):
    store = root()
    if any(os.environ.get(k) for k in AGENT) and store.resolve() == (Path.home() / ".claude/policy").resolve():
        raise Refused("only the owner's pick applies a plan")
    asked = json.loads(Path(path).read_text())
    if fingerprint(store) != asked["fingerprint"]:
        raise Refused("the settings changed after the question was asked; write it again")
    with tempfile.TemporaryDirectory(prefix="policy-back-") as d:
        kept = [n for n in FILES if (store / n).exists()]
        for name in kept:
            shutil.copy2(store / name, Path(d) / name)
        try:
            run(asked["plan"], store)
        except (Refused, subprocess.TimeoutExpired) as why:
            for name in kept:
                shutil.copy2(Path(d) / name, store / (".back-" + name))
                os.replace(store / (".back-" + name), store / name)
            raise Refused("%s. Everything was put back" % why)
    print("; ".join(asked["lines"]))


def main(argv):
    if len(argv) != 2 or argv[0] not in ("request", "show", "apply"):
        print(__doc__.strip())
        return 0 if argv in (["-h"], ["--help"], ["help"]) else 2
    try:
        if argv[0] == "show":
            print("\n".join(rehearse(json.loads(Path(argv[1]).read_text()))) or "nothing changes")
        else:
            {"request": request, "apply": apply}[argv[0]](argv[1])
        return 0
    except (Refused, OSError, ValueError, KeyError) as why:
        print("policy plan: %s" % why, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
