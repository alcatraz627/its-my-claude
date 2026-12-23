"""The front door starts every guard a command could concern, and combines what they say as Claude Code would."""
import importlib.util
import json
import os
os.environ["HOOK_TEST"] = "1"  # keeps real hooks fired here out of the live ledger
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "zrecover"))
from testlib import expect, finish  # noqa: E402

FRONT = os.path.join(HERE, "bash-front.py")
T = tempfile.mkdtemp(prefix="bash-front-")


def ask(cmd, guards=None, *flags, raw=None):
    env = dict(os.environ)
    if guards is not None:
        env["BASH_GUARDS"] = os.path.join(T, "guards.json")
        with open(env["BASH_GUARDS"], "w") as f:
            json.dump({"guards": guards}, f)
    inp = raw or json.dumps({"session_id": "front-test", "hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": T, "tool_input": {"command": cmd}})
    return subprocess.run([sys.executable, FRONT, *flags], input=inp, capture_output=True, text=True, env=env)


def started(cmd, **kw):
    return ask(cmd, None, "--which", **kw).stdout


spec = importlib.util.spec_from_file_location("bash_front", FRONT)
front_door = importlib.util.module_from_spec(spec)
spec.loader.exec_module(front_door)
TABLE = front_door.guards(os.path.join(HERE, "bash-guards.json"))
ALL = len(TABLE)
for cmd, name in (("rm -rf x", "safe-delete"), ("r''m x", "safe-delete"), ("r\\m x", "safe-delete"), ("r\\\nm x", "safe-delete"),
                  ("ls; pwd", "guard-command-chaining"), ("git push", "gcc-gh"), ("/opt/homebrew/bin/gh pr merge 1", "guard-policy.sh"),
                  ("rg -rn x", "guard-rg-replace"), ("cu'r'l -X POST x", "block-curl"), ("cat ~/.frontdesk/owner-keys/a", "guard-owner-keys"),
                  ("tmp-jail on", "tmp-jail-guard"), ("bun run dev", "guard-dev-server-port"), ("npm run dev:web", "guard-dev-server-port")):
    expect("%r starts %s" % (cmd, name), name in started(cmd))
expect("a plain read starts two at most", len(started("ls -la").splitlines()) <= 2)
expect("a command spelled in escapes starts them all", len(started("echo $'\\x72m'").splitlines()) == ALL)
expect("so does an input it cannot read", len(started("", raw="not json").splitlines()) == ALL)

deny = {"run": """echo '{"hookSpecificOutput":{"permissionDecision":"deny","permissionDecisionReason":"no"}}'""", "always": True}
old_block = {"run": """echo '{"decision":"block","reason":"old no"}'""", "always": True}
exit2 = {"run": "echo hard no >&2; exit 2", "always": True}
allow = {"run": """echo '{"hookSpecificOutput":{"permissionDecision":"allow","updatedInput":{"command":"b"}}}'""", "always": True}
question = {"run": """echo '{"hookSpecificOutput":{"permissionDecision":"ask","permissionDecisionReason":"sure?"}}'""", "always": True}
note = {"run": """echo '{"hookSpecificOutput":{"additionalContext":"a note"}}'""", "always": True}
silent, broken = {"run": "cat >/dev/null", "always": True}, {"run": "echo oops >&2; exit 1", "always": True}
stuck = {"run": "sleep 30", "always": True, "timeout": 1}

r = ask("x", [silent, broken])
expect("nothing to say, or a guard that broke, lets the command through", (r.returncode, r.stdout, r.stderr) == (0, "", ""))
r = ask("x", [silent, old_block])
expect("one voice is passed on untouched", json.loads(r.stdout) == {"decision": "block", "reason": "old no"})
r = ask("x", [allow, question, note, deny, exit2, old_block])
expect("a refusal beats the rest, and every reason and note is kept", r.returncode == 2 and all(w in r.stderr for w in ("no", "hard no", "old no", "a note")) and "sure?" not in r.stderr)
r = json.loads(ask("x", [allow, question, note]).stdout)["hookSpecificOutput"]
expect("a question beats an allow", r["permissionDecision"] == "ask" and r["permissionDecisionReason"] == "sure?" and r["additionalContext"] == "a note")
r = json.loads(ask("x", [allow, note]).stdout)["hookSpecificOutput"]
expect("a rewritten command survives a note", r["updatedInput"] == {"command": "b"} and r["permissionDecision"] == "allow")
r = ask("x", [stuck, deny])
expect("a guard that hangs is given up on, and the others still decide", "deny" in r.stdout)
r = ask("x", [{"run": "echo said; exit 0", "words": "zzz"}, {"run": deny["run"], "test": "no_such_test"}])
expect("a guard whose own test fails is started", "deny" in r.stdout)

# Every guard that waits on a shell command is behind the front, but for the three that must run even when it breaks.
ALONE = ["guard-secret-file-read.sh", "guard-anthropic-credentials.sh", "guard-system-dir-writes.sh"]
with open(os.path.expanduser("~/.claude/settings.json")) as f:
    waits = [h["command"] for g in json.load(f)["hooks"]["PreToolUse"] if not g.get("matcher") or re.match(g["matcher"], "Bash") and "Bash" in g["matcher"].split("|")
             for h in g["hooks"] if not h.get("async")]
front = [w for w in waits if "bash-front.py" in w]
stray = [w for w in waits if w not in front and "bash-wal.sh" not in w and os.path.basename(w) not in ALONE]
expect("the front is on, once", len(front) == 1)
expect("no other guard on shell commands stands beside it: %s" % stray, not stray)
expect("the three that always run stand on their own", all(any(w.endswith(n) for w in waits) for n in ALONE))
bare = [os.path.expanduser(g["run"].split()[0]) for g in TABLE if g["run"].startswith("~")]
expect("every guard behind the front can be started: %s" % [b for b in bare if not os.access(b, os.X_OK)], all(os.access(b, os.X_OK) for b in bare))
r = subprocess.run(["/bin/sh", "-c", front[0]], input='{"tool_input": {"command": "ls"}}', capture_output=True, text=True,
                   env=dict(os.environ, BASH_GUARDS="/nowhere.json"))
expect("a broken front refuses and says what to repair", r.returncode == 2 and "Repair" in r.stderr)
finish()
