#!/usr/bin/env python3
"""Count what happened in every interactive Claude Code session, one row per session per day.

The rows are plain counts, so any week can be summed by project, by model or by word with no
model call. Nothing here ever holds message text: a row has numbers, ids, tool names, model
names, hook tags and the owner's steering words, never a sentence.

    count-days.py run  [--budget SECONDS]     scan new or grown transcripts, rewrite their rows
    count-days.py week [--days N] [--end DATE] [--by project|day|model|word]

Rows go to days.jsonl beside this file, keyed "<session id>:<YYYY-MM-DD>" (local calendar day).
_days-state.json remembers each transcript's size and modified time, so a second run with
nothing changed only stats the files. extract-events.py calls `run` with a short budget so
the daemon's two-minute limit is never the thing that stops a first full pass.

Counting rules and the shapes of the transcript rows they come from: see
assets/reports/20261215-idream-mining/LAYER0.md. Runs on the system Python 3.9.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROW_VERSION = 1

# The owner's steering words: the Signal column of the principal-agent table in GLOSSARY.md.
# count-days.test.py checks every one still appears in that table.
STEER_WORDS = ("intent", "alignment", "validate", "deliberate", "stupid", "idiot", "sigh",
               "sprawl", "distasteful", "annoying", "praise", "delight")
# "validate" alone is a programmer's word; the owner's steering use is "validate me / this".
STEER_RE = re.compile(r"\b(validate)\s+(?:me|this)\b|\b(%s)s?\b" % "|".join(
    w for w in STEER_WORDS if w != "validate"), re.IGNORECASE)

# The correction pattern the live hook uses (i-dream src/hooks.rs, `correction_re`). The test
# reads hooks.rs and fails if the two drift apart.
CORRECTION_RE = re.compile(
    r"(no,?\s+that|wrong[.! ]|undo\s+this|revert\s+this|not\s+right|"
    r"not\s+what\s+i\s+want|i\s+said\b|try\s+again|go\s+back|start\s+over|"
    r"you\s+misunderstood|not\s+correct|please\s+fix|you.?re\s+wrong|"
    r"that.?s\s+wrong|no\s+no\b|stop\s+doing|i\s+didn.?t\s+ask)",
    re.IGNORECASE,
)
# A question asks; it does not correct. The hook judges only the statements.
SENTENCE_SPLIT = re.compile(r"(?<=[.!?\n])\s+")

INTERRUPT_PREFIX = "[Request interrupted"
# Things the owner does at the prompt that are not a message: a `!` shell line, its output, a
# built-in command such as /clear or /model. Skill commands (<command-message>) stay turns.
NOT_A_MESSAGE = ("<bash-input>", "<bash-stdout>", "<bash-stderr>", "<command-name>")
IDLE_GAP_SECONDS = 600
REPEAT_MIN_WORDS = 6
REPEAT_SHARE = 0.6
HOT_EDITS = 3
EDIT_TOOLS = ("Edit", "MultiEdit", "Write", "NotebookEdit")
AGENT_TOOLS = ("Agent", "Task")

# A command that makes a record, and the id its output carries when it did.
MAKERS = (
    ("atones", ("atone.sh add",), re.compile(r"\bmist-\d{8}-\d{6}-[0-9a-f]{2}\b")),
    ("affirms", ("affirm.sh add",), re.compile(r"\baff-\d{8}-\d{6}-[0-9a-f]{2}\b")),
    ("pins", ("pin add",), re.compile(r"\bpin-\d{14}-[0-9a-f]{2}\b")),
    ("proposals", ("propose.sh add",), re.compile(r"\bprop-\d{8}-\d{6}-[0-9a-f]{2}\b")),
)
HOOK_ERROR_RE = re.compile(r"^(\w+)(?::([\w.-]+))? hook error:\s*(.*)", re.DOTALL)
BRACKET_TAG_RE = re.compile(r"\[([A-Za-z][\w.-]{1,30})\]")
LEAD_TAG_RE = re.compile(r"^(?:\W{0,3})([a-z][a-z0-9-]{2,24}):")


def _load_hookpop():
    sys.path.insert(0, str(HERE.parent / "scripts" / "hooks"))
    import hookpop  # who a prompt is from: the one shared list of machine prompt prefixes
    return hookpop


def _load_classify():
    """Take classify() and SEAT_PREFIXES out of extract-events.py without running it.

    That file does its whole job at import time, so it cannot be imported; reading the two
    definitions from its source keeps one copy of the rule for who counts as the owner.
    """
    tree = ast.parse((HERE / "extract-events.py").read_text())
    wanted = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "classify":
            wanted.append(node)
        elif isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "SEAT_PREFIXES" for t in node.targets):
            wanted.append(node)
    if len(wanted) != 2:
        raise RuntimeError("extract-events.py no longer defines classify() and SEAT_PREFIXES")
    ns = {"Path": Path}
    exec(compile(ast.Module(body=wanted, type_ignores=[]), "extract-events.py", "exec"), ns)
    return ns["classify"]


def parse_ts(s):
    """Epoch seconds from an ISO timestamp, or None."""
    if not isinstance(s, str) or len(s) < 19:
        return None
    try:
        if s.endswith("Z") and s[10] == "T":
            frac = 0.0
            if len(s) > 20 and s[19] == ".":
                frac = float("0" + s[19:-1])
            import calendar
            return calendar.timegm((int(s[0:4]), int(s[5:7]), int(s[8:10]),
                                    int(s[11:13]), int(s[14:16]), int(s[17:19]))) + frac
        from datetime import datetime
        return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except (ValueError, OverflowError):
        return None


def local_day(epoch):
    return time.strftime("%Y-%m-%d", time.localtime(epoch))


def next_midnight(epoch):
    t = time.localtime(epoch)
    return time.mktime((t.tm_year, t.tm_mon, t.tm_mday + 1, 0, 0, 0, 0, 0, -1))


def words_of(text):
    return re.findall(r"[a-z0-9']+", re.sub(r"<[^>]*>", " ", text.lower()))


def result_text(block):
    c = block.get("content")
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return " ".join(x.get("text", "") for x in c if isinstance(x, dict))
    return ""


def hook_tag(text):
    m = BRACKET_TAG_RE.search(text[:200])
    if m:
        return m.group(1)
    m = LEAD_TAG_RE.match(text)
    return m.group(1) if m else "untagged"


class Day:
    def __init__(self):
        self.rows = 0
        self.owner_turns = 0
        self.interrupts = 0
        self.corrections = 0
        self.repeats = 0
        self.steer = Counter()
        self.tools = Counter()
        self.tool_errors = 0
        self.edits = Counter()
        self.hook_blocks = Counter()
        self.dispatches = Counter()
        self.ids = {"atones": [], "affirms": [], "pins": [], "proposals": []}
        self.minutes = 0.0
        self.tokens = {}


def owner_text(e, hookpop):
    """What the owner typed in this user row, or None when the row is not the owner's turn.

    Returns (kind, text) with kind "turn" or "interrupt".
    """
    if e.get("isMeta") or e.get("isSidechain"):
        return None
    msg = e.get("message")
    c = msg.get("content") if isinstance(msg, dict) else None
    if isinstance(c, str):
        text = c
    elif isinstance(c, list):
        parts = []
        for b in c:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_result":
                return None
            if b.get("type") == "text":
                parts.append(b.get("text") or "")
        text = "\n".join(parts)
    else:
        return None
    text = text.strip()
    if not text:
        return None
    if text.startswith(INTERRUPT_PREFIX):
        return ("interrupt", text)
    # rowSource marks harness, hook, slash-command and relayed rows; a typed prompt has none.
    # Older transcripts lack it, so the shell and built-in command envelopes are also named.
    if e.get("rowSource") is not None or text.startswith(NOT_A_MESSAGE):
        return None
    origin = e.get("origin")
    if isinstance(origin, dict) and origin.get("kind") != "human":
        return None
    if hookpop.is_automated_prompt(text):
        return None
    return ("turn", text)


def queued_human_text(att):
    """A prompt the owner typed while a turn was running: it arrives as an attachment, not a user row."""
    origin = att.get("origin")
    if not (isinstance(origin, dict) and origin.get("kind") == "human"):
        return None
    p = att.get("prompt")
    if isinstance(p, list):
        p = "\n".join(b.get("text", "") for b in p if isinstance(b, dict) and b.get("type") == "text")
    return p.strip() if isinstance(p, str) and p.strip() else None


def scan_transcript(path, hookpop):
    """Read one transcript line by line and return {date: row fields}, without session or project."""
    days = defaultdict(Day)
    seen_uuid = set()
    seen_tool = set()
    makers = {}                 # tool_use id -> row field that command would fill
    made = set()
    usage = {}                  # message id -> [date, model, in, out, cache_write, cache_read]
    stamps = []
    prior_sets = []
    last_day = local_day(os.stat(path).st_mtime)

    with open(path, "r", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if not isinstance(e, dict):
                continue
            uid = e.get("uuid")
            if uid is not None:
                if uid in seen_uuid:
                    continue
                seen_uuid.add(uid)
            ts = parse_ts(e.get("timestamp"))
            if ts is not None:
                last_day = local_day(ts)
                stamps.append(ts)
            d = days[last_day]
            d.rows += 1
            t = e.get("type")

            if t == "user":
                got = owner_text(e, hookpop)
                if got:
                    note_owner(d, got, prior_sets)
                msg = e.get("message")
                c = msg.get("content") if isinstance(msg, dict) else None
                if isinstance(c, list):
                    for b in c:
                        if isinstance(b, dict) and b.get("type") == "tool_result":
                            note_result(d, b, makers, made)
            elif t == "assistant":
                note_assistant(d, e, seen_tool, makers, usage, last_day)
            elif t == "attachment":
                att = e.get("attachment")
                if isinstance(att, dict):
                    if att.get("type") == "queued_command":
                        text = queued_human_text(att)
                        if text and not hookpop.is_automated_prompt(text):
                            kind = "interrupt" if text.startswith(INTERRUPT_PREFIX) else "turn"
                            note_owner(d, (kind, text), prior_sets)
                    elif att.get("type") == "hook_blocking_error":
                        be = att.get("blockingError")
                        be = be.get("blockingError") if isinstance(be, dict) else be
                        name = "%s:%s" % (att.get("hookName") or att.get("hookEvent") or "hook",
                                          hook_tag(str(be or "")))
                        d.hook_blocks[name] += 1

    add_minutes(days, stamps)
    for mid, (day, model, i, o, cw, cr) in usage.items():
        slot = days[day].tokens.setdefault(model, {"in": 0, "out": 0, "cw": 0, "cr": 0})
        slot["in"] += i
        slot["out"] += o
        slot["cw"] += cw
        slot["cr"] += cr
    return days


def note_owner(d, got, prior_sets):
    kind, text = got
    if kind == "interrupt":
        d.interrupts += 1
        return
    d.owner_turns += 1
    statements = " ".join(s for s in SENTENCE_SPLIT.split(text) if not s.rstrip().endswith("?"))
    if CORRECTION_RE.search(statements):
        d.corrections += 1
    for m in STEER_RE.finditer(text):
        d.steer[(m.group(1) or m.group(2)).lower()] += 1
    w = words_of(text)
    s = set(w)
    if len(w) >= REPEAT_MIN_WORDS and s:
        for prev in prior_sets:
            # Shared words over the larger of the two, so a long earlier message full of
            # common words cannot make every short reply look like a repeat of it.
            if len(s & prev) / max(len(s), len(prev)) >= REPEAT_SHARE:
                d.repeats += 1
                break
    prior_sets.append(s)


def note_assistant(d, e, seen_tool, makers, usage, day):
    msg = e.get("message")
    if not isinstance(msg, dict) or e.get("isSidechain"):
        return
    mid, model, u = msg.get("id"), msg.get("model"), msg.get("usage")
    if mid and model and not str(model).startswith("<") and isinstance(u, dict):
        now = [int(u.get("input_tokens") or 0), int(u.get("output_tokens") or 0),
               int(u.get("cache_creation_input_tokens") or 0), int(u.get("cache_read_input_tokens") or 0)]
        old = usage.get(mid)
        if old is None:
            usage[mid] = [day, model] + now
        else:
            old[2:] = [max(a, b) for a, b in zip(old[2:], now)]
    c = msg.get("content")
    if not isinstance(c, list):
        return
    for b in c:
        if not (isinstance(b, dict) and b.get("type") == "tool_use"):
            continue
        tid = b.get("id")
        if tid in seen_tool:
            continue
        seen_tool.add(tid)
        name = b.get("name") or "?"
        inp = b.get("input") if isinstance(b.get("input"), dict) else {}
        d.tools[name] += 1
        if name in AGENT_TOOLS:
            d.dispatches[str(inp.get("model") or "inherit").lower()] += 1
        elif name in EDIT_TOOLS:
            target = inp.get("file_path") or inp.get("notebook_path")
            if target:
                d.edits[target] += 1
        elif name == "Bash":
            cmd = str(inp.get("command") or "")
            for field, needles, rx in MAKERS:
                if any(n in cmd for n in needles):
                    makers[tid] = (field, rx)
                    break


def note_result(d, block, makers, made):
    text = result_text(block)
    if block.get("is_error"):
        m = HOOK_ERROR_RE.match(text)
        if m:
            d.hook_blocks["%s%s:%s" % (m.group(1), ":" + m.group(2) if m.group(2) else "",
                                       hook_tag(m.group(3)))] += 1
        else:
            d.tool_errors += 1
        return
    made_by = makers.pop(block.get("tool_use_id"), None)
    if made_by:
        field, rx = made_by
        m = rx.search(text)
        if m and m.group(0) not in made:
            made.add(m.group(0))
            d.ids[field].append(m.group(0))


def add_minutes(days, stamps):
    """Sum the gaps under ten minutes between rows, splitting a gap that crosses local midnight."""
    stamps.sort()
    for a, b in zip(stamps, stamps[1:]):
        gap = b - a
        if gap <= 0 or gap >= IDLE_GAP_SECONDS:
            continue
        while a < b:
            cut = min(b, next_midnight(a))
            days[local_day(a)].minutes += (cut - a) / 60.0
            a = cut


def day_rows(sid, project, days):
    out = []
    for date in sorted(days):
        d = days[date]
        hot = sum(1 for n in d.edits.values() if n >= HOT_EDITS)
        out.append({
            "v": ROW_VERSION, "key": "%s:%s" % (sid, date), "session": sid, "date": date,
            "project": project, "rows": d.rows,
            "owner_turns": d.owner_turns, "interrupts": d.interrupts,
            "corrections": d.corrections, "steer": dict(sorted(d.steer.items())),
            "repeats": d.repeats, "tools": dict(sorted(d.tools.items())),
            "tool_errors": d.tool_errors, "hot_edit_files": hot,
            "hook_blocks": dict(sorted(d.hook_blocks.items())),
            "atones": d.ids["atones"], "affirms": d.ids["affirms"],
            "pins": d.ids["pins"], "proposals": d.ids["proposals"],
            "dispatches": dict(sorted(d.dispatches.items())),
            "minutes": round(d.minutes, 1), "tokens": d.tokens,
        })
    return out


def read_json(path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def write_atomic(path, text):
    tmp = path.with_name("%s.%d.tmp" % (path.name, os.getpid()))
    tmp.write_text(text)
    os.replace(str(tmp), str(path))


def load_rows(path):
    by_session = defaultdict(list)
    try:
        with open(path) as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                by_session[r["session"]].append(r)
    except OSError:
        pass
    return by_session


def run(projects, root, budget=None):
    started = time.time()
    classify = _load_classify()
    hookpop = _load_hookpop()
    root.mkdir(parents=True, exist_ok=True)
    days_file, state_file = root / "days.jsonl", root / "_days-state.json"
    state = read_json(state_file, {})
    rows_by_session = load_rows(days_file)

    files = []
    if projects.exists():
        for pd in projects.iterdir():
            if pd.is_dir():
                files.extend(f for f in pd.glob("*.jsonl") if f.is_file())
    stats = {}
    for f in files:
        st = f.stat()
        stats[f] = (st.st_size, st.st_mtime_ns, st.st_mtime)
    files.sort(key=lambda f: stats[f][2], reverse=True)

    scanned = rows_changed = skipped_for_budget = 0
    state_changed = rows_dirty = False
    last_flush = time.time()

    def flush():
        """Save what is counted so far, so a long first pass that dies keeps its progress."""
        if rows_dirty:
            lines = []
            for s in sorted(rows_by_session):
                lines.extend(json.dumps(r, separators=(",", ":")) for r in rows_by_session[s])
            write_atomic(days_file, "\n".join(lines) + "\n")
        if state_changed:
            write_atomic(state_file, json.dumps(state, separators=(",", ":")))

    for f in files:
        sid = f.stem
        size, mtime_ns, _ = stats[f]
        prev = state.get(sid)
        if prev and prev.get("size") == size and prev.get("mtime_ns") == mtime_ns:
            continue
        if budget is not None and time.time() - started > budget:
            skipped_for_budget += 1
            continue
        kind, _, _ = classify(f)
        if kind == "interactive":
            new = day_rows(sid, f.parent.name, scan_transcript(f, hookpop))
            scanned += 1
            if new != rows_by_session.get(sid, []):
                if new:
                    rows_by_session[sid] = new
                else:
                    del rows_by_session[sid]
                rows_changed += 1
                rows_dirty = True
        state[sid] = {"size": size, "mtime_ns": mtime_ns, "kind": kind}
        state_changed = True
        if time.time() - last_flush > 120:
            flush()
            rows_dirty = state_changed = False
            last_flush = time.time()

    flush()
    # A run that found nothing new is still a finished run, and the daily check reads this file's time.
    state_file.touch()
    total = sum(len(v) for v in rows_by_session.values())
    print("count-days: %d transcript(s) read, %d session(s) with new rows, %d rows in %d sessions"
          "%s, %.1fs" % (scanned, rows_changed, total, len(rows_by_session),
                         ", %d left for the next run" % skipped_for_budget if skipped_for_budget else "",
                         time.time() - started))
    return 0


def short_project(name):
    return re.sub(r"^-Users-[^-]+", "", name).lstrip("-") or name


def week(root, days, end, by, out=sys.stdout):
    rows = []
    try:
        with open(root / "days.jsonl") as f:
            for line in f:
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    pass
    except OSError:
        print("week: no days.jsonl yet; run `count-days.py run` first", file=sys.stderr)
        return 1
    end_epoch = time.mktime(time.strptime(end, "%Y-%m-%d"))
    first = time.strftime("%Y-%m-%d", time.localtime(end_epoch - (days - 1) * 86400 + 3600))
    rows = [r for r in rows if first <= r["date"] <= end]

    if by == "model":
        agg = defaultdict(lambda: Counter())
        for r in rows:
            for m, t in r["tokens"].items():
                for k, v in t.items():
                    agg[m][k] += v
            for m, n in r["dispatches"].items():
                agg[m]["agents"] += n
        head = ["model", "in", "out", "cache_w", "cache_r", "agents"]
        table = [[m, c["in"], c["out"], c["cw"], c["cr"], c["agents"]] for m, c in sorted(agg.items())]
    elif by == "word":
        agg = Counter()
        for r in rows:
            agg.update(r["steer"])
        head = ["word", "count"]
        table = [[w, n] for w, n in agg.most_common()]
    else:
        key = (lambda r: r["date"]) if by == "day" else (lambda r: short_project(r["project"]))
        agg = defaultdict(lambda: Counter())
        sess = defaultdict(set)
        for r in rows:
            k = key(r)
            c = agg[k]
            sess[k].add(r["session"])
            c["turns"] += r["owner_turns"]
            c["intr"] += r["interrupts"]
            c["corr"] += r["corrections"]
            c["steer"] += sum(r["steer"].values())
            c["rpt"] += r["repeats"]
            c["tools"] += sum(r["tools"].values())
            c["errs"] += r["tool_errors"]
            c["blk"] += sum(r["hook_blocks"].values())
            c["agents"] += sum(r["dispatches"].values())
            c["min"] += r["minutes"]
            c["out_k"] += sum(t["out"] for t in r["tokens"].values()) / 1000.0
        head = [by, "sess", "turns", "intr", "corr", "steer", "rpt", "tools", "errs", "blk", "agents", "min", "out_k"]
        table = [[k, len(sess[k])] + [round(c[h]) for h in head[2:-2]] + [round(c["min"]), round(c["out_k"])]
                 for k, c in sorted(agg.items(), key=lambda kv: (-kv[1]["turns"], kv[0]))]
        if table:
            total = ["total", len({r["session"] for r in rows})] + [sum(t[i] for t in table) for i in range(2, len(head))]
            table.append(total)
    print("week %s to %s, by %s, %d row(s)" % (first, end, by, len(rows)), file=out)
    cells = [head] + [[str(c) for c in row] for row in table]
    widths = [max(len(r[i]) for r in cells) for i in range(len(head))]
    for n, row in enumerate(cells):
        print("  ".join(c.ljust(widths[i]) if i == 0 else c.rjust(widths[i]) for i, c in enumerate(row)).rstrip(), file=out)
        if n == 0:
            print("  ".join("-" * w for w in widths), file=out)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    home = Path.home() / ".claude"
    r = sub.add_parser("run", help="scan new or grown transcripts and rewrite their rows")
    r.add_argument("--projects", default=str(home / "projects"))
    r.add_argument("--root", default=str(home / "sessions-domain"))
    r.add_argument("--budget", type=float, default=None, help="stop starting new transcripts after this many seconds")
    w = sub.add_parser("week", help="print a text table of the last days")
    w.add_argument("--root", default=str(home / "sessions-domain"))
    w.add_argument("--days", type=int, default=7)
    w.add_argument("--end", default=time.strftime("%Y-%m-%d"))
    w.add_argument("--by", choices=("project", "day", "model", "word"), default="project")
    a = ap.parse_args(argv)
    if a.cmd == "run":
        return run(Path(a.projects), Path(a.root), a.budget)
    return week(Path(a.root), a.days, a.end, a.by)


if __name__ == "__main__":
    sys.exit(main())
