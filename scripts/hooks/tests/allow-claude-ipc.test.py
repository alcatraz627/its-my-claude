#!/usr/bin/env python3
"""allow-claude-ipc.py: a lone claude-ipc call is allowed; anything else that would run is not.

Run: python3 allow-claude-ipc.test.py   (HOOK=<path> points it at a mutated copy)
"""
import json
import os
os.environ["HOOK_TEST"] = "1"  # keeps real hooks fired here out of the live ledger
import subprocess
import sys

HOOK = os.environ.get("HOOK", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "allow-claude-ipc.py"))
passed = failed = 0


def allowed(cmd):
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}})
    out = subprocess.run([sys.executable, HOOK], input=payload, capture_output=True, text=True).stdout
    return '"allow"' in out


def case(want, cmd):
    global passed, failed
    got = allowed(cmd)
    label = "allow" if want else "leave"
    if got == want:
        passed += 1
        print(f"  ok    {label}: {cmd!r:.70}")
    else:
        failed += 1
        print(f"  FAIL  {label}: {cmd!r:.70}  got {'allow' if got else 'no decision'}")


case(True, "claude-ipc inbox")
case(True, "claude-ipc send --to peer 'I ran git push origin main earlier'")
case(True, 'claude-ipc send --to peer "deploy with gcloud run deploy && wait"')
case(True, "claude-ipc send --to peer --file - <<'EOF'\n$(rm x) is only text here\nEOF")
case(True, "claude-ipc send --to peer 'x' 2>/dev/null")
case(False, "claude-ipc send --to peer hi && rm x")
case(False, "claude-ipc send --to peer hi; git push")
case(False, "claude-ipc send --to peer hi | sh")
case(False, 'claude-ipc send --to a "$(sudo rm x)"')
case(False, "claude-ipc send --to a `whoami`")
case(False, "claude-ipc send --to a --file - <<EOF\n$(rm x)\nEOF")
case(False, "echo hi | claude-ipc send --to a -")
case(False, "git push; claude-ipc send --to a hi")
case(False, "claude-ipc send --to a 'unclosed")

# The owed-asks rail (soft rail). The command is the shape of the 2026-11-04 slack-automation slip (atone
# mist-20261104-145725-fe): two peer asks unanswered for two hours, then a Cloudflare DNS write. The owed
# list is a stand-in claude-ipc, because a real session cannot be made to owe an ask from a test.
import tempfile
tmp = tempfile.mkdtemp()
flag = os.path.join(tmp, "owed")
fake = os.path.join(tmp, "claude-ipc")
with open(fake, "w") as f:
    f.write('#!/bin/sh\nif [ -e "%s" ]; then echo "msg-ed0f64b9dbef4a65 from gates-clear-c7: which Winhere domains are live?"; '
            'echo "msg-e458ad83773f4d4c from gates-clear-c7: can the DNS records be added?"; '
            'else echo "nothing owed - all asks settled"; fi\n' % flag)
os.chmod(fake, 0o755)
snz = os.path.join(tmp, "snooze.sh")
with open(snz, "w") as f:
    f.write('#!/bin/bash\n[ -e "%s" ]\n' % os.path.join(tmp, "snoozed"))
os.environ.update({"CLAUDE_IPC_UNDER_TEST": fake, "SOFT_RAIL_STATE": os.path.join(tmp, "skips"),
                   "SOFT_RAIL_LOG": os.path.join(tmp, "rails.jsonl"), "SOFT_RAIL_SNOOZE": snz})
CF = ("curl -s -X POST https://api.cloudflare.com/client/v4/zones/z1/dns_records "
      "-H 'Authorization: Bearer t' -d '{\"type\":\"A\",\"name\":\"winhere.dev\",\"content\":\"34.110.200.21\"}'")


def verdict(cmd, sid="s1"):
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}, "session_id": sid})
    out = subprocess.run([sys.executable, HOOK], input=payload, capture_output=True, text=True).stdout
    return json.loads(out) if out.strip() else {}


def denied(cmd, sid="s1"):
    return verdict(cmd, sid).get("hookSpecificOutput", {}).get("permissionDecision") == "deny"


def rail(label, want, got, detail=""):
    global passed, failed
    if want == got:
        passed += 1
        print(f"  ok    {label}")
    else:
        failed += 1
        print(f"  FAIL  {label} {detail}")


rail("owed: nothing owed, the Cloudflare write passes", False, denied(CF))
open(flag, "w").close()
v = verdict(CF)
reason = v.get("hookSpecificOutput", {}).get("permissionDecisionReason", "")
rail("owed: the Cloudflare DNS write is held while two asks are owed", "deny", v.get("hookSpecificOutput", {}).get("permissionDecision"))
rail("owed: the hold names the rule, the owed asks and the way past", True,
     "ipc-owed" in reason and "2 peer asks" in reason and "gates-clear-c7" in reason and "--skip" in reason, reason[:200])
rail("owed: a retry is held again", True, denied(CF))
for cmd in ("gcloud run services update winhere-pim --region asia-east2 --update-env-vars A=b",
            "npx wrangler deploy", "kubectl apply -f x.yaml", "terraform apply -auto-approve"):
    rail(f"owed: infrastructure write held: {cmd[:40]}", True, denied(cmd))
for cmd in ("gcloud run services describe winhere-pim", "gcloud config set project x", "gcloud config configurations create staging", "ls -la",
            "curl -s https://api.cloudflare.com/client/v4/zones", "curl -X POST http://localhost:3000/api/x",
            "wrangler tail", "claude-ipc reply msg-ed0f64b9dbef4a65 'not started, back after this build'"):
    rail(f"owed: read, local or the answer itself is not held: {cmd[:40]}", False, denied(cmd))
