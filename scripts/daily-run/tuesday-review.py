#!/usr/bin/env python3
"""Reads everything the Tuesday run produced and turns it into one page of questions for the owner.

  tuesday-review.py gather           collect the week's results into one folder; calls no model
  tuesday-review.py run [--dry-run]  gather, let one strong model check every claim, then build the page
  tuesday-review.py apply            act on the owner's answers, once they are in
  tuesday-review.py reopen PROP-ID   undo one item the review closed by itself

The model can only read files. This program does all the writing, and drops whatever it cannot confirm:
a file that is not there, an item that is not open, an option it does not know. The questions join
i-dream's weekly page, or get their own page when that one is missing. Guide: features/daily-run.md
"""
import argparse
import datetime as dt
import glob
import json
import os
import re
import subprocess
import sys

HOME = os.path.expanduser("~")
G = os.environ.get("REVIEW_GCC", os.path.join(HOME, ".claude"))
STATE = os.environ.get("REVIEW_STATE", os.path.join(G, "state/daily-run/review"))
PAGES = os.environ.get("REVIEW_PAGES", os.path.join(G, "assets/decision-pages"))
PROPOSE = os.environ.get("REVIEW_PROPOSE", os.path.join(G, "scripts/propose.sh"))
HANDOFF = os.environ.get("REVIEW_HANDOFF", os.path.join(G, "scripts/schedule/handoff.sh"))
PAGE_TOOL = os.environ.get("REVIEW_PAGE_TOOL", os.path.join(G, "scripts/decision-page/decision-page.sh"))
INBOX = os.environ.get("DAILY_RUN_INBOX", os.path.join(HOME, "Code/Claude/its-my-config/shell/zcmd/tools/zterminal-inbox.py"))
DAILY = os.path.join(os.path.dirname(os.path.realpath(__file__)), "gcc-daily")
BRIEF = os.path.join(os.path.dirname(os.path.realpath(__file__)), "tuesday-review-brief.md")
MODEL, SPEND_CAP, TIME_CAP = "opus", "8", 5400
MOST_CARDS, MOST_CLOSED = 15, 10
ACTS = ("file", "close", "reject", "agent", "nothing")
OWN = "own-steps"      # the card listing what agents changed without asking

SCHEMA = {
    "type": "object", "required": ["summary", "cards", "corrections", "shipped", "notes"],
    "properties": {
        "summary": {"type": "string"},
        "cards": {"type": "array", "items": {
            "type": "object", "required": ["question", "context", "evidence", "options"],
            "properties": {
                "question": {"type": "string"}, "context": {"type": "string"},
                "evidence": {"type": "array", "items": {"type": "string"}},
                "note_file": {"type": "string"},
                "options": {"type": "array", "items": {
                    "type": "object", "required": ["label", "recommended", "act"],
                    "properties": {"label": {"type": "string"}, "recommended": {"type": "boolean"},
                                   "act": {"enum": list(ACTS)}, "id": {"type": "string"},
                                   "title": {"type": "string"}, "body": {"type": "string"}}}}}}},
        "corrections": {"type": "array", "items": {
            "type": "object", "required": ["card", "context"],
            "properties": {"card": {"type": "string"}, "context": {"type": "string"}, "recommend": {"type": "string"}}}},
        "shipped": {"type": "array", "items": {
            "type": "object", "required": ["id", "what", "evidence"],
            "properties": {"id": {"type": "string"}, "what": {"type": "string"},
                           "evidence": {"type": "array", "items": {"type": "string"}}}}},
        "notes": {"type": "array", "items": {
            "type": "object", "required": ["file", "finding"],
            "properties": {"file": {"type": "string"}, "finding": {"type": "string"}}}},
    },
}


def today():
    fixed = os.environ.get("DAILY_RUN_NOW")
    return (dt.datetime.fromisoformat(fixed) if fixed else dt.datetime.now())


def read_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w") as f:
        f.write(text)
    os.replace(path + ".tmp", path)


def call(*args, **kw):
    return subprocess.run(list(args), capture_output=True, text=True, **kw)


