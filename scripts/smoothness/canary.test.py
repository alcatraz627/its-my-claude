#!/usr/bin/env python3
"""The scorer must not flatter a watcher: misses, false alarms and double claims all have to show."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("canary", Path(__file__).with_name("canary.py"))
canary = importlib.util.module_from_spec(spec)
spec.loader.exec_module(canary)

KEY = {"faults": [{"kind": "freeze", "start_s": 2.0, "duration_ms": 100, "says": ""},
                  {"kind": "lag", "start_s": 5.0, "duration_ms": 1900, "says": ""}]}


def said(kind, at):
    return {"kind": kind, "start_s": at, "duration_ms": 100, "what": ""}


rows, extra = canary.score(KEY, [said("freeze", 2.05), said("lag", 5.0)])
assert all(s for _, s in rows) and not extra
rows, extra = canary.score(KEY, [])
assert not any(s for _, s in rows)
rows, extra = canary.score(KEY, [said("freeze", 2.0), said("freeze", 2.1), said("freeze", 9.0)])
assert rows[0][1] and not rows[1][1] and len(extra) == 2, "one fault is paired once; the rest are false alarms"
assert canary.answers('words [1] more\n```json\n[{"kind": "lag"}]\n```') == [{"kind": "lag"}]
assert canary.answers("```json\n[]\n```") == []
print("canary scorer: ok")
