#!/usr/bin/env python3
"""Which repo a written pull request number is linked to, and which numbers are left alone.

Run: python3 ~/.claude/scripts/pr-links/pr_links.test.py
"""
import os, sys, tempfile, time, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pr_links as P  # noqa: E402

ORG = "acme/"
NOW = time.time()
TOP = {ORG + "chat-bot": 689, ORG + "billing": 179, ORG + "harbor-web": 164, ORG + "reader": 79,
       ORG + "reader-service": 124, ORG + "hub": 74, ORG + "stock-app": 26, ORG + "report-builder": 472, ORG + "old-forge": 695, "me/tool": 0}
KNOWN = {"names": {s.split("/")[1]: s for s in TOP}, "top": TOP, "at": {s: 0 if "old" in s else NOW for s in TOP}}


class Links(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        os.makedirs(self.dir.name + "/.git")
        with open(self.dir.name + "/.git/config", "w") as f:
            f.write('[remote "origin"]\n\turl = https://github.com/%sbilling.git\n' % ORG)

    def tearDown(self):
        self.dir.cleanup()

    def link(self, text, **kw):
        return P.link(text, self.dir.name, known=KNOWN, **kw)

    def to(self, repo, n):
        return "](https://github.com/%s%s/pull/%d)" % (ORG, repo, n)

    def test_the_repo_is_the_one_named_and_else_the_one_worked_in(self):
        for text, repo, n in [("Merge Harbor #164 now", "harbor-web", 164), ("hub#71 is up", "hub", 71), ("PR #170 is green", "billing", 170),
                              ("Merged PR 172 today", "billing", 172), ("**Stock App:** pull request #12 waits", "stock-app", 12),
                              ("Merge Reader #113", "reader-service", 113), ("Reader #12", "reader", 12),
                              ("Close PR #644?", "chat-bot", 644), ("Report page width fix (PR #154)", "billing", 154),
                              ("I merge #687 next", "chat-bot", 687)]:
            self.assertIn(self.to(repo, n), self.link(text), text)

    def test_a_number_that_names_no_pull_request_is_left_alone(self):
        for text in ["I marked task #21 done", "row #30 is next", "The footer, #7, moved", "color #333333", "`PR #12` in code", "see https://x.y/#12",
                     "[hub #71](https://github.com/%shub/pull/71)" % ORG, "new-thing #14 has findings", "on port 3999 at PR 10%"]:
            self.assertEqual(self.link(text), text)

    def test_a_list_goes_on_in_the_same_repo_only_while_the_numbers_are_close(self):
        self.assertIn(self.to("harbor-web", 160), self.link("Harbor #158 and #160"))
        self.assertNotIn("/pull/24)", self.link("chat-bot #689 and #24"))

    def test_a_number_placed_once_means_the_same_thing_again(self):
        self.assertEqual(self.link("hub #72 is reviewed. If #72 passes, I merge.").count(self.to("hub", 72)), 2)

    def test_quoted_words_stay_word_for_word_in_a_checkpoint(self):
        text = '- "merge PR #170 when green" (owner)'
        self.assertEqual(self.link(text, keep_quotes=True), text)
        self.assertNotEqual(self.link(text), text)

    def test_linking_twice_changes_nothing(self):
        once = self.link("Harbor PR #164, hub#71 and **PR #170**")
        self.assertEqual(self.link(once), once)
        self.assertEqual(once.count("]("), 3)


unittest.main()
