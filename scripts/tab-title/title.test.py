#!/usr/bin/env python3
"""The tab shows the right symbol and a name nobody else has, in the session's own terminal."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BOX = tempfile.mkdtemp(prefix="tab-title-")
SESSIONS, STATE = os.path.join(BOX, "sessions"), os.path.join(BOX, "state")
os.makedirs(SESSIONS)
os.environ["TAB_SESSIONS_DIR"], os.environ["TAB_STATE_DIR"] = SESSIONS, STATE

spec = importlib.util.spec_from_file_location("title", os.path.join(HERE, "title.py"))
title = importlib.util.module_from_spec(spec)
spec.loader.exec_module(title)
title.asked_an_agent = lambda sid: False

passed, failed = 0, 0


def ok(what, got, want):
    global passed, failed
    if got == want:
        passed += 1
    else:
        failed += 1
        print("  FAIL: %s: got %r want %r" % (what, got, want))


def session(sid, name, source="user", cwd="/x/folder"):
    tty = os.path.join(BOX, "tty-" + sid)
    open(tty, "w").close()
    with open(os.path.join(SESSIONS, sid + ".json"), "w") as f:
        json.dump({"sessionId": sid, "pid": 1, "name": name, "nameSource": source, "cwd": cwd, "tty": tty}, f)
    return tty


def shown(tty):
    return open(tty).read().replace("\033]0;", "").replace("\007", "")


def transcript(*rows):
    path = os.path.join(BOX, "t.jsonl")
    with open(path, "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    return path


def user(text):
    return {"type": "user", "message": {"content": text}}


def run(i, command, bad=False):
    return [{"type": "assistant", "message": {"content": [
                {"type": "tool_use", "id": i, "name": "Bash", "input": {"command": command}}]}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": i, "is_error": bad}]}}]


for name, want in [("vb", "vb"), ("gcc-work", "gcc-work"), ("clanky-opus", "clanky"),
                   ("idream-audit-monthly", "idream"), ("switchboard", "switchboard"),
                   ("averyverylongsingleword", "averyverylon"), ("", "claude"), ("--", "claude")]:
    ok("short name of %r" % name, title.short(name), want)

a = {"name": "idream-audit-monthly", "nameSource": "user"}
b = {"name": "idream-reader-weekly", "nameSource": "user"}
ok("two alike keep one more part", [title.tab_name(a, [b]), title.tab_name(b, [a])], ["idream-audit", "idream-reader"])
ok("a made-up name gives way to the folder",
   title.tab_name({"name": "csync-30", "nameSource": "derived", "cwd": "/c/csync"}, []), "csync")

for text, want in [
        ("All live.", None),
        ("Built.\n\nWhich one: A, B or C?", "needs"),
        ("Why did it fail? The port was taken.\n\nFixed.", None),
        ("Built.\n\nIf no reply: hold, only you can log in", "needs"),
        ("Built.\n\nIf no reply: I start the review", "yours"),
        ("Built.\n\nIf no reply: nothing", None),
        ("┌─ 💾 core-dump · x\n│  🟢 Done  a\n└──", "saved"),
        ("┌─ 💾 core-dump · x\n│  🟡 Waiting on you  a\n└──", "saved"),
        ("┌─ 💾 core-dump · x\n│  🟠 Needs you  a\n└──", "needs"),
        ("┌─ 🧭 catchup · x\n│  🟡 Waiting on you  a\n└──", "yours")]:
    ok("ending of %r" % text[-40:], title.ending(text), want)

red, green = run("1", "pytest -q", True), run("2", "pytest -q")
ok("a red last test is a failure", title.last_test_failed(transcript(user("go"), *red)), True)
ok("a later green run clears it", title.last_test_failed(transcript(user("go"), *red, *green)), False)
ok("a red test in an older turn does not count", title.last_test_failed(transcript(user("go"), *red, user("next"))), False)
ran = lambda c: bool(title.TESTBUILD.search(c))
ok("a test or build is known by its command", [ran(c) for c in (
    "cargo test --quiet", "python3 a/b.test.py", "bash x.test.sh", "bun --cwd=/x test", "s4s run --for 8m -- make all", "/x/node_modules/.bin/tsc --noEmit")], [True] * 6)
ok("a command that only names one is not", [ran(c) for c in (
    "ls a.test.py", "git commit -m 'make it plain'", "rg -n x b.test.ts", "sed -n 1,9p c.test.sh")], [False] * 4)
ok("a failed search is not a failure", title.last_test_failed(transcript(user("go"), *run("3", "rg x", True))), False)

bg = {"session_id": "s1", "background_tasks": [{"status": "running", "command": "pytest"}]}
ok("a running job shows as its own job", title.derive(dict(bg, last_assistant_message="Started.")), "job")
ok("stuck on the owner wins over a running job",
   title.derive(dict(bg, last_assistant_message="If no reply: hold, your login")), "needs")

tty = session("s1", "gcc-work")
title.on_prompt("s1", {"prompt": "go"})
ok("a prompt shows Working in the session's terminal", shown(tty), "⠿ gcc-work")
title.on_stop("s1", {"session_id": "s1", "last_assistant_message": "Done."})
ok("a finished turn shows Finished", shown(tty), "✓ gcc-work")
title.show("s1", "needs", by_hand=True)
title.on_stop("s1", {"session_id": "s1", "last_assistant_message": "Done."})
ok("a state set by hand survives the end of the turn", shown(tty), "🟠 gcc-work")
title.on_prompt("s1", {"prompt": "Keep-warm wake 2: reply warm"})
title.on_stop("s1", {"session_id": "s1", "last_assistant_message": "warm"})
ok("a keep-warm wake changes nothing", shown(tty), "🟠 gcc-work")
title.on_prompt("s1", {"prompt": "go on"})
title.on_stop("s1", {"session_id": "s1", "last_assistant_message": "Done."})
ok("the next message clears the hand-set state", shown(tty), "✓ gcc-work")
title.on_failure("s1", {"error": "rate_limit"})
ok("a usage limit shows Paused", shown(tty), "⏸ gcc-work")
title.on_start("s1", {"source": "clear"})
ok("a cleared session shows only its name", shown(tty), "gcc-work")
ok("a session with no terminal writes nothing", title.show("nobody", "work"), None)

path = transcript(user("go"))
hook = [sys.executable, os.path.join(HERE, "title.py"), "hook", "needs"]
subprocess.run(hook, input=json.dumps({"session_id": "s1", "transcript_path": path}), text=True)
ok("a question on screen shows Needs you", shown(tty), "🟠 gcc-work")
time.sleep(4.5)
ok("and stays while nobody has answered", shown(tty), "🟠 gcc-work")
with open(path, "a") as f:
    f.write("{}\n")
time.sleep(4.5)
ok("an answer puts Working back", shown(tty), "⠿ gcc-work")

print("---\npass=%d fail=%d" % (passed, failed))
sys.exit(1 if failed else 0)
