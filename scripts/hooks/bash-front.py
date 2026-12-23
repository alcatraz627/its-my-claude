#!/usr/bin/env python3
"""The one hook a shell command waits for: it reads the command once and starts only the guards that could have something to say.

Before this, every command started all of the guards and waited for the slowest, and about 7 of 32
applied. The guards and the words each looks for are in bash-guards.json, beside this file. A guard's
words may be too broad, never too narrow: a needless start costs a little time, a missed one is a hole.

  - A command it cannot read plainly, or any fault in here, starts every guard.
  - Words are looked for in the command as typed and again with its quotes and backslashes taken out,
    because the shell runs r''m as rm.
  - Guards marked "always" run on every command, whatever it says.

It answers the way Claude Code would have combined them: a refusal beats a question, a question beats an
allow, and every note is kept. One guard with something to say is passed on untouched.

  bash-front.py                 the hook: reads the PreToolUse input
  bash-front.py --which         names the guards it would start for that input, and starts none
"""
import json
import os
import re
import signal
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TABLE = os.environ.get("BASH_GUARDS", os.path.join(HERE, "bash-guards.json"))
HOME = os.path.expanduser("~")
CLAUDE = os.path.join(HOME, ".claude")


def plain(cmd):
    """The command with quoting removed, so a word split by quotes reads as the shell reads it."""
    return re.sub(r"['\"\\]", "", cmd.replace("\\\n", ""))


# ── the guards whose question is not a word in the command ──

def in_owner_keys(inp, cmd):
    return "owner-keys" in cmd or "owner-keys" in os.path.realpath(inp.get("cwd") or "/")


def jailed(inp, cmd):
    return "tmp-jail" in cmd or os.path.exists(os.path.join(CLAUDE, "run/tmpjail", inp.get("session_id") or "-"))


def nested(inp, cmd):
    return ".claude/.claude" in cmd or (".claude/" in cmd and inp.get("cwd") == CLAUDE)


def grep_or_heed(inp, cmd):
    """grep, or an earlier grep note in this session still waiting to be marked as followed."""
    import glob
    return "grep" in cmd or bool(glob.glob("/tmp/claude-heedkey-prefer-ripgrep-%s-*" % (inp.get("session_id") or "")[:8]))


def quoted_mention(inp, cmd):
    """An ask or deny pattern matches the whole command: only then can a quoted word be what matched."""
    files = [os.path.join(CLAUDE, "settings.json")]
    if inp.get("cwd"):
        files += [os.path.join(inp["cwd"], ".claude", n) for n in ("settings.json", "settings.local.json")]
    import fnmatch
    for f in files:
        try:
            with open(f) as fh:
                perms = json.load(fh).get("permissions") or {}
        except (OSError, ValueError):
            continue
        for rule in (perms.get("ask") or []) + (perms.get("deny") or []):
            if isinstance(rule, str) and rule.startswith("Bash("):
                glob = rule[5:-1]
                head = glob.split(":", 1)[0]
                if fnmatch.fnmatchcase(cmd, glob) or (":" in glob and cmd.startswith(head)):
                    return True
    return False


def dream_note(inp, cmd):
    """A learned note for shell commands whose pattern is in this one (subconscious/hooks/pre-tool-use.sh)."""
    with open(os.path.join(CLAUDE, "i-dream/interventions.json")) as f:
        items = json.load(f)
    project = os.path.basename((inp.get("cwd") or "").rstrip("/"))
    subject = re.sub(r"(<<-?\s*['\"]?(\w+)['\"]?[^\n]*\n).*?\n\s*\2\b", r"\1", cmd, flags=re.S)[:4000]
    for it in items:
        t = it.get("trigger") or {}
        if it.get("form") == "nudge" and t.get("tool") == "Bash" and t.get("project") in (None, "", project):
            if not t.get("input_pattern") or re.search(t["input_pattern"], subject, re.I):
                return True
    return False


def gcc_gh(inp, cmd):
    """A row of gcc-gh's own table fits; its merge rows fit any gh call."""
    with open(os.environ.get("GCC_GH_TABLE", os.path.join(CLAUDE, "scripts/gcc-gh/checks.json"))) as f:
        rows = json.load(f)["checks"]
    return any(re.search(r.get("when") or r"\bgh\b", cmd) for r in rows if re.search(r.get("tools") or "^Bash$", "Bash"))


def cloud_login(inp, cmd):
    """A cloud command, or a Google login this session has not been told about (vg's gcloud-auth-hook.py)."""
    if re.search(r"gcloud|gsutil|\bbq\b|\bvg\b|api-keys", cmd):
        return True
    base = os.path.join(HOME, ".cache/vg")
    try:
        with open(os.path.join(base, "login-seen", re.sub(r"[^\w-]", "_", inp.get("session_id") or ""))) as f:
            seen = float(f.read())
    except (OSError, ValueError):
        seen = time.time() - 3600
    log = os.path.join(base, "auth-log.jsonl")
    if not os.path.exists(log) or os.path.getmtime(log) <= seen:
        return False
    with open(log, "rb") as f:
        f.seek(max(0, os.path.getsize(log) - 65536))
        recent = f.read().decode(errors="replace").splitlines()[-400:]
    # Checks of the login land in this file all day; only a login, or a check that was refused before, is news.
    rows = [json.loads(line) for line in recent if line.startswith("{") and line.endswith("}")]
    return any(r.get("ts", 0) > seen and (r.get("ev") == "login" or r.get("state") == "live" and before.get("state") in ("reauth", "dead", "none"))
               for before, r in zip([{}] + rows, rows))