def report(outcome, reason, detail):
    """Tell the daily run what really happened."""
    if os.environ.get("GCC_SCHED_META"):
        with open(os.environ["GCC_SCHED_META"], "w") as f:
            f.write("outcome=%s\nreason=%s\ndetail=%s\n" % (outcome, reason, detail.replace("\n", " ")))


# Gather

def newest(pattern):
    hits = glob.glob(os.path.join(G, pattern)) if not pattern.startswith("/") else glob.glob(pattern)
    return max(hits, key=os.path.getmtime) if hits else None


def week_rows(path, key, since):
    """The rows of a log from the last week, judged by the date their own field carries."""
    out = []
    try:
        with open(path) as f:
            for line in f:
                try:
                    if str(json.loads(line).get(key, ""))[:10] >= since:
                        out.append(line)
                except ValueError:
                    continue
    except OSError:
        pass
    return out


def idream_page():
    """(slug, config) of the weekly page still waiting for an answer, or (None, None)."""
    pending = read_json(os.path.join(G, "i-dream/reader/state.json"), {}).get("pending_pages") or []
    for slug in reversed(pending):
        cfg = read_json(os.path.join(PAGES, slug, "config.json"), None)
        if cfg:
            return slug, cfg
    return None, None


def gather(at):
    """Write the week's results into one folder and return (folder, what could not be found)."""
    day, since = at.date().isoformat(), (at.date() - dt.timedelta(days=7)).isoformat()
    out, missing = os.path.join(STATE, day), []
    os.makedirs(out, exist_ok=True)
    files = {
        "backlog-sort.md": newest("topics/backlog-triage-*.md"),
        "preference-candidates.md": newest("topics/preference-candidates-*.md"),
        "local-model-audit.md": newest(HOME + "/Code/local-models/logs/self-audit/*.md"),
        "thesaurus-review.txt": newest("style/last-weekly-review.txt"),
        "usage-report.txt": newest("state/daily-run/weekly/usage.txt"),
        "seats.txt": newest("state/daily-run/weekly/seats.txt"),
        "models.txt": newest("state/daily-run/weekly/models.txt"),
        "waits.txt": newest("state/daily-run/weekly/waits.txt"),
    }
    for name, src in files.items():
        if not src or dt.date.fromtimestamp(os.path.getmtime(src)).isoformat() < since:
            missing.append("%s: nothing newer than a week" % name)
            continue
        with open(src, errors="replace") as f:
            write(os.path.join(out, name), "Copied from %s\n\n%s" % (src, f.read()))
    for name, src, key in (("daily-run-results.jsonl", "state/daily-run/history.jsonl", "started"),
                           ("keepwarm-defects.jsonl", "keepwarm/defects.jsonl", "at"),
                           ("session-triage.jsonl", "sessions-domain/triage.jsonl", "date"),
                           ("friction.jsonl", "style/friction-ledger.jsonl", "ts"),
                           ("own-steps.jsonl", "logs/own-steps.jsonl", "ts")):
        rows = week_rows(os.path.join(G, src), key, since)
        write(os.path.join(out, name), "".join(rows)) if rows else missing.append("%s: no rows this week" % name)
    slug, cfg = idream_page()
    if cfg:
        write(os.path.join(out, "idream-page.json"), json.dumps(cfg, indent=1, ensure_ascii=False))
        if os.path.exists(os.path.join(PAGES, slug, "page.md")):
            with open(os.path.join(PAGES, slug, "page.md")) as f:
                write(os.path.join(out, "idream-report.md"), f.read())
    else:
        missing.append("idream-page.json: no weekly page is waiting")
    notes = []
    for path in sorted(glob.glob(os.path.join(G, "handoffs/tags/*.md"))):
        with open(path) as f:
            body = f.read()
        after = re.search(r"^after: (\S+)", body, re.M)
        if not after or after.group(1) <= day:
            notes.append("## %s\n\n%s" % (path, body))
    write(os.path.join(out, "owner-notes.md"), "\n\n".join(notes) or "No notes are due.\n")
    repos = ["%s\n%s" % (r, call("git", "-C", r, "status", "-sb", "--untracked-files=no").stdout[:1500])
             for r in (G, HOME + "/Code/Claude/i-dream", HOME + "/Code/Claude/its-my-config")]
    write(os.path.join(out, "repos.txt"), "\n\n".join(repos))
    return out, missing


