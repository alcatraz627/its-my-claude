#!/usr/bin/env python3
"""Blanket approval for claude-ipc commands, owner ruling 2026-09-10.

The ask tier matches substrings anywhere in a Bash command, so an ipc message
whose BODY mentions "gcloud run deploy" or "git push" was prompting the owner as
if the agent were about to deploy or push. This hook answers first: a command
that runs claude-ipc and nothing else is allowed outright. Anything more (a
chain, a pipe, a $( ) or backtick in the message, an unquoted heredoc that
substitutes) is left to the other hooks and tiers, as is anything the shared
parser cannot read.

A second job, a soft rail (conventions/soft-rails.md, atone peer-ask-unanswered-while-heads-down):
a command that changes outside infrastructure (a cloud, DNS, deploy or cluster write, or a remote
API write through curl) is held while `claude-ipc owed` lists asks this session has not answered.
Two peer asks sat unanswered for two hours while the agent drafted a Cloudflare write. The hold
names the owed asks and says to answer first, even with "not started". The agent may step past one
call with  allow-claude-ipc.py --skip "<the call>" --reason "<why, six words or more>"; the reason
is logged. Owner off-switch: hook-snooze.sh add ipc-owed (expiring). Reads and local commands are
never held. Only Bash is wired to this hook, so MCP routes to infrastructure are not covered.
"""
import hashlib
import importlib.util
import json
import os
import re
import shlex
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
RAIL = "ipc-owed"
STATE = os.environ.get("SOFT_RAIL_STATE", os.path.expanduser("~/.claude/state/soft-rail-skips"))
LOG = os.environ.get("SOFT_RAIL_LOG", os.path.expanduser("~/.claude/logs/soft-rails.jsonl"))
SNOOZE = os.environ.get("SOFT_RAIL_SNOOZE", os.path.join(HERE, "hook-snooze.sh"))
IPC = os.environ.get("CLAUDE_IPC_UNDER_TEST", "claude-ipc")
SKIP_TTL, MIN_WORDS, MIN_CHARS = 600, 6, 30
def _rx(rx):
    return lambda c: bool(rx.search(c.line()))


# curl short options that take a value, so `-H x` or `-ofile` is not read as a flag cluster.
CURL_VALUE_SHORT = set("AbcCdDeEFHKmoPQrTuUwxXyYz")
CURL_DATA_LONG = {"--data", "--data-raw", "--data-binary", "--data-urlencode", "--data-ascii", "--json"}
CURL_FORM_LONG = {"--form", "--form-string", "--upload-file"}
CURL_LOCAL = re.compile(r"^(?:https?://)?(?:localhost|127\.|0\.0\.0\.0|\[::1\])", re.I)


def curl_writes(c):
    """True when this curl sends a body or a write verb to somewhere that is not this machine.

    curl makes a POST by itself when it is given -d, --data*, --json or -F, and a PUT for -T, so the verb
    need not be spelled out. -G turns -d data into a query string (a GET)."""
    args = c.words()[1:]
    method, data, form, get = "", False, False, False
    i = 0
    while i < len(args):
        a = args[i]
        i += 1
        if a.startswith("--"):
            name, eq, val = a.partition("=")
            takes_value = name in CURL_DATA_LONG or name in CURL_FORM_LONG or name == "--request"
            if takes_value and not eq and i < len(args):
                val = args[i]
                i += 1
            if name == "--request":
                method = val.upper()
            elif name in CURL_DATA_LONG:
                data = True
            elif name in CURL_FORM_LONG:
                form = True
            elif name == "--get":
                get = True
            elif name == "--head":
                method = "HEAD"
        elif a.startswith("-") and len(a) > 1:
            for k, ch in enumerate(a[1:], 1):
                if ch == "G":
                    get = True
                elif ch == "I":
                    method = "HEAD"
                elif ch in CURL_VALUE_SHORT:
                    rest = a[k + 1:]
                    if not rest and i < len(args):
                        rest = args[i]
                        i += 1
                    if ch == "X":
                        method = rest.upper()
                    elif ch == "d":
                        data = True
                    elif ch in "FT":
                        form = True
                    break
    if any(CURL_LOCAL.match(w) for w in args):
        return False
    if method in ("POST", "PUT", "PATCH", "DELETE"):
        return True
    return method not in ("GET", "HEAD") and (form or (data and not get))


