"""Offline tests for gdoc.py: draw.io blocks, pageless mode and body readability.

Run: uv run --with markdown --with pygments python3 ~/.claude/scripts/gdoc/gdoc.test.py
The Docs and Drive APIs are replaced by fakes, so nothing here touches Google. One test
renders a real draw.io diagram and is skipped when the draw.io command line is missing.
"""
import importlib.util
import pathlib
import tempfile
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).parent
spec = importlib.util.spec_from_file_location("gdoc", HERE / "gdoc.py")
gdoc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gdoc)

DRAWIO_XML = ('<mxfile><diagram id="d" name="Page-1"><mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/>'
              '<mxCell id="a" value="Box" style="rounded=1;" vertex="1" parent="1"><mxGeometry x="10" y="10" width="80" height="40" as="geometry"/></mxCell>'
              '</root></mxGraphModel></diagram></mxfile>')


def kinds(blocks):
    return [b[0] for b in blocks]


class DrawioBlocks(unittest.TestCase):
    def test_fence_becomes_a_drawio_block(self):
        blocks = gdoc.md_blocks(f"Before.\n\n```drawio\n{DRAWIO_XML}\n```\n\nAfter.\n")
        self.assertEqual(kinds(blocks), ["p", "drawio", "p"])
        self.assertEqual(blocks[1][1], DRAWIO_XML)

    def test_file_reference_is_read_from_beside_the_markdown(self):
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / "flow.drawio").write_text(DRAWIO_XML + "\n")
            blocks = gdoc.md_blocks("![Flow](flow.drawio)\n", d)
        self.assertEqual(kinds(blocks), ["drawio"])
        self.assertEqual(blocks[0][1], DRAWIO_XML)

    def test_missing_file_stops_with_the_path(self):
        with tempfile.TemporaryDirectory() as d, self.assertRaises(SystemExit) as cm:
            gdoc.md_blocks("![Flow](nope.drawio)\n", d)
        self.assertIn("nope.drawio", str(cm.exception))

    def test_an_ordinary_image_is_not_taken_for_a_diagram(self):
        # The opposite proof: the .drawio match must not swallow plain images.
        blocks = gdoc.md_blocks("![Logo](logo.png)\n", "/nonexistent")
        self.assertNotIn("drawio", kinds(blocks))

    def test_a_drawio_name_inside_a_sentence_is_left_alone(self):
        blocks = gdoc.md_blocks("See ![x](flow.drawio) for the flow.\n", "/nonexistent")
        self.assertNotIn("drawio", kinds(blocks))


