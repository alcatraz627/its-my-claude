#!/usr/bin/env python3
"""Publish a set of markdown files into one Google Doc, one tab per file, styled by
the shared document spec, and keep it updated in place.

The markdown is the source of truth. The first run creates the Doc in the named
Drive folder; every run rewrites the Cover tab (the README, with its links to the
other files turned into links to their tabs) and one tab per file. Headings,
paragraphs, bullets, numbered lists, tables, code blocks, callouts, quotes, bold,
italic, inline code and links are recreated through the Docs API, and Mermaid and
draw.io diagrams become images (rendered locally, briefly hosted in the Doc's folder), in the fonts,
sizes, colours and table look of ~/.claude/scripts/shared/doc-style.json ("gdoc").
The Doc is set to pageless mode (one continuous page, no page breaks) unless the config says otherwise.

A draw.io diagram is either a code fence tagged `drawio` holding the diagram's XML, or a
standalone image line pointing at a .drawio file next to the markdown: `![alt](flow.drawio)`.
Rendering needs the draw.io desktop app's command line: `brew install --cask drawio`
(remove with `brew uninstall --cask drawio`). A multi-page file shows its first page.

Auth is the signed-in gcloud account with a Drive scope (`gcloud auth login
--enable-gdrive-access`, once, by the owner). Nothing here talks to Slack or a bot.

Usage:
  gdoc.py <config.json> --confirm            publish (create or update)
  gdoc.py <config.json> --dry-run            parse the markdown and stop
  gdoc.py <config.json> --status             account, folder, doc id, scopes
  gdoc.py <config.json> --samples "<tab>"    append one sample of every block to that tab

Config (JSON): account, folder, title, cover (a markdown file, becomes the Cover
tab), docs (markdown paths, one tab each). Written back: doc_id, tabs {file: tabId}.
Optional per doc: fonts, spacing ([above, below] by heading level and "body"), and
tight_tables (default from the spec, true: shrinks the empty lines Google leaves around
each table; false keeps them). Also optional: locked (a reason; a publish then refuses),
pageless (default true, which also sizes tables and images to the pageless text column;
false keeps the Doc in pages at the page width) and readability
(a dict of line_spacing, space_below and widow_orphan for body text, or false to leave
Docs' own body defaults).
"""
import argparse
import difflib
import json
import pathlib
import re
import shutil
import hashlib
import subprocess
import time
import sys
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

DOCS = "https://docs.googleapis.com/v1/documents"
sys.path.insert(0, str(pathlib.Path.home() / ".claude" / "scripts" / "shared"))
import doc_style  # noqa: E402

DRIVE_SCOPES = ("https://www.googleapis.com/auth/drive", "https://www.googleapis.com/auth/drive.file",
                "https://www.googleapis.com/auth/documents")
G = doc_style.load_look("gdoc")
SPEC = {"callouts": G["callouts"]}
# House faces for a Google Doc: Comfortaa for the title and headings, Open Sans for body text and tables.
# They sit here, not in the shared spec, because /word-doc reads the same spec file with its own fonts.
# A doc's own "fonts" in its config still wins (see main).
DEFAULT_FONTS = {"title": "Comfortaa", "heading": "Comfortaa", "body": "Open Sans"}


def apply_fonts(fonts):
    """Set the named faces; a new body face also becomes the table text, which has its own entries."""
    G["fonts"].update(fonts)
    if fonts.get("body"):
        for key in ("table", "table_light"):
            if key in G:
                G[key].update({"header_font": fonts["body"], "body_font": fonts["body"]})


apply_fonts(DEFAULT_FONTS)
CALLOUT_RE = re.compile(r"^\[!(NOTE|TIP|WARNING|IMPORTANT|CAUTION)\]\s*")
SOFT_BREAK = "\u000b"  # a line break inside one paragraph, so a block keeps one box
SAMPLES_HEADING = "Blocks the document skills produce"
# Body text defaults that make long reading easier. The spec (G["readability"]) and then the config override them.
READABILITY_DEFAULTS = {"line_spacing": 115, "space_below": 6, "widow_orphan": True}
READ = dict(READABILITY_DEFAULTS, **G.get("readability", {}))


def apply_pageless():
    """Size tables and images for the pageless text column and use the pageless heading rhythm.

    Pageless Docs draw text in the reader's own Text width column (516 pt at the default,
    Narrow), not the page less its margins, and centre tables and images at their point
    width, so anything sized to the 468 pt page sits inset from the text. Call it before a
    config's own spacing is merged, so the config still wins.
    """
    global PAGE_WIDTH_PT
    P = G.get("pageless", {})
    if P.get("text_width_pt"):
        G["table"]["page_width_pt"] = PAGE_WIDTH_PT = P["text_width_pt"]
    G["spacing"].update(P.get("spacing", {}))


def is_stroke(ch):
    """Box drawing, arrows and arrowheads: the parts of a text diagram drawn lighter."""
    o = ord(ch)
    return 0x2190 <= o <= 0x21FF or 0x2500 <= o <= 0x257F or 0x25A0 <= o <= 0x25FF or 0x27F0 <= o <= 0x27FF