# The one careful read

def ask_model(folder, missing):
    """Run the reviewer and return (its answer, dollars spent). It has file reading and nothing else."""
    with open(BRIEF) as f:
        prompt = f.read().replace("{folder}", folder).replace("{missing}", "\n".join("- " + m for m in missing) or "- nothing")
    cmd = ["claude", "-p", "--restricted", "--strict-mcp-config", "--tools", "Read,Glob,Grep", "--add-dir", HOME + "/Code", "--add-dir", G,
           "--model", MODEL, "--max-budget-usd", SPEND_CAP, "--output-format", "json", "--json-schema", json.dumps(SCHEMA)]
    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
    p = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=TIME_CAP, cwd=G, env=env)
    try:
        out = json.loads(p.stdout)
    except ValueError:
        raise RuntimeError((p.stderr or p.stdout).strip()[-300:] or "no answer")
    last = out[-1] if isinstance(out, list) else out
    write(os.path.join(folder, "model-call.json"), json.dumps(last, indent=1))
    answer = last.get("structured_output")
    if last.get("is_error") or not isinstance(answer, dict):
        raise RuntimeError("%s after $%.2f" % (last.get("subtype") or "no answer", last.get("total_cost_usd") or 0))
    return answer, last.get("total_cost_usd") or 0


# Keeping only what holds up

def real_files(paths):
    """The evidence that points at something that exists. A line number after a colon is allowed."""
    return [p for p in paths if os.path.exists(os.path.expanduser(re.sub(r":[\d,-]+$", "", p.strip())))]


def open_items():
    """Ids on the backlog that are still open."""
    out = set()
    try:
        with open(os.path.join(G, "proposals.jsonl")) as f:
            for line in f:
                row = json.loads(line) if line.strip() else {}
                if row.get("status") == "open":
                    out.add(row.get("id"))
    except (OSError, ValueError):
        pass
    return out


def sift(answer, still_open, page):
    """(the parts that can be trusted, why each of the others was dropped)."""
    good, dropped = {"summary": answer["summary"], "cards": [], "corrections": [], "shipped": [], "notes": []}, []
    for c in answer["cards"][:MOST_CARDS]:
        opts = c["options"]
        why = None
        if not real_files(c["evidence"]):
            why = "no evidence file exists"
        elif not 2 <= len(opts) <= 4 or sum(o["recommended"] for o in opts) != 1:
            why = "needs two to four options and one recommendation"
        elif any(o["act"] in ("close", "reject") and o.get("id") not in still_open for o in opts):
            why = "it would close an item that is not open"
        elif any(o["act"] in ("file", "agent") and not (o.get("title") and o.get("body")) for o in opts):
            why = "an option has no title or text to file"
        if why:
            dropped.append("%s (%s)" % (c["question"], why))
        else:
            good["cards"].append({**c, "evidence": real_files(c["evidence"])})
    dropped += ["%s (over the limit of %d questions)" % (c["question"], MOST_CARDS) for c in answer["cards"][MOST_CARDS:]]
    known = {str(x["id"]): x for x in (page or {}).get("decisions", []) + (page or {}).get("sections", [])}
    for c in answer["corrections"]:
        card = known.get(c["card"])
        codes = [o["code"] for o in (card or {}).get("options", [])]
        if not card or (c.get("recommend") and codes and c["recommend"] not in codes):
            dropped.append("correction to card %s (no such card or option)" % c["card"])
        else:
            good["corrections"].append(c)
    for s in answer["shipped"]:
        if s["id"] in still_open and real_files(s["evidence"]) and len(good["shipped"]) < MOST_CLOSED:
            good["shipped"].append({**s, "evidence": real_files(s["evidence"])})
        else:
            dropped.append("closing %s (not open, over the limit, or its evidence is not there)" % s["id"])
    tags = os.path.join(G, "handoffs/tags") + "/"
    for n in answer["notes"]:
        if n["file"].startswith(tags) and os.path.exists(n["file"]):
            good["notes"].append(n)
        else:
            dropped.append("note %s (no such file)" % n["file"])
    return good, dropped


