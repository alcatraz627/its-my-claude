#!/usr/bin/env python3
"""Tells you when the chat plugin has fallen behind the config it was ported from.

Each chat skill is a condensed copy of one or more source files in ~/.claude. When a
source changes, the copy goes stale silently. This check records a fingerprint of each
skill's sources (SOURCES.tsv), and on every run reports skills whose sources moved,
source files the plugin has never decided about, malformed descriptions, and text that
must not reach a public repo.

Usage:
  drift-check.py [check] [--json]   report; exits 1 if anything needs attention
  drift-check.py ack SKILL|--all    after reading the source change, record it as reviewed
It runs only when asked. Nothing schedules it. It lives in maint/, not bin/, because
Claude Code puts a plugin's bin/ on every installer's PATH, and this check only
makes sense on the machine that holds the source config.
"""
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
GCC = PLUGIN.parents[1]
SOURCES = PLUGIN / "SOURCES.tsv"
INVENTORY = PLUGIN / "INVENTORY.md"
README = PLUGIN / "README.md"
# Kept outside the repo on purpose: a list of private names in a public repo leaks them.
DENY = Path(os.environ.get("GCC_CHAT_DENY", Path.home() / ".config" / "gcc-chat" / "deny.txt"))
DESC_MAX = 200
BODY_MAX = 160
# Words that mean a skill still leans on the local config a chat user does not have.
LOCAL_LEAK = re.compile(r"~/\.claude|/Users/\w|scripts/hooks|\b(core-dump|atone|kanban|WAL)\b")
# Source folders whose every entry should be either ported or ruled out in INVENTORY.md.
SOURCE_DIRS = {"rules": "*.md", "conventions": "*.md", "personas": "*.md", "skills": "*/SKILL.md"}
NOT_ENTRIES = {"README", "00-index", "runtime-notes", "shared", "BUILD_LOG"}


def fingerprint(paths):
    """One hash over all of a skill's source files, so a change in any of them shows."""
    h = hashlib.sha256()
    for rel in paths:
        p = GCC / rel
        h.update(rel.encode())
        h.update(p.read_bytes() if p.is_file() else b"MISSING")
    return h.hexdigest()[:16]


def read_sources():
    rows = []
    if not SOURCES.exists():
        return rows
    for line in SOURCES.read_text().splitlines():
        if not line.strip() or line.startswith("#") or line.startswith("skill\t"):
            continue
        parts = line.split("\t")
        parts += [""] * (4 - len(parts))
        rows.append({"skill": parts[0], "sources": [s for s in parts[1].split(",") if s],
                     "hash": parts[2], "reviewed": parts[3]})
    return rows


def write_sources(rows):
    out = ["# Each chat skill, the ~/.claude files it was condensed from, their fingerprint when last reviewed.",
           "# Update with: drift-check.py ack SKILL", "skill\tsources\tsrc_hash\treviewed"]
    out += ["\t".join([r["skill"], ",".join(r["sources"]), r["hash"], r["reviewed"]]) for r in rows]
    SOURCES.write_text("\n".join(out) + "\n")


def frontmatter(text):
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    fields = {}
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                fields[k.strip()] = v.strip()
    return fields, text[m.end():] if m else text


