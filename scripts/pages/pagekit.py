"""Build an HTML page in the shared house style, as one self-contained file.

A generator imports this, hands over a title and a body, and gets back a page
that carries the shared colours, components and behaviour inline. The same file
is the local preview and the thing that gets published, so they cannot differ.

    import sys; sys.path.insert(0, "/Users/<you>/.claude/scripts/pages")
    import pagekit
    html = pagekit.page("Title", pagekit.size_columns(body_html))

From markdown:  pagekit.from_markdown(text)  (needs the `markdown` package).
Guide: ~/.claude/conventions/pages.md
"""
import html as _html
import json
import re
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
COLORS = HERE.parent.parent / "conventions" / "html-assets" / "colors.css"

NOTES_COL = 9.0   # percent of the table, for a trailing column of buttons
ID_COL = 8.0      # percent, for a column that holds only short ids
WIDE_FROM = 8     # a table scrolls sideways only from this many columns


def slug(text):
    """The anchor a heading gets. It matches what GitHub and most markdown viewers make."""
    s = re.sub(r"<[^>]+>", "", text)
    s = re.sub(r"['’]", "", _html.unescape(s).lower())
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def _text(cell):
    return _html.unescape(re.sub(r"<[^>]+>", " ", cell)).strip()


def size_columns(body, button_col_class=None):
    """Give every table column a width that follows how much it holds.

    Left alone, a browser gives a column of ids the same room as a column of
    sentences. Here a column's share grows with the square root of its usual cell
    length, so the widest text column stays within about three times the
    narrowest. A column holding only short ids gets a small fixed share.
    """
    def table(m):
        t = m.group(0)
        heads = re.findall(r"<th\b([^>]*)>(.*?)</th>", t, flags=re.S)
        rows = [re.findall(r"<td\b[^>]*>(.*?)</td>", r, flags=re.S) for r in re.findall(r"<tr\b[^>]*>(.*?)</tr>", t, flags=re.S)]
        rows = [r for r in rows if r]
        if not heads or not rows:
            return t
        has_buttons = bool(button_col_class) and button_col_class in heads[-1][0]
        n = len(heads) - (1 if has_buttons else 0)
        weights, fixed = [], []
        for c in range(n):
            lengths = sorted(len(_text(r[c])) for r in rows if c < len(r))
            usual = lengths[len(lengths) * 3 // 4] if lengths else 0
            longest = lengths[-1] if lengths else 0
            head_len = len(_text(heads[c][1]))
            if longest <= 8:
                fixed.append(max(ID_COL, head_len * 0.9))
                weights.append(0)
            else:
                fixed.append(0)
                weights.append(min(9.0, max(3.0, usual ** 0.5, head_len * 0.35)))
        room = 100.0 - (NOTES_COL if has_buttons else 0) - sum(fixed)
        if sum(weights):
            widths = [f if f else room * w / sum(weights) for f, w in zip(fixed, weights)]
        else:
            widths = [f * (room + sum(fixed)) / (sum(fixed) or 1) for f in fixed]
        cols = "".join(f'<col style="width:{w:.1f}%">' for w in widths)
        if has_buttons:
            cols += f'<col style="width:{NOTES_COL}%">'
        cls = ' class="kit-wide"' if len(heads) >= WIDE_FROM else ""
        return re.sub(r"<table[^>]*>", f"<table{cls}><colgroup>{cols}</colgroup>", t, count=1)
    return re.sub(r"<table\b[^>]*>.*?</table>", table, body, flags=re.S)


def heading_ids(body):
    """Every heading gets an anchor, so any section can be linked to."""
    return re.sub(r"<(h[2-4])>(.*?)</\1>", lambda m: f'<{m.group(1)} id="{slug(m.group(2))}">{m.group(2)}</{m.group(1)}>', body, flags=re.S)


def side_by_side(body):
    """Two or three labelled lists in a row sit beside each other. In markdown, each is a bold line then a list."""
    block = r"<p><strong>([^<.]+)</strong></p>\s*(<ul>(?:(?!</ul>).)*</ul>)\s*"
    def run(m):
        cols = re.findall(block, m.group(0), flags=re.S)
        return '<div class="kit-cols">' + "".join(f'<section class="kit-col"><h4>{label}</h4>{items}</section>' for label, items in cols) + "</div>"
    return re.sub(r"(?:%s){2,}" % block, run, body, flags=re.S)


def cell_lists(body):
    """A table cell written as a lead line and bullets (`Lead.<br>• one<br>• two`) becomes a real list."""
    def cell(m):
        inner = m.group(1)
        if not re.search(r"<br\s*/?>\s*•", inner):
            return m.group(0)
        parts = [x.strip() for x in re.split(r"<br\s*/?>", inner)]
        lead = "".join(f"<p>{x}</p>" for x in parts if x and not x.startswith("•"))
        items = "".join(f"<li>{x[1:].strip()}</li>" for x in parts if x.startswith("•"))
        return f"<td>{lead}<ul>{items}</ul></td>"
    return re.sub(r"<td>(.*?)</td>", cell, body, flags=re.S)


def from_markdown(text):
    """Markdown to a body in the house style: anchors, real lists in cells, side-by-side lists, sized columns."""
    import markdown
    body = markdown.Markdown(extensions=["tables", "fenced_code", "sane_lists"]).convert(text)
    return size_columns(heading_ids(side_by_side(cell_lists(body))))


def main():
    """pagekit.py <in.md> <out.html> [title] [--sections]: one markdown file to one page."""
    import sys
    sections = "--sections" in sys.argv
    sys.argv = [a for a in sys.argv if a != "--sections"]
    if len(sys.argv) < 3:
        sys.exit("usage: uv run --with markdown python3 pagekit.py <in.md> <out.html> [title] [--sections]")
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    text = src.read_text()
    first = re.search(r"^# (.+)$", text, flags=re.M)
    title = sys.argv[3] if len(sys.argv) > 3 else (first.group(1) if first else src.stem)
    if first:
        text = text.replace(first.group(0), "", 1)
    out.write_text(page(title, from_markdown(text), sections=sections))
    print(out)


# Sets the theme before the first paint, so a light-mode reader never sees a dark flash.
# kit.js repeats the choice once the page exists and owns the switch.
THEME_BEFORE_PAINT = (
    "(function(){var t=null;try{t=localStorage.getItem('kit-theme')}catch(e){}"
    "document.documentElement.dataset.theme=t||(matchMedia('(prefers-color-scheme: light)').matches?'light':'dark')})()"
)


# The icon set every page carries, as a sprite: <svg class="kit-i"><use href="#kit-i-NAME"/></svg>.
ICONS = {
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/>',
    "moon": '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>',
    "search": '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',
    "play": '<path d="M6 3l14 9-14 9z"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" rx="1"/>',
    "open": '<path d="M15 3h6v6M10 14 21 3M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>',
    "restart": '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/>',
    "copy": '<rect x="8" y="8" width="14" height="14" rx="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/>',
    "clock": '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
    "logs": '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M16 13H8M16 17H8M10 9H8"/>',
    "server": '<rect x="2" y="2" width="20" height="8" rx="2"/><rect x="2" y="14" width="20" height="8" rx="2"/><path d="M6 6h.01M6 18h.01"/>',
    "alert": '<path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><path d="M12 9v4M12 17h.01"/>',
    "help": '<circle cx="12" cy="12" r="10"/><path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3M12 17h.01"/>',
    "chip": '<rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/><path d="M9 1v3M15 1v3M9 20v3M15 20v3M20 9h3M20 14h3M1 9h3M1 14h3"/>',
    "close": '<path d="M18 6 6 18M6 6l12 12"/>',
    "file": '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/>',
    "chevron": '<path d="m6 9 6 6 6-6"/>',
    "back": '<path d="M19 12H5M12 19l-7-7 7-7"/>',
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "pencil": '<path d="M17 3a2.85 2.85 0 0 1 4 4L7.5 20.5 2 22l1.5-5.5z"/><path d="m15 5 4 4"/>',
    "archive": '<rect x="2" y="3" width="20" height="5" rx="1"/><path d="M4 8v11a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8M10 12h4"/>',
    "undo": '<path d="M3 7v6h6"/><path d="M21 17a9 9 0 0 0-15-6.7L3 13"/>',
    "link": '<path d="M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7"/>',
    "up": '<path d="m18 15-6-6-6 6"/>',
    "dot": '<circle cx="12" cy="12" r="3.5"/>',
    "minus": '<path d="M5 12h14"/>',
    "bang": '<path d="M12 4v10M12 19.5v.01"/>',
    "refresh": '<path d="M21 12a9 9 0 0 1-15 6.7L3 16"/><path d="M3 21v-5h5"/><path d="M3 12a9 9 0 0 1 15-6.7L21 8"/><path d="M21 3v5h-5"/>',
}
SPRITE = '<svg hidden aria-hidden="true">' + "".join(
    f'<symbol id="kit-i-{name}" viewBox="0 0 24 24">{shape}</symbol>' for name, shape in ICONS.items()) + "</svg>"
# A favicon cannot read the page's colour variables, so it carries the one literal colour.
FAVICON_STROKE = "%235b9cf5"


def icon(name, extra=""):
    """One icon from the sprite, as markup."""
    return f'<svg class="kit-i {extra}" aria-hidden="true"><use href="#kit-i-{name}"/></svg>'


def favicon(name):
    """A data-URI favicon drawn from the same icon as the page's bar."""
    shape = ICONS[name].replace('"', "'").replace("<", "%3C").replace(">", "%3E").replace("#", "%23")
    return ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' "
            f"stroke='{FAVICON_STROKE}' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E{shape}%3C/svg%3E")


