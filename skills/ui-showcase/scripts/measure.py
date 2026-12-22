"""What a running page is really made of: its colours, text sizes, gaps, corners, shadows and speeds, counted.

    uv run --with playwright python3 measure.py URL --out measured.json [--wait SELECTOR]

A capture script that already has a page open can call census(page) for each screen and merge() the results.
"""
import argparse
import json
from collections import Counter
from pathlib import Path

CENSUS = """() => {
  const seen = {ink: {}, fill: {}, line: {}, size: {}, weight: {}, family: {}, gap: {}, corner: {}, shadow: {}, speed: {}, height: {}};
  const add = (k, v) => { if (v !== undefined && v !== '') seen[k][v] = (seen[k][v] || 0) + 1; };
  const cv = document.createElement('canvas'); cv.width = cv.height = 1; const cx = cv.getContext('2d', {willReadFrequently: true});
  const hex = c => { cx.clearRect(0, 0, 1, 1); cx.fillStyle = c; cx.fillRect(0, 0, 1, 1); const d = cx.getImageData(0, 0, 1, 1).data;
    return d[3] < 250 ? null : '#' + [d[0], d[1], d[2]].map(n => n.toString(16).padStart(2, '0')).join(''); };
  const px = v => Math.round(parseFloat(v) * 10) / 10;
  for (const e of document.querySelectorAll('body *')) {
    const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
    if (!r.width || !r.height || s.visibility === 'hidden' || e.closest('svg') !== null && e.tagName !== 'svg') continue;
    if ([...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) { add('ink', hex(s.color) || undefined); add('size', px(s.fontSize)); add('weight', s.fontWeight); add('family', s.fontFamily.split(',')[0].replace(/"/g, '')); }
    add('fill', hex(s.backgroundColor) || undefined);
    if (parseFloat(s.borderTopWidth) && s.borderTopStyle !== 'none') add('line', hex(s.borderTopColor) || undefined);
    for (const g of [s.rowGap, s.columnGap, s.paddingTop, s.paddingLeft, s.marginTop]) { const n = px(g); if (n > 0 && n <= 64) add('gap', n); }
    const c = px(s.borderTopLeftRadius); if (c > 0) add('corner', s.borderTopLeftRadius.includes('%') || c >= Math.min(r.width, r.height) / 2 ? 'round' : c);
    if (s.boxShadow !== 'none') add('shadow', s.boxShadow);
    for (const d of s.transitionDuration.split(',')) { const n = Math.round((d.includes('ms') ? parseFloat(d) : parseFloat(d) * 1000)); if (n > 0) add('speed', n); }
    if (e.matches('button, input, select, [role=button]')) add('height', Math.round(r.height));
  }
  return seen; }"""


def census(page):
    """Count what the page shows right now."""
    return page.evaluate(CENSUS)


def merge(counts):
    """Several screens counted as one."""
    total = {}
    for c in counts:
        for kind, values in c.items():
            total.setdefault(kind, Counter()).update(values)
    return {kind: dict(v.most_common()) for kind, v in total.items()}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("url")
    ap.add_argument("--out", required=True)
    ap.add_argument("--wait", help="a selector that shows the page is ready")
    a = ap.parse_args()
    from playwright.sync_api import sync_playwright
    out = {}
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Exception:
            # This Playwright wants a browser that is not downloaded: use the newest one that is.
            have = sorted((Path.home() / "Library/Caches/ms-playwright").glob("chromium_headless_shell-*/*/chrome-headless-shell"))
            if not have:
                raise
            browser = p.chromium.launch(executable_path=str(have[-1]))
        for look in ("dark", "light"):
            page = browser.new_page(viewport=dict(width=1440, height=1000), color_scheme=look)
            page.goto(a.url)
            if a.wait:
                page.wait_for_selector(a.wait)
            page.wait_for_timeout(500)
            out[look] = merge([census(page)])
            page.close()
        browser.close()
    Path(a.out).write_text(json.dumps(out, indent=1))
    print(a.out, {k: len(v) for k, v in out["dark"].items()})


if __name__ == "__main__":
    main()
