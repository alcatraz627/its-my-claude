"""The page that uses every part of the kit: demo.md, then the parts markdown cannot write.

    uv run --with markdown python3 demo.py <out.html>

Open it before changing the kit, and run check_page.py on it after.
"""
import sys
from pathlib import Path

import pagekit

HERE = Path(__file__).resolve().parent
BUILDS = (("web", "Web app", "bad", "Checkout test timed out", "The payment page took 31 seconds. The test allows 30."),
          ("api", "API", "worst", "Migration stopped halfway", "Two of five tables were changed. The rest wait for a person."),
          ("docs", "Docs", "good", "", "42 pages built, no dead links."),
          ("worker", "Worker", "warn", "Passed on the second try", "The first try lost its network for four seconds."),
          ("search", "Search index", "good", "", "1.2 million rows in nine minutes."),
          ("mail", "Mail templates", "note", "", "Passed. One picture has no description."),
          ("auth", "Sign-in", "good", "", "Every flow passed on three browsers."),
          ("mobile", "Phone app", "none", "", "Not built this week."))
WORDS = {"worst": "Stopped", "bad": "Failed", "warn": "Passed late", "note": "Passed, with a note", "good": "Passed", "none": "Not run"}


def main():
    if len(sys.argv) < 2:
        sys.exit("usage: uv run --with markdown python3 demo.py <out.html>")
    text = (HERE / "demo.md").read_text().replace("# Page kit demo\n", "", 1)
    worst_first = sorted(BUILDS, key=lambda b: list(WORDS).index(b[2]))
    records = pagekit.browse(
        [{"id": key, "title": name, "state": (tone, WORDS[tone]), "line": line, "group": "Needs a look" if tone in ("worst", "bad", "warn") else "Fine",
          "tags": {"result": tone, "runs": ["Every push"] if key != "docs" else ["Every push", "Nightly"]},
          "body": f"<p>{body}</p>" + pagekit.size_columns("<table><thead><tr><th>Step</th><th>What it did</th></tr></thead><tbody>"
                                                          "<tr><td>1</td><td>Fetched the code and its packages</td></tr><tr><td>2</td><td>Ran the checks</td></tr></tbody></table>")}
         for key, name, tone, line, body in worst_first],
        name="build", filters=[("result", "Result", [(t, w, t) for t, w in WORDS.items()]), ("runs", "Runs")])
    body = pagekit.from_markdown(text) + '<h2 id="many-records">Many records</h2><p>A list that stays in view, and the chosen record beside it.</p>' + records
    out = Path(sys.argv[1])
    out.write_text(pagekit.page("Page kit demo", body, sections=True))
    print(out)


if __name__ == "__main__":
    main()
