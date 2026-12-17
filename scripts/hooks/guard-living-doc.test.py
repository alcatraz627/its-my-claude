#!/usr/bin/env python3
"""Tests for the living-doc soft rail: ledger lines are refused, current-state edits pass.

Runs the hook as Claude Code would (JSON on stdin, a fresh process) against copies
of real living docs, so a fixture can never be changed by a test. LIVING_DOC_HOOK
points the suite at another copy of the hook, which is how each rule is
mutation-checked. Run: python3 guard-living-doc.test.py
"""
import importlib.util
import json
import os
import shlex
import shutil
import subprocess
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.environ.get("LIVING_DOC_HOOK", os.path.join(HERE, "guard-living-doc.py"))
HOME = os.path.expanduser("~")

# Real living docs, each holding real past ledger lines.
REAL_REVIEW = os.path.join(HOME, ".claude/assets/reports/20261027-readability-gate-fixture/review-before-rewrite.md")
REAL_DIRECTIONS = os.path.join(HOME, "Code/Versable/versable-builder/docs/plan/DIRECTIONS.md")
REAL_STATUS = os.path.join(HOME, "Code/Versable/gcp/contract/v6/auth-module-status.md")
# Real docs that quote a stamp without being living status docs.
REAL_DONOTS = os.path.join(HOME, "Code/Versable/versable-builder/docs/DO-NOTS.md")
REAL_SCENARIOS = os.path.join(HOME, "Code/Versable/slack-automation/docs/clanky/rollcall-scenarios.md")

# Ledger lines agents really wrote into living docs (review.md 2026-10-20, plan-handoff.md, fleet-log.md).
REAL_LINES = {
    "update stamp": [
        "Updated 2026-10-20 ~20:15 IST. Every PR below is up to date with its base and shows **mergeable**.",
        "**Status at ~22:10 IST: steps 1 to 8 are merged.** I updated ws #42 against the new `main`.",
        "| ⚪  | [ep #343](https://x/pull/343) | Engine refuses held-job reads |  | updated 20:15, mergeable |",
        "## Update ~02:52: goal-indictment.md landed; three of seven lenses are in",
        "## Waiting on you (as of 08:43)",
    ],
    "history heading": ["## Your replies, checked", "## What was pushed"],
    # slack-automation worklist.md and enhancement-product RUNTIME.md.
    "dated entry": ["- 2026-11-05 02:30 IST: list created.", "- 2026-04-14: Runtime file created. Beginning initial scan."],
}
# Real lines from living docs that only look like ledger lines: wrapped prose that
# starts with a date, a date-only "as of", a heading that merely begins with "Status".
NOT_LEDGER = [
    "2026-07-21 and redirects to the org's default workspace. ",
    "20:15:49Z, each with the reply \"nothing worth waking anyone for\". The author",
    "Current count: ~35 as of 2026-04-23. These overlap with items (usually in the same sentence)",
    "#### Status Logic",
    "_Last updated: 2026-12-18_",
    "_Last updated: 2026-04-24._",
]


def slurp(p):
    with open(p) as f:
        return f.read()


def spit(p, text):
    with open(p, "w") as f:
        f.write(text)


