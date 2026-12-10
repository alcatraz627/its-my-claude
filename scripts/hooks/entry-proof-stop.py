#!/usr/bin/env python3
"""Holds a "it works" claim about a user-facing entry point until the reply shows proof.

A user-facing entry point is something the owner opens or types: a TUI screen,
a CLI verb, a page, a dashboard view. A claim that one works or was tested is
only true when the built thing was launched in the owner's real state, with
nothing planted to make it pass. This hook reads the final reply of a session
(Stop) or a sub-agent (SubagentStop) and, when a sentence pairs a success word
with an entry-point word, requires one of these in the reply:

  Entry-point proof: <command run> · <state it ran in> · <captured output path>
  UNCONFIRMED: <entry path> not run

It blocks once, then lets the turn end, so a false fire costs one extra turn.
Registered per project in .claude/settings.json (frontdesk, claude-ipc), owner
ruling 2026-12-10 after atone mist-20261210-083337-0d. Mute for one project:
touch <project>/.claude/.no-entry-proof-gate
"""

import json
import os
import re
import sys

CLAIM = re.compile(
    r"\b(tested|works|working|verified|passes|passing|fixed|done|ready|shipped|live|built and tested|checked)\b",
    re.I,
)
SURFACE = re.compile(
    r"(\b(tui|dashboard|picker|screen|page|view|pane|button|cli|verb|command|subcommand|prompt|menu|tab|row)\b"
    r"|claude-ipc -i|\bzdesk\b|\b-i\b)",
    re.I,
)
PROOF = re.compile(r"entry-point proof\s*:|\bunconfirmed\b", re.I)

REASON = (
    "This reply says a user-facing entry point works ({hit}). Tests that plant the "
    "precondition do not prove it. Before ending, launch the BUILT entry point in the "
    "owner's real state (no seeded token, row or fixture), capture its output, and add "
    "a line 'Entry-point proof: <command> · <state> · <captured output path>'. If you "
    "cannot run it, write 'UNCONFIRMED: <entry path> not run' instead of the claim. "
    "A seat's claim you relay counts as your own. Blocks once."
)


def last_assistant_text(event: dict) -> str:
    text = event.get("last_assistant_message")
    if isinstance(text, str) and text.strip():
        return text
    path = event.get("agent_transcript_path") or event.get("transcript_path")
    if not path or not os.path.isfile(path):
        return ""
    last = ""
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get("type") != "assistant":
                continue
            content = (row.get("message") or {}).get("content") or []
            parts = [c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text"]
            if any(p.strip() for p in parts):
                last = "\n".join(parts)
    return last


def unproven_claim(text: str) -> str:
    """The first sentence that claims an entry point works, or "" when the reply carries proof."""
    if PROOF.search(text):
        return ""
    prose = re.sub(r"```.*?```", " ", text, flags=re.S)
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", prose):
        claim = CLAIM.search(sentence)
        surface = SURFACE.search(sentence)
        if claim and surface:
            return sentence.strip()[:160]
    return ""


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0
    if event.get("stop_hook_active"):
        return 0
    cwd = event.get("cwd") or os.getcwd()
    if os.path.exists(os.path.join(cwd, ".claude", ".no-entry-proof-gate")):
        return 0
    hit = unproven_claim(last_assistant_text(event))
    if hit:
        print(json.dumps({"decision": "block", "reason": REASON.format(hit=hit)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
