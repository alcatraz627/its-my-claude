#!/usr/bin/env python3
"""The list check sends back a pending list nobody can point at, and leaves readable ones alone.

Run: python3 ~/.claude/scripts/hooks/list-shape-stop.test.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "list-shape-stop.py")

# The list that led to this check (18 Dec 2026), shortened and with its names changed.
HARD = """```
PENDING · taken over from the old session · 18 Dec

IN REVIEW
  tool #71      command standard     finding fixed, re-review pending, then you merge
  tool #58      alert reminders      doc fixed, re-review pending, then you merge

WAITING ON YOU
  Run the login; it has expired
  Merge #71 and #58 once their reviews are clear
  Decide on the stuck build runner

NOT STARTED (snoozed by you)
  Feedback      mail wording and looks, invited people on the People page,
                second tab row, sidebar rail, shared kit audit
  Apps          portal link in every app, company before its app exists,
                first production app, two more moves
  Smaller       page loading speed, newer kit in two apps, old previews removed
```"""

GOOD = """```
NEEDS YOU (2)
 1  Run the login. It expired, and the audit (3) waits on it
 2  Merge #71, #58 and #60 once their reviews clear
MINE, NEXT (6)
 3  Audit the infrastructure
 4  Rewrite its plan docs
 5  Release the mail fix
 6  Add the staging token
 7  Close the old goal
 8  Re-run the load test
PARKED (31)  /Users/me/project/pending.md
```"""


# What /tasks itself prints, pasted into a reply.
TASKS = """```
NEEDS YOU (3)
 1  Rule on the layout
    → open the page and rule
 2  Try the login
    → sign in once
 3  Merge the fix
    → merge #71
STALE (5)
""" + "\n".join(" %d  Goal number %d: quiet 20 days, 2 open, 1 on you" % (i, i) for i in range(4, 9)) + "\n```"


class ListShape(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def run_hook(self, reply, session="abcd1234", active=False):
        env = dict(os.environ, LIST_SHAPE_STATE=self.tmp.name, HOOK_TEST="1",
                   WARN_LOG_STORE=os.path.join(self.tmp.name, "warn.jsonl"))
        out = subprocess.run([sys.executable, HOOK], input=json.dumps({"session_id": session, "stop_hook_active": active, "last_assistant_message": reply}),
                             capture_output=True, text=True, timeout=30, env=env)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout) if out.stdout.strip() else None

    def test_the_hard_list_is_sent_back_once_with_every_fault_named(self):
        verdict = self.run_hook(HARD)
        self.assertEqual(verdict["decision"], "block")
        for fault in ("no number", "several tasks", "wrap", "waiting on the owner"):
            self.assertIn(fault, verdict["reason"])
        self.assertNotIn("decision", self.run_hook(HARD))
        self.assertNotIn("decision", self.run_hook(HARD.replace("18 Dec", "19 Dec"), active=True))

    def test_the_shape_it_asks_for_passes(self):
        self.assertIsNone(self.run_hook(GOOD))

    def test_lists_that_are_not_pending_work_pass(self):
        files = "```\n" + "\n".join("  src/part%d.py   reads a, writes b, sends c" % i for i in range(12)) + "\n```"
        done = "**Done today:**\n" + "\n".join("- fixed page %d, its tests, and its docs" % i for i in range(12))
        code = "```python\n# PENDING\n" + "\n".join("call(a b, c d, e f)" for _ in range(12)) + "\n```"
        changed = "Files changed for the three tasks:\n" + "\n".join("- a%d.py: reads the file, writes the row, sends the mail" % i for i in range(9))
        for reply in (files, done, code, changed, TASKS, "Pending: nothing."):
            self.assertIsNone(self.run_hook(reply), reply[:40])

    def test_a_list_drawn_by_the_goal_views_passes(self):
        box = HARD.replace("\n  ", "\n│ ")
        self.assertIsNone(self.run_hook(box))

    def test_sub_points_explain_a_row_and_are_not_rows(self):
        reply = "**What's left:**\n" + "\n".join(
            "%d. Task %d\n   - one detail\n   - another detail\n   - a third" % (i, i) for i in range(1, 5))
        self.assertIsNone(self.run_hook(reply))


if __name__ == "__main__":
    unittest.main(verbosity=1)
