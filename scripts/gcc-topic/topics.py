#!/usr/bin/env python3
"""gcc-topic: the guides, parts and checks the gcc has for one kind of work.

The owner says "gcc cli best practices" and the agent gets the cli row before it starts.
Every topic is one entry in topics.json. Guide: ~/.claude/features/gcc-topic.md

Usage:
  gcc-topic                   list the topics
  gcc-topic cli [page ...]    print a topic's row (gcc::cli and its other names work too)
  gcc-topic check "some text" say which topics a message would bring up, changing nothing
  gcc-topic lint              check every path, pattern and row in the table
  gcc-topic match             read a prompt on stdin, print new rows (the hinter calls this)

Exit: 0 fine, 1 lint found a fault, 2 unknown topic or word.
"""
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.realpath(__file__))   # it is run through a link on PATH
ROOT = os.path.join(os.path.expanduser("~"), ".claude")
TABLE = os.environ.get("GCC_TOPIC_FILE", os.path.join(HERE, "topics.json"))
SIGNALS = os.path.join(HERE, "..", "owner-signals", "signals.json")
STATE_DIR = os.environ.get("GCC_TOPIC_STATE", os.path.join(ROOT, ".turn-state"))
LOG = os.environ.get("GCC_TOPIC_LOG", os.path.join(ROOT, "logs", "gcc-topic.jsonl"))
MUTE = os.path.join(ROOT, ".no-gcc-topic")
MAX_LINES, MAX_TOPICS, MAX_PROMPT = 5, 3, 3500

# "gcc" as a word of its own. The tools and sessions named gcc-something are not it, however they are spelled.
GCC = r"(?<![\w/.=-])(?:gcc(?:::|\b)(?![-/]\w)(?!\s+(?:gh|work|mods|hub|topic|proposals?|chat)\b)(?!\s+-)|std::claude\b)"
GUIDE = r"\b(?:guid(?:ance|es?|elines?)|best pra\w+|rules?|ruling|way|standards?|properly|for (?:reference|similar|all|how|idea\w*|variants?)|with references)\b"
ASK = r"\b(?:check|consult|follow|read|see how|look (?:at|into|up)|scour|(?:as )?per|apply|use|using|ask|other systems|says?|have any\w*|according to|refer)\b"
# Talking about the C compiler, not the owner's config, or saying not to use the gcc.
NOT_ASKED = re.compile(r"\b(?:compil\w+|clang|g\+\+|linker|makefile|cflags|brew|gcc[ @-]?\d+)\b|\b(?:don'?t|do not|without) (?:use|using|follow|check)\b")
TAGGED = re.compile(r"<(system-reminder|pasted_content|task-notification|local-command-[a-z]+|command-[a-z]+|agent-message)[^>]*>.*?</\1[^>]*>", re.S)
CLAUSE = re.compile(r"[\n;]|(?<=[.!?])\s|\s\+\s|\s->\s")


def load():
    with open(TABLE) as f:
        return json.load(f)["topics"]


def names(topic):
    return [topic["id"]] + list(topic.get("also", []))


def find(topics, word):
    word = re.sub(r"^(?:gcc|std::claude)::", "", word.lower())
    return next((t for t in topics if word in names(t)), None)


def save_patterns():
    """What "save this in the gcc" looks like. Owned by owner-signals, read here so a save is not taken for a question."""
    try:
        with open(SIGNALS) as f:
            return next(s["match"] for s in json.load(f)["signals"] if s["id"] == "save-in-gcc")
    except (OSError, ValueError, KeyError, StopIteration):
        return []


def near(words, clause, gap):
    return re.search(words + r".{0,%d}" % gap + GCC, clause) or re.search(GCC + r".{0,%d}" % gap + words, clause)


def heard(topics, clause):
    hits = []
    for t in topics:
        try:
            if any(re.search(p, clause) for p in t["hears"]):
                hits.append(t)
        except (KeyError, TypeError, re.error):
            continue   # one broken row never silences the others
    return hits


def matching(topics, text):
    """The topics a message asks the gcc about, or [] when it names none clearly."""
    text = TAGGED.sub(" ", text).lower()
    found = [t for w in re.findall(r"(?<![\w/.-])(?:gcc|std::claude)::([a-z-]+)", text) for t in [find(topics, w)] if t]
    if len(text) > MAX_PROMPT:   # a paste or a brief: only the exact spelling counts
        return unique(found)
    saves, before = save_patterns(), ""
    for clause in CLAUSE.split(text):
        if re.search(GCC, clause) and not NOT_ASKED.search(clause) and not any(re.search(p, clause) for p in saves):
            if near(GUIDE, clause, 45) or near(ASK, clause, 25):
                found += heard(topics, clause) or heard(topics, before)
        before = clause if clause.strip() else before
    return unique(found)


def unique(topics):
    return list({t["id"]: t for t in topics}.values())[:MAX_TOPICS]


def said(items):
    return ", ".join(i.get("say") or i["path"] for i in items)


