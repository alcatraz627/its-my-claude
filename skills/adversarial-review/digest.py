#!/usr/bin/env python3
"""The short form of an adversarial-review indictment, for pasting into a reply.

The full findings table runs to six columns of proof and does not survive a
terminal. This prints what the owner reads first: the report's own verdict
lines, then one row per finding in the report's order, each holding the
claim numbers it refutes and the opening sentences of its "what is actually
broken" cell, cut at a word if long.
Every word is lifted from the report, so the summary cannot soften or drop a
finding; the full table stays in the file, linked on the last line. The last two
columns, `checked` and `action`, print empty: whoever did the work fills them in.

Findings are read from every ranked table under a findings heading, or, when a
report has none, from its numbered `### 1.` headings or `1. **High · ...**` items. The number of rows is
checked against `findings=N` on the report's Coverage line: a difference prints
both numbers and exits 1, as does a report where neither can be read.

Usage: digest.py <indictment.md>
"""
import os
import re
import sys

MAX = 200
MIN = 60


# The column that says what is wrong goes by many names across real reports.
WHAT = re.compile(r"broken|breaks|broke\b|wrong|worse|missing|defect|failure|cost and proof|^findings?$")
# A numbered finding written as a heading: `### 1. Medium: the title`.
NUMBERED = re.compile(r"^###\s+(\d+)[.)]\s+(?:(critical|high|medium|low)\b\W*)?(.+)", re.I)


# A numbered finding written as a list item: `1. **High · EXECUTED — the title.** the rest`.
LISTED = re.compile(r"^(\d+)\.\s+\*\*(?:Critical|High|Medium|Low)\s*·\s*(\w+)\s*[—:-]\s*(.+?)\*\*")


def cells(line):
    """A table row's cells. A pipe that is escaped or inside backticks is part of its cell."""
    masked = re.sub(r"`[^`]*`", lambda m: m.group().replace("|", "\0"), line.strip())
    parts = re.split(r"(?<!\\)\|", masked.strip("|"))
    return [p.replace("\0", "|").replace("\\|", "|").strip() for p in parts]


def columns(header):
    """Which columns hold the rank and the defect, or None for a table that is not a list of findings."""
    names = [re.sub(r"[*_`]", "", h).strip().lower() for h in header]
    rank = next((i for i, h in enumerate(names) if h in ("rank", "#")), None)
    what = next((i for i, h in enumerate(names) if WHAT.search(h)), None)
    if rank is None or what is None:
        return None
    evidence = next((i for i, h in enumerate(names) if h == "evidence"), None)
    claim = next((i for i, h in enumerate(names) if "claim" in h and i != what), None)
    return rank, what, evidence, claim


def read(lines):
    """Every finding in the report, as (rank, evidence, claim cell, defect), with the failed attacks."""
    table_rows, headed_rows, listed_rows, section = [], [], [], ""
    cols, in_table, fenced = None, False, False
    failed = unconfirmed = 0
    for l in lines:
        if l.lstrip().startswith("```"):
            fenced = not fenced
        if fenced:
            continue
        if not l.startswith("|"):
            in_table = False
        if l.startswith("## "):
            section = l.lower()
        # A findings section, not the later one that re-checks an earlier round's findings.
        ours = "finding" in section and "re-derived" not in section
        if ours and l.startswith("|"):
            c = cells(l)
            if not in_table:
                in_table, cols = True, columns(c)
            elif cols and not set(l.replace("|", "").strip()) <= set("-: "):
                c += [""] * (max(i for i in cols if i is not None) + 1 - len(c))
                rank, what, evidence, claim = (c[i] if i is not None else "" for i in cols)
                table_rows.append((rank, evidence, claim, what))
        elif ours and NUMBERED.match(l):
            n, severity, title = NUMBERED.match(l).groups()
            headed_rows.append((n, severity or "", "", title.strip()))
        elif LISTED.match(l):
            n, evidence, title = LISTED.match(l).groups()
            listed_rows.append((n, evidence, "", title))
        elif "failed attacks" in section and l.startswith("- "):
            failed += 1
            unconfirmed += "UNCONFIRMED" in l
    # A report with both lists them in the table and then explains each under a heading.
    return table_rows or headed_rows or listed_rows, failed, unconfirmed


def lead(text):
    """The prosecutor's opening sentences, enough to stand alone, cut at a word if long."""
    text = re.sub(r"\*\*|(?<!\w)\*(?!\s)|(?<!\s)\*(?!\w)", "", text)
    ends = [m.start() for m in re.finditer(r"(?<=[a-z0-9)`\"'%])\.\s+(?=[A-Z`\"*(])", text)]
    s = text.rstrip(".")
    for e in ends:
        # A short opener ("A3 targets the wrong place") needs the sentence that says why.
        if e >= MIN:
            s = text[:e]
            break
    if len(s) > MAX:
        s = s[:MAX].rsplit(" ", 1)[0].rstrip(",;:.") + " …"
    return s.replace("|", "\\|")


def claim_ids(text):
    m = re.match(r"\s*((?:#\d+[,\s]*)+)", text)
    return m.group(1).strip(" ,") if m else "-"


def main():
    if len(sys.argv) != 2:
        print("usage: digest.py <indictment.md>", file=sys.stderr)
        return 2
    path = os.path.abspath(sys.argv[1])
    lines = open(path, encoding="utf-8").read().splitlines()
    head = [l for l in lines[:12] if l.startswith("**Prior:**") or l.startswith("**Claims ledger:**")]

    rows, failed, unconfirmed = read(lines)
    stated = re.findall(r"Coverage:.*?\bfindings\s*=\s*(\d+)", "\n".join(lines))
    stated = int(stated[-1]) if stated else None

    out = list(head)
    status = 0
    if stated is not None and stated != len(rows):
        status = 1
        out += ["", f"MISMATCH: the report says findings={stated}, this summary holds {len(rows)}. Read the report."]
    elif stated is None and not rows:
        status = 1
        out += ["", "No findings could be read, and the report gives no findings= count. Read the report."]
    if rows:
        out += ["", "| # | evidence | refutes | what is broken | checked | action |", "|---|---|---|---|---|---|"]
        for rank, evidence, claim, what in rows:
            out.append(f"| {rank or '?'} | {evidence or '?'} | {claim_ids(claim)} | {lead(what)} |  |  |")
    elif status == 0:
        out += ["", "No findings."]
    if failed:
        held = failed - unconfirmed
        out += ["", f"{held} attack(s) did not land; {unconfirmed} could not be checked (UNCONFIRMED)."]
    out += ["", "Full findings with proof:", path]
    print("\n".join(out))
    return status


if __name__ == "__main__":
    sys.exit(main())
