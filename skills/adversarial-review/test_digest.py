"""The review summary never holds fewer findings than its report says, without saying so.

Run: python3 ~/.claude/skills/adversarial-review/test_digest.py
"""
import os
import subprocess
import sys
import tempfile
import unittest

DIGEST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "digest.py")

TABLES = """## Findings (ranked)
| rank | evidence | claim it refutes | what is broken | proof |
|---|---|---|---|---|
| 1 | EXECUTED | #2 | The save button drops the note. | `a \\| b` |
| 2 | CITED |
### Smaller
| # | evidence | what breaks and proof |
|---|---|---|
| 3 | CITED | A `x | y` filter is ignored. |
### Counted errands
| Errand | By pointer | By keyboard |
|---|---|---|
| open | 2 | 1 |
## Round-1 findings, re-derived
| # | round-1 finding | now |
|---|---|---|
| 1 | old | fixed |
## Contradictions
| # | Document A | What breaks |
|---|---|---|
| 1 | a | b |
## Failed attacks
- an attack that held
Coverage: files=2 findings=3
"""

HEADED = """## Findings
### 1. Medium: two saves overwrite each other
### 2. Low: the gallery omits a control
Coverage: findings=2
"""

LISTED = """1. **High · EXECUTED — One box selects two rows.** Both are archived.
2. **Low · CITED — The label is cut.** It reads as another word.
Coverage: findings=2
"""


def digest(report):
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "report.md")
        with open(path, "w") as f:
            f.write(report)
        r = subprocess.run([sys.executable, DIGEST, path], capture_output=True, text=True)
    rows = [l for l in r.stdout.splitlines() if l.startswith("| ") and not l.startswith("| # |")]
    return r.returncode, rows, r.stdout


class Digest(unittest.TestCase):
    def test_every_findings_table_and_no_other(self):
        code, rows, out = digest(TABLES)
        self.assertEqual((code, len(rows)), (0, 3), out)
        self.assertIn("| 1 | EXECUTED | #2 | The save button drops the note |  |  |", rows)
        self.assertIn("| what is broken | checked | action |", out)
        self.assertIn("filter is ignored", rows[2])

    def test_numbered_headings_and_numbered_items(self):
        for report in (HEADED, LISTED):
            code, rows, out = digest(report)
            self.assertEqual((code, len(rows)), (0, 2), out)

    def test_a_short_count_prints_both_numbers_and_fails(self):
        code, _, out = digest(TABLES.replace("findings=3", "findings=5"))
        self.assertEqual(code, 1)
        self.assertIn("findings=5, this summary holds 3", out)

    def test_nothing_readable_is_never_called_clean(self):
        for report in ("", "## Findings\nprose only\n"):
            code, _, out = digest(report)
            self.assertEqual(code, 1, out)
        code, rows, out = digest("## Findings\nCoverage: findings=0\n")
        self.assertEqual((code, len(rows)), (0, 0), out)
        self.assertIn("No findings.", out)


if __name__ == "__main__":
    unittest.main()