def sh(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.strip()


def gapi(tok, url, method="GET", body=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, method=method)
    req.add_header("Authorization", f"Bearer {tok}")
    req.add_header("Content-Type", "application/json")
    # A dropped connection is retried only when repeating the call cannot change the Doc twice:
    # a read, or a batch made only of style updates. An insert or delete is never sent again.
    safe = method == "GET" or all(set(r) <= {"updateTextStyle", "updateParagraphStyle", "updateTableCellStyle",
                                             "updateTableColumnProperties", "pinTableHeaderRows", "updateDocumentStyle"}
                                  for r in (body or {}).get("requests", [{"x": 1}]))
    for attempt in range(4 if safe else 1):
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if safe and e.code in (429, 500, 502, 503, 504) and attempt < 3:
                time.sleep(2 ** attempt * 3); continue
            raise SystemExit(f"{method} {url.split('?')[0]} -> {e.code}: {e.read().decode(errors='replace')[:800]}")
        except (ConnectionError, TimeoutError, urllib.error.URLError) as e:
            if attempt == (3 if safe else 0):
                raise SystemExit(f"{method} {url.split('?')[0]} -> {e}; nothing retried a call that could apply twice. Re-run the publish.")
            time.sleep(2 ** attempt * 3)


def rgb(hexstr):
    h = hexstr.lstrip("#")
    return {"color": {"rgbColor": {"red": int(h[0:2], 16) / 255, "green": int(h[2:4], 16) / 255, "blue": int(h[4:6], 16) / 255}}}


def pt(n):
    return {"magnitude": n, "unit": "PT"}


def edge(hexcolor, width, padding):
    return {"color": rgb(hexcolor), "width": pt(width), "padding": pt(padding), "dashStyle": "SOLID"}


def box(fill, pad, left=None, right=True):
    """Paragraph borders drawn in the fill colour: invisible, but their padding gives the box room inside."""
    b = {"borderTop": edge(fill, 1, pad), "borderBottom": edge(fill, 1, pad)}
    if right: b["borderRight"] = edge(fill, 1, pad)
    b["borderLeft"] = edge(left[0], left[1], pad) if left else edge(fill, 1, pad)
    return b


def text_style(start, end, tab, font=None, weight=None, size=None, color=None, italic=None, offset=None):
    ts, f = {}, []
    if font: ts["weightedFontFamily"] = {"fontFamily": font, "weight": weight or 400}; f.append("weightedFontFamily")
    if size: ts["fontSize"] = pt(size); f.append("fontSize")
    if color: ts["foregroundColor"] = rgb(color); f.append("foregroundColor")
    if italic is not None: ts["italic"] = italic; f.append("italic")
    if offset: ts["baselineOffset"] = offset; f.append("baselineOffset")
    return {"updateTextStyle": {"range": {"startIndex": start, "endIndex": end, "tabId": tab}, "textStyle": ts, "fields": ",".join(f)}}


def stroke_spans(text):
    """UTF-16 [start, end) spans of the stroke characters in a diagram."""
    spans, i, start = [], 0, None
    for ch in text:
        if is_stroke(ch):
            if start is None: start = i
        elif start is not None:
            spans.append((start, i)); start = None
        i += u16(ch)
    if start is not None: spans.append((start, i))
    return spans


# Fence languages pygments does not know, mapped to one that reads the same syntax.
LEXER_ALIASES = {"jsonc": "json5"}


def highlight_requests(text, lang, start, tab):
    """Token colours from pygments (the same tango palette pandoc uses in Word), merged into runs."""
    try:
        from pygments.lexers import get_lexer_by_name
        from pygments.styles import get_style_by_name
        from pygments.util import ClassNotFound
    except ImportError:
        print("  note: pygments missing, code left uncoloured (run with --with pygments)"); return []
    try:
        lexer = get_lexer_by_name(LEXER_ALIASES.get(lang, lang), stripnl=False, ensurenl=False)
    except ClassNotFound:
        return []
    colors = G["code"].get("colors")
    style = None if colors else get_style_by_name(G["code"]["highlight"])

    def token_style(ttype):
        """A spec palette maps token types to colours, the most specific listed type winning."""
        if style:
            st = style.style_for_token(ttype); return st["color"], st["bold"], st["italic"]
        t = ttype
        while t is not None and str(t)[len("Token."):] not in colors and t.parent is not None:
            t = t.parent
        name = str(t)[len("Token."):]
        italic = G["code"].get("italic_comments") and str(ttype).startswith("Token.Comment")
        return colors.get(name), False, bool(italic)

    spans, i = [], 0
    for ttype, value in lexer.get_tokens(text):
        n = u16(value)
        key = token_style(ttype)
        st = {"color": key[0], "bold": key[1], "italic": key[2]}
        if value.strip() and (st["color"] or st["bold"] or st["italic"]):
            if spans and spans[-1][2] == key and spans[-1][1] == i:
                spans[-1][1] = i + n
            else:
                spans.append([i, i + n, key])
        i += n
    reqs = []
    for a, z, (color, bold, italic) in spans:
        ts, f = {"bold": bool(bold), "italic": bool(italic)}, ["bold", "italic"]
        if color: ts["foregroundColor"] = rgb(color); f.append("foregroundColor")
        reqs.append({"updateTextStyle": {"range": {"startIndex": start + a, "endIndex": start + z, "tabId": tab}, "textStyle": ts, "fields": ",".join(f)}})
    return reqs


def paragraphs(content):
    """Every paragraph in a body, including those inside table cells."""
    for el in content:
        if "paragraph" in el:
            yield el["paragraph"]
        elif "table" in el:
            for row in el["table"]["tableRows"]:
                for cell in row["tableCells"]:
                    yield from paragraphs(cell["content"])


def place_objects(tok, doc_id, tid):
    """Swap each object marker for the image, chip, footnote or page break it stands for, last first."""
    body = tab_body(get_doc(tok, doc_id), tid)
    found = []
    for p in paragraphs(body.get("content", [])):
        for x in p["elements"]:
            tr = x.get("textRun")
            if not tr: continue
            for m in OBJ_RE.finditer(tr["content"]):
                found.append((x["startIndex"] + u16(tr["content"][:m.start()]), u16(m.group(0)), int(m.group(1))))
    if not found: return 0
    reqs, notes = [], []
    for idx, n, k in sorted(found, reverse=True):
        kind, o = OBJECTS[k]
        loc = {"index": idx, "tabId": tid}
        reqs.append({"deleteContentRange": {"range": {"startIndex": idx, "endIndex": idx + n, "tabId": tid}}})
        if kind == "image":
            ok = o.get("hosted") or (o["uri"].startswith(("http://", "https://")) and o["uri"].lower().split("?")[0].endswith((".png", ".jpg", ".jpeg", ".gif")))
            if ok:
                img = {"location": loc, "uri": o["uri"]}
                if o.get("width_pt"):
                    img["objectSize"] = {"width": {"magnitude": o["width_pt"], "unit": "PT"}}
                reqs.append({"insertInlineImage": img})
            else:
                print(f"  note: image {o['uri']!r} is not a public PNG, JPEG or GIF URL; its alt text stands in")
                reqs.append({"insertText": {"location": loc, "text": f"[{o['alt'] or 'image'}]"}})
        elif kind == "person":
            reqs.append({"insertPerson": {"location": loc, "personProperties": {"email": o["email"]}}})
        elif kind == "date":
            reqs.append({"insertDate": {"location": loc, "dateElementProperties": {"timestamp": o["date"] + "T12:00:00Z"}}})
        elif kind == "richlink":
            reqs.append({"insertRichLink": {"location": loc, "richLinkProperties": {"uri": o["uri"]}}})
        elif kind == "pagebreak":
            reqs.append({"insertPageBreak": {"location": loc}})
        elif kind == "footnote":
            reqs.append({"createFootnote": {"location": loc}})
            notes.append(o["text"])
    replies = gapi(tok, f"{DOCS}/{doc_id}:batchUpdate", "POST", {"requests": reqs}).get("replies", [])
    ids = [r["createFootnote"]["footnoteId"] for r in replies if "createFootnote" in r]
    if ids:
        batch(tok, doc_id, [{"insertText": {"endOfSegmentLocation": {"segmentId": fid, "tabId": tid}, "text": text}}
                            for fid, text in zip(ids, notes)])
    return len(found)


# Mermaid diagrams become images. The Docs API cannot take image bytes: it fetches a URL once, when it
# inserts the image, and keeps its own copy. So each diagram is rendered to a PNG, uploaded to the
# Doc's Drive folder, shared by link only for the length of the run, inserted, then trashed.
MERMAID_CACHE = pathlib.Path.home() / ".cache" / "gdoc-mermaid"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
PAGE_WIDTH_PT = 468  # a Letter page less one-inch margins


def mermaid_config():
    """The Mermaid theme from the spec, as mermaid-cli's config file wants it (hex colours with a #)."""
    M = G.get("mermaid") or {}
    tv = {k: (f"#{v}" if re.fullmatch(r"[0-9A-Fa-f]{6}", str(v)) else v) for k, v in M.get("themeVariables", {}).items()}
    return {"theme": M.get("theme", "default"), "themeVariables": tv} if M else {}


def render_mermaid(src):
    """Render one Mermaid diagram to a PNG at twice its size in the spec's theme, cached by source and theme."""
    import hashlib
    MERMAID_CACHE.mkdir(parents=True, exist_ok=True)
    theme = json.dumps(mermaid_config(), sort_keys=True)
    key = hashlib.sha256((src + theme).encode()).hexdigest()[:16]
    png, mmd = MERMAID_CACHE / f"{key}.png", MERMAID_CACHE / f"{key}.mmd"
    if png.exists(): return png
    mmd.write_text(src)
    cmd = ["npx", "-y", "-p", "@mermaid-js/mermaid-cli@11.4.2", "mmdc", "-i", str(mmd), "-o", str(png), "-s", "2", "-b", "white"]
    if theme != "{}":
        conf = MERMAID_CACHE / f"{key}.config.json"
        conf.write_text(theme)
        cmd += ["-c", str(conf)]
    if pathlib.Path(CHROME).exists():
        cfg = MERMAID_CACHE / "puppeteer.json"
        cfg.write_text(json.dumps({"executablePath": CHROME, "headless": "new"}))
        cmd += ["-p", str(cfg)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode or not png.exists():
        raise SystemExit(f"mermaid render failed for diagram {key}: {r.stderr.strip()[-600:]}")
    return png


DRAWIO_CACHE = pathlib.Path.home() / ".cache" / "gdoc-drawio"
DRAWIO_APP_BIN = "/Applications/draw.io.app/Contents/MacOS/draw.io"


def drawio_bin():
    """The draw.io command line: the brew wrapper on PATH, else the binary inside the desktop app."""
    found = shutil.which("drawio") or (DRAWIO_APP_BIN if pathlib.Path(DRAWIO_APP_BIN).exists() else None)
    if not found:
        raise SystemExit("a draw.io diagram needs the draw.io command line, and none is installed. "
                         "Install it with: brew install --cask drawio  (remove it with: brew uninstall --cask drawio)")
    return found


def render_drawio(src):
    """Render one draw.io diagram (its XML) to a PNG at twice its size, cached by its source."""
    import hashlib
    DRAWIO_CACHE.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(src.encode()).hexdigest()[:16]
    png, xml = DRAWIO_CACHE / f"{key}.png", DRAWIO_CACHE / f"{key}.drawio"
    if png.exists(): return png
    xml.write_text(src)
    cmd = [drawio_bin(), "-x", "-f", "png", "-s", "2", "-b", "10", "-o", str(png), str(xml)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if r.returncode or not png.exists():
        raise SystemExit(f"draw.io render failed for diagram {key}: {(r.stderr or r.stdout).strip()[-600:]}")
    return png


def png_width_pt(png):
    """The width a 2x render should show at, in points, never wider than the page."""
    w = int.from_bytes(png.read_bytes()[16:20], "big")
    return min(PAGE_WIDTH_PT, round(w / 2 * 0.75))


def drive_upload_shared(tok, folder, png, name, uploaded):
    """Upload a PNG into the folder, share it by link, and return a URL the Docs API can fetch.

    The file id goes into `uploaded` before sharing, so a failed share still gets cleaned up.
    """
    boundary = "gdocmermaid"
    meta = json.dumps({"name": name, "parents": [folder]})
    body = (f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{meta}\r\n"
            f"--{boundary}\r\nContent-Type: image/png\r\n\r\n").encode() + png.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request("https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart&supportsAllDrives=true",
                                 data=body, method="POST")
    req.add_header("Authorization", f"Bearer {tok}")
    req.add_header("Content-Type", f"multipart/related; boundary={boundary}")
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            fid = json.load(r)["id"]
    except urllib.error.HTTPError as e:
        raise SystemExit(f"diagram upload -> {e.code}: {e.read().decode(errors='replace')[:400]}")
    uploaded.append(fid)
    gapi(tok, f"https://www.googleapis.com/drive/v3/files/{fid}/permissions?supportsAllDrives=true", "POST",
         {"role": "reader", "type": "anyone"})
    return f"https://drive.google.com/uc?export=view&id={fid}"


DIAGRAM_RENDERERS = {"mermaid": render_mermaid, "drawio": render_drawio}


def diagrams_to_images(tok, folder, blocks, uploaded):
    """Swap each Mermaid or draw.io block for a paragraph holding its image; record each upload to clean up later."""
    out = []
    for b in blocks:
        if b[0] not in DIAGRAM_RENDERERS:
            out.append(b); continue
        png = DIAGRAM_RENDERERS[b[0]](b[1])
        uri = drive_upload_shared(tok, folder, png, f"gdoc-diagram-{png.stem}.png", uploaded)
        out.append(("p", [(obj_marker("image", {"uri": uri, "alt": "diagram", "hosted": True,
                                                "width_pt": png_width_pt(png)}), set())]))
    return out


def drive_cleanup(tok, file_ids):
    """Trash the uploaded diagram files, every one even if some fail; return the ids left behind.

    The Doc keeps its own copy of each image.
    """
    left = []
    for fid in file_ids:
        try:
            gapi(tok, f"https://www.googleapis.com/drive/v3/files/{fid}?supportsAllDrives=true", "PATCH", {"trashed": True})
        except (SystemExit, Exception):
            left.append(fid)
    return left


def strip_md(text):
    text = re.sub(r"^---\n.*?\n---\n", "", text, count=1, flags=re.S)
    return re.sub(r"<!-- sessions: .*? -->\n?", "", text)


# A block is ("h", level, runs) ("p", runs) ("li", depth, ordered, runs) ("code", text, lang) ("diagram", text)
# ("table", rows, meta) ("callout", KIND, runs) ("quote", runs) ("rule",). A run is (text, set of styles).
# meta is {"variant": "main"|"light", "header": bool}.

class Blocks(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks, self.runs, self.style, self.list_stack = [], [], [], []
        self.in_pre, self.pre_text, self.table, self.row, self.cell = False, "", None, None, None
        self.block_kind, self.quote_depth, self.next_variant = None, 0, "main"

    def handle_comment(self, data):
        m = re.match(r"\s*table:\s*(\w+)", data)
        if m: self.next_variant = m.group(1)

    def _flush(self):
        if self.block_kind and self.runs:
            kind = self.block_kind
            if kind[0] == "p" and self.quote_depth:
                first = self.runs[0][0]
                m = CALLOUT_RE.match(first)
                if m:
                    self.runs[0] = (first[m.end():], self.runs[0][1])
                    kind = ("callout", m.group(1))
                else:
                    kind = ("quote",)
            self.blocks.append(kind + (self.runs,))
        self.block_kind, self.runs = None, []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self._flush(); self.block_kind = ("h", int(tag[1]))
        elif tag == "p":
            if self.cell is None:
                if self.block_kind and self.block_kind[0] == "li" and not runs_text(self.runs).strip():
                    self.runs = []  # a loose item wraps its text in <p>; that text is the item's own
                else:
                    self._flush(); self.block_kind = ("p",)
        elif tag in ("ul", "ol"):
            self._flush(); self.list_stack.append(tag == "ol")
        elif tag == "li":
            self._flush(); self.block_kind = ("li", len(self.list_stack), self.list_stack[-1] if self.list_stack else False)
        elif tag == "pre":
            self._flush(); self.in_pre, self.pre_text, self.pre_lang = True, "", ""
        elif tag == "table":
            self._flush(); self.table = []
        elif tag == "tr":
            self.row = []
        elif tag in ("td", "th"):
            self.cell = []
        elif tag in ("strong", "b"):
            self.style.append("bold")
        elif tag in ("em", "i"):
            self.style.append("italic")
        elif tag == "code" and self.in_pre:
            self.pre_lang = (a.get("class") or "").replace("language-", "").split(" ")[0]
        elif tag == "code" and not self.in_pre:
            self.style.append("code")
        elif tag == "a":
            self.style.append("link:" + a.get("href", ""))
        elif tag == "br":
            self.handle_data("\n")
        elif tag == "img":
            self.handle_data(obj_marker("image", {"uri": a.get("src", ""), "alt": a.get("alt", "")}))
        elif tag == "hr":
            self._flush(); self.blocks.append(("rule",))
        elif tag == "blockquote":
            self._flush(); self.quote_depth += 1

    def handle_endtag(self, tag):
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6", "p", "li"):
            self._flush()
        elif tag in ("ul", "ol"):
            self._flush()
            if self.list_stack: self.list_stack.pop()
        elif tag == "pre":
            self.in_pre = False
            if self.pre_lang == "mermaid":
                self.blocks.append(("mermaid", self.pre_text.rstrip("\n")))
            elif self.pre_lang == "drawio":
                self.blocks.append(("drawio", self.pre_text.strip()))
            elif self.pre_lang in ("", "diagram", "ascii", "text"):
                self.blocks.append(("diagram", self.pre_text.rstrip("\n")))
            else:
                self.blocks.append(("code", self.pre_text.rstrip("\n"), self.pre_lang))
        elif tag in ("td", "th"):
            self.row.append(self.cell); self.cell = None
        elif tag == "tr":
            if self.row: self.table.append(self.row)
            self.row = None
        elif tag == "table":
            rows, header = self.table, True
            if rows and not any(runs_text(c).strip() for c in rows[0]):
                rows, header = rows[1:], False  # an empty header row: a header-less card table
            self.blocks.append(("table", rows, {"variant": self.next_variant, "header": header}))
            self.table, self.next_variant = None, "main"
        elif tag in ("strong", "b", "em", "i", "a") or (tag == "code" and not self.in_pre):
            if self.style: self.style.pop()
        elif tag == "blockquote":
            self._flush(); self.quote_depth = max(0, self.quote_depth - 1)

    def handle_data(self, data):
        if self.in_pre:
            self.pre_text += data; return
        if self.cell is not None:
            self.cell.append((data, set(self.style))); return
        if self.block_kind is None:
            if not data.strip(): return
            self.block_kind = ("p",)
        self.runs.append((data.replace("\n", " "), set(self.style)))


OBJECTS = []  # inline objects placed after the text pass: (kind, payload)
OBJ_RE = re.compile("⁣O(\\d+)⁣")
RICH_HOSTS = ("docs.google.com", "drive.google.com", "sheets.google.com", "slides.google.com")


def obj_marker(kind, payload):
    OBJECTS.append((kind, payload))
    return f"⁣O{len(OBJECTS) - 1}⁣"


DRAWIO_REF_RE = re.compile(r"^!\[[^\]]*\]\(([^)\s]+\.drawio)\)[ \t]*$", re.M)


def inline_drawio_files(text, base):
    """Turn a standalone `![alt](flow.drawio)` line into a drawio fence holding that file's XML."""
    def swap(m):
        path = (pathlib.Path(base) if base else pathlib.Path.cwd()) / m.group(1)
        if not path.is_file():
            raise SystemExit(f"draw.io file not found: {path} (referenced as {m.group(1)!r})")
        return "```drawio\n" + path.read_text().strip() + "\n```"
    return DRAWIO_REF_RE.sub(swap, text)


def md_blocks(text, base=None):
    """The markdown as blocks. `base` is the folder a `![](x.drawio)` path is read from."""
    import markdown  # provided by `uv run --with markdown`
    text = inline_drawio_files(text, base)
    # Footnotes: the definitions leave the text and each reference becomes an object marker.
    notes = dict(re.findall(r"^\[\^([^\]]+)\]:\s*(.+)$", text, flags=re.M))
    text = re.sub(r"^\[\^[^\]]+\]:.*\n?", "", text, flags=re.M)
    text = re.sub(r"\[\^([^\]]+)\]", lambda m: obj_marker("footnote", {"text": notes.get(m.group(1), "")}) if m.group(1) in notes else m.group(0), text)
    h = markdown.Markdown(extensions=["tables", "fenced_code", "sane_lists"]).convert(widen_list_indent(escape_channel_starts(text)))
    p = Blocks(); p.feed(h); p._flush()
    return pad_inline_code(channel_code(autolink(chips(p.blocks))))


LIST_ITEM_RE = re.compile(r"^( *)([-*+]|\d+[.)]) ")
CHANNEL_START_RE = re.compile(r"^((?:\s*(?:(?:[-*+]|\d+[.)])\s+|>\s*))*)#(?=[a-z])")


def widen_list_indent(text):
    """Nest list items the way GitHub does, whatever indent the writer used.

    python-markdown only nests an item indented by 4 spaces, so 2-space bullets and 3-space bullets
    under a numbered item ("1. ") came out flat or tangled. An item nests under the nearest open
    item whose text column it reaches, and is rewritten to 4 spaces per level. Fenced code is left
    alone, and an item that sits under no open item keeps its indent (doubled when it is not a
    multiple of 4, as before).
    """
    out, fenced, open_items = [], False, []  # open_items: the text column of each item still open
    for line in text.split("\n"):
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
            out.append(line)
            continue
        m = None if fenced else LIST_ITEM_RE.match(line)
        if m:
            n = len(m.group(1))
            while open_items and n < open_items[-1]:
                open_items.pop()
            if open_items:
                line = " " * (4 * len(open_items)) + line[n:]
            elif n % 4:
                line = " " * (n * 2) + line[n:]
            open_items.append(n + len(m.group(2)) + 1)
        elif not fenced and line.strip() and not line.startswith(" "):
            open_items.clear()
        out.append(line)
    return "\n".join(out)


def escape_channel_starts(text):
    """Keep a line that opens with a Slack channel (#scraper-requests) from becoming a heading.

    python-markdown reads `#word` with no space as a heading, which GitHub does not. Only a hash
    straight before a lowercase letter is escaped, so `# Title` and `## Title` are untouched. Also
    reaches past a list or quote marker, where the same line would otherwise open a heading inside it.
    """
    out, fenced = [], False
    for line in text.split("\n"):
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        elif not fenced:
            line = CHANNEL_START_RE.sub(lambda m: m.group(1) + "\\#", line)
        out.append(line)
    return "\n".join(out)


def chips(blocks):
    """Links shaped like a person, a date or a Google file become chips; a \\newpage paragraph becomes a page break."""
    def fix(runs):
        out = []
        for t, st in runs:
            link = next((s[5:] for s in st if s.startswith("link:")), None)
            if link and link.startswith("mailto:"):
                out.append((obj_marker("person", {"email": link[7:], "name": t}), set()))
            elif link and link.startswith("date:"):
                out.append((obj_marker("date", {"date": link[5:], "text": t}), set()))
            elif link and t.strip() == link and urllib.parse.urlparse(link).hostname in RICH_HOSTS:
                out.append((obj_marker("richlink", {"uri": link}), set()))
            else:
                out.append((t, st))
        return out
    fixed = []
    for b in blocks:
        if b[0] == "p" and runs_text(b[1]).strip() == "\\newpage":
            fixed.append(("p", [(obj_marker("pagebreak", {}), set())]))
        elif b[0] in ("h", "p", "li", "callout", "quote"):
            fixed.append(b[:-1] + (fix(b[-1]),))
        elif b[0] == "table":
            fixed.append(("table", [[fix(c) for c in r] for r in b[1]], b[2]))
        else:
            fixed.append(b)
    return fixed


def map_runs(blocks, fix):
    """Apply `fix` (runs in, runs out) to every paragraph-like block and table cell; headings and code are left alone."""
    fixed = []
    for b in blocks:
        if b[0] in ("p", "li", "callout", "quote"):
            fixed.append(b[:-1] + (fix(b[-1]),))
        elif b[0] == "table":
            fixed.append(("table", [[fix(c) for c in r] for r in b[1]], b[2]))
        else:
            fixed.append(b)
    return fixed


URL_RE = re.compile(r"https?://[^\s<>\[\]]+")


def trim_url(url):
    """A bare URL without the sentence punctuation or unmatched closing bracket that trails it."""
    while url and (url[-1] in ".,;:!?'\"" or (url[-1] == ")" and url.count(")") > url.count("("))):
        url = url[:-1]
    return url


def autolink(blocks):
    """A bare http(s) URL in running text becomes a link; text already linked or in code is left alone."""
    def fix(runs):
        out = []
        for t, st in runs:
            if "http" not in t or "code" in st or any(s.startswith("link:") for s in st):
                out.append((t, st)); continue
            pos = 0
            for m in URL_RE.finditer(t):
                url = trim_url(m.group())
                if not re.match(r"https?://[^/\s]", url) or m.start() < pos:
                    continue
                if m.start() > pos: out.append((t[pos:m.start()], st))
                out.append((url, set(st) | {"link:" + url}))
                pos = m.start() + len(url)
            if pos < len(t): out.append((t[pos:], st))
        return out
    return map_runs(blocks, fix)


# A hash that starts a word, then a lowercase channel name. Not a heading (those are blocks by now),
# not a URL fragment (the hash follows text), not an issue number (needs a letter first).
CHANNEL_RE = re.compile(r"(?<![^\s(\[{\"'\u201c])#([a-z][a-z0-9_]*(?:-[a-z0-9_]+)*)(?!\w)")


def channel_code(blocks):
    """Slack channel names (#scraper-requests) get the inline-code look; a hex colour like #fff does not."""
    def is_channel(m):
        name = m.group(1)
        return not (len(name) in (3, 4, 6, 8) and re.fullmatch(r"[0-9a-f]+", name))
    def fix(runs):
        out = []
        for t, st in runs:
            if "#" not in t or "code" in st or any(s.startswith("link:") for s in st):
                out.append((t, st)); continue
            pos = 0
            for m in CHANNEL_RE.finditer(t):
                if not is_channel(m): continue
                if m.start() > pos: out.append((t[pos:m.start()], st))
                out.append((m.group(), set(st) | {"code"}))
                pos = m.end()
            if pos < len(t): out.append((t[pos:], st))
        return out
    return map_runs(blocks, fix)


def pad_inline_code(blocks):
    """Docs has no padding on a text run, so inline code gets a thin space either side in the same tint."""
    pad = G["inline_code"]["pad"]
    def fix(runs):
        out = []
        for t, st in runs:
            if "code" in st and t:
                out += [(pad, {"codepad"}), (t, st), (pad, {"codepad"})]
            else:
                out.append((t, st))
        return out
    fixed = []
    for b in blocks:
        if b[0] in ("h", "p", "li", "callout", "quote"):
            fixed.append(b[:-1] + (fix(b[-1]),))
        elif b[0] == "table":
            fixed.append(("table", [[fix(c) for c in r] for r in b[1]], b[2]))
        else:
            fixed.append(b)
    return fixed


def u16(s):
    return len(s.encode("utf-16-le")) // 2


def runs_text(runs):
    return "".join(t for t, _ in runs)


# Placeholder address used by Docs published before 2026-12-11; link_pass still recognises and replaces it.
INTERNAL = "https://gdoc-internal.invalid/"
# Tab id per file key, set before writing, so an internal link points at its tab from the first write.
TAB_IDS = {}


def relink(blocks, files, here):
    """Mark links to the set's markdown files and to #headings, so they can become links to tabs and headings."""
    def fix(runs):
        out = []
        for t, st in runs:
            st = set(st)
            for s in list(st):
                if s.startswith("link:"):
                    target, _, anchor = s[5:].partition("#")
                    if target in files or (not target and anchor):
                        st.discard(s); st.add("link:@" + (target or here) + "#" + anchor)
            out.append((t, st))
        return out
    fixed = []
    for b in blocks:
        if b[0] in ("h", "p", "li", "callout", "quote"):
            fixed.append(b[:-1] + (fix(b[-1]),))
        elif b[0] == "table":
            fixed.append(("table", [[fix(c) for c in r] for r in b[1]], b[2]))
        else:
            fixed.append(b)
    return fixed


def style_requests(runs, start, tab, base_size=None):
    out, i = [], start
    for text, st in runs:
        n = u16(text)
        if n and st:
            ts, fields = {}, []
            if "bold" in st: ts["bold"] = True; fields.append("bold")
            if "italic" in st: ts["italic"] = True; fields.append("italic")
            if "code" in st:
                ts["weightedFontFamily"] = {"fontFamily": G["fonts"]["mono"]}; fields.append("weightedFontFamily")
                ts["backgroundColor"] = rgb(G["palette"]["code_bg"]); fields.append("backgroundColor")
                ts["fontSize"] = pt((base_size or G["sizes"]["body"]) + G["inline_code"]["size_delta"]); fields.append("fontSize")
            if "codepad" in st:
                ts["backgroundColor"] = rgb(G["palette"]["code_bg"]); fields.append("backgroundColor")
            link = next((s[5:] for s in st if s.startswith("link:")), None)
            if link and link.startswith("@") and TAB_IDS.get(link[1:].partition("#")[0]):
                ts["link"] = {"tabId": TAB_IDS[link[1:].partition("#")[0]]}; fields.append("link")
            elif link and link.startswith("http"):
                ts["link"] = {"url": link}; fields.append("link")
            if fields:
                out.append({"updateTextStyle": {"range": {"startIndex": i, "endIndex": i + n, "tabId": tab},
                                                "textStyle": ts, "fields": ",".join(fields)}})
        i += n
    return out


def readability_style():
    """Body paragraph settings for easier reading: looser lines, a gap between paragraphs, no stranded lines."""
    out = {}
    if READ.get("line_spacing"): out["lineSpacing"] = READ["line_spacing"]
    if READ.get("space_below") is not None: out["spaceBelow"] = pt(READ["space_below"])
    if READ.get("widow_orphan"): out["avoidWidowAndOrphan"] = True
    return out


def document_mode_requests(tab_ids, pageless=True):
    """One updateDocumentStyle per tab that sets pageless (or paged) mode. Each tab keeps its own document style."""
    mode = "PAGELESS" if pageless else "PAGES"
    return [{"updateDocumentStyle": {"documentStyle": {"documentFormat": {"documentMode": mode}},
                                     "fields": "documentFormat.documentMode", "tabId": tid}} for tid in tab_ids]


def document_modes(doc):
    """{tabId: documentMode} read back from a Doc (a tab with no mode reads as PAGES)."""
    def walk(tabs):
        for t in tabs:
            yield t["tabProperties"]["tabId"], t["documentTab"].get("documentStyle", {}).get("documentFormat", {}).get("documentMode", "PAGES")
            yield from walk(t.get("childTabs", []))
    return dict(walk(doc.get("tabs", [])))


def set_document_mode(tok, doc_id, tab_ids, pageless=True):
    """Set every tab to pageless (or paged) and read the Doc back; returns the tabs that did not take the mode."""
    batch(tok, doc_id, document_mode_requests(tab_ids, pageless))
    want = "PAGELESS" if pageless else "PAGES"
    got = document_modes(get_doc(tok, doc_id))
    return [t for t in tab_ids if got.get(t) != want]


def named_style_requests(tab):
    """The heading ramp, title, subtitle and body from the spec, set on the tab's named styles."""
    f, sz, col, wt, sp = G["fonts"], G["sizes"], G["heading_colors"], G["heading_weights"], G["spacing"]
    reqs = []
    def one(name, key, font, extra=None):
        ts = {"weightedFontFamily": {"fontFamily": font, "weight": wt.get(key, 400)}, "fontSize": pt(sz[key]), "bold": False, "italic": key == "h6"}
        fields = ["weightedFontFamily", "fontSize", "bold", "italic"]
        if key in col: ts["foregroundColor"] = rgb(col[key]); fields.append("foregroundColor")
        ps, pfields = {}, []
        if key in sp:
            ps = {"spaceAbove": pt(sp[key][0]), "spaceBelow": pt(sp[key][1])}; pfields = ["spaceAbove", "spaceBelow"]
        for k, v in (extra or {}).items():  # a spacing entry for this style wins over the readability defaults
            if k not in ps: ps[k] = v; pfields.append(k)
        if key.startswith("h"):
            ps["keepWithNext"] = True; pfields.append("keepWithNext")
        if (key.startswith("h") or key in ("title", "subtitle")) and G.get("heading_line_spacing"):
            # Headings inherit Normal text's leading, which would spread a two-line title apart.
            ps["lineSpacing"] = G["heading_line_spacing"]; pfields.append("lineSpacing")
        if key in ("title", "subtitle"):
            ps["alignment"] = "START"; pfields.append("alignment")  # Docs centres both by default
        reqs.append({"updateNamedStyle": {"tabId": tab, "namedStyle": {"namedStyleType": name, "textStyle": ts, "paragraphStyle": ps},
                                          "fields": ",".join(["namedStyleType"] + ["textStyle." + x for x in fields] + ["paragraphStyle." + x for x in pfields])}})
    one("NORMAL_TEXT", "body", f["body"], readability_style()); one("TITLE", "title", f["title"]); one("SUBTITLE", "subtitle", f["title"])
    for i in range(1, 7): one(f"HEADING_{i}", f"h{i}", f["heading"] if i < 6 else f["body"])
    return reqs


RESET_TEXT = "bold,italic,underline,strikethrough,smallCaps,backgroundColor,foregroundColor,fontSize,weightedFontFamily,baselineOffset,link"
RESET_PARA = ("shading,borderTop,borderBottom,borderLeft,borderRight,indentStart,indentFirstLine,indentEnd,"
              "spaceAbove,spaceBelow,lineSpacing,keepLinesTogether")


def reset_requests(start, end, tab):
    """Plain text with no bullet over a range, so new paragraphs carry nothing from the text they were inserted beside."""
    rng = lambda: {"startIndex": start, "endIndex": end, "tabId": tab}  # one dict each, so shifting one moves only it
    # Bullets go first: removing one adds an indent, which the paragraph reset then clears.
    return [{"deleteParagraphBullets": {"range": rng()}},
            {"updateTextStyle": {"range": rng(), "textStyle": {}, "fields": RESET_TEXT}},
            {"updateParagraphStyle": {"range": rng(), "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"}, "fields": "namedStyleType," + RESET_PARA}}]


def tab_requests(blocks, tab, opening=True, marker_base=0, reset=False, want_end=False):
    """Text pass: everything but tables, appended in order; a table leaves a marker paragraph.

    `opening` False means the blocks are appended after existing text, so the first heading keeps its space above.
    `reset` clears the style each new paragraph picks up from the text it is inserted beside, for writing
    into the middle of a tab.
    """
    reqs, cursor, markers = [], 1, []
    def para(text, pstyle):
        nonlocal cursor
        t = text + "\n"
        reqs.append({"insertText": {"location": {"index": cursor, "tabId": tab}, "text": t}})
        start = cursor; cursor += u16(t)
        if reset:
            reqs.extend(reset_requests(start, cursor, tab))
        reqs.append({"updateParagraphStyle": {"range": {"startIndex": start, "endIndex": cursor, "tabId": tab},
                                              "paragraphStyle": pstyle, "fields": ",".join(pstyle)}})
        return start
    # Google reads leading tabs as nesting only when one bullets request covers the whole list.
    run = None  # [start, tabs, preset, last item's start] of the list being written
    def end_list(next_kind=None):
        nonlocal cursor, run
        if run:
            if next_kind == "p":
                # List items carry no gap of their own, so a paragraph after a list would sit on its last line.
                reqs.append({"updateParagraphStyle": {"range": {"startIndex": run[3], "endIndex": cursor, "tabId": tab},
                                                      "paragraphStyle": {"spaceBelow": pt(body_gap)}, "fields": "spaceBelow"}})
            reqs.append({"createParagraphBullets": {"range": {"startIndex": run[0], "endIndex": cursor, "tabId": tab}, "bulletPreset": run[2]}})
            cursor -= run[1]  # the request consumes the leading tabs it used for nesting
            run = None
    body_gap = G["spacing"]["body"][1] if "body" in G["spacing"] else READ.get("space_below", 6)
    boxed, prev, last_p = ("code", "diagram", "callout", "quote"), None, None
    for b in blocks:
        kind = b[0]
        if kind != "li":
            end_list(kind)
        if kind in boxed and prev in boxed:
            # Google fuses adjacent paragraphs whose borders match; a small empty line keeps two boxes apart.
            s = para("", {"namedStyleType": "NORMAL_TEXT", "spaceAbove": pt(0), "spaceBelow": pt(0), "lineSpacing": 100})
            reqs.append(text_style(s, s + 1, tab, size=4))
        first, after_title, prev = prev is None, prev == "title", kind
        if kind == "h" and first and opening and b[1] == 1:
            # The tab's opening H1 is the document title, and a paragraph straight after it the subtitle.
            s = para(runs_text(b[2]), {"namedStyleType": "TITLE"})
            reqs += style_requests(b[2], s, tab)
            prev = "title"
        elif kind == "h":
            hs = {"namedStyleType": f"HEADING_{min(b[1], 6)}"}
            if first and opening:  # the tab's opening heading needs no room above it, whatever its level's spacing
                hs["spaceAbove"] = pt(0)
            s = para(runs_text(b[2]), hs)
            reqs += style_requests(b[2], s, tab)
        elif kind == "p" and after_title and " | " in runs_text(b[1]):
            # Only a "<topic> | <date> | <author>" line is a subtitle; ordinary intro prose stays body text.
            s = para(runs_text(b[1]), {"namedStyleType": "SUBTITLE"})
            reqs += style_requests(b[1], s, tab)
        elif kind == "p":
            s = para(runs_text(b[1]), {"namedStyleType": "NORMAL_TEXT"})
            reqs += style_requests(b[1], s, tab)
            last_p = (s, cursor)
        elif kind == "li":
            depth, ordered, runs = b[1], b[2], list(b[3])
            lead = max(depth - 1, 0)
            L = G["lists"]
            check = runs and re.match(r"^\[[ xX]\]\s+", runs[0][0])
            if check:
                runs[0] = (runs[0][0][check.end():], runs[0][1])
            s = para("\t" * lead + runs_text(runs), {"namedStyleType": "NORMAL_TEXT", "lineSpacing": L["line_spacing"],
                                                     "spaceAbove": pt(L["space_above"]), "spaceBelow": pt(L["space_below"])})
            reqs += style_requests(runs, s + lead, tab)
            if run is None and last_p and last_p[1] == s:
                # A paragraph that introduces a list sits on it, with no body gap between them.
                reqs.append({"updateParagraphStyle": {"range": {"startIndex": last_p[0], "endIndex": last_p[1], "tabId": tab},
                                                      "paragraphStyle": {"spaceBelow": pt(L["space_above"])}, "fields": "spaceBelow"}})
            if run is None:
                run = [s, 0, "BULLET_CHECKBOX" if check else "NUMBERED_DECIMAL_ALPHA_ROMAN" if ordered else "BULLET_DISC_CIRCLE_SQUARE", s]
            run[1] += lead
            run[3] = s
        elif kind in ("code", "diagram"):
            C, bg = G["code"], G["palette"]["code_bg"]
            text = b[1].replace("\n", SOFT_BREAK)
            bar = (C["bar"], C["bar_pt"]) if kind == "code" else None
            s = para(text, {"namedStyleType": "NORMAL_TEXT", "shading": {"backgroundColor": rgb(bg)}, **box(bg, C["pad_pt"], left=bar),
                            "indentStart": pt(C["pad_pt"]), "indentFirstLine": pt(C["pad_pt"]), "indentEnd": pt(C["pad_pt"]),
                            "spaceAbove": pt(C["space_pt"]), "spaceBelow": pt(C["space_pt"]), "lineSpacing": C["line_spacing"], "keepLinesTogether": True})
            weight = C["weight"] if kind == "code" else C["diagram_weight"]
            # Diagrams keep a face with full box-drawing glyphs, so their lines join; code takes the code face.
            face = G["fonts"]["mono"] if kind == "code" else G["fonts"].get("diagram", G["fonts"]["mono"])
            reqs.append(text_style(s, cursor, tab, font=face, weight=weight, size=G["sizes"]["code"]))
            if kind == "diagram":
                for a, z in stroke_spans(text):
                    reqs.append(text_style(s + a, s + z, tab, font=face, weight=C["stroke_weight"], color=C["stroke"]))
            else:
                reqs += highlight_requests(b[1], b[2], s, tab)
        elif kind == "callout":
            c, K = SPEC["callouts"][b[1]], G["callout"]
            label = f"{c['glyph']} {c['label'].upper() if K['label_upper'] else c['label']}"
            s = para(label + SOFT_BREAK + runs_text(b[2]),
                     {"namedStyleType": "NORMAL_TEXT", "shading": {"backgroundColor": rgb(c["fill"])},
                      **box(c["fill"], K["pad_pt"], left=(c["bar"], K["bar_pt"])),
                      "indentStart": pt(K["indent_pt"]), "indentFirstLine": pt(K["indent_pt"]), "indentEnd": pt(K["pad_pt"]),
                      "spaceAbove": pt(K["space_pt"]), "spaceBelow": pt(K["space_pt"]), "lineSpacing": 115})
            reqs.append(text_style(s, cursor, tab, font=K["body_font"], weight=K["body_weight"], size=K["body_pt"], color=K["body_color"]))
            reqs.append(text_style(s, s + u16(label), tab, font=K["label_font"], weight=K["label_weight"], size=K["label_pt"], color=c["bar"]))
            if c.get("glyph_pt"):  # JetBrains Mono draws ◈ at about half the size of its other glyphs
                reqs.append(text_style(s, s + u16(c["glyph"]), tab, font=K["label_font"], weight=K["label_weight"], size=c["glyph_pt"], color=c["bar"]))
            reqs += style_requests(b[2], s + u16(label) + 1, tab, base_size=K["body_pt"])
        elif kind == "quote":
            Q = G["quote"]
            mark = Q["mark"] + " "
            s = para(mark + runs_text(b[1]),
                     {"namedStyleType": "NORMAL_TEXT", "shading": {"backgroundColor": rgb(Q["fill"])},
                      **box(Q["fill"], Q["pad_pt"], left=(Q["bar"], Q["bar_pt"])),
                      "indentStart": pt(Q["indent_pt"]), "indentFirstLine": pt(Q["indent_pt"]), "indentEnd": pt(Q["pad_pt"]),
                      "spaceAbove": pt(Q["space_pt"]), "spaceBelow": pt(Q["space_pt"]), "lineSpacing": 115})
            reqs.append(text_style(s, cursor, tab, font=Q["font"], size=Q["pt"], color=Q["color"], italic=Q["italic"]))
            reqs.append(text_style(s, s + 1, tab, font=Q.get("mark_font") or Q["font"], size=Q["mark_pt"], color=Q["mark_color"], italic=False, offset=Q["mark_offset"]))
            reqs += style_requests(b[1], s + u16(mark), tab, base_size=Q["pt"])
        elif kind == "rule":
            R = G["rule"]
            para("", {"namedStyleType": "NORMAL_TEXT", "borderBottom": edge(R["color"], R["pt"], 0),
                      "spaceAbove": pt(R["space_pt"]), "spaceBelow": pt(R["space_pt"])})
        elif kind == "table":
            marker = f"⁣TABLE{marker_base + len(markers)}⁣"
            para(marker, {"namedStyleType": "NORMAL_TEXT"})
            markers.append((b[1], b[2]))
    end_list()
    if want_end:
        return reqs, markers, cursor
    return reqs, markers


def find_markers(tab_body):
    out = []
    for el in tab_body.get("content", []):
        p = el.get("paragraph")
        if not p: continue
        text = "".join(x.get("textRun", {}).get("content", "") for x in p["elements"])
        m = re.match(r"⁣TABLE(\d+)⁣\n", text)
        if m: out.append((int(m.group(1)), el["startIndex"], el["endIndex"]))
    return out


def table_insert_requests(markers_found, tables, tab):
    reqs = []
    for idx, start, end in sorted(markers_found, key=lambda x: -x[1]):
        rows = tables[idx][0]
        reqs.append({"deleteContentRange": {"range": {"startIndex": start, "endIndex": end - 1, "tabId": tab}}})
        reqs.append({"insertTable": {"rows": len(rows), "columns": max(len(r) for r in rows), "location": {"index": start, "tabId": tab}}})
    return reqs


def column_widths(rows):
    """Column widths that fill the text column, giving room to the columns that hold the most text.

    Works the way a browser lays out an auto-width table: each column has a least width (its
    longest word unbroken) and a natural width (its longest line on one line). When every
    column fits at its natural width, the spare room is shared in proportion to it; otherwise
    each column gets its least width plus a share of the rest in proportion to how much it
    would still wrap. A short column (a status, a date) stays narrow and a prose column gets
    the width, instead of every long column splitting the page evenly.
    """
    page = G["table"]["page_width_pt"]
    least, natural = column_needs(rows)
    cols = len(least)
    if sum(least) >= page:
        widths = least
    elif sum(natural) <= page:
        widths = [n * page / sum(natural) for n in natural]
    else:
        # A label or status column that fits on one line in under 30% of the table is not wrapped.
        whole = [n <= page * 0.3 for n in natural]
        if sum(n for n, w in zip(natural, whole) if w) + sum(m for m, w in zip(least, whole) if not w) > page or all(whole):
            whole = [False] * cols
        low = [n if w else m for n, m, w in zip(natural, least, whole)]
        wrap = [0 if w else n - m for n, m, w in zip(natural, least, whole)]
        spare = page - sum(low)
        widths = [m + spare * w / (sum(wrap) or 1) for m, w in zip(low, wrap)]
    return [round(w * page / sum(widths), 2) for w in widths]


def column_needs(rows):
    """Each column's least width (its longest word unbroken) and natural width (its longest line), in points."""
    T = G["table"]
    page, pad, floor = T["page_width_pt"], 2 * T["padding_pt"] + 6, 24
    cols = max(len(r) for r in rows)
    least, natural = [], []
    for c in range(cols):
        lo = hi = 0.0
        for i, r in enumerate(rows):
            if c >= len(r): continue
            # Plex Sans averages 0.46 em a character (measured on a Doc); 0.5 keeps a margin, the header a little more.
            # A monospaced table font sets char_em to about 0.62.
            em = T.get("char_em", 0.5)
            per_char = T["font_pt"] * (em * 1.12 if i == 0 else em)
            for line in runs_text(r[c]).split("\n"):
                hi = max(hi, len(line.strip()) * per_char)
                lo = max(lo, max((len(w) for w in line.split()), default=0) * per_char)
        # A long unbroken token (a URL, a path) may wrap rather than take more than half the table.
        least.append(max(min(lo + pad, page / 2), floor)); natural.append(max(hi + pad, floor))
    return least, natural


def cell_range(loc, row, col, nrows, ncols):
    return {"tableCellLocation": {"tableStartLocation": loc, "rowIndex": row, "columnIndex": col}, "rowSpan": nrows, "columnSpan": ncols}


def cell_style(rng, style):
    return {"updateTableCellStyle": {"tableRange": rng, "tableCellStyle": style, "fields": ",".join(style)}}


def table_style_requests(tab_body, tables_in_order, tab, els=None):
    """Column widths, borders, padding, fills for each table's variant, then the cell text, last cell first.

    `els` names the table elements to fill; by default the tab's last tables, which a whole-tab write has just made.
    """
    T, TL = G["table"], G["table_light"]
    reqs = []
    tables = els if els is not None else [el for el in tab_body.get("content", []) if "table" in el][-len(tables_in_order):]
    def line(color, width, dash=T["dash"]):
        return {"color": rgb(color), "width": pt(width), "dashStyle": dash}
    pad = pt(T["padding_pt"])
    cells = []
    for el, (rows, meta) in zip(tables, tables_in_order):
        t, loc = el["table"], {"index": el["startIndex"], "tabId": tab}
        nrows, ncols = t["rows"], t["columns"]
        light, header = meta["variant"] == "light", meta["header"]
        for ci, w in enumerate(column_widths(rows)):
            reqs.append({"updateTableColumnProperties": {"tableStartLocation": loc, "columnIndices": [ci],
                                                         "tableColumnProperties": {"widthType": "FIXED_WIDTH", "width": pt(w)}, "fields": "width,widthType"}})
        whole = cell_range(loc, 0, 0, nrows, ncols)
        edges = ("borderTop", "borderBottom", "borderLeft", "borderRight")
        if light:
            # No fill and no verticals: white edges everywhere, then a separator under every row, then the header rule.
            reqs.append(cell_style(whole, {**{e: line("FFFFFF", 1, "SOLID") for e in edges},
                                           "paddingTop": pad, "paddingBottom": pad, "paddingLeft": pad, "paddingRight": pad}))
            reqs.append(cell_style(whole, {"borderBottom": line(TL["separator"], TL["separator_pt"], TL["dash"])}))
            if header:
                reqs.append(cell_style(cell_range(loc, 0, 0, 1, ncols), {"borderBottom": line(TL["rule"], TL["rule_pt"], TL["dash"])}))
        else:
            reqs.append(cell_style(whole, {**{e: line(T["border"], T["border_pt"]) for e in edges},
                                           "paddingTop": pad, "paddingBottom": pad, "paddingLeft": pad, "paddingRight": pad}))
            if header:
                # After the body grid, so the edge the two share takes the header colour.
                reqs.append(cell_style(cell_range(loc, 0, 0, 1, ncols), {"backgroundColor": rgb(T["header_fill"]),
                                                                         **{e: line(T["header_border"], T["border_pt"]) for e in edges}}))
            first = 1 if header else 0
            if T["first_col"] and nrows > first:
                reqs.append(cell_style(cell_range(loc, first, 0, nrows - first, 1), {"backgroundColor": rgb(T["first_col_fill"])}))
        if header and T.get("pin_header") and nrows > 1:
            reqs.append({"pinTableHeaderRows": {"tableStartLocation": loc, "pinnedHeaderRowsCount": 1}})
        # A row moves whole to the next page rather than splitting.
        reqs.append({"updateTableRowStyle": {"tableStartLocation": loc, "rowIndices": list(range(nrows)), "tableRowStyle": {"preventOverflow": True}, "fields": "preventOverflow"}})
        head_color = TL["header_text"] if light else T["header_text"]
        for r, trow in enumerate(t["tableRows"]):
            for c, tcell in enumerate(trow["tableCells"]):
                runs = rows[r][c] if r < len(rows) and c < len(rows[r]) else []
                cells.append((tcell["content"][0]["startIndex"], runs, header and r == 0, head_color, c == 0 and r >= (1 if header else 0)))
    for start, runs, is_head, head_color, is_label in sorted(cells, key=lambda x: -x[0]):
        text = runs_text(runs).strip(" \t\n")  # not .strip(): it would eat the thin spaces padding inline code
        end = start + u16(text) if text else start + 1
        if text:
            reqs.append({"insertText": {"location": {"index": start, "tabId": tab}, "text": text}})
        ts = {"fontSize": pt(T["font_pt"]), "weightedFontFamily": {"fontFamily": T["header_font"] if is_head else T["body_font"]}, "bold": bool((is_label and T.get("bold_first_col")) or (is_head and T.get("header_bold"))),
              "foregroundColor": rgb(head_color if is_head else T["text"])}
        reqs.append({"updateTextStyle": {"range": {"startIndex": start, "endIndex": end, "tabId": tab}, "textStyle": ts,
                                         "fields": "fontSize,weightedFontFamily,bold,foregroundColor"}})
        reqs.append({"updateParagraphStyle": {"range": {"startIndex": start, "endIndex": end, "tabId": tab},
                                              "paragraphStyle": {"spaceAbove": pt(0), "spaceBelow": pt(0), "lineSpacing": T["line_spacing"]},
                                              "fields": "spaceAbove,spaceBelow,lineSpacing"}})
        if text and not is_head:
            reqs += style_requests(list(runs), start, tab, base_size=T["font_pt"])
            # A bulleted line inside a cell hangs its wrapped text under the first word, with a little air below.
            off = 0
            for line_text in text.split("\n"):
                if line_text.startswith("\u2022 "):
                    a = start + off; z = a + u16(line_text)
                    reqs.append({"updateParagraphStyle": {"range": {"startIndex": a, "endIndex": z, "tabId": tab},
                                                          "paragraphStyle": {"indentStart": pt(9), "indentFirstLine": pt(0), "spaceBelow": pt(2)},
                                                          "fields": "indentStart,indentFirstLine,spaceBelow"}})
                off += u16(line_text) + 1
    return reqs


def heading_slug(text):
    """The anchor a markdown heading gets, the way the sources write their #links."""
    return re.sub(r"[^\w\- ]", "", text.strip().lower()).replace(" ", "-")


def walk_paragraphs(content):
    """Every paragraph in a tab body, table cells included, in order."""
    for el in content:
        if "paragraph" in el:
            yield el["paragraph"]
        for row in el.get("table", {}).get("tableRows", []):
            for cell in row["tableCells"]:
                yield from walk_paragraphs(cell["content"])


def block_runs(blocks):
    """Each paragraph's runs in the order the Doc holds them, table cells included."""
    for b in blocks:
        if b[0] in ("h", "p", "li", "callout", "quote"):
            yield b[-1]
        elif b[0] == "table":
            for row in b[1]:
                yield from row


def internal_targets(blocks):
    """Every internal link in a tab, in order, as "file#anchor"; a link split over styled runs counts once."""
    out = []
    for runs in block_runs(blocks):
        prev = None
        for t, st in runs:
            if not t: continue
            link = next((x[6:] for x in st if x.startswith("link:@")), None)
            if link and link != prev:
                out.append(link)
            prev = link
    return out


def anchor_index(blocks):
    """A tab's heading anchors: ({anchor: heading position}, anchors two headings share)."""
    seen, idx, shared = {}, {}, set()
    for i, b in enumerate(x for x in blocks if x[0] == "h"):
        slug = heading_slug(runs_text(b[2]))
        n = seen.get(slug, 0); seen[slug] = n + 1
        anchor = slug if n == 0 else f"{slug}-{n}"
        if anchor in idx: shared.add(anchor)
        idx.setdefault(anchor, i)
    return idx, shared


def check_links(plan):
    """Every internal link that points nowhere or at an anchor two headings share, named with its tab."""
    maps = {k: anchor_index(b) for k, _, b in plan}
    problems = []
    for key, _, blocks in plan:
        for target in internal_targets(blocks):
            f, _, anchor = target.partition("#")
            if f not in maps:
                problems.append(f"{key}: link to {target}: no tab is built from {f}")
            elif anchor and anchor in maps[f][1]:
                problems.append(f"{key}: link to {target}: two headings in {f} share that anchor")
            elif anchor and anchor not in maps[f][0]:
                problems.append(f"{key}: link to {target}: no heading in {f} has that anchor")
    return problems


def doc_headings(content):
    """A tab's headings in order, as Docs heading ids ("" for a title Docs gave no id)."""
    out = []
    for el in content:
        ps = el.get("paragraph", {}).get("paragraphStyle", {})
        kind = ps.get("namedStyleType", "")
        if kind == "TITLE" or kind.startswith("HEADING_"):
            out.append(ps.get("headingId") or "")
    return out


def link_key(link):
    """An internal link read back from Docs as (tab id, heading id), or None for an outside link."""
    if not link: return None
    if "heading" in link: return (link["heading"].get("tabId"), link["heading"].get("id"))
    if link.get("headingId"): return (link.get("tabId"), link["headingId"])
    if link.get("tabId") and not link.get("url"): return (link["tabId"], "")
    if link.get("url", "").startswith(INTERNAL): return ("?", "")
    return None


def link_pass(doc, plan):
    """Requests that point every internal link at its heading, read against the Doc as it now is.

    Links are matched to the markdown by order within each tab. Returns (requests, links in place, notes).
    """
    tid_of = {k: t for k, t, _ in plan}
    maps = {k: anchor_index(b)[0] for k, _, b in plan}
    heads, counts = {}, {}
    for key, tid, blocks in plan:
        body = tab_body(doc, tid) or {}
        heads[key] = doc_headings(body.get("content", []))
        counts[key] = sum(1 for b in blocks if b[0] == "h")
    reqs, placed, notes = [], 0, []
    for key, tid, blocks in plan:
        want = internal_targets(blocks)
        groups = []
        for para in walk_paragraphs((tab_body(doc, tid) or {}).get("content", [])):
            prev = None
            for e in para["elements"]:
                lk = link_key(e.get("textRun", {}).get("textStyle", {}).get("link"))
                if lk is None:
                    prev = None; continue
                if lk == prev: groups[-1][1].append(e)
                else: groups.append([lk, [e]])
                prev = lk
        if len(groups) != len(want):
            notes.append(f"{key}: {len(want)} internal links in the markdown, {len(groups)} in the Doc; left pointing at their tabs")
            continue
        for (cur, els), target in zip(groups, want):
            f, _, anchor = target.partition("#")
            i = maps.get(f, {}).get(anchor) if anchor else None
            hid = ""
            if i is not None and counts.get(f) == len(heads.get(f, [])):
                hid = heads[f][i]
            elif i is not None:
                notes.append(f"{key}: {f} has {counts.get(f)} headings in the markdown and {len(heads.get(f, []))} in the Doc; {target} points at the tab")
            want_key = (tid_of[f], hid)
            placed += 1
            if cur == want_key: continue
            link = {"heading": {"id": hid, "tabId": tid_of[f]}} if hid else {"tabId": tid_of[f]}
            for e in els:
                reqs.append({"updateTextStyle": {"range": {"startIndex": e["startIndex"], "endIndex": e["endIndex"], "tabId": tid},
                                                 "textStyle": {"link": link}, "fields": "link"}})
    return reqs, placed, notes


def flat(text, code=False):
    """Text cut into lines for comparing, with objects, thin spaces and soft breaks evened out.

    Prose lines are trimmed and their spaces collapsed; code keeps its indentation, since that is meaning.
    """
    text = OBJ_RE.sub("[obj]", text).replace("\u2009", "").replace(SOFT_BREAK, "\n")
    if code:
        return [line.rstrip() for line in text.split("\n")]
    return [re.sub(r"\s+", " ", line).strip() for line in text.split("\n")]


def markdown_lines(blocks):
    """What a tab's text should read as, line by line, from its markdown blocks."""
    out = []
    for b in blocks:
        k = b[0]
        if k == "h": out += flat(runs_text(b[2]))
        elif k == "li": out += flat(re.sub(r"^\[[ xX]\]\s+", "", runs_text(b[3])))
        elif k == "table": out += [" | ".join(" ".join(x for x in flat(runs_text(c)) if x) for c in row) for row in b[1]]
        elif k in ("code", "diagram"): out += flat(b[1], code=True)
        elif k in ("mermaid", "drawio"): out.append("[obj]")
        elif k in ("p", "quote", "callout"): out += flat(runs_text(b[-1]))
    return [x for x in out if x]


def doc_lines(content):
    """What a tab's text reads as in the Doc, line by line; chips and images read as [obj]."""
    monos = {G["fonts"]["mono"], G["fonts"].get("diagram", G["fonts"]["mono"])}
    def text(par):
        t = ""
        for e in par["elements"]:
            if "textRun" in e: t += e["textRun"]["content"]
            elif any(k in e for k in ("inlineObjectElement", "person", "dateElement", "richLink", "footnoteReference")): t += "[obj]"
        return t
    def is_code(par):
        runs = [e["textRun"] for e in par["elements"] if e.get("textRun", {}).get("content", "").strip()]
        return bool(runs) and all(r.get("textStyle", {}).get("weightedFontFamily", {}).get("fontFamily") in monos for r in runs)
    out = []
    for el in content:
        if "paragraph" in el:
            out += flat(text(el["paragraph"]), code=is_code(el["paragraph"]))
        for row in el.get("table", {}).get("tableRows", []):
            out.append(" | ".join(" ".join(x for p in walk_paragraphs(c["content"]) for x in flat(text(p)) if x) for c in row["tableCells"]))
    return [x for x in out if x]


def diff_tabs(tok, doc_id, parsed, tabs):
    """Print, per tab, how the Doc's text differs from the markdown, and change nothing. Returns the count of tabs that differ."""
    doc, changed = get_doc(tok, doc_id), 0
    for name, _, blocks in parsed:
        tid = tabs.get(name)
        body = tab_body(doc, tid) if tid else None
        if body is None:
            print(f"  {name:28} differs: no such tab in the Doc ({'never published' if not tid else 'deleted there'})")
            changed += 1; continue
        d = list(difflib.unified_diff(markdown_lines(blocks), doc_lines(body.get("content", [])),
                                      f"{name} (markdown)", f"{name} (Doc)", lineterm="", n=1))
        if not d:
            print(f"  {name:28} same"); continue
        changed += 1
        print(f"  {name:28} differs")
        print("\n".join(d))
    return changed


def verify_doc(doc, tabs, state):
    """What the Doc holds, read from the Doc: its tab tree and where every internal link really points.

    Returns (summary lines, problems). A problem is a link to a tab or heading that is gone, a leftover
    placeholder, or a tab whose text changed in the Doc since the last publish.
    """
    tree = all_tabs(doc)
    titles = {tid: t for t, tid, _ in tree}
    heading_ids = {tid: set(h for h in doc_headings((tab_body(doc, tid) or {}).get("content", [])) if h) for tid in titles}
    lines = []
    for t, tid, parent in tree:
        lines.append(f"  tab     {'  ' if parent else ''}{t}  ({tid})")
    kinds = {"heading": 0, "tab": 0, "placeholder": 0, "dangling": 0}
    problems = []
    for key, tid in tabs.items():
        body = tab_body(doc, tid)
        if body is None:
            problems.append(f"{key}: tab {tid} is not in the Doc"); continue
        for para in walk_paragraphs(body.get("content", [])):
            for e in para["elements"]:
                lk = link_key(e.get("textRun", {}).get("textStyle", {}).get("link"))
                if lk is None: continue
                text = e["textRun"]["content"].strip()[:40]
                if lk[0] == "?":
                    kinds["placeholder"] += 1; problems.append(f"{key}: \"{text}\" still has a placeholder address")
                elif lk[0] not in titles or (lk[1] and lk[1] not in heading_ids[lk[0]]):
                    kinds["dangling"] += 1; problems.append(f"{key}: \"{text}\" points at a tab or heading that is gone")
                else:
                    kinds["heading" if lk[1] else "tab"] += 1
        if edited_in_doc(body, state.get(key)):
            problems.append(f"{key}: the Doc text changed since the last publish (see --diff)")
    lines.append(f"verify   {len(tabs)} tabs; internal links: {kinds['heading']} to headings, {kinds['tab']} to tabs, "
                 f"{kinds['dangling']} gone, {kinds['placeholder']} placeholders; {len(problems)} problem(s)")
    return lines, problems


def get_doc(tok, doc_id):
    return gapi(tok, f"{DOCS}/{doc_id}?includeTabsContent=true")


def batch(tok, doc_id, requests, chunk=400):
    for i in range(0, len(requests), chunk):
        gapi(tok, f"{DOCS}/{doc_id}:batchUpdate", "POST", {"requests": requests[i:i + chunk]})


def all_tabs(doc):
    """Every tab as (title, id, parent id or None), children included."""
    out = []
    def walk(ts, parent):
        for t in ts:
            p = t["tabProperties"]; out.append((p["title"], p["tabId"], parent)); walk(t.get("childTabs", []), p["tabId"])
    walk(doc.get("tabs", []), None)
    return out


def tab_body(doc, tab_id):
    def walk(tabs):
        for t in tabs:
            if t["tabProperties"]["tabId"] == tab_id: return t["documentTab"]["body"]
            r = walk(t.get("childTabs", []))
            if r: return r
    return walk(doc.get("tabs", []))


def tighten_table_gaps(tok, doc_id, tid):
    """Shrink the empty lines Google leaves around a table, so a table sits close to the text beside it."""
    content = tab_body(get_doc(tok, doc_id), tid).get("content", [])
    reqs = []
    for i, el in enumerate(content):
        p = el.get("paragraph")
        if not p or "".join(x.get("textRun", {}).get("content", "") for x in p["elements"]) != "\n":
            continue
        beside = [content[j] for j in (i - 1, i + 1) if 0 <= j < len(content)]
        if not any("table" in n for n in beside):
            continue
        rng = {"startIndex": el["startIndex"], "endIndex": el["endIndex"], "tabId": tid}
        reqs.append({"updateParagraphStyle": {"range": rng, "paragraphStyle": {"spaceAbove": pt(0), "spaceBelow": pt(0), "lineSpacing": 100},
                                              "fields": "spaceAbove,spaceBelow,lineSpacing"}})
        reqs.append({"updateTextStyle": {"range": rng, "textStyle": {"fontSize": pt(4)}, "fields": "fontSize"}})
    if reqs:
        batch(tok, doc_id, reqs)


def write_tab(tok, doc_id, tid, blocks, clear=True):
    body = tab_body(get_doc(tok, doc_id), tid)
    end = body["content"][-1]["endIndex"]
    wipe = [{"deleteContentRange": {"range": {"startIndex": 1, "endIndex": end - 1, "tabId": tid}}}] if clear and end > 2 else []
    reqs, tables = tab_requests(blocks, tid, opening=clear)
    if not clear:
        shift = end - 2  # append before the tab's final newline, which the API keeps
        for r in reqs:
            for k in ("insertText",):
                if k in r: r[k]["location"]["index"] += shift
            for k in ("updateParagraphStyle", "updateTextStyle", "createParagraphBullets"):
                if k in r: r[k]["range"]["startIndex"] += shift; r[k]["range"]["endIndex"] += shift
    # One batchUpdate is applied whole or not at all, so a failure never leaves the tab empty.
    batch(tok, doc_id, wipe + named_style_requests(tid) + reqs, chunk=100000)
    if tables:
        body = tab_body(get_doc(tok, doc_id), tid)
        batch(tok, doc_id, table_insert_requests(find_markers(body), tables, tid))
        body = tab_body(get_doc(tok, doc_id), tid)
        batch(tok, doc_id, table_style_requests(body, tables, tid))
    place_objects(tok, doc_id, tid)
    return len(reqs), len(tables)


SAMPLES_MD = "## " + SAMPLES_HEADING + """

Every block /gdoc and /word-doc can write, once each, in the shared style. Compare against the samples above and change the spec, not the document.

### Paragraph with inline styles

Plain text with **bold**, *italic*, `inline code`, and [a link](https://example.com). Sentences are short and the point comes first.

### Bullets

- A first point
- A second point, with a nested list
    - A nested point
    - Another nested point
- A third point

### Numbered steps

1. Read the spec
2. Change the spec, not the document
3. Re-run the skill

### Checklist

- [ ] Review the Style Guide
- [ ] Change the spec
- [ ] Re-run both skills

### Table

| Column | What it holds | Why it matters |
|---|---|---|
| Source | A logical feed | Each upload is a generation |
| Claim | One source's value for one field | Never overwritten |
| Revision | The whole catalog at one moment | Every export pins one |

### Table, light variant

A comment line `<!-- table: light -->` before a table picks the light variant, for lighter concerns.

<!-- table: light -->
| Column | What it holds | Why it matters |
|---|---|---|
| Source | A logical feed | Each upload is a generation |
| Claim | One source's value for one field | Never overwritten |
| Revision | The whole catalog at one moment | Every export pins one |

### Card table

An empty header row makes a card: no header, the first column tinted.

| | |
|---|---|
| For | Engineering |
| Serves | The technical discussion with the team |
| Answers to | Doc 02 for the words |

### Code block

```python
def current(field, claims, order):
    # the first ranked source wins
    ranked = [c for s in order for c in claims if c.source == s]
    return ranked[0] if ranked else None
```

```markdown
## A heading in markdown

Some **bold** text, a [link](https://example.com), and a list:

- one
- two
```

### Text diagram

```
  Source ─▶ Source file ─▶ Source row ─▶ Claim ─▶ Record ─▶ Revision
```

### Callouts

> [!NOTE] A note carries context the reader can skip.

> [!TIP] A tip names a shortcut worth taking.

> [!WARNING] A warning names a way to lose data or time.

> [!IMPORTANT] An important block names the one thing the reader must not miss.

> [!CAUTION] A caution names an irreversible action.

### Quote

> Stop arguing about the model in a meeting; argue about row 41.

### Rich content

A footnote sits at the end of a sentence.[^1] Chips carry live objects: a person, [Aakarsh](mailto:aakarsh@versable.ai), a date, [Oct 1, 2026](date:2026-10-01), and a Google file as a rich link: <DOC_URL>

An inline image from a public URL:

![Sample image](https://www.google.com/images/branding/googlelogo/2x/googlelogo_color_272x92dp.png)

A rule separates sections:

---

Text after the rule.

[^1]: A footnote is written as [^1] in the text and a [^1]: line anywhere in the file.
"""


def archive(tok, doc_id, cfg, confirm):
    """Retire an old Doc: its title (the Drive file name) gains an [Archive] prefix, then it goes to the trash.

    Trash, not permanent delete: Drive keeps it restorable for 30 days. Refuses a Doc outside the
    config's folder or the Doc the config currently publishes to."""
    files = "https://www.googleapis.com/drive/v3/files"
    meta = gapi(tok, f"{files}/{doc_id}?fields=id,name,parents,trashed&supportsAllDrives=true")
    print(f"archive  {meta['name']!r}  ({doc_id}), trashed={meta.get('trashed')}")
    if doc_id == cfg.get("doc_id"):
        print("STOP: that is the Doc this config publishes to."); return 2
    if cfg["folder"] not in meta.get("parents", []):
        print(f"STOP: the Doc is not in the config's folder {cfg['folder']}."); return 2
    if not confirm:
        print("STOP: re-run with --confirm to rename and trash it."); return 2
    name = meta["name"] if meta["name"].startswith("[Archive]") else "[Archive] " + meta["name"]
    gapi(tok, f"{files}/{doc_id}?supportsAllDrives=true", "PATCH", {"name": name})
    done = gapi(tok, f"{files}/{doc_id}?supportsAllDrives=true&fields=name,trashed", "PATCH", {"trashed": True})
    print(f"archived {done['name']!r}, trashed={done['trashed']} (restore from Drive's trash within 30 days)")
    return 0


SKIP_HEADINGS = re.compile(r"^(\d+\.\s*)?(open questions?|references|sources|further reading|appendix: links)$", re.I)
SUBTITLE_RE = re.compile(r"^[^|]{1,40} \| [A-Z][a-z]{2} \d{1,2}, \d{4} \| .+$")


def content_checks(blocks, house=True):
    """House-style notes on one tab's markdown: the title block, the Notes section and sections nobody reads.

    Advisory only: each note names what to change, and the publish still runs. With house=False (a config
    "profile" other than "house") only the table-width check runs, for docs with their own deliberate schema.
    """
    notes = []
    if not blocks or blocks[0][0] != "h" or blocks[0][1] != 1:
        return ["the tab does not open with a # Title line"]
    if not house:
        return [n for n in table_width_notes(blocks)]
    title = runs_text(blocks[0][2])
    if len(title.split()) > 5:
        notes.append(f"title has {len(title.split())} words; keep it to one phrase of 5 or fewer")
    sub = runs_text(blocks[1][1]) if len(blocks) > 1 and blocks[1][0] == "p" else ""
    if not SUBTITLE_RE.match(sub):
        notes.append('the line after the title should read "<topic> | <Mon D, YYYY> | <author>"')
    h2 = [i for i, b in enumerate(blocks) if b[0] == "h" and b[1] == 2]
    if not h2 or runs_text(blocks[h2[0]][2]).strip().lower() != "notes":
        notes.append('the first section should be "## Notes"')
    else:
        i, items, other = h2[0] + 1, 0, False
        while i < len(blocks) and blocks[i][0] != "h":
            if blocks[i][0] == "li":
                items += blocks[i][1] == 1
            else:
                other = True
            i += 1
        if other: notes.append("Notes holds only a bullet list")
        if items > 3: notes.append(f"Notes has {items} points; keep it to 3")
    for b in blocks:
        if b[0] == "h" and SKIP_HEADINGS.match(runs_text(b[2]).strip()):
            notes.append(f'"{runs_text(b[2]).strip()}" is a section readers skip; fold what matters into the part it belongs to')
    return notes + table_width_notes(blocks)


def table_width_notes(blocks):
    """A note for each table too wide for the page even with every column at its longest word."""
    notes = []
    tables = [b for b in blocks if b[0] == "table" and b[1]]
    for n, b in enumerate(tables, 1):
        least, _ = column_needs(b[1])
        if sum(least) > G["table"]["page_width_pt"]:
            notes.append(f"table {n} ({len(least)} columns) is wider than the page even with every column at its "
                         "longest word, so Google will break words mid-cell; cut columns or split the table")
    return notes


NUM_PREFIX = re.compile(r"^\d+(?:\.\d+)*\.?\s+")
# Bump when a change to this script changes what a tab looks like, so every tab is written again once.
SCRIPT_REV = "2026-12-11b"


def split_source(text):
    """One long markdown cut at its # headings into tabs, as [(file name, text)].

    A #link whose heading lands in another tab becomes "<file>#<anchor>", with the anchor that heading
    has inside its own tab, so links keep working after the split.
    """
    parts, fence = [], False
    for line in text.split("\n"):
        if line.startswith("```"): fence = not fence
        if not fence and line.startswith("# "):
            parts.append([line])
        elif parts:
            parts[-1].append(line)
    names = ["%02d-%s.md" % (i, heading_slug(NUM_PREFIX.sub("", p[0][2:].strip())) or "tab") for i, p in enumerate(parts, 1)]
    owner, seen = {}, {}
    for i, p in enumerate(parts):
        local, fence = {}, False
        for line in p:
            if line.startswith("```"): fence = not fence; continue
            m = None if fence else re.match(r"^#{1,6} (.+)$", line)
            if not m: continue
            slug = heading_slug(m.group(1))
            n = seen.get(slug, 0); seen[slug] = n + 1
            ln = local.get(slug, 0); local[slug] = ln + 1
            owner.setdefault(slug if n == 0 else f"{slug}-{n}", (i, slug if ln == 0 else f"{slug}-{ln}"))
    out = []
    for i, p in enumerate(parts):
        def sub(m, i=i):
            o = owner.get(m.group(2))
            if not o: return m.group(0)
            return f"[{m.group(1)}]({'' if o[0] == i else names[o[0]]}#{o[1]})"
        body, fence = [], False
        for line in p:
            if line.startswith("```"): fence = not fence
            body.append(line if fence else re.sub(r"\[([^\]]+)\]\(#([^)]+)\)", sub, line))
        out.append((names[i], "\n".join(body).strip() + "\n"))
    return out


def tab_hash(title, parent, blocks):
    """A fingerprint of everything that decides how a tab looks: its text, title, parent, the style and this script."""
    def enc(o):
        if isinstance(o, set): return sorted(o)
        raise TypeError(type(o))
    raw = json.dumps([SCRIPT_REV, title, parent, blocks, G], default=enc, sort_keys=True, ensure_ascii=False)
    raw = OBJ_RE.sub(lambda m: json.dumps(OBJECTS[int(m.group(1))], sort_keys=True), raw)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


# Bump when doc_lines reads text differently, so fingerprints taken before are re-recorded, never compared.
TEXT_REV = "2"


def text_hash(body):
    """A fingerprint of a tab's text as the Doc holds it, used to notice edits made in the Doc."""
    return TEXT_REV + ":" + hashlib.sha256("\n".join(doc_lines((body or {}).get("content", []))).encode()).hexdigest()[:16]


def edited_in_doc(body, entry, blocks=None):
    """True when the Doc's text changed since the last publish and the markdown does not already say the same.

    A fingerprint from an older reading never counts. Once an edit made in the Doc has been carried into the
    markdown, the two read the same and the tab is no longer in conflict.
    """
    old = (entry or {}).get("doc", "")
    if not (old.startswith(TEXT_REV + ":") and text_hash(body) != old):
        return False
    return blocks is None or doc_lines((body or {}).get("content", [])) != markdown_lines(blocks)


# Section patching. A tab is a run of sections, each a heading and what follows it up to the next heading.
# A publish rewrites only the sections whose markdown changed, so the rest of the Doc (its comments, heading
# links and anyone's edits) stays as it is. Which side changed a section is decided against the section
# fingerprints recorded at the last publish: "md_secs" (markdown sections then) and "doc_secs" (Doc sections
# known to match what was published).

def sec_hash(lines):
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()[:16]


def md_sections(blocks):
    """The markdown's sections: [{"blocks", "lines", "hash", "render"}], split before every heading."""
    secs = []
    for b in blocks:
        if b[0] == "h" or not secs:
            secs.append([])
        secs[-1].append(b)
    out = []
    for s in secs:
        lines = markdown_lines(s)
        out.append({"blocks": s, "lines": lines, "hash": sec_hash(lines), "render": tab_hash("", None, s)})
    return out


def doc_sections(content):
    """The Doc tab's sections: [{"start", "end", "lines", "hash", "title"}], split before every title or heading paragraph.

    `end` of the last section stops before the tab's final newline, which the Docs API never deletes.
    """
    secs = []
    for el in content:
        if "paragraph" not in el and "table" not in el:
            continue
        style = el.get("paragraph", {}).get("paragraphStyle", {}).get("namedStyleType", "")
        if style == "TITLE" or style.startswith("HEADING_") or not secs:
            secs.append({"start": el["startIndex"], "els": []})
        secs[-1]["els"].append(el)
    tab_end = content[-1]["endIndex"] - 1 if content else 1
    last = content[-1].get("paragraph") if content else None
    tail_empty = not last or "".join(x.get("textRun", {}).get("content", "") for x in last["elements"]) == "\n"
    for i, s in enumerate(secs):
        s["tail_empty"] = tail_empty
        s["end"] = secs[i + 1]["start"] if i + 1 < len(secs) else tab_end
        s["lines"] = doc_lines(s.pop("els"))
        s["hash"] = sec_hash(s["lines"])
        s["title"] = (s["lines"] or ["(empty)"])[0][:50]
    return secs


def section_plan(md, doc, entry, force=False, keep_doc=False):
    """Which sections to rewrite, which to leave, and which both sides changed.

    Returns (ops, kept, conflicts). Each op is (i1, i2, j1, j2): markdown sections md[i1:i2] replace Doc
    sections doc[j1:j2]. A range only the Doc changed is kept, so edits made in the Doc survive. A range
    both changed is a conflict: markdown wins with `force`, the Doc with `keep_doc`, otherwise the run stops.
    """
    entry = entry or {}
    pub_md, pub_doc, rend = set(entry.get("md_secs", [])), set(entry.get("doc_secs", [])), entry.get("render", {})
    codes = difflib.SequenceMatcher(None, [m["hash"] for m in md], [d["hash"] for d in doc], autojunk=False).get_opcodes()
    # A section whose text appears on both sides of the diff in different places was moved; who moved it is unknown.
    loose_md = {m["hash"] for t, i1, i2, _, _ in codes if t != "equal" for m in md[i1:i2]}
    loose_doc = {d["hash"] for t, _, _, j1, j2 in codes if t != "equal" for d in doc[j1:j2]}
    moved = loose_md & loose_doc
    ops, kept, conflicts = [], [], []
    # Neighbouring changed sections land in one run; pairing them by heading lets each be decided alone.
    runs = []
    for tag, i1, i2, j1, j2 in codes:
        if tag != "replace":
            runs.append((tag, i1, i2, j1, j2)); continue
        heads = lambda xs: [(x["lines"] or [""])[0] for x in xs]
        for t, a1, a2, b1, b2 in difflib.SequenceMatcher(None, heads(md[i1:i2]), heads(doc[j1:j2]), autojunk=False).get_opcodes():
            if t == "equal":
                runs += [("pair", i1 + a1 + n, i1 + a1 + n + 1, j1 + b1 + n, j1 + b1 + n + 1) for n in range(a2 - a1)]
            else:
                runs.append((t, i1 + a1, i1 + a2, j1 + b1, j1 + b2))
    for tag, i1, i2, j1, j2 in runs:
        if tag == "equal":
            # Same text, but the style or this script changed how it renders.
            ops += [(i, i + 1, j, j + 1) for i, j in zip(range(i1, i2), range(j1, j2))
                    if rend.get(md[i]["hash"]) not in (None, md[i]["render"])]
            continue
        M, D = md[i1:i2], [d for d in doc[j1:j2] if d["lines"]]  # an empty section holds nothing to keep
        md_changed = any(m["hash"] not in pub_md for m in M) or any(d["hash"] in pub_doc for d in D)
        doc_changed = any(d["hash"] not in pub_doc for d in D) or any(m["hash"] in pub_md for m in M)
        label = ", ".join(x["title"] for x in D) or "(new) " + ", ".join((m["lines"] or [""])[0][:40] for m in M)
        if any(x["hash"] in moved for x in M + D):
            md_changed = doc_changed = True
        if md_changed and doc_changed and not force:
            (kept if keep_doc else conflicts).append(label)
        elif md_changed or (force and doc_changed):
            ops.append((i1, i2, j1, j2))
        else:
            kept.append(label)
    return sorted(ops, key=lambda o: o[2]), kept, conflicts


def shift_requests(reqs, by):
    """Move requests written for the start of a tab to an index further in."""
    for r in reqs:
        if "insertText" in r:
            r["insertText"]["location"]["index"] += by
        for k in ("updateParagraphStyle", "updateTextStyle", "createParagraphBullets", "deleteParagraphBullets"):
            if k in r:
                r[k]["range"]["startIndex"] += by; r[k]["range"]["endIndex"] += by
    return reqs


def patch_requests(md, doc, ops, tid):
    """The text pass for a section patch: one list of requests, the lowest op in the tab applied last.

    Returns (requests, tables in reading order). Table markers are numbered across all ops.
    """
    tab_end = doc[-1]["end"] if doc else 1
    per_op, tables = [], []
    for i1, i2, j1, j2 in sorted(ops, key=lambda o: o[2]):
        a = doc[j1]["start"] if j1 < len(doc) else tab_end
        b = doc[j2 - 1]["end"] if j2 > j1 else a
        head = [{"deleteContentRange": {"range": {"startIndex": a, "endIndex": b, "tabId": tid}}}] if b > a else []
        if j1 == j2 == len(doc) and doc and not doc[-1]["tail_empty"]:
            # Appending after a last line that holds text: break that line first, then write into the new empty one.
            head = [{"insertText": {"location": {"index": a, "tabId": tid}, "text": "\n"}}]
            a += 1; b = a
        blocks = [x for m in md[i1:i2] for x in m["blocks"]]
        reqs, markers, cursor = tab_requests(blocks, tid, opening=(a == 1), marker_base=len(tables), reset=True, want_end=True)
        shift_requests(reqs, a - 1)
        tables += markers
        tail = []
        if j2 == len(doc) and cursor > 1:
            # The tab's final empty line keeps the style of whatever was deleted above it; make it plain.
            end = a - 1 + cursor
            tail = reset_requests(end, end + 1, tid)
        per_op.append((a, head + reqs + tail))
    out = []
    for _, reqs in sorted(per_op, key=lambda x: -x[0]):
        out += reqs
    return out, tables


def empty_table(el):
    return all("".join(x.get("textRun", {}).get("content", "") for p in walk_paragraphs(c["content"]) for x in p["elements"]).strip() == ""
               for row in el["table"]["tableRows"] for c in row["tableCells"])


def patch_tab(tok, doc_id, tid, md, doc, ops):
    """Rewrite only the sections in `ops`; returns (requests, tables)."""
    reqs, tables = patch_requests(md, doc, ops, tid)
    # One batchUpdate is applied whole or not at all, so a failure leaves the tab as it was.
    batch(tok, doc_id, named_style_requests(tid) + reqs, chunk=100000)
    if tables:
        body = tab_body(get_doc(tok, doc_id), tid)
        batch(tok, doc_id, table_insert_requests(find_markers(body), tables, tid))
        body = tab_body(get_doc(tok, doc_id), tid)
        new = [el for el in body.get("content", []) if "table" in el and empty_table(el)]
        if len(new) != len(tables):
            raise SystemExit(f"STOP: expected {len(tables)} new tables in tab {tid}, found {len(new)} empty ones; run --diff")
        batch(tok, doc_id, table_style_requests(body, tables, tid, els=new))
    place_objects(tok, doc_id, tid)
    return len(reqs), len(tables)


def record_sections(entry, md, doc_after, md_published):
    """Remember this publish's section fingerprints, so the next run can tell a Doc edit from a markdown edit.

    A Doc section counts as published when it reads the same as a published markdown section, or was published
    before and is still there. A Doc section that differs stays unpublished, so it is kept until the markdown
    changes it too, and then the run stops.
    """
    if md_published:
        entry["md_secs"] = [m["hash"] for m in md]
        entry["render"] = {m["hash"]: m["render"] for m in md}
    pub_md, old = set(entry.get("md_secs", [])), set(entry.get("doc_secs", []))
    entry["doc_secs"] = sorted({d["hash"] for d in doc_after if d["hash"] in pub_md or d["hash"] in old})


def load_tabs(cfg, base):
    """The tabs to publish as [(file key, title, blocks)]: the cover first, from files or from one split source."""
    if cfg.get("source"):
        src = (base / cfg["source"]).resolve()
        pieces, folder = split_source(strip_md(src.read_text())), src.parent
    else:
        pieces = [(pathlib.Path(rel).name, strip_md((base / rel).read_text())) for rel in [cfg["cover"]] + list(cfg["docs"])]
        folder = base
    out = []
    for name, text in pieces:
        m = re.search(r"^# (.+)$", text, flags=re.M)
        out.append((name, m.group(1).strip() if m else pathlib.Path(name).stem, md_blocks(text, folder)))
    return out


def build_order(parsed, cfg):
    """Reading order with group parent tabs added: [(key, title, blocks, parent key or None)].

    "groups" maps a stable key to {"title", "docs"} (or, older form, a title to its list of files), so a
    group's title can change without making its tabs again.
    """
    groups = {}
    for gk, gv in cfg.get("groups", {}).items():
        groups[gk] = gv if isinstance(gv, dict) else {"title": gk, "docs": gv}
    parent_of = {f: gk for gk, g in groups.items() for f in g["docs"]}
    titles = {n: t for n, t, _ in parsed}
    order, keys = [], set()
    for name, title, blocks in parsed:
        g = parent_of.get(name)
        if g and "group:" + g not in keys:
            page = f"# {groups[g]['title']}\n\n" + "\n".join(f"- [{titles[f]}]({f})" for f in groups[g]["docs"] if f in titles) + "\n"
            order.append(("group:" + g, groups[g]["title"], md_blocks(page), None)); keys.add("group:" + g)
        order.append((name, title, blocks, "group:" + g if g else None))
    return order


def doc_name(cfg):
    """The Drive file name: "<Title> | <Mon D, YYYY> | <author>", the date fixed at creation."""
    import datetime
    cfg.setdefault("date", datetime.date.today().strftime("%b %-d, %Y"))
    author = cfg.get("author") or G.get("author")
    return " | ".join(x for x in (cfg["title"], cfg["date"], author) if x)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config"); ap.add_argument("--confirm", action="store_true")
    ap.add_argument("--dry-run", "--plan", dest="dry_run", action="store_true",
                    help="show which tabs would be written and check every internal link; local only, no Google calls")
    ap.add_argument("--status", action="store_true", help="check the gcloud account, folder and Drive scope")
    ap.add_argument("--force", action="store_true", help="consider every tab, and let the markdown win where both it and the Doc changed a section")
    ap.add_argument("--keep-doc", action="store_true", help="where both the markdown and the Doc changed a section, keep the Doc's version this run")
    ap.add_argument("--full", action="store_true", help="rewrite whole tabs instead of only their changed sections (loses comments and edits in them)")
    ap.add_argument("--verbose", action="store_true", help="list every content check, not just their count")
    ap.add_argument("--only", metavar="TABS",
                    help="write only these tabs (comma-separated file names or tab titles); other tabs and their titles are left as they are")
    ap.add_argument("--verify", action="store_true",
                    help="read the Doc back: its tabs, where every internal link points, and edits since the last publish; changes nothing")
    ap.add_argument("--samples", metavar="TAB", help="append one sample of every block to the named tab")
    ap.add_argument("--diff", action="store_true", help="show how each tab's text in the Doc differs from the markdown; changes nothing")
    ap.add_argument("--archive", metavar="DOC_ID", help="with --confirm: prefix a Doc's title with [Archive] and move it to Drive's trash")
    a = ap.parse_args()
    cfg_path = pathlib.Path(a.config).resolve(); cfg = json.loads(cfg_path.read_text()); base = cfg_path.parent
    # A doc may ask for its own faces (title, heading, body); the body face also sets the table text.
    if cfg.get("fonts"):
        apply_fonts(cfg["fonts"])
        print(f"fonts    {G['fonts']}")
    if cfg.get("pageless", True):
        apply_pageless()
    # A doc may also ask for its own rhythm: [space above, space below] per heading level and "body".
    if cfg.get("spacing"):
        G["spacing"].update(cfg["spacing"])
    # Readability: a dict overrides the body defaults, false leaves Docs' own.
    if cfg.get("readability") is False:
        READ.clear()
    elif isinstance(cfg.get("readability"), dict):
        READ.update(cfg["readability"])
    # A publish rewrites the whole Doc, so a Doc the owner now edits by hand refuses it until the lock is removed.
    if a.confirm and not a.archive and cfg.get("locked"):
        print(f"STOP: this Doc is locked: {cfg['locked']}"); return 2
    print(f"folder   https://drive.google.com/drive/folders/{cfg['folder']}")
    print(f"title    {cfg['title']}")
    print(f"doc_id   {cfg.get('doc_id') or '(none yet: first run creates the Doc)'}")

    house = cfg.get("profile", "house") == "house"
    parsed = load_tabs(cfg, base)
    order = build_order(parsed, cfg)
    state = cfg.get("state", {})
    hashes = {k: tab_hash(t, pk, b) for k, t, b, pk in order}
    n_checks, checked = 0, 0
    for name, _, blocks in parsed:
        notes = content_checks(blocks, house)
        n_checks += len(notes); checked += bool(notes)
        if a.verbose:
            for w in notes: print(f"    check  {name}: {w}")
    if n_checks:
        print(f"checks   {n_checks} notes on {checked} tab(s){'' if a.verbose else ' (--verbose lists them)'}"
              f"{'' if house else '; profile ' + cfg['profile'] + ' skips the house title and Notes checks'}")
    rel = [(k, None, b) for k, _, b, _ in order]
    files = {k for k, _, _, _ in order}
    problems = check_links([(k, t, relink(b, files, k)) for k, t, b in rel])
    for p in problems: print(f"  LINK   {p}")
    writes = [k for k, _, _, _ in order if a.force or state.get(k, {}).get("hash") != hashes[k]]
    print(f"plan     {len(order)} tabs: {len(writes)} to write, {len(order) - len(writes)} unchanged"
          + (f" ({', '.join(writes)})" if 0 < len(writes) <= 6 else ""))
    if a.dry_run:
        return 2 if problems else 0
    if problems and (a.confirm or a.samples):
        print("STOP: fix the links above first; nothing was written."); return 2

    acct = sh("gcloud", "auth", "list", "--filter=status:ACTIVE", "--format=value(account)")
    print(f"account  {acct}  (expected {cfg['account']})")
    if acct != cfg["account"]:
        print(f"STOP: active gcloud account is not {cfg['account']}."); return 2
    tok = sh("gcloud", "auth", "print-access-token")
    with urllib.request.urlopen(f"https://oauth2.googleapis.com/tokeninfo?access_token={tok}", timeout=20) as r:
        sc = json.load(r).get("scope", "").split()
    if a.status: print("scopes   " + " ".join(x.rsplit('/', 1)[-1] for x in sc))
    if not any(x in sc for x in DRIVE_SCOPES):
        print("STOP: the gcloud token has no Drive scope. The owner runs, once, in a browser:\n  gcloud auth login --enable-gdrive-access"); return 2
    if a.status: return 0
    if a.archive:
        return archive(tok, a.archive, cfg, a.confirm)
    if a.verify:
        if not cfg.get("doc_id"): print("STOP: no doc_id in the config; nothing is published yet."); return 2
        lines, problems = verify_doc(get_doc(tok, cfg["doc_id"]), cfg.get("tabs", {}), state)
        print("\n".join(lines))
        for p in problems: print(f"  PROBLEM {p}")
        return 1 if problems else 0
    if a.diff:
        if not cfg.get("doc_id"): print("STOP: no doc_id in the config; nothing is published yet."); return 2
        n = diff_tabs(tok, cfg["doc_id"], parsed, cfg.get("tabs", {}))
        print(f"diff     {n} tab(s) differ from the markdown; the Doc was not changed"); return 0
    if not a.confirm and not a.samples: print("STOP: re-run with --confirm after the owner confirms the account and folder above."); return 2

    doc_id = cfg.get("doc_id")
    if not doc_id:
        meta = {"name": doc_name(cfg), "mimeType": "application/vnd.google-apps.document", "parents": [cfg["folder"]]}
        doc_id = gapi(tok, "https://www.googleapis.com/drive/v3/files?supportsAllDrives=true", "POST", meta)["id"]
        cfg["doc_id"] = doc_id; cfg_path.write_text(json.dumps(cfg, indent=2) + "\n")
        print(f"created  {doc_id}")
    doc = get_doc(tok, doc_id)

    if a.samples:
        by_title = {t: tid for t, tid, _ in all_tabs(doc)}
        tid = by_title.get(a.samples)
        if not tid: print(f"STOP: no tab titled {a.samples!r}; tabs are {sorted(by_title)}"); return 2
        # Replace the previous samples, from their heading to the end of the tab; the owner's own samples above stay.
        body = tab_body(doc, tid)
        start = next((el["startIndex"] for el in body["content"] if "paragraph" in el and SAMPLES_HEADING in
                      "".join(x.get("textRun", {}).get("content", "") for x in el["paragraph"]["elements"])), None)
        end = body["content"][-1]["endIndex"]
        if start and end - 1 > start:
            batch(tok, doc_id, [{"deleteContentRange": {"range": {"startIndex": start, "endIndex": end - 1, "tabId": tid}}}])
            print(f"  removed the previous samples ({end - 1 - start} characters)")
        samples = SAMPLES_MD.replace("DOC_URL", f"https://docs.google.com/document/d/{doc_id}/edit")
        n, t = write_tab(tok, doc_id, tid, md_blocks(samples), clear=False)
        print(f"  appended samples to {a.samples!r}: {n} requests, {t} tables")
        print(f"url      https://docs.google.com/document/d/{doc_id}/edit?tab={tid}"); return 0

    # Tabs: reuse each one this config made before; make the missing ones, parents before children.
    tabs = cfg.setdefault("tabs", {})
    old_ids = set(tabs.values())
    existing = {tid: (t, pa) for t, tid, pa in all_tabs(doc)}
    first_tab = doc["tabs"][0]["tabProperties"]["tabId"]
    ids, made = {order[0][0]: first_tab}, set()
    for children in (False, True):
        adds, idx = [], {}
        for key, title, _, pk in order[1:]:
            if bool(pk) != children: continue
            parent_tid = ids[pk] if pk else None
            i = idx.get(pk, 0 if pk else 1); idx[pk] = i + 1
            tid = tabs.get(key) if tabs.get(key) in existing else None
            if tid and existing[tid][1] != parent_tid:
                print(f"  moves   {key}: made again under its new parent; links into its old tab stop working")
                tid = None
            if not tid:
                tid = next((t for t, (ti, pa) in existing.items() if ti == title[:50] and pa == parent_tid and t not in ids.values()), None)
            if tid:
                ids[key] = tid; continue
            props = {"title": title[:50], "index": i}
            if parent_tid: props["parentTabId"] = parent_tid
            adds.append((key, title[:50], parent_tid, {"addDocumentTab": {"tabProperties": props}}))
        if adds:
            # Tab titles are unique across a Doc. An old tab of this config whose title a new one takes goes first;
            # a tab this config never made is someone else's, so the run stops rather than delete it.
            taken = {x[1] for x in adds}
            clash = [t for t, (ti, _) in existing.items() if ti in taken and t not in ids.values()]
            foreign = [existing[t][0] for t in clash if t not in old_ids]
            if foreign:
                print(f"STOP: tabs this config did not make already use the titles {foreign}; rename or remove them in the Doc"); return 2
            batch(tok, doc_id, [{"deleteTab": {"tabId": t}} for t in clash] + [x[3] for x in adds])
            existing = {tid: (t, pa) for t, tid, pa in all_tabs(get_doc(tok, doc_id))}
            for key, title, parent_tid, _ in adds:
                ids[key] = next(t for t, (ti, pa) in existing.items() if ti == title and pa == parent_tid and t not in ids.values())
                made.add(key)
    plan = [(key, ids[key], blocks) for key, _, blocks, _ in order]
    # --only touches the named tabs alone: no other tab is written, renamed or removed.
    only = {x.strip() for x in (a.only or "").split(",") if x.strip()}
    chosen = {k for k, t, _, _ in order if k in only or t in only} if only else {k for k, _, _ in plan}
    if only and not chosen:
        print(f"STOP: --only matched no tab; tabs are {[t for _, t, _, _ in order]}"); return 2
    stale = [] if only else [{"deleteTab": {"tabId": tid}} for tid in old_ids if tid not in ids.values() and tid in existing]
    renames = [{"updateDocumentTabProperties": {"tabProperties": {"tabId": ids[k], "title": t[:50]}, "fields": "title"}}
               for k, t, _, _ in order if k in chosen and existing.get(ids[k], ("",))[0] != t[:50]]
    if stale or renames:
        batch(tok, doc_id, stale + renames)
    tabs.clear(); tabs.update({key: tid for key, tid, _ in plan})
    cfg_path.write_text(json.dumps(cfg, indent=2) + "\n")

    doc = get_doc(tok, doc_id)
    writes = [k for k, _, _ in plan if k in chosen and (a.force or k in made or state.get(k, {}).get("hash") != hashes[k])]
    # A tab is patched section by section unless it is new or --full asks for whole tabs. A whole-tab write
    # still stops on a tab whose Doc text changed since the last publish.
    patches, conflicts, kept_all = {}, [], []
    for k, tid, b in plan:
        if k not in writes or k in made or a.full:
            continue
        md, dc = md_sections(b), doc_sections(tab_body(doc, tid).get("content", []))
        ops, kept, clash = section_plan(md, dc, state.get(k), a.force, a.keep_doc)
        if "md_secs" not in state.get(k, {}) and not ops and not clash and not kept:
            continue  # first patch of a tab whose text already matches: its style changed, so write it whole
        patches[k] = (md, dc, ops)
        conflicts += [f"{k}: {x}" for x in clash]; kept_all += [f"{k}: {x}" for x in kept]
    whole = [k for k in writes if k not in patches]
    edited = [k for k, tid, b in plan if k in whole and k not in made and edited_in_doc(tab_body(doc, tid), state.get(k), b)]
    if conflicts:
        print("STOP: both the markdown and the Doc changed these sections since the last publish:")
        for c in conflicts: print(f"  both    {c}")
        print("Run --diff and carry the Doc's edits into the markdown; or --force (markdown wins) or --keep-doc (Doc wins). Nothing was written.")
        return 2
    if edited and not a.force:
        print(f"STOP: the Doc was edited in {', '.join(edited)} since the last publish. Run --diff, carry the edits "
              "into the markdown, then publish; or --force to write over them."); return 2
    for x in kept_all: print(f"  kept    {x} (changed only in the Doc; --diff shows it)")
    writes = [k for k in writes if k in whole or patches[k][2]]
    pageless = cfg.get("pageless", True)
    if writes:
        missed = set_document_mode(tok, doc_id, [ids[k] for k in writes], pageless)
        if missed: print(f"  WARNING: Docs did not apply the {'pageless' if pageless else 'pages'} mode to tabs {missed}")

    TAB_IDS.clear(); TAB_IDS.update(tabs)
    uploaded = []
    try:
        for name, tid, blocks in plan:
            if name not in writes and name not in patches: continue
            if name in patches:
                md, dc, ops = patches[name]
                for i1, i2, _, _ in ops:
                    for m in md[i1:i2]:
                        m["blocks"] = relink(diagrams_to_images(tok, cfg["folder"], m["blocks"], uploaded), files, name)
                n, t = patch_tab(tok, doc_id, tid, md, dc, ops) if ops else (0, 0)
                what = f"{sum(i2 - i1 for i1, i2, _, _ in ops)} of {len(md)} sections"
            else:
                blocks = diagrams_to_images(tok, cfg["folder"], blocks, uploaded)
                n, t = write_tab(tok, doc_id, tid, relink(blocks, files, name))
                what = "whole tab"
            if n and cfg.get("tight_tables", G["table"].get("tight_gaps", True)):
                tighten_table_gaps(tok, doc_id, tid)
            state.setdefault(name, {})["hash"] = hashes[name]
            cfg["state"] = state; cfg_path.write_text(json.dumps(cfg, indent=2) + "\n")
            if n: print(f"  wrote   {name:28} {what}, {n} requests, {t} tables")
    finally:
        left = drive_cleanup(tok, uploaded)
        if uploaded: print(f"  images  {len(uploaded)} diagrams inserted; {len(uploaded) - len(left)} upload copies trashed")
        if left: print(f"  WARNING: these uploads are still in the folder: {left}")
    doc = get_doc(tok, doc_id)
    reqs, placed, notes = link_pass(doc, [(k, tid, relink(b, files, k)) for k, tid, b in plan])
    if reqs:
        batch(tok, doc_id, reqs)
        doc = get_doc(tok, doc_id)
    for k, tid, b in plan:
        body = tab_body(doc, tid)
        entry = state.setdefault(k, {})
        entry["doc"] = text_hash(body)
        # The markdown counts as published when this run wrote the tab, or nothing in it changed since the last write.
        record_sections(entry, md_sections(b), doc_sections((body or {}).get("content", [])),
                        k in writes or k in patches or entry.get("hash") == hashes[k])
    cfg["state"] = state; cfg_path.write_text(json.dumps(cfg, indent=2) + "\n")
    print(f"links    {placed} internal links matched, {len(reqs)} retargeted this run")
    for n in notes: print(f"  WARNING: {n}")
    lines, problems = verify_doc(doc, tabs, state)
    print(lines[-1])
    for p in problems: print(f"  PROBLEM {p}")
    print(f"url      https://docs.google.com/document/d/{doc_id}/edit")
    return 0


if __name__ == "__main__":
    sys.exit(main())