def load_hook():
    spec = importlib.util.spec_from_file_location("guard_living_doc", HOOK)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class LivingDocRail(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="living-doc-")
        self.env = {**os.environ, "LIVING_DOC_STATE": os.path.join(self.tmp, "state"),
                    "SOFT_RAIL_LOG": os.path.join(self.tmp, "soft-rails.jsonl"),
                    "LIVING_DOC_SNOOZE": os.path.join(self.tmp, "no-snooze.sh"),
                    "WARN_LOG_STORE": os.path.join(self.tmp, "warn"),
                    "CLAUDE_CODE_SESSION_ID": "sess-a"}

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # helpers

    def copy(self, src, name=None):
        if not os.path.exists(src):
            self.skipTest(f"real fixture missing: {src}")
        dst = os.path.join(self.tmp, name or os.path.basename(src))
        shutil.copy(src, dst)
        return dst

    def doc(self, name, text):
        p = os.path.join(self.tmp, name)
        with open(p, "w") as f:
            f.write(text)
        return p

    def run_hook(self, payload, raw=None):
        r = subprocess.run(["python3", HOOK], input=raw if raw is not None else json.dumps(payload),
                           capture_output=True, text=True, env=self.env, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        if not r.stdout.strip():
            return None
        out = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual((out["hookEventName"], out["permissionDecision"]), ("PreToolUse", "deny"))
        return out["permissionDecisionReason"]

    def edit(self, path, old, new, sid="sess-a"):
        return self.run_hook({"tool_name": "Edit", "session_id": sid,
                              "tool_input": {"file_path": path, "old_string": old, "new_string": new}})

    def append_after_first_line(self, path, added):
        lines = slurp(path).splitlines()
        first = next((ln for ln in lines if ln.startswith("#")), lines[0])
        return self.edit(path, first, first + "\n\n" + added)

    def skip(self, path, reason):
        return subprocess.run(["python3", HOOK, "--skip", path, "--reason", reason],
                              capture_output=True, text=True, env=self.env, timeout=20)

    def log_rows(self):
        p = self.env["SOFT_RAIL_LOG"]
        return [json.loads(ln) for ln in slurp(p).splitlines()] if os.path.exists(p) else []

    # the three ledger rules, on real docs

    def test_update_stamp_added_to_real_review_is_denied(self):
        p = self.copy(REAL_REVIEW, "review.md")
        why = self.append_after_first_line(p, "Status at ~23:40 IST: steps 9 and 10 are merged.")
        self.assertIsNotNone(why)
        self.assertIn("update stamp", why)
        self.assertIn("in place", why)

    def test_dated_entry_added_to_real_directions_is_denied(self):
        p = self.copy(REAL_DIRECTIONS)
        why = self.append_after_first_line(p, "- 2026-12-18 20:15: merged the kit release")
        self.assertIsNotNone(why)
        self.assertIn("dated entry", why)

    def test_history_heading_added_to_real_status_doc_is_denied(self):
        p = self.copy(REAL_STATUS)
        why = self.append_after_first_line(p, "## What was pushed\n\n- the auth module")
        self.assertIsNotNone(why)
        self.assertIn("history heading", why)

    def test_each_real_ledger_line_matches_its_rule(self):
        hook = load_hook()
        for rule, lines in REAL_LINES.items():
            for ln in lines:
                self.assertIn(rule, hook.hits(hook.prose_lines(ln)), f"{rule} missed: {ln}")
        for ln in NOT_LEDGER:
            self.assertEqual(hook.hits(hook.prose_lines(ln)), {}, f"false fire: {ln}")

    # what must still pass

    def test_edit_beside_old_stamps_passes(self):
        p = self.copy(REAL_REVIEW, "review.md")
        text = slurp(p)
        self.assertIn("updated 20:15, mergeable", text)
        self.assertIsNone(self.edit(p, "| merged; 1 reply still to post", "| merged; reply posted"))
        changed = text.replace("Wider research e2e check", "Wider research end-to-end check")
        self.assertIsNone(self.run_hook({"tool_name": "Write", "tool_input": {"file_path": p, "content": changed}}))

    def test_stamp_replaced_in_place_passes(self):
        p = self.copy(REAL_REVIEW, "review.md")
        self.assertIsNone(self.edit(p, "updated 20:15, mergeable; mark ready to merge",
                                    "updated 22:40, mergeable; mark ready to merge"))

    def test_sanctioned_freshness_lines_pass(self):
        p = self.doc("DIRECTIONS.md", "")
        body = ("---\nupdated: 2026-12-18\n---\n# Directions\n\n_Last updated: 2026-12-18_\n\n"
                "## Where things stand today\n\n| Row | Status |\n|---|---|\n| A | open |\n")
        self.assertIsNone(self.run_hook({"tool_name": "Write", "tool_input": {"file_path": p, "content": body}}))

    def test_code_is_not_prose(self):
        p = self.copy(REAL_REVIEW, "review.md")
        self.assertIsNone(self.append_after_first_line(p, "Never print `Updated 23:15:04` beside Refresh."))
        self.assertIsNone(self.append_after_first_line(p, "```\nUpdated 23:15:04\n```"))

    def test_docs_that_are_not_living_pass(self):
        donots = self.copy(REAL_DONOTS)
        self.assertIsNone(self.append_after_first_line(donots, "Updated 2026-12-18 ~20:15 with two new rules."))
        scen = self.copy(REAL_SCENARIOS)
        self.assertIsNone(self.append_after_first_line(scen, "Status at ~09:00 IST: all bots replied."))
        name_only = self.doc("review.md", "# Notes on the parser\n\nPlain prose.\n")
        self.assertIsNone(self.append_after_first_line(name_only, "Updated ~20:15: added a section."))
        log = self.copy(REAL_REVIEW, "fleet-log.md")
        self.assertIsNone(self.append_after_first_line(log, "## Waiting on you (as of 08:43)"))
        dated = self.copy(REAL_REVIEW, "20261020-review.md")
        self.assertIsNone(self.append_after_first_line(dated, "Status at ~22:10 IST: merged."))

    def test_frontmatter_marker_makes_any_doc_living(self):
        p = self.doc("plan.md", "---\nliving: true\n---\n# Plan\n\nPlain prose.\n")
        self.assertIsNotNone(self.append_after_first_line(p, "Updated ~20:15: two rows closed."))

    # the soft rail: a reasoned, logged, single-use skip

    def test_skip_with_reason_passes_once_and_is_logged(self):
        p = self.copy(REAL_REVIEW, "review.md")
        line = "Status at ~23:40 IST: steps 9 and 10 are merged."
        self.assertIsNotNone(self.append_after_first_line(p, line))
        r = self.skip(p, "the owner asked for the merge time on this page today")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIsNone(self.append_after_first_line(p, line))
        self.assertIsNotNone(self.append_after_first_line(p, line), "a skip covers one edit only")
        actions = [row["action"] for row in self.log_rows()]
        self.assertEqual(actions, ["block", "skip-minted", "skip-used", "block"])
        used = [row for row in self.log_rows() if row["action"] == "skip-used"][0]
        self.assertEqual(used["reason"], "the owner asked for the merge time on this page today")

    def test_thin_reason_is_refused(self):
        p = self.copy(REAL_REVIEW, "review.md")
        r = self.skip(p, "needed here")
        self.assertEqual(r.returncode, 2)
        self.assertIsNotNone(self.append_after_first_line(p, "Status at ~23:40 IST: merged."))

    def test_skip_from_another_session_or_expired_does_not_pass(self):
        p = self.copy(REAL_REVIEW, "review.md")
        line = "Status at ~23:40 IST: merged."
        self.skip(p, "the owner asked for the merge time on this page today")
        first = slurp(p).splitlines()[0]
        self.assertIsNotNone(self.edit(p, first, first + "\n\n" + line, sid="sess-b"))
        self.skip(p, "the owner asked for the merge time on this page today")
        hook = load_hook()
        tok_path = os.path.join(self.env["LIVING_DOC_STATE"], os.path.basename(hook.skip_path(p)))
        tok = json.loads(slurp(tok_path))
        tok["ts"] = time.time() - 3600
        spit(tok_path, json.dumps(tok))
        self.assertIsNotNone(self.append_after_first_line(p, line))

    def test_owner_snooze_lets_it_through(self):
        snooze = self.env["LIVING_DOC_SNOOZE"]
        with open(snooze, "w") as f:
            f.write("exit 0\n")
        p = self.copy(REAL_REVIEW, "review.md")
        self.assertIsNone(self.append_after_first_line(p, "Status at ~23:40 IST: merged."))

    # review findings on the gate itself

    def test_edit_inside_an_existing_fence_is_judged_with_its_fence(self):
        p = self.doc("review.md", "# Review\n\n| Status | Row |\n|---|---|\n| open | A |\n\n```\nrun at noon\n```\n")
        self.assertIsNone(self.edit(p, "run at noon", "Updated 22:40 run"))
        self.assertIsNotNone(self.edit(p, "| open | A |", "| open | A |\n\nUpdated 22:40 run"))

    def test_another_sessions_edit_does_not_consume_my_skip(self):
        p = self.copy(REAL_REVIEW, "review.md")
        line = "Status at ~23:40 IST: merged."
        self.assertEqual(self.skip(p, "the owner asked for the merge time on this page today").returncode, 0)
        first = slurp(p).splitlines()[0]
        self.assertIsNotNone(self.edit(p, first, first + "\n\n" + line, sid="sess-b"))
        self.assertIsNone(self.edit(p, first, first + "\n\n" + line, sid="sess-a"))

    def test_a_skip_can_be_taken_by_only_one_of_two_racing_edits(self):
        p = self.copy(REAL_REVIEW, "review.md")
        self.skip(p, "the owner asked for the merge time on this page today")
        hook = load_hook()
        got, real, busy = [], hook.json.load, []

        def racing_load(f):
            tok = real(f)
            if not busy:
                busy.append(1)
                got.append(hook.take_skip(p, "sess-a"))
            return tok
        old_state = hook.STATE
        hook.STATE = self.env["LIVING_DOC_STATE"]
        try:
            hook.json.load = racing_load
            got.append(hook.take_skip(p, "sess-a"))
        finally:
            hook.json.load = real
            hook.STATE = old_state
        self.assertEqual(len([g for g in got if g is not None]), 1, got)

    def test_skip_is_refused_when_its_log_row_cannot_be_written(self):
        p = self.copy(REAL_REVIEW, "review.md")
        blocker = self.doc("blocker", "a file, not a folder")
        self.env["SOFT_RAIL_LOG"] = os.path.join(blocker, "soft-rails.jsonl")
        r = self.skip(p, "the owner asked for the merge time on this page today")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("logged", r.stdout)
        self.assertEqual(os.listdir(self.env["LIVING_DOC_STATE"]) if os.path.isdir(self.env["LIVING_DOC_STATE"])
                         else [], [], "no token may survive a refused skip")
        first = slurp(p).splitlines()[0]
        r = subprocess.run(["python3", HOOK], input=json.dumps({"tool_name": "Edit", "session_id": "sess-a",
                           "tool_input": {"file_path": p, "old_string": first,
                                          "new_string": first + "\n\nStatus at ~23:40 IST: merged."}}),
                           capture_output=True, text=True, env=self.env, timeout=20)
        self.assertEqual(r.returncode, 0)
        self.assertNotIn("permissionDecision", r.stdout, "a gate that cannot log lets the edit through")
        self.assertIn("not writable", r.stdout)

    def test_status_column_in_any_position_makes_a_status_table(self):
        p = self.doc("review.md", "# Notes\n\n| Status | Row |\n|---|---|\n| open | A |\n")
        self.assertIsNotNone(self.append_after_first_line(p, "Updated ~20:15: added a section."))

    def test_date_key_outside_frontmatter_is_not_sanctioned(self):
        p = self.doc("plan.md", "---\nliving: true\nupdated: 2026-12-01\n---\n# Plan\n\nPlain prose.\n")
        self.assertIsNone(self.edit(p, "updated: 2026-12-01", "updated: 2026-12-18"))
        self.assertIsNotNone(self.edit(p, "Plain prose.", "Plain prose.\n\nUpdated: 2026-12-18"))

    def test_skip_command_in_the_block_message_quotes_the_path(self):
        os.makedirs(os.path.join(self.tmp, "Project Notes"))
        p = self.copy(REAL_REVIEW, os.path.join("Project Notes", "review.md"))
        why = self.append_after_first_line(p, "Status at ~23:40 IST: merged.")
        cmd = why.split("--skip ", 1)[1].split(" --reason", 1)[0]
        self.assertEqual(shlex.split(cmd), [os.path.abspath(p)])

    def test_skip_that_cannot_be_created_exits_nonzero_with_a_message(self):
        p = self.copy(REAL_REVIEW, "review.md")
        blocker = self.doc("blocker", "a file, not a folder")
        self.env["LIVING_DOC_STATE"] = os.path.join(blocker, "state")
        r = self.skip(p, "the owner asked for the merge time on this page today")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("NOT minted", r.stdout)

    # odd input never breaks the tool

    def test_odd_input_passes_silently(self):
        p = self.copy(REAL_REVIEW, "review.md")
        for raw in ["", "not json", "[]", "null"]:
            self.assertIsNone(self.run_hook(None, raw=raw))
        for payload in [{}, {"tool_name": "Edit"}, {"tool_name": "Edit", "tool_input": "x"},
                        {"tool_name": "Edit", "tool_input": {}},
                        {"tool_name": "MultiEdit", "tool_input": {"file_path": p, "edits": ["bad", None]}},
                        {"tool_name": "Write", "tool_input": {"file_path": os.path.join(self.tmp, "gone/x.md")}}]:
            self.assertIsNone(self.run_hook(payload), payload)

    def test_multiedit_counts_every_edit(self):
        p = self.copy(REAL_REVIEW, "review.md")
        first = slurp(p).splitlines()[0]
        payload = {"tool_name": "MultiEdit", "tool_input": {"file_path": p, "edits": [
            {"old_string": "merged; 1 reply still to post", "new_string": "merged"},
            {"old_string": first, "new_string": first + "\n\n## Your replies, checked"}]}}
        self.assertIsNotNone(self.run_hook(payload))


if __name__ == "__main__":
    unittest.main(verbosity=1)
