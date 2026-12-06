#!/usr/bin/env python3
"""Checks that the UI copy lint catches agent-voice slop and leaves plain state words alone.

The slop lines are real strings from frontdesk and winhere-pim that the owner had to
catch by hand (7 Dec 2026). Run: python3 code-copy-lint.test.py
"""
import importlib.util
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("ccl", os.path.join(HERE, "code-copy-lint.py"))
ccl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ccl)

passed = failed = 0


def check(name, got, want):
    global passed, failed
    if got == want:
        passed += 1
    else:
        failed += 1
        print(f"  FAIL: {name}: got {got!r} want {want!r}")


def tells(src, path="app.tsx"):
    return sorted({t for f in ccl.judge(src, path) for t in f["tells"]})


print("-- slop the owner caught: must fire --")
check("whoever", "narrating-subject" in tells("x = 'Sent to whoever is working in ' + p"), True)
check("so it waits", tells("opt('Nobody here now, so it waits')"), ["causal-tail", "narrating-subject"])
check("count sentence", tells("n + ' agents working here'"), ["count-sentence"])
check("casual idiom", tells('<p>The reset link is on its way</p>'), ["casual-idiom"])
check("migration number on a screen", tells('<p>Available once migration 026 is applied</p>'), ["machine-token"])
check("migration number in a script", tells('echo "reopened by migration 0030"', "m.sh"), [])
check("env var on a screen", tells('<p>RESEND_API_KEY is unset on this site</p>', "org.tsx"), ["machine-token"])
check("state as a sentence", tells("    case 'unsorted': return 'Not sorted into a place yet, waiting for you.';"),
      ["state-sentence"])

print("-- plain copy: must stay quiet --")
check("state word", tells("label: 'Sent'"), [])
check("chip count", tells("`${n} agents`"), [])
check("share dialog", tells('"Anyone with the link can view"'), [])
check("env var in CLI help is fine", tells('help="Set CLAUDE_IPC_DEFAULT_TTL_S to change it"', "cli.py"), [])
check("comment is not copy", tells("// nobody calls this, so it stays"), [])

print("-- second person only where the product bans it --")
src = '<p>Enter your password</p>'
check("no config: allowed", tells(src), [])
d = tempfile.mkdtemp()
with open(os.path.join(d, ".ui-copy.json"), "w") as f:
    json.dump({"ban_person_words": True}, f)
check("product bans it", tells(src, os.path.join(d, "app", "login.tsx")), ["person-word"])

print(f"\npass={passed} fail={failed}")
sys.exit(1 if failed else 0)