class DiagramImages(unittest.TestCase):
    def test_both_kinds_become_image_paragraphs_and_other_blocks_stay(self):
        fake_png = mock.Mock(stem="abc")
        with mock.patch.dict(gdoc.DIAGRAM_RENDERERS, {"mermaid": lambda s: fake_png, "drawio": lambda s: fake_png}), \
             mock.patch.object(gdoc, "drive_upload_shared",
                               side_effect=lambda tok, folder, png, name, up: up.append("fid") or "https://x/uc?id=fid"), \
             mock.patch.object(gdoc, "png_width_pt", return_value=300):
            uploaded = []
            out = gdoc.diagrams_to_images("tok", "folder", [("mermaid", "graph TD"), ("drawio", "<x/>"), ("rule",)], uploaded)
        self.assertEqual(kinds(out), ["p", "p", "rule"])
        self.assertEqual(uploaded, ["fid", "fid"])

    def test_the_real_registry_routes_drawio_to_its_renderer(self):
        # The test above swaps the registry, so this one pins the shipped wiring itself.
        self.assertIs(gdoc.DIAGRAM_RENDERERS["drawio"], gdoc.render_drawio)
        self.assertIs(gdoc.DIAGRAM_RENDERERS["mermaid"], gdoc.render_mermaid)

    def test_missing_renderer_names_the_install_and_removal_commands(self):
        with mock.patch.object(gdoc.shutil, "which", return_value=None), \
             mock.patch.object(gdoc, "DRAWIO_APP_BIN", "/nonexistent/draw.io"), self.assertRaises(SystemExit) as cm:
            gdoc.drawio_bin()
        msg = str(cm.exception)
        self.assertIn("brew install --cask drawio", msg)
        self.assertIn("brew uninstall --cask drawio", msg)

    @unittest.skipUnless(gdoc.shutil.which("drawio") or pathlib.Path(gdoc.DRAWIO_APP_BIN).exists(), "draw.io command line not installed")
    def test_real_render_makes_a_png(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(gdoc, "DRAWIO_CACHE", pathlib.Path(d)):
            png = gdoc.render_drawio(DRAWIO_XML)
            self.assertEqual(png.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
            self.assertGreater(gdoc.png_width_pt(png), 0)


def fake_docs(initial_mode, applies=True):
    """A stand-in for the Docs API holding tab t.0 and t.1; `applies` False makes it ignore mode changes."""
    state = {"t.0": initial_mode, "t.1": initial_mode}

    def gapi(tok, url, method="GET", body=None):
        if method == "POST":
            for r in body["requests"]:
                u = r["updateDocumentStyle"]
                if applies: state[u["tabId"]] = u["documentStyle"]["documentFormat"]["documentMode"]
            return {}
        return {"tabs": [{"tabProperties": {"tabId": t}, "documentTab": {"documentStyle": {"documentFormat": {"documentMode": m}}}}
                         for t, m in state.items()]}
    return gapi


class PagelessMode(unittest.TestCase):
    def test_request_sets_pageless_on_each_tab(self):
        reqs = gdoc.document_mode_requests(["t.0", "t.1"])
        self.assertEqual([r["updateDocumentStyle"]["tabId"] for r in reqs], ["t.0", "t.1"])
        for r in reqs:
            self.assertEqual(r["updateDocumentStyle"]["documentStyle"], {"documentFormat": {"documentMode": "PAGELESS"}})
            self.assertEqual(r["updateDocumentStyle"]["fields"], "documentFormat.documentMode")

    def test_paged_option_asks_for_pages(self):
        reqs = gdoc.document_mode_requests(["t.0"], pageless=False)
        self.assertEqual(reqs[0]["updateDocumentStyle"]["documentStyle"]["documentFormat"]["documentMode"], "PAGES")

    def test_a_paged_doc_reads_back_pageless(self):
        with mock.patch.object(gdoc, "gapi", fake_docs("PAGES")):
            self.assertEqual(gdoc.set_document_mode("tok", "doc", ["t.0", "t.1"]), [])

    def test_a_refused_change_is_reported_not_swallowed(self):
        # The opposite proof: if Docs ignores the request, the read-back names the tabs that stayed paged.
        with mock.patch.object(gdoc, "gapi", fake_docs("PAGES", applies=False)):
            self.assertEqual(gdoc.set_document_mode("tok", "doc", ["t.0", "t.1"]), ["t.0", "t.1"])

    def test_a_tab_with_no_mode_reads_as_pages(self):
        doc = {"tabs": [{"tabProperties": {"tabId": "t.0"}, "documentTab": {"documentStyle": {}}}]}
        self.assertEqual(gdoc.document_modes(doc), {"t.0": "PAGES"})


def normal_text(reqs):
    return next(r["updateNamedStyle"] for r in reqs if r["updateNamedStyle"]["namedStyle"]["namedStyleType"] == "NORMAL_TEXT")


class Readability(unittest.TestCase):
    def setUp(self):
        self._read, self._spacing = dict(gdoc.READ), dict(gdoc.G["spacing"])
        gdoc.READ.clear(); gdoc.READ.update(gdoc.READABILITY_DEFAULTS)

    def tearDown(self):
        gdoc.READ.clear(); gdoc.READ.update(self._read)
        gdoc.G["spacing"].clear(); gdoc.G["spacing"].update(self._spacing)

    def test_body_gets_looser_lines_a_gap_and_no_stranded_lines(self):
        ns = normal_text(gdoc.named_style_requests("t.0"))
        ps = ns["namedStyle"]["paragraphStyle"]
        self.assertEqual(ps["lineSpacing"], 115)
        self.assertEqual(ps["spaceBelow"], {"magnitude": 6, "unit": "PT"})
        self.assertTrue(ps["avoidWidowAndOrphan"])
        for f in ("lineSpacing", "spaceBelow", "avoidWidowAndOrphan"):
            self.assertIn("paragraphStyle." + f, ns["fields"])

    def test_headings_are_not_given_the_body_settings(self):
        heading = next(r["updateNamedStyle"] for r in gdoc.named_style_requests("t.0")
                       if r["updateNamedStyle"]["namedStyle"]["namedStyleType"] == "HEADING_2")
        ps = heading["namedStyle"]["paragraphStyle"]
        self.assertEqual(ps.get("lineSpacing"), gdoc.G["heading_line_spacing"])
        self.assertNotIn("avoidWidowAndOrphan", ps)

    def test_turning_it_off_leaves_docs_own_defaults(self):
        gdoc.READ.clear()
        ns = normal_text(gdoc.named_style_requests("t.0"))
        self.assertNotIn("lineSpacing", ns["namedStyle"]["paragraphStyle"])
        self.assertNotIn("paragraphStyle.lineSpacing", ns["fields"])

    def test_a_config_value_overrides_the_default(self):
        gdoc.READ.update({"line_spacing": 130, "space_below": 10})
        ps = normal_text(gdoc.named_style_requests("t.0"))["namedStyle"]["paragraphStyle"]
        self.assertEqual((ps["lineSpacing"], ps["spaceBelow"]["magnitude"]), (130, 10))

    def test_a_body_spacing_entry_wins_over_the_readability_gap(self):
        gdoc.G["spacing"]["body"] = [2, 3]
        ps = normal_text(gdoc.named_style_requests("t.0"))["namedStyle"]["paragraphStyle"]
        self.assertEqual((ps["spaceAbove"]["magnitude"], ps["spaceBelow"]["magnitude"]), (2, 3))
        self.assertEqual(ps["lineSpacing"], 115)


class ListNesting(unittest.TestCase):
    def test_two_space_indent_nests(self):
        blocks = gdoc.md_blocks("- one\n  - inner\n- two\n")
        self.assertEqual([b[1] for b in blocks if b[0] == "li"], [1, 2, 1])

    def test_four_space_indent_still_nests(self):
        blocks = gdoc.md_blocks("- one\n    - inner\n")
        self.assertEqual([b[1] for b in blocks if b[0] == "li"], [1, 2])

    def test_three_space_bullets_nest_under_a_numbered_item(self):
        # Tight, loose (blank lines between items) and blank-before-child shapes all keep the bullets as children.
        for md in ("1. one\n   - a\n   - b\n2. two\n",
                   "1. **one**\n   - a\n   - b\n\n2. **two**\n   - c\n",
                   "1. one\n\n   - a\n\n2. two\n\n   - c\n"):
            with self.subTest(md=md):
                items = [(b[1], runs_text(b[3])) for b in gdoc.md_blocks(md) if b[0] == "li"]
                self.assertTrue(items[0][0] == 1 and items[1][0] == 2, items)
                self.assertEqual([d for d, _ in items if d == 1], [1, 1])
                self.assertNotIn("two", " ".join(t for d, t in items if d == 2))
                self.assertEqual(items[0][1].strip(), "one")

    def test_code_fences_keep_their_indent(self):
        # The opposite proof: a list-looking line inside fenced code is not touched.
        self.assertEqual(gdoc.widen_list_indent("```\n  - x\n```"), "```\n  - x\n```")


def runs_text(runs):
    return "".join(t for t, _ in runs)


def paragraph_runs(md):
    """The (text, styles) runs of the first paragraph of the markdown."""
    return next(b[1] for b in gdoc.md_blocks(md) if b[0] == "p")


class HouseFonts(unittest.TestCase):
    def setUp(self):
        self._fonts = dict(gdoc.G["fonts"])
        self._tables = {k: dict(gdoc.G[k]) for k in ("table", "table_light")}

    def tearDown(self):
        gdoc.G["fonts"].clear(); gdoc.G["fonts"].update(self._fonts)
        for k, v in self._tables.items():
            gdoc.G[k].clear(); gdoc.G[k].update(v)

    def faces(self):
        reqs = gdoc.named_style_requests("t.0")
        return {r["updateNamedStyle"]["namedStyle"]["namedStyleType"]:
                r["updateNamedStyle"]["namedStyle"]["textStyle"]["weightedFontFamily"]["fontFamily"] for r in reqs}

    def test_comfortaa_for_headings_open_sans_for_body_and_tables_and_a_doc_can_override(self):
        faces = self.faces()
        for name in ("TITLE", "SUBTITLE", "HEADING_1", "HEADING_2", "HEADING_5"):
            self.assertEqual(faces[name], "Comfortaa", name)
        self.assertEqual(faces["NORMAL_TEXT"], "Open Sans")
        for key in ("table", "table_light"):
            self.assertEqual((gdoc.G[key]["header_font"], gdoc.G[key]["body_font"]), ("Open Sans", "Open Sans"))
        # A doc's own fonts win, and a new body face carries into the tables.
        gdoc.apply_fonts({"heading": "Lora", "body": "Lato"})
        faces = self.faces()
        self.assertEqual((faces["HEADING_2"], faces["NORMAL_TEXT"], faces["TITLE"]), ("Lora", "Lato", "Comfortaa"))
        self.assertEqual(gdoc.G["table"]["body_font"], "Lato")


class BareUrls(unittest.TestCase):
    def test_bare_url_becomes_a_link_without_its_trailing_punctuation(self):
        runs = paragraph_runs("See https://claude.ai/artifact/abc_def, then (https://x.com/a_(b)) and [t](https://k.com) and `https://c.com`.\n")
        links = [(t, next(s[5:] for s in st if s.startswith("link:"))) for t, st in runs if any(s.startswith("link:") for s in st)]
        self.assertEqual(links, [("https://claude.ai/artifact/abc_def", "https://claude.ai/artifact/abc_def"),
                                 ("https://x.com/a_(b)", "https://x.com/a_(b)"), ("t", "https://k.com")])
        # The opposite proof: a URL inside inline code stays code, unlinked.
        code = [(t, st) for t, st in runs if t == "https://c.com"]
        self.assertEqual(len(code), 1)
        self.assertEqual(code[0][1], {"code"})
        # It reaches the Docs request as a link on exactly that text.
        reqs = gdoc.style_requests(runs, 1, "t.0")
        urls = [r["updateTextStyle"]["textStyle"]["link"]["url"] for r in reqs if "link" in r["updateTextStyle"]["textStyle"]]
        self.assertEqual(urls, ["https://claude.ai/artifact/abc_def", "https://x.com/a_(b)", "https://k.com"])


class ChannelNames(unittest.TestCase):
    def coded(self, runs):
        return [t for t, st in runs if "code" in st]

    def test_channel_gets_code_styling_and_headings_are_left_alone(self):
        md = ("- #scraper-requests opens a bullet\n\n#scraper-requests opens a line\n\n"
              "Post in #scraper-requests, not #fff or #12 or http://x.com/p#anchor.\n\n"
              "# Real heading\n\n## Sub #foo\n")
        blocks = gdoc.md_blocks(md)
        self.assertEqual([b[0] for b in blocks], ["li", "p", "p", "h", "h"])
        self.assertEqual(self.coded(blocks[0][3]), ["#scraper-requests"])
        self.assertEqual(self.coded(blocks[1][1]), ["#scraper-requests"])
        self.assertEqual(self.coded(blocks[2][1]), ["#scraper-requests"])
        # Headings keep their text and carry no code style, even with a hash inside.
        self.assertEqual([runs_text(b[2]) for b in blocks[3:]], ["Real heading", "Sub #foo"])
        self.assertEqual([self.coded(b[2]) for b in blocks[3:]], [[], []])
        # The styled run is padded like other inline code.
        self.assertIn(("\u2009", {"codepad"}), blocks[2][1])
        # And in a table cell.
        table = next(b for b in gdoc.md_blocks("| a |\n|---|\n| #scraper-requests |\n") if b[0] == "table")
        self.assertEqual(self.coded(table[1][1][0]), ["#scraper-requests"])


def cell(text):
    return [(text, {})]


class TableWidths(unittest.TestCase):
    def setUp(self):
        self._width = gdoc.G["table"]["page_width_pt"]
        gdoc.G["table"]["page_width_pt"] = 516

    def tearDown(self):
        gdoc.G["table"]["page_width_pt"] = self._width

    def test_widths_fill_the_text_column(self):
        rows = [[cell("Goal"), cell("Status")], [cell("Ship it"), cell("Done")]]
        self.assertAlmostEqual(sum(gdoc.column_widths(rows)), 516, delta=0.1)

    def test_prose_column_gets_the_room_and_a_status_column_stays_narrow(self):
        prose = "Writing it needs a Versable admin since 25 Nov. One more place has no caller and can be deleted"
        rows = [[cell("Measure"), cell("State"), cell("Proof")]] + [[cell("Removed the routes that ran code"), cell("ok"), cell(prose)]] * 3
        w = gdoc.column_widths(rows)
        self.assertLess(w[1], 70)
        self.assertGreater(w[2], w[0])

    def test_two_long_columns_split_by_how_much_text_each_holds(self):
        # Both columns pass the old 48-character cap, which split them evenly; the longer one must now win.
        long, short = "x " * 49, "y " * 27
        rows = [[cell("A"), cell("B")]] + [[cell(long), cell(short)]] * 4
        w = gdoc.column_widths(rows)
        self.assertGreater(w[0], w[1] * 1.3)

    def test_a_short_label_column_stays_on_one_line(self):
        rows = [[cell(""), cell("")], [cell("Time to code execution"), cell("word " * 60)]]
        w = gdoc.column_widths(rows)
        self.assertGreaterEqual(w[0], len("Time to code execution") * 5)

    def test_every_column_keeps_its_longest_word_whole(self):
        rows = [[cell("Header"), cell("Notes")], [cell("internationalisation"), cell("word " * 80)]]
        w = gdoc.column_widths(rows)
        self.assertGreaterEqual(w[0], len("internationalisation") * 5)


class Pageless(unittest.TestCase):
    def setUp(self):
        self._t, self._sp, self._img = dict(gdoc.G["table"]), dict(gdoc.G["spacing"]), gdoc.PAGE_WIDTH_PT

    def tearDown(self):
        gdoc.G["table"].clear(); gdoc.G["table"].update(self._t)
        gdoc.G["spacing"].clear(); gdoc.G["spacing"].update(self._sp)
        gdoc.PAGE_WIDTH_PT = self._img

    def test_tables_and_images_take_the_pageless_column(self):
        gdoc.apply_pageless()
        self.assertEqual(gdoc.G["table"]["page_width_pt"], 516)
        self.assertEqual(gdoc.PAGE_WIDTH_PT, 516)

    def test_without_pageless_tables_keep_the_page_width(self):
        # The opposite proof: the spec's base table width is the paged one.
        self.assertEqual(gdoc.G["table"]["page_width_pt"], 468)


def para_style_on(reqs, start):
    return [r["updateParagraphStyle"]["paragraphStyle"] for r in reqs
            if "updateParagraphStyle" in r and r["updateParagraphStyle"]["range"]["startIndex"] == start]


class Rhythm(unittest.TestCase):
    def test_a_paragraph_after_a_list_gets_a_gap(self):
        reqs, _ = gdoc.tab_requests(gdoc.md_blocks("- one\n- two\n\nAfter.\n"), "t.0")
        last_item = len("one\n") + 1
        gap = {"spaceBelow": {"magnitude": gdoc.READ["space_below"], "unit": "PT"}}
        self.assertIn(gap, para_style_on(reqs, last_item))

    def test_a_heading_after_a_list_gets_no_extra_gap(self):
        # The opposite proof: a heading brings its own space above.
        reqs, _ = gdoc.tab_requests(gdoc.md_blocks("- one\n- two\n\n## Next\n"), "t.0")
        gap = {"spaceBelow": {"magnitude": gdoc.READ["space_below"], "unit": "PT"}}
        self.assertNotIn(gap, para_style_on(reqs, len("one\n") + 1))

    def test_the_opening_heading_has_no_space_above(self):
        reqs, _ = gdoc.tab_requests(gdoc.md_blocks("## Opening\n\nText.\n\n## Later\n"), "t.0")
        heads = [r["updateParagraphStyle"]["paragraphStyle"] for r in reqs
                 if "updateParagraphStyle" in r and r["updateParagraphStyle"]["paragraphStyle"].get("namedStyleType") == "HEADING_2"]
        self.assertEqual(heads[0].get("spaceAbove"), {"magnitude": 0, "unit": "PT"})
        self.assertNotIn("spaceAbove", heads[1])

    def test_a_paragraph_that_introduces_a_list_has_no_gap_below(self):
        reqs, _ = gdoc.tab_requests(gdoc.md_blocks("Goals:\n\n- one\n- two\n"), "t.0")
        self.assertIn({"spaceBelow": {"magnitude": gdoc.G["lists"]["space_above"], "unit": "PT"}}, para_style_on(reqs, 1))

    def test_links_to_set_files_and_headings_are_marked_and_others_kept(self):
        blocks = gdoc.md_blocks("[a](03-arch.md#3-1-diagram) [b](#local) [c](https://x.io) [d](other.md)\n")
        runs = gdoc.relink(blocks, {"03-arch.md"}, "02-prop.md")[0][1]
        links = [s[5:] for _, st in runs for s in st if s.startswith("link:")]
        self.assertEqual(links, ["@03-arch.md#3-1-diagram", "@02-prop.md#local", "https://x.io", "other.md"])

    def test_appended_blocks_keep_their_first_heading_space(self):
        reqs, _ = gdoc.tab_requests(gdoc.md_blocks("# Samples\n"), "t.0", opening=False)
        self.assertEqual(reqs[1]["updateParagraphStyle"]["paragraphStyle"]["namedStyleType"], "HEADING_1")
        self.assertNotIn("spaceAbove", reqs[1]["updateParagraphStyle"]["paragraphStyle"])


def styles_in_order(reqs):
    return [r["updateParagraphStyle"]["paragraphStyle"].get("namedStyleType") for r in reqs
            if "updateParagraphStyle" in r and "namedStyleType" in r["updateParagraphStyle"]["paragraphStyle"]]


class TitleBlock(unittest.TestCase):
    def test_opening_h1_is_the_title_and_the_next_line_the_subtitle(self):
        reqs, _ = gdoc.tab_requests(gdoc.md_blocks("# Ops review\n\nWeekly review | Nov 27, 2026 | A. C.\n\nBody.\n\n# Part two\n"), "t.0")
        self.assertEqual(styles_in_order(reqs), ["TITLE", "SUBTITLE", "NORMAL_TEXT", "HEADING_1"])

    def test_a_heading_after_the_title_gets_no_subtitle(self):
        # The opposite proof: only a paragraph directly after the title becomes the subtitle.
        reqs, _ = gdoc.tab_requests(gdoc.md_blocks("# Ops review\n\n## Notes\n\nBody.\n"), "t.0")
        self.assertEqual(styles_in_order(reqs), ["TITLE", "HEADING_2", "NORMAL_TEXT"])

    def test_ordinary_intro_prose_after_the_title_stays_body_text(self):
        # An existing README cover opens with prose; it must not shrink into the Subtitle face.
        reqs, _ = gdoc.tab_requests(gdoc.md_blocks("# Project guide\n\nThis guide explains the setup.\n\n## Install\n"), "t.0")
        self.assertEqual(styles_in_order(reqs), ["TITLE", "NORMAL_TEXT", "HEADING_2"])

    def test_title_and_headings_get_tight_leading_and_title_aligns_left(self):
        named = {r["updateNamedStyle"]["namedStyle"]["namedStyleType"]: r["updateNamedStyle"]["namedStyle"]["paragraphStyle"]
                 for r in gdoc.named_style_requests("t.0")}
        self.assertEqual(named["TITLE"]["alignment"], "START")
        self.assertEqual(named["SUBTITLE"]["alignment"], "START")
        self.assertEqual(named["HEADING_2"]["lineSpacing"], gdoc.G["heading_line_spacing"])
        self.assertNotEqual(named["NORMAL_TEXT"].get("lineSpacing"), gdoc.G["heading_line_spacing"])


class CodeColours(unittest.TestCase):
    def colours(self, src, lang="python"):
        reqs = gdoc.highlight_requests(src, lang, 1, "t.0")
        return {src[r["updateTextStyle"]["range"]["startIndex"] - 1:r["updateTextStyle"]["range"]["endIndex"] - 1]:
                r["updateTextStyle"]["textStyle"] for r in reqs}

    def test_keywords_strings_and_comments_take_the_spec_palette(self):
        c = self.colours('def f():\n    return "x"  # note\n')
        self.assertEqual(c["def"]["foregroundColor"], gdoc.rgb(gdoc.G["code"]["colors"]["Keyword"]))
        self.assertEqual(c['"x"']["foregroundColor"], gdoc.rgb(gdoc.G["code"]["colors"]["Literal.String"]))
        self.assertTrue(c["# note"]["italic"])

    def test_the_most_specific_token_type_wins(self):
        c = self.colours("def f():\n    return None\n")
        self.assertEqual(c["None"]["foregroundColor"], gdoc.rgb(gdoc.G["code"]["colors"]["Keyword.Constant"]))


class ContentChecks(unittest.TestCase):
    GOOD = "# Ops review\n\nWeekly review | Nov 27, 2026 | A. C.\n\n## Notes\n\n- one\n- two\n\n## Part\n\nText.\n"

    def test_a_house_style_doc_passes(self):
        self.assertEqual(gdoc.content_checks(gdoc.md_blocks(self.GOOD)), [])

    def test_each_rule_is_named_when_broken(self):
        bad = ("# A title that runs far past five words\n\nno subtitle here\n\n## Summary\n\n- a\n\n"
               "## Notes\n\n- a\n- b\n- c\n- d\n\n## Open questions\n\n- x\n")
        notes = " ".join(gdoc.content_checks(gdoc.md_blocks(bad)))
        for phrase in ("5 or fewer", "<topic>", '"## Notes"', "skip"):
            self.assertIn(phrase, notes)

    def test_notes_with_more_than_three_points_or_prose_is_flagged(self):
        notes = gdoc.content_checks(gdoc.md_blocks(self.GOOD.replace("- two\n", "- two\n- three\n- four\n\nProse.\n")))
        self.assertTrue(any("3" in n for n in notes) and any("only a bullet list" in n for n in notes))

    def test_a_table_too_wide_for_its_words_is_flagged(self):
        # The extractor RCA's 9-column table, which Google exported as "Custo/mer".
        head = "| " + " | ".join(["Submitted"] * 9) + " |\n|" + "---|" * 9 + "\n"
        row = "| " + " | ".join(["Sundbergian"] * 9) + " |\n"
        notes = gdoc.content_checks(gdoc.md_blocks(self.GOOD + "\n" + head + row))
        self.assertTrue(any("table 1 (9 columns)" in n and "mid-cell" in n for n in notes), notes)

    def test_a_table_that_fits_is_not_flagged(self):
        table = "| Name | Status |\n|---|---|\n| keep-warm | fixed |\n"
        self.assertEqual(gdoc.content_checks(gdoc.md_blocks(self.GOOD + "\n" + table)), [])

    def test_doc_name_fixes_the_date_once(self):
        cfg = {"title": "Ops review"}
        name = gdoc.doc_name(cfg)
        self.assertRegex(name, r"^Ops review \| [A-Z][a-z]{2} \d{1,2}, \d{4} \| .+$")
        cfg["date"] = "Jul 14, 2026"
        self.assertTrue(gdoc.doc_name(cfg).startswith("Ops review | Jul 14, 2026 | "))


class PublishSafety(unittest.TestCase):
    """The review's defects: each test fails on the code before its fix."""

    def test_a_tab_is_cleared_and_rewritten_in_one_batch(self):
        body = {"content": [{"endIndex": 1}, {"endIndex": 40}]}
        with mock.patch.object(gdoc, "get_doc", return_value={}), mock.patch.object(gdoc, "tab_body", return_value=body), \
             mock.patch.object(gdoc, "batch") as sent, mock.patch.object(gdoc, "place_objects"):
            gdoc.write_tab("tok", "doc", "t.1", gdoc.md_blocks("# Title\n\nText.\n"))
        first = [list(r)[0] for r in sent.call_args_list[0].args[2]]
        self.assertEqual(first[0], "deleteContentRange")
        self.assertIn("insertText", first)

    def test_a_transient_error_on_a_read_is_retried(self):
        import urllib.error, io
        fail = urllib.error.HTTPError("u", 503, "busy", {}, io.BytesIO(b"busy"))
        ok = mock.MagicMock(); ok.__enter__.return_value = io.BytesIO(b'{"ok": 1}')
        with mock.patch.object(gdoc.urllib.request, "urlopen", side_effect=[fail, ok]), mock.patch.object(gdoc.time, "sleep"):
            self.assertEqual(gdoc.gapi("tok", "https://docs/x"), {"ok": 1})

    def test_cleanup_tries_every_upload_and_names_the_ones_left(self):
        with mock.patch.object(gdoc, "gapi", side_effect=[SystemExit("403"), {}]):
            self.assertEqual(gdoc.drive_cleanup("tok", ["a", "b"]), ["a"])

    def test_an_anchor_two_headings_share_is_refused(self):
        blocks = gdoc.relink(gdoc.md_blocks("# T\n\n## Shared\n\n## Shared\n\n## Shared-1\n\nSee [x](#shared-1).\n"), {"a.md"}, "a.md")
        self.assertTrue(any("share that anchor" in p for p in gdoc.check_links([("a.md", None, blocks)])))

    def test_links_become_heading_links_matched_by_order(self):
        blocks = gdoc.relink(gdoc.md_blocks("# T\n\n## Next\n\nGo [there](#next).\n"), {"a.md"}, "a.md")
        para = lambda style, els: {"paragraph": {"paragraphStyle": style, "elements": els}}
        content = [para({"namedStyleType": "TITLE"}, [{"textRun": {"content": "T\n"}}]),
                   para({"namedStyleType": "HEADING_2", "headingId": "h.n"}, [{"textRun": {"content": "Next\n"}}]),
                   para({}, [{"textRun": {"content": "Go "}}, {"startIndex": 10, "endIndex": 15,
                             "textRun": {"content": "there", "textStyle": {"link": {"tabId": "t.a"}}}}])]
        with mock.patch.object(gdoc, "tab_body", return_value={"content": content}):
            reqs, placed, notes = gdoc.link_pass({}, [("a.md", "t.a", blocks)])
        self.assertEqual((placed, notes), (1, []))
        self.assertEqual(reqs[0]["updateTextStyle"]["textStyle"]["link"], {"heading": {"id": "h.n", "tabId": "t.a"}})

    def test_a_split_source_keeps_links_to_headings_in_other_tabs(self):
        parts = dict(gdoc.split_source("# 1. Cover\n\nSee [deep](#21-detail).\n\n# 2. Proposal\n\n## 2.1 Detail\n"))
        self.assertIn("[deep](02-proposal.md#21-detail)", parts["01-cover.md"])

    def test_renaming_a_group_keeps_its_key(self):
        parsed = [("a.md", "A", []), ("b.md", "B", [])]
        old = gdoc.build_order(parsed, {"groups": {"deep": {"title": "Deep-Dive", "docs": ["b.md"]}}})
        new = gdoc.build_order(parsed, {"groups": {"deep": {"title": "Reference", "docs": ["b.md"]}}})
        self.assertEqual([o[0] for o in old], [o[0] for o in new])
        self.assertEqual(new[1][1], "Reference")


class DocDiff(unittest.TestCase):
    MD = "# Title\n\nIntro with `code`.\n\n- one\n- two\n\n| A | B |\n|---|---|\n| x | y |\n"

    @staticmethod
    def body(*paras, table=None):
        par = lambda t: {"paragraph": {"elements": [{"textRun": {"content": t + "\n"}}]}}
        content = [par(t) for t in paras]
        if table:
            content.append({"table": {"tableRows": [{"tableCells": [{"content": [par(c)]} for c in row]} for row in table]}})
        return content

    def test_a_doc_that_matches_its_markdown_reads_the_same(self):
        doc = self.body("Title", "Intro with  code .", "one", "\ttwo", table=[["A", "B"], ["x", "y"]])
        self.assertEqual(gdoc.markdown_lines(gdoc.md_blocks(self.MD)), gdoc.doc_lines(doc))

    def test_a_code_indent_edit_shows_up(self):
        md = gdoc.markdown_lines(gdoc.md_blocks("```py\nif x:\n    y()\n```\n"))
        mono = {"weightedFontFamily": {"fontFamily": gdoc.G["fonts"]["mono"]}}
        doc = [{"paragraph": {"elements": [{"textRun": {"content": "if x:\u000by()\n", "textStyle": mono}}]}}]
        self.assertNotEqual(md, gdoc.doc_lines(doc))

    def test_a_footnote_reads_the_same_on_both_sides(self):
        doc = [{"paragraph": {"elements": [{"textRun": {"content": "Word"}}, {"footnoteReference": {}}, {"textRun": {"content": "\n"}}]}}]
        self.assertEqual(gdoc.doc_lines(doc), ["Word[obj]"])

    def test_verify_names_a_link_to_a_tab_that_is_gone(self):
        link = {"textRun": {"content": "x", "textStyle": {"link": {"tabId": "t.gone"}}}}
        doc = {"tabs": [{"tabProperties": {"tabId": "t.a", "title": "A"},
                         "documentTab": {"body": {"content": [{"paragraph": {"elements": [link]}}]}}}]}
        _, problems = gdoc.verify_doc(doc, {"a.md": "t.a"}, {})
        self.assertTrue(any("gone" in p for p in problems))

    def test_a_fingerprint_from_an_older_reading_is_not_an_edit(self):
        body = {"content": [{"paragraph": {"elements": [{"textRun": {"content": "Text\n"}}]}}]}
        self.assertFalse(gdoc.edited_in_doc(body, {"doc": "0123456789abcdef"}))
        self.assertTrue(gdoc.edited_in_doc(body, {"doc": gdoc.TEXT_REV + ":0123456789abcdef"}))
        self.assertFalse(gdoc.edited_in_doc(body, {"doc": gdoc.text_hash(body)}))

    def test_an_edit_already_carried_into_the_markdown_is_not_a_conflict(self):
        body = {"content": [{"paragraph": {"elements": [{"textRun": {"content": "New text\n"}}]}}]}
        entry = {"doc": gdoc.TEXT_REV + ":0123456789abcdef"}
        self.assertFalse(gdoc.edited_in_doc(body, entry, gdoc.md_blocks("New text\n")))
        self.assertTrue(gdoc.edited_in_doc(body, entry, gdoc.md_blocks("Old text\n")))

    def test_jsonc_blocks_are_coloured(self):
        self.assertTrue(gdoc.highlight_requests('{"a": 1} // note', "jsonc", 1, "t.0"))

    def test_an_edit_in_the_doc_shows_up(self):
        doc = self.body("Title", "Intro with code, edited.", "one", table=[["A", "B"], ["x", "z"]])
        self.assertNotEqual(gdoc.markdown_lines(gdoc.md_blocks(self.MD)), gdoc.doc_lines(doc))


class SectionPatch(unittest.TestCase):
    """A publish rewrites only changed sections and keeps what only the Doc changed."""

    @staticmethod
    def doc(*sections, tail="\n"):
        """Doc sections from (heading, body) pairs, laid out from index 1 like a real tab."""
        content, i = [{"sectionBreak": {}, "endIndex": 1}], 1
        def par(text, style="NORMAL_TEXT"):
            nonlocal i
            el = {"startIndex": i, "endIndex": i + len(text) + 1,
                  "paragraph": {"paragraphStyle": {"namedStyleType": style}, "elements": [{"textRun": {"content": text + "\n"}}]}}
            i += len(text) + 1; return el
        for h, body in sections:
            content.append(par(h, "HEADING_2")); content.append(par(body))
        content.append(par(tail.rstrip("\n")))
        return gdoc.doc_sections(content)

    MD = "## A\n\nalpha\n\n## B\n\nbeta\n\n## C\n\ngamma\n"

    def published(self, md_text=MD):
        md = gdoc.md_sections(gdoc.md_blocks(md_text))
        entry = {}
        gdoc.record_sections(entry, md, self.doc(("A", "alpha"), ("B", "beta"), ("C", "gamma")), True)
        return entry

    def plan(self, md_text, doc, entry, **kw):
        return gdoc.section_plan(gdoc.md_sections(gdoc.md_blocks(md_text)), doc, entry, **kw)

    def test_three_way_decisions(self):
        e = self.published()
        same = self.doc(("A", "alpha"), ("B", "beta"), ("C", "gamma"))
        self.assertEqual(self.plan(self.MD, same, e), ([], [], []))
        # Markdown changed B: only B is rewritten.
        self.assertEqual(self.plan(self.MD.replace("beta", "BETA"), same, e)[0], [(1, 2, 1, 2)])
        # The Doc changed B: kept.
        doc_b = self.doc(("A", "alpha"), ("B", "beta, edited in the Doc"), ("C", "gamma"))
        ops, kept, clash = self.plan(self.MD, doc_b, e)
        self.assertEqual((ops, kept, clash), ([], ["B"], []))
        # Both changed B: a conflict, which --force or --keep-doc settles.
        both = self.MD.replace("beta", "BETA")
        self.assertEqual(self.plan(both, doc_b, e)[2], ["B"])
        self.assertEqual(self.plan(both, doc_b, e, force=True)[0], [(1, 2, 1, 2)])
        self.assertEqual(self.plan(both, doc_b, e, keep_doc=True)[1:], (["B"], []))
        # The Doc changed B and the markdown changed its neighbour C: each is decided alone.
        self.assertEqual(self.plan(self.MD.replace("gamma", "GAMMA"), doc_b, e), ([(2, 3, 2, 3)], ["B"], []))

    def test_added_removed_and_moved_sections(self):
        e = self.published()
        same = self.doc(("A", "alpha"), ("B", "beta"), ("C", "gamma"))
        self.assertEqual(self.plan(self.MD.replace("## B\n\nbeta\n\n", ""), same, e)[0], [(1, 1, 1, 2)])
        self.assertEqual(self.plan(self.MD + "\n## D\n\ndelta\n", same, e)[0], [(3, 4, 3, 3)])
        owner_added = self.doc(("A", "alpha"), ("Z", "zed"), ("B", "beta"), ("C", "gamma"))
        self.assertEqual(self.plan(self.MD, owner_added, e)[:2], ([], ["Z"]))
        moved = "## A\n\nalpha\n\n## C\n\ngamma\n\n## B\n\nbeta\n"
        self.assertTrue(self.plan(moved, same, e)[2])

    def test_without_recorded_sections_a_difference_is_a_conflict(self):
        doc = self.doc(("A", "alpha"), ("B", "beta, edited"), ("C", "gamma"))
        self.assertEqual(self.plan(self.MD.replace("beta", "BETA"), doc, {})[2], ["B"])
        # A new Doc's empty first tab is not an edit.
        self.assertEqual(self.plan(self.MD, self.doc(), {})[0], [(0, 3, 0, 1)])

    def test_a_style_change_rewrites_sections_whose_text_is_the_same(self):
        e = self.published(); e["render"] = {h: "old" for h in e["render"]}
        same = self.doc(("A", "alpha"), ("B", "beta"), ("C", "gamma"))
        self.assertEqual(len(self.plan(self.MD, same, e)[0]), 3)

    def test_patch_deletes_then_writes_each_range_lowest_last(self):
        md = gdoc.md_sections(gdoc.md_blocks(self.MD.replace("alpha", "ALPHA").replace("gamma", "GAMMA")))
        doc = self.doc(("A", "alpha"), ("B", "beta"), ("C", "gamma"))
        reqs, _ = gdoc.patch_requests(md, doc, [(0, 1, 0, 1), (2, 3, 2, 3)], "t.1")
        deletes = [r["deleteContentRange"]["range"]["startIndex"] for r in reqs if "deleteContentRange" in r]
        self.assertEqual(deletes, [doc[2]["start"], doc[0]["start"]])
        first_insert = next(r for r in reqs if "insertText" in r)["insertText"]
        self.assertEqual((first_insert["location"]["index"], first_insert["text"]), (doc[2]["start"], "C\n"))
        # Every range moves once: each request of C's first paragraph covers exactly that paragraph.
        heading = [r for r in reqs[1:5] if "range" in list(r.values())[0]]
        self.assertTrue(all(list(r.values())[0]["range"]["startIndex"] == doc[2]["start"] for r in heading))

    def test_appending_after_a_last_line_with_text_breaks_it_first(self):
        doc = self.doc(("A", "alpha"), tail="last words\n")
        md = gdoc.md_sections(gdoc.md_blocks("## A\n\nalpha\n\n## D\n\ndelta\n"))
        reqs, _ = gdoc.patch_requests(md, doc, [(1, 2, 1, 1)], "t.1")
        self.assertEqual(reqs[0]["insertText"], {"location": {"index": doc[-1]["end"], "tabId": "t.1"}, "text": "\n"})
        self.assertEqual(reqs[1]["insertText"]["location"]["index"], doc[-1]["end"] + 1)


class MermaidTheme(unittest.TestCase):
    def test_spec_colours_reach_mermaid_with_a_hash(self):
        conf = gdoc.mermaid_config()
        self.assertEqual(conf["theme"], "base")
        self.assertTrue(conf["themeVariables"]["primaryColor"].startswith("#"))
        self.assertFalse(conf["themeVariables"]["fontFamily"].startswith("#"))


if __name__ == "__main__":
    unittest.main(verbosity=1)