# How a record did, from calm to loudest, and the icon each one carries so colour is never the only sign.
TONES = {"good": "check", "note": "dot", "warn": "minus", "bad": "bang", "worst": "close", "none": ""}


def mark(tone, word=""):
    """The small square that says how one record did. `word` is what a screen reader hears."""
    said = f'role="img" aria-label="{_html.escape(word, quote=True)}"' if word else 'aria-hidden="true"'
    return f'<span class="kit-mark" data-tone="{tone}" {said}>{icon(TONES[tone]) if TONES[tone] else ""}</span>'


def browse(records, name="item", many=None, filters=()):
    """Many records on one page: a list that stays in view, the chosen record beside it, search and filters above.

    Each record is a dict. `id` and `title` are required. `body` is its HTML; leave it out when the page draws
    records itself (`kitBrowse.<name>.draw`). Optional: `state` (tone, word), `line`, `side`, `group`, `find`
    (extra words to search) and `tags` {filter key: value or list}. Records are listed in the order given.

    `filters` is a list of (key, label, options). An option is (value, word) or (value, word, tone). The first
    filter is drawn as chips a reader can combine, the others as menus. One call per page.
    Guide: conventions/pages.md, section "Many records".
    """
    many, esc = many or name + "s", lambda s: _html.escape(str(s), quote=True)
    records, seen = list(records), set()
    for r in records:
        if not r.get("id") or not r.get("title"):
            raise ValueError(f"every record needs an id and a title: {str(r)[:120]}")
        if str(r["id"]) in seen:
            raise ValueError(f"two records share the id {r['id']}, so a link could not tell them apart")
        seen.add(str(r["id"]))

    def options(key, given):
        if given:
            return [(*o, None)[:3] for o in given]
        values = [v for r in records for v in _many((r.get("tags") or {}).get(key))]
        return [(v, v, None) for v in dict.fromkeys(values)]

    controls = ""
    for at, (key, label, *given) in enumerate(filters):
        some = options(key, given[0] if given else None)
        if at == 0:
            controls += f'<div class="kit-chips" role="group" aria-label="{esc(label)}">' + "".join(
                f'<button type="button" class="kit-pick" data-filter="{esc(key)}" value="{esc(v)}" aria-pressed="false">'
                f'{mark(tone) if tone else ""}{esc(word)}<em></em></button>' for v, word, tone in some) + "</div>"
        else:
            controls += (f'<label class="kit-pick kit-menu"><span>{esc(label)}</span><select data-filter="{esc(key)}"><option value="">Any</option>'
                         + "".join(f'<option value="{esc(v)}">{esc(word)}</option>' for v, word, _tone in some) + f'</select>{icon("chevron")}</label>')

    rows, bodies, group = "", "", None
    for r in records:
        if r.get("group") and r["group"] != group:
            group = r["group"]
            rows += f'<h3 class="kit-group">{esc(group)}<span></span></h3>'
        tags = {k: [str(v) for v in _many(vs)] for k, vs in (r.get("tags") or {}).items()}
        find = f' data-find="{esc(r["find"])}"' if r.get("find") else ""
        rows += (f'<a class="kit-row" href="#{esc(name)}/{quote(str(r["id"]), safe="")}" data-id="{esc(r["id"])}" data-tags="{esc(json.dumps(tags, ensure_ascii=False))}"{find}>'
                 f'{mark(*r["state"]) if r.get("state") else "<i></i>"}<span class="kit-row-name">{esc(r["title"])}</span>'
                 f'<span class="kit-row-side">{esc(r.get("side") or "")}</span>'
                 + (f'<span class="kit-row-line">{esc(r["line"])}</span>' if r.get("line") else "") + "</a>")
        if r.get("body") is not None:
            bodies += f'<template data-record="{esc(r["id"])}">{r["body"]}</template>'

    def step(by, say, key, shape):
        return f'<button type="button" class="kit-btn kit-icon-only" data-step="{by}" data-tip="{say} {esc(name)}" data-key="{key}" aria-label="{say} {esc(name)}">{icon(shape)}</button>'
    return f"""<section class="kit-browse" data-kit-browse="{esc(name)}" data-many="{esc(many)}" data-view="list">
<div class="kit-find" role="search"><label class="kit-search">{icon("search")}<input type="search" placeholder="Search {esc(many)}" aria-label="Search {esc(many)}" autocomplete="off" spellcheck="false"><kbd>/</kbd></label>{controls}</div>
<div class="kit-split">
<nav class="kit-list" aria-label="{esc(many[:1].upper() + many[1:])}"><div class="kit-list-top"><span class="kit-count" role="status"></span><button type="button" class="kit-btn" data-clear hidden>{icon("close")}Clear</button></div>{rows}</nav>
<section class="kit-read"><div class="kit-read-bar"><button type="button" class="kit-btn kit-back" data-back>{icon("back")}All {esc(many)}</button>{step(-1, "Previous", "k", "up")}{step(1, "Next", "j", "chevron")}<span class="kit-place"></span><button type="button" class="kit-btn kit-copy" data-copy>{icon("link")}Copy link</button></div><article class="kit-record" tabindex="-1"></article></section>
</div>
<div class="kit-state" data-nothing hidden>{icon("search")}<p class="kit-state-title">No {esc(many)} match</p><p class="kit-state-text"></p><div class="kit-state-actions"><button type="button" class="kit-btn" data-clear>{icon("close")}Clear</button></div></div>
{bodies}</section>"""