def inspect():
    checks = []
    add = lambda name, ok, detail: checks.append({"name": name, "ok": ok, "detail": detail})
    rows = read_sources()
    listed = {r["skill"] for r in rows}
    skills = sorted(p.parent.name for p in (PLUGIN / "skills").glob("*/SKILL.md"))

    for r in rows:
        missing = [s for s in r["sources"] if not (GCC / s).exists()]
        if missing:
            add("source-missing:" + r["skill"], False, "gone from ~/.claude: " + ", ".join(missing))
        now = fingerprint(r["sources"])
        if r["hash"] != now:
            log = subprocess.run(["git", "-C", str(GCC), "log", "-3", "--format=%h %ad %s", "--date=short", "--"]
                                 + r["sources"], capture_output=True, text=True).stdout.strip()
            add("stale:" + r["skill"], False, (log.replace("\n", " | ") or "changed, no commit yet")
                + ". Port the change, or run: drift-check.py ack " + r["skill"])
    for s in skills:
        if s not in listed:
            add("no-sources-row:" + s, False, "add a SOURCES.tsv row naming what it was condensed from")

    inventory = INVENTORY.read_text() if INVENTORY.exists() else ""
    unlisted = []
    for folder, pattern in SOURCE_DIRS.items():
        for p in sorted((GCC / folder).glob(pattern)):
            name = p.parent.name if pattern.endswith("SKILL.md") else p.stem
            if name not in NOT_ENTRIES and "`%s`" % name not in inventory:
                unlisted.append("%s/%s" % (folder, name))
    add("inventory", not unlisted, ("no INVENTORY row: " + ", ".join(unlisted)) if unlisted else "every source has a row")

    for s in skills:
        text = (PLUGIN / "skills" / s / "SKILL.md").read_text()
        fields, body = frontmatter(text)
        desc = fields.get("description", "")
        if fields.get("name") != s:
            add("name:" + s, False, "frontmatter name %r is not the folder name" % fields.get("name"))
        if not desc or len(desc) > DESC_MAX:
            add("description:" + s, False, "%d characters, limit %d" % (len(desc), DESC_MAX))
        lines = body.strip().count("\n") + 1
        if lines > BODY_MAX:
            add("body:" + s, False, "%d lines, limit %d" % (lines, BODY_MAX))

    share = GCC / "SHARE.md"
    if share.exists():
        text = share.read_text()
        tracked = set(subprocess.run(["git", "-C", str(GCC), "ls-files"], capture_output=True, text=True).stdout.split("\n"))
        broken = []
        for path in re.findall(r"its-my-claude/(?:main|tree/main)/([^)\s#]+)", text):
            path = path.rstrip("/")
            if path not in tracked and not any(t.startswith(path + "/") for t in tracked):
                broken.append(path)
        # GitHub's heading anchor: lowercase, spaces to hyphens, most punctuation dropped.
        anchors = {re.sub(r"[^a-z0-9 -]", "", h.lower()).replace(" ", "-") for h in re.findall(r"^## (.+)$", text, re.M)}
        broken += ["#" + a for a in re.findall(r"\]\(#([^)]+)\)", text) if a not in anchors]
        add("share-links", not broken, ("not in the pushed repo or no such heading: " + ", ".join(broken)) if broken
            else "every link resolves")

    m = re.search(r"All (\d+)\s+skills", README.read_text()) if README.exists() else None
    add("readme-count", bool(m) and int(m.group(1)) == len(skills),
        "README says %s, folder has %d" % (m.group(1) if m else "nothing", len(skills)))

    leaks, denied = [], []
    deny = [w.strip() for w in DENY.read_text().splitlines() if w.strip()] if DENY.exists() else []
    for p in sorted(PLUGIN.rglob("*")):
        if not p.is_file() or "maint" in p.relative_to(PLUGIN).parts or p.suffix not in (".md", ".html", ".css", ".py", ".txt", ".json"):
            continue
        if p.name in ("INVENTORY.md", "SOURCES.tsv", "README.md"):
            continue
        text = p.read_text(errors="replace")
        rel = str(p.relative_to(PLUGIN))
        if LOCAL_LEAK.search(text):
            leaks.append(rel)
        for w in deny:
            if re.search(r"\b%s\b" % re.escape(w), text, re.I):
                denied.append("%s (%s)" % (rel, w))
    add("local-leak", not leaks, ("mentions the local config: " + ", ".join(leaks)) if leaks else "clean")
    add("private-names", not denied, ("private name found: " + ", ".join(denied)) if denied
        else ("clean" if deny else "skipped: no deny list at %s" % DENY))
    return checks


def ack(target):
    rows = read_sources()
    hit = False
    for r in rows:
        if target in ("--all", r["skill"]):
            r["hash"], r["reviewed"], hit = fingerprint(r["sources"]), dt.date.today().isoformat(), True
    if not hit:
        print("no SOURCES.tsv row for %s" % target)
        return 1
    write_sources(rows)
    print("recorded as reviewed: %s" % target)
    return 0


def main(argv):
    if argv and argv[0] == "ack":
        return ack(argv[1] if len(argv) > 1 else "")
    checks = inspect()
    bad = [c for c in checks if not c["ok"]]
    if "--json" in argv:
        print(json.dumps({"ok": not bad, "checks": checks}, indent=2))
    else:
        for c in checks:
            if not c["ok"] or c["name"] in ("inventory", "readme-count", "local-leak", "private-names", "share-links"):
                print("%-4s %-28s %s" % ("ok" if c["ok"] else "FAIL", c["name"], c["detail"]))
        print("%d checks, %d need attention" % (len(checks), len(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