# The page

def own_steps(folder):
    """The small changes agents made on their own this week, as one card that needs no model to write."""
    lines = []
    try:
        with open(os.path.join(folder, "own-steps.jsonl")) as f:
            for row in map(json.loads, f):
                lines.append("- %s (%s, %s). Undo: %s" % (row["what"].rstrip("."), row.get("project") or "no project", row["ts"][:10], row["undo"]))
    except (OSError, ValueError, KeyError):
        pass
    if not lines:
        return None
    return {"id": OWN, "title": "%d small change%s made without asking you" % (len(lines), "" if len(lines) == 1 else "s"),
            "read": "Each one is undone in one step. Name any you would rather be asked about.\n" + "\n".join(lines)}


def build_page(good, at, slug, cfg, own=None):
    """Add the review's questions to i-dream's page, or to a page of their own. Returns (slug, config)."""
    if not cfg:
        slug = "tuesday-review-" + at.strftime("%Y%m%d")
        cfg = {"title": "Tuesday review, %s" % at.strftime("%-d %B"), "storageKey": slug, "copyHeader": slug.replace("-", " "),
               "origin": {"session": "gcc-daily", "project": "~/.claude", "topic": "Tuesday review", "created": at.isoformat(timespec="seconds")},
               "groups": {}, "decisions": [], "sections": []}
    cards = {str(x["id"]): x for x in cfg["decisions"] + cfg["sections"]}
    for c in good["corrections"]:
        card = cards[c["card"]]
        card["context" if "options" in card else "read"] = c["context"]
        if c.get("recommend") and "options" in card:
            for o in card["options"]:
                o.pop("rec", None)
                if o["code"] == c["recommend"]:
                    o["rec"] = True
    ours = []
    for i, c in enumerate(good["cards"], 1):
        ours.append({"id": "W%d" % i, "question": c["question"],
                     "context": "%s\nEvidence: %s" % (c["context"], " , ".join(c["evidence"])),
                     "options": [{"code": "abcd"[n], "label": o["label"], **({"rec": True} if o["recommended"] else {})} for n, o in enumerate(c["options"])]})
    cfg["decisions"] = ours + [d for d in cfg["decisions"] if not str(d["id"]).startswith("W")]
    cfg["sections"] = [s for s in cfg["sections"] if s["id"] != OWN] + ([own] if own else [])
    write_up = os.path.join(STATE, at.date().isoformat(), "review.md")
    start = "%s Untouched means the drafted answer. W questions come from the Tuesday review. The full review: file://%s ." % (good["summary"], write_up)
    cfg["intro"] = start + (" " + cfg["intro"] if cfg.get("intro") and "The full review:" not in cfg["intro"] else "")
    return slug, cfg


def write_up(good, dropped, missing, spent, closed):
    out = ["# Tuesday review", "", good["summary"], "", "The review cost $%.2f." % spent, ""]
    if good["cards"]:
        out += ["## Questions for you", ""]
        for i, c in enumerate(good["cards"], 1):
            out += ["**W%d. %s** %s" % (i, c["question"], c["context"]), ""] + ["- `%s`" % e for e in c["evidence"]] + [""]
    if closed:
        out += ["## Closed, because it already shipped", ""]
        out += ["- `%s`: %s  \n  Undo: `python3 ~/.claude/scripts/daily-run/tuesday-review.py reopen %s`" % (s["id"], s["what"], s["id"]) for s in closed] + [""]
    if good["notes"]:
        out += ["## Your notes for this week", ""] + ["- `%s`: %s" % (n["file"], n["finding"]) for n in good["notes"]] + [""]
    if good["corrections"]:
        out += ["## Cards corrected on i-dream's page", ""] + ["- %s: %s" % (c["card"], c["context"]) for c in good["corrections"]] + [""]
    if missing:
        out += ["## Not available this week", ""] + ["- " + m for m in missing] + [""]
    if dropped:
        out += ["## Left out, because it could not be confirmed", ""] + ["- " + d for d in dropped] + [""]
    return "\n".join(out)


def tell(title, body, key):
    r = call(sys.executable, INBOX, "add", title, "--key", key, "--source", "gcc-daily", "--body=" + body)
    if r.returncode:
        print("the inbox did not take the message: " + (r.stderr or r.stdout).strip()[:200], file=sys.stderr)