def _many(v):
    return [] if v is None or v == "" else list(v) if isinstance(v, (list, tuple, set)) else [v]


WIDTHS = {"wide": "1360px", "full": "none"}


def page(title, body, tabs=None, extra_css="", extra_js="", icon_name="file", description=None, sections=None, width=None):
    """One self-contained HTML file. `tabs` is a list of (key, label); each body panel then carries data-kit-panel.

    `icon_name` picks the sprite icon shown in the bar and as the favicon, and `description`
    fills the meta tag, which falls back to the title.
    `sections` puts links to the page's sections in the bar: True for every h2 that has an id, or a list of (id, label).
    `width` is "wide", "full" or any CSS length. A page with `browse()` is wide unless told otherwise.
    """
    browses = "data-kit-browse=" in body
    esc = _html.escape(title)
    desc = _html.escape(description or title, quote=True)
    tab_bar = ""
    if tabs:
        tab_bar = '<nav class="kit-tabs" role="tablist">' + "".join(
            f'<button class="kit-tab" role="tab" data-kit-tab="{k}">{_html.escape(label)}</button>' for k, label in tabs) + "</nav>"
    if sections:
        named = [(i, _text(t)) for i, t in re.findall(r'<h2[^>]*\bid="([^"]+)"[^>]*>(.*?)</h2>', body, flags=re.S)] if sections is True else sections
        tab_bar += '<nav class="kit-sections" aria-label="Sections">' + "".join(f'<a href="#{i}">{_html.escape(label)}</a>' for i, label in named) + "</nav>"
    width = width or ("wide" if browses else None)
    parts_css = (HERE / "browse.css").read_text() if browses else ""
    parts_js = (HERE / "browse.js").read_text() if browses else ""
    if width:
        parts_css += f":root {{ --kit-width: {WIDTHS.get(width, width)}; }}\n"
    return f"""<!doctype html>
<html lang="en" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="{desc}">
<meta name="color-scheme" content="dark light">
<link rel="icon" type="image/svg+xml" href="{favicon(icon_name)}">
<title>{esc}</title>
<script>{THEME_BEFORE_PAINT}</script>
<style>
{COLORS.read_text()}
{(HERE / "kit.css").read_text()}
{(HERE / "tip.css").read_text()}
{parts_css}{extra_css}
</style>
</head>
<body>
{SPRITE}
<header class="kit-bar"><div class="kit-bar-inner"><h1 class="kit-title">{icon(icon_name)}{esc}</h1><button type="button" class="kit-theme" data-kit-theme aria-label="Switch theme">{icon("sun", "kit-i-sun")}{icon("moon", "kit-i-moon")}</button></div>{tab_bar}</header>
<main class="kit-page">
{body}
</main>
<script>
{(HERE / "kit.js").read_text()}
{(HERE / "tip.js").read_text()}
{parts_js}{extra_js}
</script>
</body>
</html>
"""


if __name__ == "__main__":
    main()
