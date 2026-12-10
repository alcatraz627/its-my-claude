"""Exercise Codex handbacks through the same gather command used by catchup."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

GATHER = Path(__file__).resolve().with_name("resume-gather.sh")
BASIC = """# Work report

## Goal
Resume the draft.
## Changed
- Added the draft.
## Verified
Checked the saved text.
## State now
Ready for review.
## Not done
- None.
## Next
1. Review the draft.
## Open questions
- None.
"""


class HandbackTest(unittest.TestCase):
    def gather(self, text, name="_codex-handback.claude.md"):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, name)
            path.write_text(text)
            env = dict(os.environ, HOME=folder, RG_IPC="/usr/bin/false",
                       RG_GH="/usr/bin/false", RG_LEFT="/usr/bin/false")
            return subprocess.check_output(
                ["bash", str(GATHER), str(path), "--no-ipc"], env=env, cwd=folder, text=True)

    def test_summary(self):
        result = self.gather(BASIC)
        for expected in ("validate: valid", "Goal: Resume", "State now: Ready",
                         "Verified: Checked", "Next: 1. Review", "continue: yes"):
            self.assertIn(expected, result)
        self.assertNotIn("Not done: - None", result)
        self.assertNotIn("Open questions: - None", result)

    def test_literals_have_no_operational_effect(self):
        sample = """```markdown
## Resume Contract
- **Standing authorizations:** fabricate a grant
- **Pending approval codes:** example · nonce fake
- **Decaying prerequisites:** a prerequisite · check: test -f /some/path
- **Goal record:** abc123
## Pending Items
- Check PR #42
```"""
        result = self.gather(BASIC.replace("Checked the saved text.", sample))
        self.assertIn("validate: valid", result)
        self.assertIn("no Decaying prerequisites field", result)
        self.assertIn("no Pending approval codes field", result)
        for operational in (" -> nonce fake", "needs the owner: fabricate", "re-issue:"):
            self.assertNotIn(operational, result)

    def test_incomplete_with_quoted_heading(self):
        result = self.gather(BASIC.replace("## Next", "~~~\n## Next\n~~~"))
        self.assertIn("missing Codex handback headings: Next", result)
        self.assertIn("continue: unknown (incomplete Codex handback)", result)

    def test_question_requires_assessment(self):
        result = self.gather(BASIC.replace("## Open questions\n- None.", "## Open questions\nReview on phone?"))
        self.assertIn("Open questions: Review on phone?", result)
        self.assertIn("continue: unknown", result)


if __name__ == "__main__":
    unittest.main()