def rows(topics):
    """The hint: a full row for one topic, one line each for several, five lines at most."""
    if len(topics) == 1:
        t = topics[0]
        parts = [("read", said(t["read"]))]
        if t.get("extra"):
            parts.append((t["extra"]["label"], said([t["extra"]])))
        parts += [("reuse", said(t["reuse"])), ("check", "; ".join(i["say"] for i in t["check"]))]
        return "\n".join(["gcc::%s  (paths from ~/.claude)" % t["id"]] + ["  %-7s %s" % p for p in parts])
    return "\n".join(["gcc topics  (paths from ~/.claude)"] + [
        "gcc::%s  read %s | reuse %s | check %s" % (t["id"], said(t["read"] + ([t["extra"]] if t.get("extra") else [])),
                                                    said(t["reuse"]), "; ".join(i["say"] for i in t["check"])) for t in topics])


def state_path(sid):
    return os.path.join(STATE_DIR, "gcc-topic-%s.json" % re.sub(r"[^\w-]", "", sid)[:36])


def read_state(sid):
    try:
        with open(state_path(sid)) as f:
            state = json.load(f)
        return state if isinstance(state, dict) else {}
    except (OSError, ValueError):
        return {}


def write_state(sid, state):
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(state_path(sid), "w") as f:
        json.dump(state, f)


def log(sid, event, topics, **more):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a") as f:
        f.write(json.dumps(dict({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "sid": sid[:8], "event": event, "topics": topics}, **more)) + "\n")


def cmd_match(text):
    if os.path.exists(MUTE) or not text.strip():
        return 0
    sid = os.environ.get("CLAUDE_HINT_SID") or os.environ.get("CLAUDE_CODE_SESSION_ID") or ""
    state = read_state(sid) if sid else {}
    new = [t for t in matching(load(), text) if t["id"] not in state]
    if not new:
        return 0
    out = rows(new)
    if sid:
        now = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime())
        write_state(sid, dict(state, **{t["id"]: {"at": now, "status": "open"} for t in new}))
        at = re.search(r"gcc|std::claude", text, re.I)
        log(sid, "hint", [t["id"] for t in new], words=" ".join(text[max(0, at.start() - 60):at.end() + 60].split()))
    print(out)
    return 0


def faults(topics):
    """Everything wrong with the table, one line each."""
    bad, seen = [], {}
    for i, t in enumerate(topics):
        name = t.get("id", "#%d" % i) if isinstance(t, dict) else "#%d" % i
        missing = [k for k in ("id", "hears", "read", "reuse", "check") if not (isinstance(t, dict) and t.get(k))]
        if missing:
            bad.append("%s: missing %s" % (name, ", ".join(missing)))
            continue
        for word in names(t):
            if word in seen:
                bad.append("%s: %r already names %s" % (name, word, seen[word]))
            seen[word] = name
        items = t["read"] + t["reuse"] + t["check"] + ([t["extra"]] if t.get("extra") else [])
        for item in items:
            p = item.get("path")
            if p and not os.path.exists(os.path.join(ROOT, os.path.expanduser(p))):
                bad.append("%s: %s does not exist" % (name, p))
            if not p and not item.get("say"):
                bad.append("%s: an entry has neither path nor say" % name)
        bad += ["%s: a check has no say" % name for c in t["check"] if not c.get("say")]
        for p in t["hears"] + [c["ran"] for c in t["check"] if c.get("ran")] + [t.get("files", "")]:
            try:
                re.compile(p)
            except re.error as e:
                bad.append("%s: bad pattern %r: %s" % (name, p, e))
        if not bad:
            row = rows([t])
            if row.count("\n") >= MAX_LINES or "\\" in row:   # the injector expands backslashes
                bad.append("%s: its row is over %d lines or holds a backslash" % (name, MAX_LINES))
    return bad


def main(argv):
    cmd = argv[0] if argv else "list"
    if cmd == "match":
        try:
            return cmd_match(sys.stdin.read())
        except Exception:
            return 0   # a fault here must never reach the owner's prompt
    if cmd in ("-h", "--help", "help"):
        print(__doc__.strip())
        return 0
    try:
        topics = load()
    except (OSError, ValueError, KeyError, TypeError) as e:
        print("gcc-topic: cannot read %s: %s" % (TABLE, e), file=sys.stderr)
        return 1
    if cmd == "lint":
        bad = faults(topics)
        print("\n".join(bad) if bad else "ok: %d topics" % len(topics))
        return 1 if bad else 0
    if cmd == "check":
        print("\n".join(t["id"] for t in matching(topics, " ".join(argv[1:]))) or "none")
        return 0
    if cmd == "list":
        for t in topics:
            print("%-9s %s" % (t["id"], ", ".join(t.get("also", []))))
        return 0
    picked = [find(topics, w) for w in argv]
    if None in picked:
        print("gcc-topic: no topic %r. Topics: %s" % (argv[picked.index(None)], ", ".join(t["id"] for t in topics)), file=sys.stderr)
        return 2
    print("\n".join(rows([t]) for t in unique(picked)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