rail("owed: a chained command the parser cannot trust is left alone", False, denied("echo hi && " + CF + " 'unclosed"))

thin = subprocess.run([sys.executable, HOOK, "--skip", "x", "--reason", "needed here"],
                      capture_output=True, text=True).stdout
rail("skip: a thin reason is refused", True, "refused" in thin)
# the call to skip is printed in the hold: pull it out the way an agent would
call = reason.split("--skip '", 1)[1].split("' --reason", 1)[0]
env = dict(os.environ, CLAUDE_CODE_SESSION_ID="s1")
subprocess.run([sys.executable, HOOK, "--skip", call, "--reason", "the peer asked about domains not this record and it cannot wait"],
               env=env, capture_output=True, text=True)
rail("skip: a reasoned skip lets that one call through", False, denied(CF))
rail("skip: and covers one call only", True, denied(CF))
subprocess.run([sys.executable, HOOK, "--skip", call, "--reason", "the peer asked about domains not this record and it cannot wait"],
               env=dict(os.environ, CLAUDE_CODE_SESSION_ID="other"), capture_output=True, text=True)
rail("skip: another session's skip does not pass", True, denied(CF))
REASON = "the peer asked about domains not this record and it cannot wait"
# A skip belongs to the session that minted it: another session meeting the same call must not spend it.
subprocess.run([sys.executable, HOOK, "--skip", call, "--reason", REASON], env=env, capture_output=True, text=True)
rail("skip: another session meeting the call is held", True, denied(CF, "s2"))
rail("skip: and that attempt leaves the owner session's skip alone", False, denied(CF, "s1"))
open(os.path.join(tmp, "snoozed"), "w").close()
rail("snooze: the owner's expiring off-switch passes the call", False, denied(CF))
os.remove(os.path.join(tmp, "snoozed"))
rows = [json.loads(ln) for ln in open(os.environ["SOFT_RAIL_LOG"])]
actions = [r["action"] for r in rows]
rail("skip: minted, used, blocked and snoozed are all logged", True,
     {"skip-minted", "skip-used", "block", "snoozed"} <= set(actions), str(actions))
used = next((r for r in rows if r["action"] == "skip-used"), {})
rail("skip: the used row carries the reason and session", True,
     "domains" in used.get("reason", "") and used.get("session") == "s1", str(used))
# Findings from the codex review of the rails: what counts as an infrastructure write.
for cmd in ("curl --data 'event=deploy' https://deploy.example.net/hook", "curl -sd event=deploy https://deploy.example.net/hook",
            "curl -F file=@a.txt https://deploy.example.net/up", "curl --json '{\"a\":1}' https://deploy.example.net/hook",
            "curl -T build.zip https://deploy.example.net/up", "curl -XPOST https://deploy.example.net/hook",
            "kubectl rollout restart deployment/api", "kubectl rollout undo deployment/api"):
    rail(f"owed: implicit or attached curl write, or a rollout change, is held: {cmd[:44]}", True, denied(cmd))
for cmd in ("kubectl rollout status deployment/api", "kubectl rollout history deployment/api",
            "curl -G -d q=1 https://api.example.net/search", "curl --data x=y http://localhost:3000/hook",
            "curl -X GET https://api.example.net/x", "curl -sS -o out.json https://api.example.net/x"):
    rail(f"owed: a read is not held: {cmd[:44]}", False, denied(cmd))

# The printed skip command must survive the shell when the call holds an apostrophe, and must then let the call through.
OB = "curl -s -X POST https://api.example.net/people -d \"name=O'Brien\""
msg = verdict(OB).get("hookSpecificOutput", {}).get("permissionDecisionReason", "")
cmdline = msg.split("python3 ", 1)[1].split("; the reason is logged", 1)[0] if "python3 " in msg else ""
cmdline = cmdline.replace('"<why it cannot wait, 6+ words>"', '"' + REASON + '"')
minted = subprocess.run(["bash", "-c", "python3 " + cmdline], env=dict(os.environ, CLAUDE_CODE_SESSION_ID="s1"),
                        capture_output=True, text=True)
rail("skip: the printed command runs as printed when the call holds an apostrophe", True,
     "minted" in minted.stdout and not denied(OB), minted.stdout + minted.stderr + cmdline)

# A held call's arguments are logged without the secrets in them.
SECRET = "FAKE-TEST-TOKEN-9f3k2x7q"
LEAKY = ("curl -s -X POST https://api.example.net/deploy -H 'Authorization: Bearer %s' "
         "-H 'X-Api-Key: %s-key' -u admin:%s-pw -d 'api_key=%s-body'" % ((SECRET,) * 4))
rail("log: the leaky call is held", True, denied(LEAKY))
subprocess.run([sys.executable, HOOK, "--skip", LEAKY, "--reason", REASON], env=env, capture_output=True, text=True)
logged = open(os.environ["SOFT_RAIL_LOG"]).read()
rail("log: a held call with credentials in its arguments is logged", True, "api.example.net/deploy" in logged)
rail("log: no row carries the token, key, password or body secret", True, SECRET not in logged,
     "; ".join(ln[:200] for ln in logged.splitlines() if SECRET in ln))

with open(fake, "w") as f:
    f.write('#!/bin/sh\necho "broker error: cannot read mailbox"\nexit 1\n')
rail("owed: a claude-ipc that errors fails open", False, denied(CF))
os.environ["CLAUDE_IPC_UNDER_TEST"] = os.path.join(tmp, "missing")
rail("owed: a missing claude-ipc fails open", False, denied(CF))

print(f"---- pass={passed} fail={failed}")
sys.exit(1 if failed else 0)