TESTS = {f.__name__: f for f in (in_owner_keys, jailed, nested, grep_or_heed, quoted_mention, dream_note, gcc_gh, cloud_login)}


def fits(row, inp, texts):
    if row.get("always"):
        return True
    if row.get("test"):
        return any(TESTS[row["test"]](inp, t) for t in texts)
    return any(re.search(row["words"], t, re.I) for t in texts)


def chosen(rows, inp):
    cmd = (inp.get("tool_input") or {}).get("command")
    if not isinstance(cmd, str) or re.search(r"\$'[^']*\\", cmd):     # $'\x72m' can spell anything
        return rows
    texts = [cmd] if plain(cmd) == cmd else [cmd, plain(cmd)]
    picked = []
    for row in rows:
        try:
            if fits(row, inp, texts):
                picked.append(row)
        except Exception:
            picked.append(row)
    return picked


def guards(table=TABLE):
    """The shared table, and the local one beside it when there is one."""
    rows = []
    for path in (table, table.replace(".json", ".local.json")):
        if path == table or os.path.exists(path):
            with open(path) as f:
                rows += json.load(f)["guards"]
    return rows


# ── running them ──

def start(row, raw):
    """Files, not pipes: a guard that leaves a job behind must not hold the answer open."""
    # Loaded here because they are a third of the wait, and a plain command starts no guard.
    import subprocess
    import tempfile
    out, err = tempfile.TemporaryFile(), tempfile.TemporaryFile()
    stdin = tempfile.TemporaryFile()
    stdin.write(raw)
    stdin.seek(0)
    return row, subprocess.Popen(["/bin/sh", "-c", row["run"]], stdin=stdin, stdout=out, stderr=err, start_new_session=True), out, err


def finish(job, began):
    import subprocess
    row, p, out, err = job
    try:
        code = p.wait(max(0.1, row.get("timeout", 60) - (time.monotonic() - began)))
    except subprocess.TimeoutExpired:
        # Claude Code lets a call through when its hook runs out of time, so the others decide.
        os.killpg(p.pid, signal.SIGKILL)
        return None
    out.seek(0)
    err.seek(0)
    return {"code": code, "out": out.read().decode(errors="replace"), "err": err.read().decode(errors="replace")}


def spoke(answer):
    return answer and (answer["code"] == 2 or answer["out"].strip() not in ("", "{}"))


RANK = {"allow": 1, "ask": 2, "defer": 3, "deny": 4}


def merge(answers):
    """(what to print, what to print as an error, exit code) for several guards with something to say."""
    best, reasons, notes, shown, changed = 0, [], [], [], None
    for a in answers:
        if a["code"] == 2:
            says = {"permissionDecision": "deny", "permissionDecisionReason": a["err"].strip()}
        else:
            try:
                body = json.loads(a["out"])
            except ValueError:
                continue     # plain words from a hook that passed are shown to nobody
            says = dict(body.get("hookSpecificOutput") or {})
            if body.get("decision") == "block":
                says.update(permissionDecision="deny", permissionDecisionReason=body.get("reason", ""))
            if body.get("systemMessage"):
                shown.append(body["systemMessage"])
        rank = RANK.get(says.get("permissionDecision"), 0)
        if rank > best:
            best, reasons = rank, []
        if rank and rank == best:
            reasons.append(says.get("permissionDecisionReason") or "")
        if says.get("additionalContext"):
            notes.append(says["additionalContext"])
        changed = says.get("updatedInput") or changed
    said = {"hookEventName": "PreToolUse"}
    if best:
        said.update(permissionDecision=next(k for k, v in RANK.items() if v == best), permissionDecisionReason="\n\n".join(r for r in reasons if r))
    if notes:
        said["additionalContext"] = "\n\n".join(notes)
    if changed and best < RANK["deny"]:
        said["updatedInput"] = changed
    if best == RANK["deny"]:
        # Exit 2 is the refusal that holds in every permission mode.
        return "", said["permissionDecisionReason"] + ("\n\nAlso noted:\n" + "\n\n".join(notes) if notes else ""), 2
    return json.dumps({"hookSpecificOutput": said, **({"systemMessage": "\n".join(shown)} if shown else {})}), "", 0


def main():
    raw = sys.stdin.buffer.read()
    rows = guards()
    try:
        signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError()))
        signal.alarm(3)     # a pattern that never ends must not hold the command
        picked = chosen(rows, json.loads(raw))
    except Exception:
        picked = rows
    finally:
        signal.alarm(0)
    if sys.argv[1:] == ["--which"]:
        print("\n".join(r["run"] for r in picked))
        return 0
    began = time.monotonic()
    answers = [finish(job, began) for job in [start(r, raw) for r in picked]]
    answers = [a for a in answers if spoke(a)]
    if not answers:
        return 0
    if len(answers) == 1:
        out, err, code = answers[0]["out"], answers[0]["err"], answers[0]["code"]
    else:
        out, err, code = merge(answers)
    sys.stdout.write(out)
    sys.stderr.write(err)
    return code


if __name__ == "__main__":
    sys.exit(main())
