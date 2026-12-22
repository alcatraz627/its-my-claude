"""Walk a built showcase page as a reader does: every tab in dark and light, the size switch, and the picture viewer.

    uv run --with playwright python3 walk.py PAGE.html OUT_DIR

Writes a picture of each and prints what failed. Read the pictures: this only proves that the page works.
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

page_file, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
bad = []
with sync_playwright() as p:
    try:
        browser = p.chromium.launch()
    except Exception:
        # This Playwright wants a browser that is not downloaded: use the one the owner has.
        browser = p.chromium.launch(channel="chrome")
    for look in ("dark", "light"):
        page = browser.new_page(viewport=dict(width=1440, height=1000), color_scheme=look)
        page.on("pageerror", lambda e: bad.append(f"{look}: {e}"))
        page.goto(page_file.as_uri())
        page.wait_for_timeout(500)
        for tab in page.locator("[data-kit-tab]").evaluate_all("l => l.map(e => e.dataset.kitTab)"):
            page.locator(f"[data-kit-tab='{tab}']").click()
            page.wait_for_timeout(400)
            page.screenshot(path=str(out / f"{tab}-{look}.png"))
            empty = page.locator(".sc-shot:visible img").evaluate_all("l => l.filter(i => i.complete && !i.naturalWidth).length")
            if empty:
                bad.append(f"{tab} {look}: {empty} pictures did not draw")
        page.locator("[data-kit-tab='screens']").click()
        for size in page.locator(".sc-seg [data-view]").evaluate_all("l => l.map(e => e.dataset.view)")[1:]:
            page.locator(f".sc-seg [data-view='{size}']").click()
            page.wait_for_timeout(400)
            page.screenshot(path=str(out / f"screens-{size}-{look}.png"))
        page.locator(".sc-open:visible").first.click()
        page.wait_for_timeout(300)
        first = page.locator(".sc-boxbar b").inner_text()
        page.keyboard.press("ArrowRight")
        page.wait_for_timeout(300)
        if page.locator(".sc-shot:visible").count() > 1 and page.locator(".sc-boxbar b").inner_text() == first:
            bad.append(f"{look}: the right arrow stays on {first}")
        page.screenshot(path=str(out / f"viewer-{look}.png"))
        page.keyboard.press("Escape")
        if page.locator(".sc-box").is_visible():
            bad.append(f"{look}: Esc leaves the picture open")
        page.close()
    browser.close()
print(f"{len(list(out.glob('*.png')))} pictures in {out}")
for line in bad:
    print("FAIL", line)
sys.exit(1 if bad else 0)