def cmd_run(dry=False, model=ask_model):
    at = today()
    folder, missing = gather(at)
    done = read_json(os.path.join(folder, "review.json"), None)
    if done:
        print("today's review is already made: " + done["url"])
        report("ok", "done", "already made")
        return 0
    if dry:
        print("%s\n%s" % (folder, "\n".join("  missing " + m for m in missing)))
        return 0
    wait = call(DAILY, "may-spend")
    if wait.returncode == 1:
        report("ok", "held", wait.stdout.strip())
        print("held: " + wait.stdout.strip())
        return 0
    try:
        answer, spent = model(folder, missing)
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as e:
        report("failed", "model_error", str(e)[:200])
        print("the review failed: %s" % str(e)[:300], file=sys.stderr)
        return 1
    write(os.path.join(folder, "answer.json"), json.dumps(answer, indent=1, ensure_ascii=False))
    slug, cfg = idream_page()
    good, dropped = sift(answer, open_items(), cfg)
    closed = []
    for s in good["shipped"]:
        r = call("bash", PROPOSE, "done", s["id"], "Already shipped, found by the Tuesday review: %s Evidence: %s" % (s["what"], ", ".join(s["evidence"])))
        if r.returncode == 0:
            closed.append(s)
        else:
            dropped.append("closing %s (%s)" % (s["id"], (r.stderr or r.stdout).strip()[:120]))
    slug, cfg = build_page(good, at, slug, cfg, own_steps(folder))
    write(os.path.join(folder, "review.md"), write_up(good, dropped, missing, spent, closed))
    write(os.path.join(PAGES, slug, "config.json"), json.dumps(cfg, indent=1, ensure_ascii=False))
    check = call("bash", PAGE_TOOL, "check", slug)
    call("bash", PAGE_TOOL, "pending", "add", slug)
    url = "file://%s/%s/" % (PAGES, slug)
    write(os.path.join(folder, "review.json"), json.dumps({"slug": slug, "url": url, "spent": spent, "cards": good["cards"], "notes": good["notes"],
                                                           "applied": False}, indent=1, ensure_ascii=False))
    count = len(cfg["decisions"]) + len(cfg["sections"])
    broken = check.returncode != 0 and "ok  config" not in check.stdout
    # An inbox body is the command `zterminal inbox run` starts; the summary lives in review.md.
    tell("Tuesday review: %d to answer" % count, "open %s" % url, "tuesday-review-" + at.date().isoformat())
    detail = "%d questions, %d closed, $%.2f" % (count, len(closed), spent)
    report("failed" if broken else "ok", "page_broken" if broken else "done", (check.stdout + check.stderr).strip()[-200:] if broken else detail)
    print(detail + "\n" + url)
    return 1 if broken else 0


# The owner's answers

def answer_text(slug):
    """What the owner submitted, or None. i-dream keeps its own copy once it has read its page."""
    if slug.startswith("idream-reader-"):
        path = os.path.join(G, "i-dream/reader/runs", slug[len("idream-reader-"):], "answer.txt")
        if os.path.exists(path):
            with open(path) as f:
                return f.read()
        return None      # i-dream reads the answer first, so both always act on the same one
    r = call("bash", PAGE_TOOL, "answer", slug, "--consume")
    return r.stdout if r.returncode == 0 else None


def act(option, card, note):
    """Do what one picked option says. Returns a line for the record."""
    extra = " Owner's note: %s" % note if note else ""
    kind = option["act"]
    if kind in ("close", "reject"):
        r = call("bash", PROPOSE, "done" if kind == "close" else "reject", option["id"], "Owner's answer on the Tuesday review: %s.%s" % (option["label"], extra))
    elif kind == "file":
        r = call("bash", PROPOSE, "add", "--title", option["title"], "--body", option["body"] + extra + " Evidence: " + ", ".join(card["evidence"]), "--tags", "src:tuesday-review")
    elif kind == "agent":
        r = call("bash", HANDOFF, "tag", option["body"] + extra, "--title", option["title"], "--kind", "do", "--domain", "gcc")
    elif note:
        r = call("bash", PROPOSE, "add", "--title", "Owner's note: " + card["question"][:90], "--body", note + " (on: %s)" % card["context"], "--tags", "src:tuesday-review")
    else:
        return "nothing to do"
    return (r.stdout or r.stderr).strip().splitlines()[-1][:160] if (r.stdout or r.stderr).strip() else ("done" if r.returncode == 0 else "failed")