# Commands that change something outside this machine. Verbs are listed, so reads (describe, list, get, tail) pass.
INFRA = [
    ("gcloud", _rx(re.compile(r"^gcloud\b(?!.*\b(?:config|auth|info|version)\b).*\b(?:create|update|delete|deploy|submit|"
                             r"add-iam-policy-binding|remove-iam-policy-binding|set-iam-policy|enable|disable|patch|replace|import)\b"))),
    ("wrangler", _rx(re.compile(r"^(?:npx\s+)?wrangler\s+(?:deploy|publish|rollback|delete|secret\s+(?:put|delete|bulk)|"
                               r"(?:kv|r2)\b.*\b(?:put|delete|create)\b|d1\s+(?:execute|migrations\s+apply))"))),
    ("terraform", _rx(re.compile(r"^terraform\s+(?:apply|destroy|import)\b"))),
    # rollout status and history only read; restart, undo, pause and resume change the cluster.
    ("kubectl", _rx(re.compile(r"^kubectl\s+(?:apply|delete|patch|replace|scale|create|rollout\s+(?:restart|undo|pause|resume))\b"))),
    ("vercel", _rx(re.compile(r"^(?:npx\s+)?vercel\s+(?:deploy|--prod|promote|rollback|remove|rm|env\s+(?:add|rm)|domains\s+(?:add|rm))"))),
    ("curl", lambda c: os.path.basename(c.name) == "curl" and curl_writes(c)),
]

# Values that must not reach the log: a held curl or deploy call carries its credentials in its arguments.
SECRET_SUBS = [
    (re.compile(r"(?i)(authorization[\"']?\s*[:=]\s*)(?:(?:bearer|basic|token|digest)\s+)?[^\s\"',}]+"), r"\1[redacted]"),
    (re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{6,}"), r"\1 [redacted]"),
    (re.compile(r"(?i)(\s(?:-u|--user|--proxy-user|--oauth2-bearer)[\s=]+)(?:\"[^\"]*\"|'[^']*'|\S+)"), r"\1[redacted]"),
    (re.compile(r"(?i)([\"']?[\w.-]*(?:token|secret|passw(?:or)?d|api[_-]?key|access[_-]?key|private[_-]?key|credential)[\w.-]*[\"']?\s*[:=]\s*[\"']?)[^\s\"'&,}]+"), r"\1[redacted]"),
    (re.compile(r"(?i)(\b[a-z][a-z0-9+.-]*://[^/\s:@]+:)[^@\s/]+@"), r"\1[redacted]@"),
    (re.compile(r"\b(?:sk-|ghp_|gho_|ghs_|github_pat_|xox[abprs]-|AKIA|AIza|glpat-)[A-Za-z0-9_-]{8,}"), "[redacted]"),
]


def redact(text):
    for rx, sub in SECRET_SUBS:
        text = rx.sub(sub, text)
    return text


def rail_log(row):
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a") as f:
            safe = {k: redact(v) if isinstance(v, str) else v for k, v in row.items()}
            f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "rail": RAIL, **safe}, ensure_ascii=False) + "\n")
    except OSError:
        pass


def token(target):
    return os.path.join(STATE, "%s-%s.json" % (RAIL, hashlib.sha256(target.encode()).hexdigest()[:20]))


def mint_skip(target, reason):
    reason = (reason or "").strip()
    if len(reason.split()) < MIN_WORDS or len(reason) < MIN_CHARS:
        print("ipc-owed skip refused: the reason must say why this call cannot wait for the owed answers, in at least "
              "%d words. It is logged and read in the weekly hook review." % MIN_WORDS)
        return 2
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    os.makedirs(STATE, exist_ok=True)
    with open(token(target), "w") as f:
        json.dump({"target": redact(target), "reason": reason, "ts": time.time(), "session": sid}, f)
    rail_log({"action": "skip-minted", "target": target, "reason": reason, "session": sid})
    print("ipc-owed skip minted: the next attempt at this call passes once, within ten minutes. Reason logged.")
    return 0


