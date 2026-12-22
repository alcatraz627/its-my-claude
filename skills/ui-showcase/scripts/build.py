"""Turn a showcase folder into one HTML page that shows a product as it really is.

    uv run --with pillow python3 build.py FOLDER [--out PAGE.html]

FOLDER holds showcase.json and the pictures it names. `build.py --example` prints a showcase.json to copy.
A section with nothing in it is left out, and a picture named but missing stops the build.
"""
import argparse
import base64
import html
import io
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(Path.home() / ".claude/scripts/pages"))
import pagekit  # noqa: E402

EXAMPLE = {
    "name": "Product name",
    "what": "One sentence: what it is and who uses it.",
    "source": "commit or version the pictures were taken from",
    "made": "2026-12-23",
    "views": [{"key": "desk", "label": "Desk"}, {"key": "phone", "label": "Phone"}],
    "screens": [{"name": "List", "group": "Everyday", "say": "What a person does here.",
                 "shots": {"desk.dark": "list-desk-dark.png", "desk.light": "list-desk-light.png", "phone.dark": "list-phone-dark.png"}}],
    "flows": [{"name": "Answer an agent", "say": "When a person does this.",
               "steps": [{"say": "What they do, then what they see.", "shots": {"desk.dark": "answer-1.png"}}]}],
    "design": {"measured": "measured.json", "named": {"size": [14, 12.5], "gap": [4, 8], "corner": [8]},
               "meaning": [{"name": "Amber", "colour": {"dark": "#ffb340", "light": "#9a5b00"}, "say": "Something waits on you."}]},
    "parts": [{"name": "Button", "say": "Where it is used.", "states": [{"name": "At rest", "shots": {"desk.dark": "button.png"}}]}],
    "themes": [{"name": "Dusk", "say": "What sets it apart.", "shots": {"desk.dark": "dusk-dark.png"}}],
    "variants": [{"name": "How the list shows an answer", "say": "What is being decided.", "link": "http://localhost:5106/dp/answer-rows/",
                  "options": [{"name": "Bold lead", "say": "What this one gains.", "rec": True, "shots": {"desk.dark": "lead-dark.png"}}]}],
    "practices": [{"rule": "What a good product does.", "from": "where the rule comes from", "verdict": "holds", "proof": "what was run or seen"}],
    "gaps": [{"what": "What is wrong, as a person meets it.", "cost": "What it costs them.", "fix": "What would fix it."}],
}
VERDICTS = {"holds": ("Holds", "ok"), "partly": ("Partly", "warn"), "fails": ("Fails", "err"), "not checked": ("Not checked", "dim")}
MAX_SIDE = 1600
esc = html.escape


class Shots:
    """The pictures, each stored once however often it is shown."""

    def __init__(self, folder):
        self.folder, self.ids, self.data, self.missing = folder, {}, {}, []

    def add(self, name):
        if name in self.ids:
            return self.ids[name]
        path = self.folder / name
        if not path.exists():
            self.missing.append(name)
            return None
        from PIL import Image
        im = Image.open(path).convert("RGB")
        im.thumbnail((MAX_SIDE, 4000))
        buf = io.BytesIO()
        im.save(buf, "WEBP", quality=84, method=4)
        key = f"p{len(self.ids)}"
        self.ids[name] = key
        self.data[key] = dict(w=im.width, h=im.height, b=base64.b64encode(buf.getvalue()).decode())
        return key

    def figure(self, shots, caption, say="", number=None, cls=""):
        got = {k: self.add(v) for k, v in (shots or {}).items()}
        first = next((self.data[v] for v in got.values() if v), None)
        ratio = f' style="aspect-ratio:{first["w"]}/{min(first["h"], int(first["w"] * 1.1) if first["w"] > 700 else first["h"])}"' if first else ""
        count = f'<b class="sc-n">{number}</b>' if number else ""
        head = f'<span class="sc-name">{esc(caption)}</span>' if caption else ""
        words = f'<span class="sc-say">{esc(say)}</span>' if say else ""
        return (f'<figure class="sc-shot {cls}" data-shots="{esc(json.dumps(got), quote=True)}" data-name="{esc(caption or say, quote=True)}">'
                f'<button type="button" class="sc-open" aria-label="Open {esc(caption or say, quote=True)}"{ratio}><img alt="" loading="lazy"></button>'
                f'<figcaption>{count}<span>{head}{words}</span><span class="sc-only" hidden></span></figcaption></figure>')


