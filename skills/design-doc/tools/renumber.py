"""Renumbers a numbered design doc in place after sections were added or moved, keeps
every existing link pointing at the same heading, resolves [[Tab › Title]]
placeholders, and adds a linked list of sections under each tab heading.

Schema: "# N. Tab", "## N.M Section", "### N.M.K Subsection", "####" unnumbered.
Slugs follow GitHub's rule, which better-file-browser now shares.
"""
import re
import sys

P = sys.argv[1]
lines = open(P).read().split("\n")
NUM = re.compile(r"^\d+(?:\.\d+)*\.?\s+")


def gh_slug(text, seen):
    s = re.sub(r"[^\w\- ]", "", text.strip().lower()).replace(" ", "-")
    n = seen.get(s, 0)
    seen[s] = n + 1
    return s if n == 0 else "%s-%d" % (s, n)


def in_code_mask(ls):
    mask, fence = [], False
    for l in ls:
        if l.startswith("```"):
            mask.append(True)
            fence = not fence
        else:
            mask.append(fence)
    return mask


# Drop the section lists added on a previous run: the label, a blank line,
# then its bullets.
kept, skip = [], False
for l in lines:
    if l == "Sections in this tab:":
        skip = True
        if kept and kept[-1] == "":
            kept.pop()
        continue
    if skip and (l == "" or l.startswith("- [")):
        continue
    skip = False
    kept.append(l)
lines = kept
code = in_code_mask(lines)

old_seen, new_seen = {}, {}
counters = [0, 0, 0]
old_to_new = {}      # old slug -> (new slug, old shown text, new shown text)
index = {}           # (tab, title) -> (num, slug)
dupes = set()
tab_sections = {}    # tab line index -> [(num, title, slug)]
tab, tab_line = None, None
for i, l in enumerate(lines):
    if code[i]:
        continue
    m = re.match(r"^(#{1,4}) (.+)$", l)
    if not m:
        continue
    lvl, text = len(m.group(1)), m.group(2)
    old_slug = gh_slug(text, old_seen)
    title = NUM.sub("", text)
    if lvl == 4:
        new_text = title
    else:
        counters[lvl - 1] += 1
        for d in range(lvl, 3):
            counters[d] = 0
        num = "%d." % counters[0] if lvl == 1 else ".".join(str(c) for c in counters[:lvl])
        new_text = "%s %s" % (num, title)
    new_slug = gh_slug(new_text, new_seen)
    lines[i] = "#" * lvl + " " + new_text
    old_to_new[old_slug] = (new_slug, text, new_text)
    if lvl == 1:
        tab, tab_line = title, i
        tab_sections[i] = []
        key = (tab, None)
    else:
        key = (tab, title)
        if lvl == 2:
            tab_sections[tab_line].append((new_text, new_slug))
    if key in index:
        dupes.add(key)
    else:
        index[key] = (new_text, new_slug)

unresolved = []


def fix_links(l):
    def sub(m):
        shown, slug = m.group(1), m.group(2)
        if slug not in old_to_new:
            unresolved.append(("anchor", slug))
            return m.group(0)
        new_slug, old_text, new_text = old_to_new[slug]
        if shown == old_text:
            shown = new_text
        return "[%s](#%s)" % (shown, new_slug)
    return re.sub(r"\[([^\]]+)\]\(#([^)]+)\)", sub, l)


def fix_placeholders(l):
    def sub(m):
        body, _, label = m.group(1).partition("|")
        tabname, _, title = body.partition(" › ")
        key = (tabname.strip(), title.strip() or None)
        if key not in index or key in dupes:
            unresolved.append(("ref", key))
            return m.group(0)
        shown, slug = index[key]
        return "[%s](#%s)" % (label.strip() or shown, slug)
    return re.sub(r"\[\[([^\]]+)\]\]", sub, l)


for i, l in enumerate(lines):
    if code[i] or l.startswith("#"):
        continue
    # Inline code is quoted text, not a link: leave `[[...]]` and `[x](#y)` inside backticks alone.
    parts = l.split("`")
    lines[i] = "`".join(p if k % 2 else fix_placeholders(fix_links(p)) for k, p in enumerate(parts))

# A linked list of sections under every tab heading except the Cover.
out = []
for i, l in enumerate(lines):
    out.append(l)
    secs = tab_sections.get(i)
    if secs and not l.startswith("# 1. "):
        out.append("")
        out.append("Sections in this tab:")
        out.append("")
        out.extend("- [%s](#%s)" % s for s in secs)

# A list needs a blank line after it, or the next paragraph folds into its last item.
fixed = []
for k, l in enumerate(out):
    fixed.append(l)
    if l.startswith("- [") and k + 1 < len(out) and out[k + 1] and not out[k + 1].startswith(("- ", "  ")):
        fixed.append("")
open(P, "w").write("\n".join(fixed))
print("unresolved:", unresolved)
