#!/usr/bin/env python3
"""Triage, with a stand-in model: what is sent, what is refused, and what is asked again."""
import contextlib
import importlib.util
import io
import json
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("triage_days", HERE / "triage-days.py")
t = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t)

TODAY = time.strftime("%Y-%m-%d")
NOW = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())


def entry(uid, text, kind="user", **over):
    return dict({"uuid": uid, "type": kind, "timestamp": NOW, "message": {"content": text}}, **over)


class Triage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "p").mkdir()
        lines = [entry("1", "make the list\nshorter"), entry("2", "no, that is longer"), entry("2", "no, that is longer"),
                 entry("3", "a secret from a tool", rowSource="hook"), entry("4", "agent words", kind="assistant")]
        (self.root / "p" / "s.jsonl").write_text("\n".join(json.dumps(x) for x in lines))
        self.day(3)

    def day(self, turns):
        row = {"key": "s:" + TODAY, "session": "s", "date": TODAY, "project": "p", "owner_turns": turns, "interrupts": 0,
               "corrections": 1, "repeats": 0, "tool_errors": 0, "minutes": 1, "steer": {}, "atones": []}
        (self.root / "days.jsonl").write_text(json.dumps(row) + "\n")

    def go(self, answer):
        sent = []

        def model(prompt):
            sent.append(prompt)
            if isinstance(answer, Exception):
                raise answer
            return answer, 0.001
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            t.run(self.root, self.root, 5, 7, model=model)
        return sent, t.read_lines(self.root / "triage.jsonl")

    def answer(self, quote, score=2, tags=("correction-loop", "made-up")):
        return "Here: " + json.dumps({"score": score, "tags": list(tags), "why": "asked twice", "quotes": [quote]})

    def test_only_the_owners_words_are_sent_and_the_answer_is_kept_once(self):
        sent, kept = self.go(self.answer("make the list shorter"))
        self.assertEqual(sent[0].count("no, that is longer"), 1)
        self.assertNotIn("secret", sent[0])
        self.assertNotIn("agent words", sent[0])
        self.assertEqual((kept[0]["score"], kept[0]["tags"]), (2, ["correction-loop"]))
        self.assertEqual(self.go(self.answer("make the list"))[0], [])
        self.day(5)   # the day grew, so it is asked about again and its answer replaced
        sent, kept = self.go(self.answer("make the list", score=3))
        self.assertEqual((len(sent), len(kept), kept[0]["score"]), (1, 1, 3))

    def test_an_answer_that_cannot_be_trusted_is_not_kept(self):
        for bad in (self.answer("make it longer"), self.answer("make the list", score=7), "no json", json.dumps({"score": 1, "tags": [], "quotes": []}), RuntimeError("limit")):
            self.assertEqual(self.go(bad)[1], [], bad)


if __name__ == "__main__":
    unittest.main()
