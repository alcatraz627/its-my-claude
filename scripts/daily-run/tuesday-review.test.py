#!/usr/bin/env python3
"""The Tuesday review with a stand-in model, backlog and page tool. Nothing real is read, closed or sent."""
import copy
import importlib.util
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))


def option(label, rec=False, act="nothing", **kw):
    return {"label": label, "recommended": rec, "act": act, **kw}


class Review(unittest.TestCase):
    def setUp(self):
        self.t = os.path.realpath(tempfile.mkdtemp())
        self.g = self.t + "/gcc"
        for d in ("handoffs/tags", "i-dream/reader/runs/2026w52", "assets/decision-pages/idream-reader-2026w52"):
            os.makedirs(os.path.join(self.g, d))
        self.calls = self.t + "/calls"
        for name in ("propose", "handoff", "page"):
            with open("%s/%s.sh" % (self.t, name), "w") as f:
                f.write('printf "%%s\\n" "%s $*" >> %s\necho "ok  config"\n' % (name, self.calls))
        with open(self.t + "/inbox.py", "w") as f:
            f.write("import sys\nopen(%r, 'a').write('inbox ' + ' '.join(sys.argv[1:]) + '\\n')\n" % self.calls)
        with open(self.g + "/proposals.jsonl", "w") as f:
            for i, status in (("prop-open", "open"), ("prop-open2", "open"), ("prop-done", "done")):
                f.write(json.dumps({"id": i, "status": status, "title": "T " + i}) + "\n")
        self.proof = self.t + "/proof.sh"
        open(self.proof, "w").close()
        self.page = self.g + "/assets/decision-pages/idream-reader-2026w52/config.json"
        with open(self.page, "w") as f:
            json.dump({"title": "Week", "storageKey": "idream-reader-2026w52", "intro": "From i-dream.", "sections": [{"id": "1", "title": "x", "read": "old"}],
                       "decisions": [{"id": "T1", "question": "q", "context": "old", "options": [{"code": "a", "label": "Keep", "rec": True}, {"code": "b", "label": "Done"}]}]}, f)
        with open(self.g + "/i-dream/reader/state.json", "w") as f:
            json.dump({"pending_pages": ["idream-reader-2026w52"]}, f)
        with open(self.t + "/limits.json", "w") as f:
            f.write("{}")
        os.environ.update(REVIEW_GCC=self.g, REVIEW_STATE=self.t + "/review", REVIEW_PAGES=self.g + "/assets/decision-pages", REVIEW_PROPOSE=self.t + "/propose.sh",
                          REVIEW_HANDOFF=self.t + "/handoff.sh", REVIEW_PAGE_TOOL=self.t + "/page.sh", DAILY_RUN_INBOX=self.t + "/inbox.py",
                          USAGE_GATE_FILE=self.t + "/limits.json", DAILY_RUN_NOW="2026-12-22T06:30")
        os.environ.pop("GCC_SCHED_META", None)
        spec = importlib.util.spec_from_file_location("tuesday_review", HERE + "/tuesday-review.py")
        self.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.m)
        self.answer = {"summary": "One thing matters.", "notes": [], "corrections": [], "shipped": [], "cards": [
            {"question": "Keep the gate?", "context": "It fired 9 times.", "evidence": [self.proof + ":12"],
             "options": [option("Keep", True), option("Drop it", act="reject", id="prop-open"), option("Fix it", act="agent", title="Fix", body="Do it")]}]}

    def run_it(self, answer=None):
        return self.m.cmd_run(model=lambda folder, missing: (answer or self.answer, 1.5))

    def said(self, word):
        if not os.path.exists(self.calls):
            return []
        with open(self.calls) as f:
            return [x.strip() for x in f if x.startswith(word)]

    def config(self):
        with open(self.page) as f:
            return json.load(f)

    def test_its_questions_join_the_weekly_page_and_corrections_change_the_cards_there(self):
        self.answer["corrections"] = [{"card": "T1", "context": "It shipped.", "recommend": "b"}, {"card": "1", "context": "new"}, {"card": "T9", "context": "no such card"}]
        self.assertEqual(self.run_it(), 0)
        c = self.config()
        self.assertEqual([d["id"] for d in c["decisions"]], ["W1", "T1"])
        self.assertEqual([o.get("rec", False) for o in c["decisions"][1]["options"]], [False, True])
        self.assertEqual((c["decisions"][1]["context"], c["sections"][0]["read"]), ("It shipped.", "new"))
        self.assertIn("From i-dream.", c["intro"])
        self.assertEqual(len(self.said("inbox add")), 1)
        with open(self.t + "/review/2026-12-22/review.md") as f:
            self.assertIn("T9", f.read())

    def test_a_claim_that_cannot_be_confirmed_never_reaches_the_owner_or_the_backlog(self):
        bad = []
        for change in ({"evidence": ["/no/such/file"]}, {"options": [option("Only", True)]}, {"options": [option("a", True), option("b", True)]},
                       {"options": [option("a", True), option("b", act="close", id="prop-done")]}, {"options": [option("a", True), option("b", act="file")]}):
            bad.append({**copy.deepcopy(self.answer["cards"][0]), **change})
        self.answer["cards"] += bad
        self.answer["shipped"] = [{"id": "prop-open", "what": "w", "evidence": [self.proof]}, {"id": "prop-open2", "what": "w", "evidence": ["/gone"]},
                                  {"id": "prop-done", "what": "w", "evidence": [self.proof]}]
        self.run_it()
        self.assertEqual([d["id"] for d in self.config()["decisions"]], ["W1", "T1"])
        self.assertEqual([x.split()[:3] for x in self.said("propose")], [["propose", "done", "prop-open"]])

    def test_it_gets_its_own_page_when_the_weekly_one_is_missing(self):
        with open(self.g + "/i-dream/reader/state.json", "w") as f:
            json.dump({"pending_pages": []}, f)
        self.assertEqual(self.run_it(), 0)
        self.assertTrue(os.path.exists(self.g + "/assets/decision-pages/tuesday-review-20261222/config.json"))
        self.assertEqual(len(self.config()["decisions"]), 1, "the old page is left alone")

    def test_a_second_run_on_the_same_day_does_not_pay_again(self):
        self.run_it()
        self.assertEqual(self.m.cmd_run(model=lambda *a: self.fail("asked twice")), 0)

    def test_a_failed_model_call_is_a_failure_and_leaves_the_page_alone(self):
        before = self.config()

        def broken(*_):
            raise RuntimeError("out of budget")
        self.assertEqual(self.m.cmd_run(model=broken), 1)
        self.assertEqual(self.config(), before)

    def answered(self, text):
        with open(self.g + "/i-dream/reader/runs/2026w52/answer.txt", "w") as f:
            f.write(text)
        self.m.cmd_apply()

    def test_answers_wait_until_they_are_in_and_are_acted_on_once(self):
        self.run_it()
        self.m.cmd_apply()
        self.assertEqual(self.said("propose") + self.said("handoff"), [])
        self.answered("idream reader 2026w52\nW1c T1a\nW1 note: by Friday")
        self.m.cmd_apply()
        tags = self.said("handoff tag")
        self.assertEqual(len(tags), 1)
        self.assertIn("by Friday", tags[0])

    def test_an_untouched_page_means_the_drafted_answer(self):
        self.answer["cards"][0]["options"] = [option("Keep"), option("Drop it", True, act="reject", id="prop-open")]
        self.run_it()
        self.answered("all items: agree as drafted")
        self.assertTrue(self.said("propose reject prop-open"))

    def test_small_changes_agents_made_are_listed_and_a_remark_on_them_becomes_a_task(self):
        os.makedirs(self.g + "/logs")
        with open(self.g + "/logs/own-steps.jsonl", "w") as f:
            for ts, what in (("2026-12-21T10:00:00", "Restarted lm net"), ("2026-12-01T10:00:00", "Too old")):
                f.write(json.dumps({"ts": ts, "what": what, "undo": "start it again", "project": "csync"}) + "\n")
        self.run_it()
        card = self.config()["sections"][-1]
        self.assertEqual((card["id"], card["title"]), ("own-steps", "1 small change made without asking you"))
        self.assertIn("Restarted lm net (csync, 2026-12-21). Undo: start it again", card["read"])
        self.assertNotIn("Too old", card["read"])
        self.answered("W1a\nown-steps: agree: ask me before restarts at night")
        self.m.cmd_apply()
        self.assertEqual(len([x for x in self.said("handoff tag") if "restarts at night" in x]), 1)

    def test_every_line_the_owner_writes_arrives_and_the_closing_notes_stay_out(self):
        self.run_it()
        self.answered("Week:\nW1c T1a\nW1 note: by Friday\nand tell csync\nown-steps: agree: ask before restarts\nundo the one from yesterday\nnotes:\nsomething else")
        with open(self.calls) as f:
            sent = f.read()
        self.assertIn("by Friday\nand tell csync", sent)
        self.assertIn("ask before restarts\nundo the one from yesterday", sent)
        self.assertNotIn("something else", sent)

    def test_disagreeing_with_the_small_changes_becomes_a_task_even_without_a_word(self):
        self.run_it()
        self.answered("W1a\nown-steps: DISAGREE")
        self.assertEqual(len(self.said("handoff tag")), 1)

    def test_a_week_with_no_small_changes_adds_no_card_and_plain_agreement_adds_no_task(self):
        self.run_it()
        self.assertEqual([s["id"] for s in self.config()["sections"]], ["1"])
        self.answered("W1a\nown-steps: agree")
        self.assertEqual(self.said("handoff"), [])

    def test_a_note_for_this_week_is_closed_only_after_the_owner_answers(self):
        tag = self.g + "/handoffs/tags/a.md"
        with open(tag, "w") as f:
            f.write("---\ntitle: x\ntimes: 1\n---\nlook\n")
        self.answer["notes"] = [{"file": tag, "finding": "it held"}, {"file": self.proof, "finding": "outside the folder"}]
        self.run_it()
        self.assertEqual(self.said("handoff"), [])
        self.answered("W1a")
        self.assertEqual(self.said("handoff"), ["handoff close-tag %s it held" % tag])


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0], "-q"] + sys.argv[1:])