def panel(key, inner):
    return f'<section data-kit-panel="{key}">{inner}</section>'


def grouped(screens, shots):
    out, order = [], []
    for s in screens:
        if s.get("group", "") not in order:
            order.append(s.get("group", ""))
    for g in order:
        out.append((f"<h2>{esc(g)}</h2>" if g else "") + '<div class="sc-grid">' + "".join(shots.figure(s["shots"], s["name"], s.get("say", "")) for s in screens if s.get("group", "") == g) + "</div>")
    return "".join(out)


def scale(title, values, named, draw, unit=""):
    """One measured scale: what is in use, how often, and which values nobody named."""
    if not values:
        return ""
    items = sorted(((float(v) if re.fullmatch(r"[\d.]+", v) else v, n) for v, n in values.items()), key=lambda x: (isinstance(x[0], str), x[0]))
    named = {float(n) if not isinstance(n, str) else n for n in (named or [])}
    strays = [v for v, _ in items if v not in named] if named else []
    note = f"{len(items)} in use" + (f", {len(named)} named, the rest amber" if strays else "")
    cells = "".join(f'<li class="{"is-stray" if v in strays else ""}">{draw(v)}<span class="sc-val">{v:g}{unit}</span><span class="sc-uses">{n}</span></li>' if not isinstance(v, str)
                    else f'<li>{draw(v)}<span class="sc-val">{esc(v)}</span><span class="sc-uses">{n}</span></li>' for v, n in items)
    return f'<h3>{title} <span class="kit-dim">{note}</span></h3><ul class="sc-scale">{cells}</ul>'


def design(d, folder):
    if not d:
        return ""
    m = json.loads((folder / d["measured"]).read_text()) if d.get("measured") else {}
    if m and not (m.get("dark") or m.get("light")):
        sys.exit("build: the measured file holds counts under dark and light; write merge([...]) for each look")
    named = d.get("named", {})
    out = []
    if d.get("meaning"):
        rows = "".join('<li>' + "".join(f'<i class="sc-look-{k}" style="background:{esc(c, quote=True)}"></i>' for k, c in x["colour"].items())
                       + f'<span><b>{esc(x["name"])}</b>{esc(x["say"])}</span></li>' for x in d["meaning"])
        out.append(f'<h2>What each colour means</h2><ul class="sc-means">{rows}</ul>')
    any_look = m.get("dark") or m.get("light") or {}
    if any_look:
        out.append("<h2>What is in use</h2>")
        for look in ("dark", "light"):
            c = m.get(look)
            if not c:
                continue
            blocks = ""
            for kind, label in (("fill", "Surfaces"), ("ink", "Text"), ("line", "Lines")):
                sw = "".join(f'<li data-tip="{esc(v)}: {n} uses"><i style="background:{esc(v)}"></i><span class="sc-val">{esc(v)}</span></li>' for v, n in list(c.get(kind, {}).items())[:16])
                more = max(0, len(c.get(kind, {})) - 16)
                blocks += f'<h3>{label} <span class="kit-dim">{len(c.get(kind, {}))} in use</span></h3><ul class="sc-swatches">{sw}</ul>' + (f'<p class="kit-dim">{more} rarer ones not drawn</p>' if more else "")
            out.append(f'<div class="sc-look-{look}">{blocks}</div>')
        out.append(scale("Text sizes", any_look.get("size"), named.get("size"), lambda v: f'<b style="font-size:{min(v, 44)}px">Ag</b>'))
        out.append(scale("Weights", any_look.get("weight"), named.get("weight"), lambda v: f'<b style="font-size:20px;font-weight:{int(v)}">Ag</b>'))
        out.append(scale("Gaps", any_look.get("gap"), named.get("gap"), lambda v: f'<i class="sc-bar" style="width:{v}px"></i>'))
        out.append(scale("Corners", any_look.get("corner"), named.get("corner"), lambda v: f'<i class="sc-corner" style="border-top-left-radius:{"26px" if isinstance(v, str) else f"{min(v, 26)}px"}"></i>'))
        out.append(scale("Control heights", any_look.get("height"), named.get("height"), lambda v: f'<i class="sc-tall" style="height:{min(v, 60)}px"></i>'))
        out.append(scale("Speeds", any_look.get("speed"), named.get("speed"), lambda v: f'<i class="sc-speed" style="--d:{v}ms"></i>', " ms"))
        shadows = list(any_look.get("shadow", {}).items())
        if shadows:
            out.append(f'<h3>Depth <span class="kit-dim">{len(shadows)} in use</span></h3><ul class="sc-scale">' + "".join(f'<li><i class="sc-depth" style="box-shadow:{esc(s, quote=True)}"></i><span class="sc-uses">{n}</span></li>' for s, n in shadows[:12]) + "</ul>")
    return "".join(out)


