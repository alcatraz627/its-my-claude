"""Checks the session picture: what the small model may say, and what happens when it says nothing useful.

Run: python3 ~/.claude/scripts/goals/tests/session_status.test.py
No model is called: each test hands `refresh` a stand-in.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

T = tempfile.mkdtemp(prefix="session-status-test-")
os.environ["SESSION_STATUS_DIR"] = os.path.join(T, "state")
os.environ["SESSION_STATUS_TRANSCRIPT"] = os.path.join(T, "t.jsonl")
os.environ["KEEPWARM_TASK_STORE"] = os.path.join(T, "tasks")
TOOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "session_status.py")
sys.path.insert(0, os.path.dirname(TOOL))
import session_status as ss  # noqa: E402

SID = "aaaaaaaa-0000-0000-0000-000000000001"
ROWS = [{"id": "1", "subject": "Fix login", "status": "completed"}, {"id": "2", "subject": "Draw the list", "status": "in_progress"},
        {"id": "3", "subject": "Write the guide", "status": "pending"}]
LABELS = {"T1", "T2", "T3", "M1", "A1"}


def answer(**groups):
    return "Here it is:\n" + json.dumps(dict({"headline": "h", "needs_you": [], "doing": [], "left": [], "done": []}, **groups))


def texts(d, key):
    return [i["text"] for i in d[key]]


def turn(kind, text):
    if kind == "queued":        # typed while the agent worked
        return {"type": "attachment", "attachment": {"type": "queued_command", "prompt": text, "origin": {"kind": "human"}}}
    if kind == "notice":        # queued too, but by a background job
        return {"type": "attachment", "attachment": {"type": "queued_command", "prompt": text, "origin": {"kind": "task-notification"}}}
    if kind == "user":
        return {"type": "user", "message": {"role": "user", "content": text}, "origin": {"kind": "human"}, "promptSource": "typed"}
    return {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}


def session(*turns):
    with open(os.environ["SESSION_STATUS_TRANSCRIPT"], "w") as f:
        f.writelines(json.dumps(turn(*t)) + "\n" for t in turns)


class Sift(unittest.TestCase):
    def test_a_line_that_points_at_nothing_is_dropped(self):
        d = ss.sift(answer(left=[{"text": "Invented", "from": "T9"}, {"text": "No label"}, {"text": "Asked for", "from": "M1"}]), LABELS, ROWS)
        self.assertEqual(texts(d, "left"), ["Asked for", "Write the guide"])

    def test_the_task_list_wins_over_the_model(self):
        d = ss.sift(answer(done=[{"text": "Guide written", "from": "T3"}], needs_you=[{"text": "Fix login", "from": "T1"}]), LABELS, ROWS)
        self.assertEqual((texts(d, "done"), texts(d, "needs_you")), ([], []))

    def test_an_open_task_the_model_left_out_comes_back(self):
        d = ss.sift(answer(), LABELS, ROWS)
        self.assertEqual((texts(d, "doing"), texts(d, "left"), d["done_count"]), (["Draw the list"], ["Write the guide"], 1))

    def test_the_owner_step_is_kept_only_where_it_belongs(self):
        d = ss.sift(answer(needs_you=[{"text": "Sign in", "from": "A1", "do": "run x"}], left=[{"text": "Later", "from": "M1", "do": "run y"}]), LABELS, ROWS)
        self.assertEqual(d["needs_you"][0]["do"], "run x")
        self.assertNotIn("do", d["left"][0])

    def test_a_task_waiting_on_the_owner_is_not_listed_as_left_too(self):
        d = ss.sift(answer(needs_you=[{"text": "Pick a title", "from": "T3"}], left=[{"text": "The guide", "from": "T3"}, {"text": "Dark mode", "from": "M1"}]), LABELS, ROWS)
        self.assertEqual((texts(d, "needs_you"), texts(d, "left")), (["Pick a title"], ["Dark mode"]))

    def test_a_task_marked_as_the_owners_waits_on_them_wherever_the_model_put_it(self):
        rows = ROWS + [{"id": "4", "subject": "Board, owner only: close two cards", "status": "pending"}, {"id": "5", "subject": "Pick a name", "description": "USER: yours to say", "status": "pending"}]
        d = ss.sift(answer(left=[{"text": "Close two cards", "from": "T4"}]), LABELS | {"T4", "T5"}, rows)
        self.assertEqual((texts(d, "needs_you"), texts(d, "left")), (["Close two cards", "Pick a name"], ["Write the guide"]))

    def test_prose_is_not_a_list(self):
        for bad in ("I cannot do that", "{broken", "[]"):
            with self.assertRaises(ss.NoAnswer):
                ss.sift(bad, LABELS, ROWS)


class Material(unittest.TestCase):
    def test_a_short_reply_stands_right_after_the_questions_it_answers(self):
        session(("user", "Build it"), ("assistant", "Built. " + "x" * 3000 + " Put it live? Restart it?"), ("user", "y to both"), ("assistant", "Both done."))
        text, labels = ss.material(ROWS, ss.read_session(os.environ["SESSION_STATUS_TRANSCRIPT"]))
        self.assertLess(text.index("M1 Build it"), text.index("A1 Built."))
        self.assertIn("Restart it?\nM2 y to both\nA2 Both done.", text)
        self.assertEqual(labels, {"T1", "T2", "T3", "M1", "M2", "A1", "A2"})

    def test_a_question_in_the_middle_of_a_long_answer_is_kept(self):
        session(("user", "Build it"), ("assistant", "Built. " + "x" * 1500 + ". Restart staging? " + "y" * 1500 + " Done."), ("user", "y"))
        text, _ = ss.material(ROWS, ss.read_session(os.environ["SESSION_STATUS_TRANSCRIPT"]))
        self.assertIn("Restart staging?", text)

    def test_what_the_owner_typed_while_the_agent_worked_is_read(self):
        session(("user", "Build it"), ("assistant", "Starting."), ("queued", "make it blue"), ("notice", "<task-notification>done</task-notification>"), ("assistant", "Built, in blue."))
        self.assertEqual(ss.read_session(os.environ["SESSION_STATUS_TRANSCRIPT"]),
                         [("M", "Build it"), ("A", "Starting."), ("M", "make it blue"), ("A", "Built, in blue.")])

    def test_a_keep_warm_reply_does_not_replace_the_answer(self):
        session(("user", "Build it"), ("assistant", "Built. Put it live?"), ("user", "[keepwarm] wake 1"), ("assistant", "warm"), ("assistant", "Warm."))
        self.assertEqual(ss.read_session(os.environ["SESSION_STATUS_TRANSCRIPT"]), [("M", "Build it"), ("A", "Built. Put it live?")])


class Refresh(unittest.TestCase):
    def setUp(self):
        self.calls = []
        os.makedirs(os.environ["KEEPWARM_TASK_STORE"], exist_ok=True)
        for r in ROWS:
            with open(os.path.join(os.environ["KEEPWARM_TASK_STORE"], r["id"] + ".json"), "w") as f:
                json.dump(r, f)
        stale = os.path.join(os.environ["SESSION_STATUS_DIR"], SID + ".json")
        if os.path.exists(stale):
            os.remove(stale)

    def model(self, text):
        self.calls.append(text)
        return answer(left=[{"text": "Add dark mode", "from": "M1"}]), 0.007

    def test_the_model_is_asked_again_only_when_the_session_moved_on(self):
        session(("user", "add dark mode please"), ("assistant", "Started."))
        first = ss.refresh(SID, model=self.model)
        ss.refresh(SID, model=self.model)
        self.assertEqual(len(self.calls), 1)
        self.assertIn("M1 add dark mode please", self.calls[0])
        self.assertIn("T2 [in_progress] Draw the list", self.calls[0])
        self.assertEqual(texts(first, "left"), ["Add dark mode", "Write the guide"])
        session(("user", "add dark mode please"), ("assistant", "Started."), ("user", "and a phone layout"))
        ss.refresh(SID, model=self.model)
        self.assertEqual(len(self.calls), 2)
        session(("user", "add dark mode please"), ("assistant", "Dark mode is live."), ("user", "and a phone layout"))
        ss.refresh(SID, model=self.model)
        self.assertEqual(len(self.calls), 3, "the same answer in other words")
        with open(os.path.join(os.environ["KEEPWARM_TASK_STORE"], "3.json"), "w") as f:
            json.dump(dict(ROWS[2], description="x" * 300 + " USER: pick the title"), f)
        self.assertEqual(texts(ss.refresh(SID, model=self.model), "needs_you"), ["Write the guide"])
        self.assertEqual(len(self.calls), 4, "a task whose description changed")

    def test_a_failed_read_leaves_the_last_picture_alone(self):
        session(("user", "add dark mode please"), ("assistant", "Started."))
        ss.refresh(SID, model=self.model)

        def broken(text):
            raise ss.NoAnswer("limit reached")
        with self.assertRaises(ss.NoAnswer):
            ss.refresh(SID, force=True, model=broken)
        self.assertEqual(texts(ss.stored(SID), "left"), ["Add dark mode", "Write the guide"])


class Command(unittest.TestCase):
    def run_it(self, *args, path=None):
        env = dict(os.environ, **({"PATH": path} if path else {}))
        return subprocess.run([sys.executable, TOOL, *args], capture_output=True, text=True, env=env)

    def test_with_no_model_to_ask_it_still_shows_the_tasks_and_says_so(self):
        Refresh.setUp(self)
        session(("user", "add dark mode please"), ("assistant", "Started."))
        fake = os.path.join(T, "bin")
        os.makedirs(fake, exist_ok=True)
        with open(os.path.join(fake, "claude"), "w") as f:
            f.write("#!/bin/sh\necho 'limit reached' >&2\nexit 1\n")
        os.chmod(os.path.join(fake, "claude"), 0o755)
        p = self.run_it("--session", SID, path=fake + ":/usr/bin:/bin")
        self.assertEqual(p.returncode, 0)
        for want in ("NOW (1)\n 1  Draw the list", "LEFT (1)\n 2  Write the guide", "Not read again: limit reached"):
            self.assertIn(want, p.stdout)

    def test_the_task_list_alone_knows_the_owners_tasks_by_their_description(self):
        Refresh.setUp(self)
        with open(os.path.join(os.environ["KEEPWARM_TASK_STORE"], "3.json"), "w") as f:
            json.dump(dict(ROWS[2], description="USER: choose the title"), f)
        d = ss.from_tasks(SID)
        self.assertEqual((texts(d, "needs_you"), texts(d, "left")), (["Write the guide"], []))

    def test_a_session_id_that_is_a_path_is_refused(self):
        self.assertEqual(self.run_it("--session", "../../etc").returncode, 2)


class Hook(unittest.TestCase):
    """The prompt hook that sends the agent to the picture, on words the owner really typed."""
    def said(self, prompt):
        hook = os.path.join(os.path.dirname(TOOL), "..", "hooks", "task-table-inject.sh")
        p = subprocess.run(["bash", hook], input=json.dumps({"prompt": prompt, "session_id": "zzhook%02d" % os.getpid()}), capture_output=True, text=True)
        return "session_status.py" in p.stdout

    def test_it_hears_a_status_ask(self):
        for words in ("What all is done and left, give me meaningful updates instead of numbers", "Status update please", "what's next",
                      "Show me your full task list from here on as a table", "tell me what do you need from me when you are done"):
            self.assertTrue(self.said(words), words)

    def test_it_stays_quiet_otherwise(self):
        for words in ("fix it", "check the http status in the report", "/tasks all", "<task-notification> what is left",
                      "Another Claude session sent a message:\n<agent-message>status report: what is left</agent-message>",
                      "<pasted_content id=1>status report: what is left</pasted_content id=1> why did this fail?"):
            self.assertFalse(self.said(words), words)


class Lines(unittest.TestCase):
    def test_one_run_of_numbers_and_a_short_done_list(self):
        out = "\n".join(ss.lines({"headline": "Going well", "needs_you": [{"text": "Sign in", "do": "run x"}], "doing": [], "left": [{"text": "Guide"}],
                                  "done": [{"text": "d%d" % i} for i in range(8)], "done_count": 20}))
        self.assertIn("NEEDS YOU (1)\n 1  Sign in\n    → run x\nLEFT (1)\n 2  Guide\nDONE (20)\n 3  d0", out)
        self.assertNotIn("NOW", out)
        self.assertNotIn("d5", out)


if __name__ == "__main__":
    unittest.main()
