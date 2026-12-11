"""Turns a numbered multi-tab design doc into docs portal pages, one page per tab.

  python3 portal_split.py <doc.md> <out_dir> --slug <url-slug> --title "<cover page title>"
                          [--summaries summaries.json] [--status proposed]

The Cover becomes index.md and every other tab NN-<slug>.md, each with the portal's
frontmatter. A link to a heading in another tab becomes /plans/<slug>/<page>/#anchor;
date and person chips become plain text and a bold name. Summaries come from the
optional JSON map of tab title to summary, else the tab's first sentence of prose.
"""
import argparse
import datetime
import json
import re
from pathlib import Path

# The portal accepts these topics; a tab's title picks one by keyword, else overview.
TOPICS = [("glossary", "terms"), ("operation", "runbook"), ("runbook", "runbook"),
          ("integration", "api"), ("code", "api"), ("api", "api"),
          ("adoption", "connections"), ("proposal", "decisions"), ("trade", "decisions"),
          ("wave", "decisions"), ("plan", "decisions"), ("architecture", "how-it-works"),
          ("data model", "how-it-works"), ("flow", "how-it-works"), ("mail", "how-it-works")]


def slug(text):
    return re.sub(r"[^\w\- ]", "", text.strip().lower()).replace(" ", "-")


def first_sentence(lines):
    """The first sentence of ordinary prose in a tab, for its summary."""
    fence = False
    for l in lines[1:]:
        if l.startswith("```"): fence = not fence; continue
        if fence or not l.strip() or l.startswith(("#", "-", "|", "Sections in this tab", ">", "!", "Written by")) or re.match(r"^\d+\. ", l):
            continue
        text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", l).replace("`", "").replace("**", "")
        return re.split(r"(?<=\.)\s", text, maxsplit=1)[0][:200]
    return ""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("doc"); ap.add_argument("out")
    ap.add_argument("--slug", required=True); ap.add_argument("--title", required=True)
    ap.add_argument("--summaries"); ap.add_argument("--status", default="proposed")
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    text = Path(a.doc).read_text()
    text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)
    text = re.sub(r"^<!-- sessions:.*-->\n", "", text, flags=re.M)
    summaries = json.loads(Path(a.summaries).read_text()) if a.summaries else {}

    tabs, fence = [], False
    for l in text.split("\n"):
        if l.startswith("```"): fence = not fence
        m = None if fence else re.match(r"^# (\d+)\. (.+)$", l)
        if m:
            tabs.append({"num": int(m.group(1)), "title": m.group(2), "lines": [l]})
        elif tabs:
            tabs[-1]["lines"].append(l)
    for tb in tabs:
        if tb["num"] == 1:
            tb["file"], tb["url"] = "index.md", f"/plans/{a.slug}/"
        else:
            tb["file"] = "%02d-%s.md" % (tb["num"], slug(tb["title"]))
            tb["url"] = f"/plans/{a.slug}/{tb['file'][:-3]}/"

    owner = {}
    for i, tb in enumerate(tabs):
        seen, fence = {}, False
        for l in tb["lines"]:
            if l.startswith("```"): fence = not fence; continue
            m = None if fence else re.match(r"^#{1,4} (.+)$", l)
            if m:
                s = slug(m.group(1)); n = seen.get(s, 0); seen[s] = n + 1
                owner.setdefault(s if n == 0 else f"{s}-{n}", i)

    today = datetime.date.today().isoformat()
    for i, tb in enumerate(tabs):
        def sub(m):
            j = owner.get(m.group(2))
            return m.group(0) if j is None or j == i else f"[{m.group(1)}]({tabs[j]['url']}#{m.group(2)})"
        body, fence = [], False
        for l in tb["lines"]:
            if l.startswith("```"): fence = not fence
            body.append(l if fence else re.sub(r"\[([^\]]+)\]\(#([^)]+)\)", sub, l))
        body = "\n".join(body).strip() + "\n"
        body = re.sub(r"\[([^\]]+)\]\(date:[^)]+\)", r"\1", body)
        body = re.sub(r"\[([^\]]+)\]\(mailto:[^)]+\)", r"**\1**", body)
        if tb["num"] == 1:
            body = body.split("\n", 1)[1].lstrip("\n")
        title = a.title if tb["num"] == 1 else f"{tb['num']}. {tb['title']}"
        summary = summaries.get(tb["title"])
        if not summary:
            summary = first_sentence(tb["lines"])
            print(f"  WARNING: no summary for {tb['title']!r} in --summaries; used its first sentence: {summary!r}")
        topic = "overview" if tb["num"] == 1 else next((t for k, t in TOPICS if k in tb["title"].lower()), "overview")
        fm = (f'---\ntitle: "{title}"\nsummary: "{summary.replace(chr(34), chr(39))}"\nkind: plan\nstatus: {a.status}\n'
              f'reader: {"anyone" if tb["num"] <= 2 else "engineer"}\ntopic: {topic}\nlast_updated: {today}\n---\n\n')
        (out / tb["file"]).write_text(fm + body)
        print(tb["file"])


if __name__ == "__main__":
    main()