def build(folder, out):
    m = json.loads((folder / "showcase.json").read_text())
    shots = Shots(folder)
    tabs, body = [], []

    def add(key, label, inner):
        if inner:
            tabs.append((key, label))
            body.append(panel(key, inner))

    gaps, practices = m.get("gaps", []), m.get("practices", [])
    bad = [p["verdict"] for p in practices if p["verdict"] not in VERDICTS]
    if bad:
        sys.exit(f"build: a practice's verdict is one of {', '.join(VERDICTS)}; found {', '.join(sorted(set(bad)))}")
    # A verdict with nothing seen behind it was not checked, whatever it says.
    for p in practices:
        if not (p.get("proof") or "").strip():
            p.update(verdict="not checked", proof="")
    screens = grouped(m.get("screens", []), shots)
    flows = "".join(f'<h2>{esc(f["name"])}</h2>' + (f'<p>{esc(f["say"])}</p>' if f.get("say") else "") + '<div class="sc-steps">'
                    + "".join(shots.figure(s["shots"], "", s["say"], number=i) for i, s in enumerate(f["steps"], 1)) + "</div>" for f in m.get("flows", []))
    parts = "".join(f'<h3>{esc(p["name"])}</h3>' + (f'<p>{esc(p["say"])}</p>' if p.get("say") else "") + '<div class="sc-parts">'
                    + "".join(shots.figure(s["shots"], s["name"], cls="is-part") for s in p["states"]) + "</div>" for p in m.get("parts", []))
    themes = '<div class="sc-grid">' + "".join(shots.figure(t["shots"], t["name"], t.get("say", "")) for t in m["themes"]) + "</div>" if m.get("themes") else ""
    choices = "".join(f'<h2>{esc(c["name"])}</h2>' + (f'<p>{esc(c["say"])}</p>' if c.get("say") else "") + '<div class="sc-grid">'
                      + "".join(shots.figure(o["shots"], o["name"], o.get("say", ""), cls="is-rec" if o.get("rec") else "") for o in c["options"]) + "</div>"
                      + (f'<p><a class="kit-btn" href="{esc(c["link"], quote=True)}">Decide it</a></p>' if c.get("link") else "") for c in m.get("variants", []))
    counts = [(len(m.get("screens", [])), "screen", "screens"), (len(m.get("flows", [])), "flow", "flows"), (len(m.get("themes", [])), "theme", "themes"), (len(gaps), "gap", "gaps")]
    facts = "".join(f'<button type="button" class="kit-btn" data-goto="{key}"><b>{n}</b> {one if n == 1 else many}</button>' for n, one, many in counts if n for key in [many])
    first = m.get("screens", [None])[0]
    lead = "".join(f"<li><b>{esc(g['what'])}</b> {esc(g.get('cost', ''))}</li>" for g in gaps[:3])
    add("overview", "Overview", f'<p class="sc-what">{esc(m["what"])}</p><div class="sc-facts">{facts}</div>'
        + (shots.figure(first["shots"], first["name"], first.get("say", ""), cls="is-hero") if first else "")
        + (f'<h2>Worth fixing first</h2><ol class="sc-lead">{lead}</ol>' if lead else "<p>No gaps found.</p>")
        + f'<p class="kit-dim">Pictures from {esc(m.get("source", "an unnamed version"))}, {esc(m.get("made", ""))}</p>')
    add("screens", "Screens", screens)
    add("flows", "Flows", flows)
    add("design", "Design system", design(m.get("design"), folder) + (f"<h2>Parts</h2>{parts}" if parts else ""))
    add("themes", "Themes", themes)
    add("variants", "Variants", choices)
    order = {"fails": 0, "partly": 1, "not checked": 2, "holds": 3}
    rows = "".join(f'<tr><td>{esc(p["rule"])}</td><td><span class="sc-verdict is-{VERDICTS[p["verdict"]][1]}">{VERDICTS[p["verdict"]][0]}</span></td><td>{esc(p["proof"])}</td><td class="kit-dim">{esc(p["from"])}</td></tr>'
                   for p in sorted(practices, key=lambda p: order[p["verdict"]]))
    add("practices", "Practices", pagekit.size_columns(f"<table><thead><tr><th>Rule</th><th>Here</th><th>Seen</th><th>From</th></tr></thead><tbody>{rows}</tbody></table>") if rows else "")
    rows = "".join(f'<tr><td>{esc(g["what"])}</td><td>{esc(g.get("cost", ""))}</td><td>{esc(g.get("fix", ""))}</td></tr>' for g in gaps)
    add("gaps", "Gaps", pagekit.size_columns(f"<table><thead><tr><th>What is wrong</th><th>What it costs</th><th>Fix</th></tr></thead><tbody>{rows}</tbody></table>") if rows else "")
    if shots.missing:
        sys.exit("build: these pictures are named and not there: " + ", ".join(shots.missing))
    views = m.get("views") or [{"key": "desk", "label": "Desk"}]
    seg = lambda name, label, opts: f'<div class="sc-seg" role="radiogroup" aria-label="{label}">' + "".join(f'<button type="button" role="radio" aria-checked="{str(i == 0).lower()}" data-{name}="{k}">{esc(w)}</button>' for i, (k, w) in enumerate(opts)) + "</div>"
    control = '<div class="sc-ctl">' + (seg("view", "Screen size", [(v["key"], v["label"]) for v in views]) if len(views) > 1 else "") + seg("look", "Look", [("page", "One look"), ("both", "Dark and light")]) + "</div>"
    box = '<div class="sc-box" role="dialog" aria-modal="true" aria-label="Picture" hidden><div class="sc-boxbar"><b></b><span class="kit-dim"></span><button type="button" class="kit-btn kit-icon-only" data-step="-1" aria-label="Previous picture" data-tip="Previous" data-key="←">' + pagekit.icon("back") + '</button><button type="button" class="kit-btn kit-icon-only" data-step="1" aria-label="Next picture" data-tip="Next" data-key="→">' + pagekit.icon("back", "sc-flip") + '</button><button type="button" class="kit-btn kit-icon-only" data-close aria-label="Close" data-tip="Close" data-key="Esc">' + pagekit.icon("close") + '</button></div><div class="sc-boxpics"></div></div>'
    page = pagekit.page(m["name"], control + "".join(body) + box, tabs=tabs, extra_css=(HERE / "showcase.css").read_text(),
                        extra_js="const SHOTS = " + json.dumps(shots.data) + ";\n" + (HERE / "showcase.js").read_text(), icon_name="file", description=m["what"])
    out.write_text(page)
    print(f"{out}  {out.stat().st_size / 1e6:.1f} MB, {len(shots.data)} pictures, sections: {', '.join(label for _, label in tabs)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", nargs="?")
    ap.add_argument("--out")
    ap.add_argument("--example", action="store_true", help="print a showcase.json to copy")
    a = ap.parse_args()
    if a.example:
        print(json.dumps(EXAMPLE, indent=2))
        return
    if not a.folder:
        ap.error("name the showcase folder")
    folder = Path(a.folder).resolve()
    build(folder, Path(a.out).resolve() if a.out else folder / "showcase.html")


if __name__ == "__main__":
    main()
