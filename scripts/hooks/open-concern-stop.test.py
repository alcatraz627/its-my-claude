#!/usr/bin/env python3
"""Checks open-concern-stop: a ready claim is held once for each complaint about a screen it leaves unmentioned."""
import json, os, subprocess, sys, tempfile
os.environ["HOOK_TEST"] = "1"  # keeps real hooks fired here out of the live ledger

HOOK = os.environ.get("OPEN_CONCERN_HOOK", os.path.join(os.path.dirname(os.path.abspath(__file__)), "open-concern-stop.py"))
tmp = tempfile.mkdtemp(prefix="concern-")
NOW, REPO = 1_800_000_000, "/w/Code/shop"
passed = failed = 0
# The recorded case (mist-20261204-110612-e7): typed 13 hours earlier, in another session.
MESSY = "The load sheet configuration screen is so messy and overwhelming, it needs improvement."
READY = "Both code PRs are ready for you to merge."


def check(name, want, reply, typed, cwd=REPO, sid=None, active=False):
    global passed, failed
    sid = sid or f"s{passed + failed:07d}"
    history = os.path.join(tmp, "history.jsonl")
    with open(history, "w") as f:
        f.write("".join(json.dumps({"timestamp": (NOW - h * 3600) * 1000, "display": t, "project": p}) + "\n" for h, t, p in typed))
    r = subprocess.run([sys.executable, HOOK], capture_output=True, text=True, input=json.dumps(
        {"last_assistant_message": reply, "cwd": cwd, "session_id": sid, "stop_hook_active": active}),
        env=dict(os.environ, OPEN_CONCERN_TYPED=history, OPEN_CONCERN_STATE=tmp, OPEN_CONCERN_NOW=str(NOW)))
    held = '"decision": "block"' in r.stdout
    good = r.returncode == 0 and held == (want is not None) and (not want or want in r.stdout)
    passed, failed = passed + good, failed + (not good)
    print(("  ok    " if good else "  FAIL  ") + name + ("" if good else f": {r.stdout}{r.stderr}"))


check("a ready claim that leaves a complaint unmentioned is held, quoting it", "so messy and overwhelming", READY, [(13, MESSY, REPO)], sid="same")
check("the same complaint is asked about once a session", None, READY, [(13, MESSY, REPO)], sid="same")
check("a reply that speaks to it passes", None, READY + " The load sheet configuration was redrawn as two steps.", [(13, MESSY, REPO)])
check("a reply that claims nothing passes", None, "I am still working on the load tests.", [(13, MESSY, REPO)])
check("'not ready' is no claim", None, "PR #107 is not ready to merge.", [(13, MESSY, REPO)])
check("nor is a condition", None, "Once CI is green it is ready to merge.", [(13, MESSY, REPO)])
check("a complaint about another project does not count", None, READY, [(13, MESSY, "/w/Code/other")])
check("one typed in a worktree of this repo does", "so messy", READY, [(13, MESSY, "/w/Code/_wt/shop-sheets")])
check("one from three days ago does not", None, READY, [(72, MESSY, REPO)])
check("an instruction that complains of nothing does not", None, READY, [(2, "Add a table to the settings page and push it.", REPO)])
check("a long complaint sharing two stray words is still unmentioned", "standardize", READY + " The sidebar branch passed.",
      [(5, "Also standardize the UI of all the new pages as per the design branch, the page title is not at all implemented as the "
           "standard component, the footer buttons differ between every modal and the sidebar cells overflow noticeably", REPO)])
check("a turn already held is not held again", None, READY, [(13, MESSY, REPO)], active=True)
check("with no history to read it stays quiet", None, READY, [])
print(f"---- pass={passed} fail={failed}")
sys.exit(1 if failed else 0)