def take_skip(target, sid):
    """Spend this call's skip when it is live and was minted by this session; anyone else's is left alone."""
    path = token(target)
    try:
        with open(path) as f:
            tok = json.load(f)
        expired = time.time() - float(tok.get("ts") or 0) > SKIP_TTL
    except (OSError, ValueError, TypeError, AttributeError):
        return None
    if not expired and tok.get("session") and sid and tok["session"] != sid:
        return None
    # Renaming first means two racing calls cannot both spend the same skip.
    claim = "%s.used-%d" % (path, os.getpid())
    try:
        os.rename(path, claim)
        os.remove(claim)
    except OSError:
        return None
    return None if expired else (tok.get("reason") or "")


def owed_lines():
    """The asks this session still owes an answer to, one per line; empty when none or when unreadable."""
    try:
        r = subprocess.run([IPC, "owed"], capture_output=True, text=True, timeout=4)
    except (OSError, subprocess.SubprocessError):
        return []
    out = [ln.strip() for ln in r.stdout.splitlines() if ln.strip()]
    if r.returncode != 0 or not out or out[0].lower().startswith("nothing owed"):
        return []
    return out


def infra_rail(payload, commands):
    """Hold a call that changes outside infrastructure while peer asks are owed. Prints a deny, or returns."""
    call = next((c.line() for c in commands for _n, hits in INFRA if hits(c)), None)
    if not call:
        return
    owed = owed_lines()
    if not owed:
        return
    sid = payload.get("session_id") or ""
    reason = take_skip(call, sid)
    if reason is not None:
        rail_log({"action": "skip-used", "target": call, "reason": reason, "session": sid})
        return
    try:
        if subprocess.run(["bash", SNOOZE, "check", RAIL], capture_output=True, timeout=5).returncode == 0:
            rail_log({"action": "snoozed", "target": call, "session": sid})
            return
    except (OSError, subprocess.SubprocessError):
        pass
    rail_log({"action": "block", "target": call, "owed": len(owed), "session": sid})
    shown = "; ".join(owed[:3])
    msg = ("ipc-owed (soft rail): %d peer ask%s still owed an answer (%s). Answer first, even with one line "
           "(claude-ipc reply <msg-id> \"not started, back after this\"), then run this call. A peer waiting while you "
           "change infrastructure is how a policy rule got missed. If this call cannot wait, step past it once: "
           "python3 %s --skip %s --reason \"<why it cannot wait, %d+ words>\"; the reason is logged and reviewed."
           % (len(owed), "" if len(owed) == 1 else "s", shown, shlex.quote(os.path.abspath(__file__)), shlex.quote(call), MIN_WORDS))
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": msg}}))


if sys.argv[1:2] == ["--skip"]:
    tgt = sys.argv[2] if len(sys.argv) > 2 else ""
    if not tgt or tgt.startswith("--"):
        print('usage: allow-claude-ipc.py --skip "<the call>" --reason "<why, six words or more>"')
        sys.exit(2)
    sys.exit(mint_skip(tgt, sys.argv[sys.argv.index("--reason") + 1] if "--reason" in sys.argv[:-1] else ""))

try:
    payload = json.load(sys.stdin)
except Exception:  # noqa: BLE001  a malformed payload is somebody else's call
    sys.exit(0)

if payload.get("tool_name") != "Bash":
    sys.exit(0)
command = str((payload.get("tool_input") or {}).get("command") or "")
try:
    spec = importlib.util.spec_from_file_location("shellparse", os.environ.get(
        "SHELLPARSE_UNDER_TEST", os.path.join(os.path.dirname(os.path.abspath(__file__)), "shellparse.py")))
    sp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sp)
    p = sp.parse(command)
except Exception:  # noqa: BLE001  unreadable means no blanket allow
    sys.exit(0)
ran = [c for c in p.commands if c.name]
# A newline is an operator too, but a heredoc needs one; a second command would show in `ran`.
if not p.ok or any(o.op != "\n" for o in p.operators) or len(ran) != 1 or ran[0].name != "claude-ipc" or ran[0].depth != 0:
    if p.ok:
        infra_rail(payload, ran)
    sys.exit(0)
print(json.dumps({
    "hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "allow",
        "permissionDecisionReason": "claude-ipc is blanket-approved (owner ruling 2026-09-10); "
                                    "a message body is not a command",
    }
}))