# The line each kind of answer starts with (dp-core.ts, compose). Whatever stands between two of them is more of the first.
STARTS = re.compile(r"^(?:[A-Za-z]\w* note: |[\w-]+: (?:agree|DISAGREE)\b|[\w-]+ text: |notes:$|all items: agree as drafted$)")


def remarks(text):
    """What the owner wrote beside each question or card, every line of it: {"W1 note": ..., "own-steps": ...}."""
    out, key = {}, None
    for line in text.split("\n"):
        if STARTS.match(line):
            key, _, first = line.partition(":")
            out[key] = first.strip()
        elif key:
            out[key] += "\n" + line
    return {k: v.strip() for k, v in out.items()}


def cmd_apply():
    """Act on every review whose answer is in. A review is acted on once."""
    acted = waiting = 0
    for path in sorted(glob.glob(os.path.join(STATE, "*/review.json"))):
        rev = read_json(path, {})
        if rev.get("applied"):
            continue
        text = answer_text(rev["slug"])
        if text is None:
            waiting += 1
            continue
        picks = dict(re.findall(r"\b(W\d+)([a-d])\b", text))
        said = remarks(text)
        notes = {k[:-len(" note")]: v for k, v in said.items() if k.endswith(" note")}
        results = rev.setdefault("results", {})
        for i, card in enumerate(rev["cards"], 1):
            key = "W%d" % i
            if key in results:
                continue
            code = picks.get(key)
            option = card["options"]["abcd".index(code)] if code and "abcd".index(code) < len(card["options"]) else next(o for o in card["options"] if o["recommended"])
            results[key] = "%s: %s" % (option["label"], act(option, card, notes.get(key)))
            write(path, json.dumps(rev, indent=1, ensure_ascii=False))     # after each, so a cut-off run never files one twice
            acted += 1
        said_own = re.sub(r"^agree(?:: |$)", "", said.get(OWN, "")).strip()
        if said_own and OWN not in results:
            results[OWN] = act({"act": "agent", "title": "Owner on the small changes agents make", "body":
                                "Turn this into the rule in rules/never-halt-on-authority-you-hold.md, and undo any change it names."}, {}, said_own)
            write(path, json.dumps(rev, indent=1, ensure_ascii=False))
        for n in rev["notes"]:
            if os.path.exists(n["file"]):
                call("bash", HANDOFF, "close-tag", n["file"], n["finding"])
        rev["applied"] = True
        write(path, json.dumps(rev, indent=1, ensure_ascii=False))
    line = "%d answers acted on" % acted + (", %d pages still with you" % waiting if waiting else "")
    print(line)
    report("ok", "done", line if acted or waiting else "")
    return 0


def cmd_reopen(pid):
    old = None
    with open(os.path.join(G, "proposals.jsonl")) as f:
        for line in f:
            row = json.loads(line) if line.strip() else {}
            if row.get("id") == pid:
                old = row
    if not old or old.get("status") == "open":
        raise SystemExit("tuesday-review: %s is %s" % (pid, "already open" if old else "not on the backlog"))
    r = call("bash", PROPOSE, "add", "--allow-duplicate", "--title", old["title"], "--body", "Reopened from %s. %s" % (pid, old.get("body", "")), "--tags", "reopened")
    print((r.stdout or r.stderr).strip())
    return r.returncode


def main(argv):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("gather")
    sub.add_parser("run").add_argument("--dry-run", action="store_true")
    sub.add_parser("apply")
    sub.add_parser("reopen").add_argument("id")
    a = p.parse_args(argv)
    if a.cmd == "apply":
        return cmd_apply()
    if a.cmd == "reopen":
        return cmd_reopen(a.id)
    return cmd_run(dry=a.cmd == "gather" or a.dry_run)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
