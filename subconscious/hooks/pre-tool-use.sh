#!/bin/bash
# i-dream's own background claude calls carry I_DREAM_CHILD=1; their hooks must
# not feed the daemon (it was downvoting its own intentions, 2026-10-06).
[ -n "${I_DREAM_CHILD:-}" ] && exit 0
case "${CLAUDE_CODE_ENTRYPOINT:-}" in ""|cli|claude-vscode) ;; *) exit 0 ;; esac
# The owner can pause i-dream from Switchboard; a paused i-dream adds nothing here.
[ "$(bash "$HOME/.claude/scripts/pol/pol.sh" get idream.run 2>/dev/null)" = "block" ] && exit 0
# i-dream: PreToolUse hook: compiled-intervention nudges, and gates that hold a call once.
# stdout carries at most one hookSpecificOutput/additionalContext JSON.
HOOK_INPUT=$(cat)
IDREAM_INPUT="$HOOK_INPUT" python3 << 'PYEOF' 2>/dev/null || true
import sys, re, json, time, os, hashlib
import os.path as _p

raw = os.environ.get("IDREAM_INPUT", "")
if not raw:
    sys.exit(0)
try:
    data = json.loads(raw)
except Exception:
    sys.exit(0)

tool =data.get("tool_name", "") or ""
ipath = _p.expanduser("~/.claude/i-dream/interventions.json")
if not tool or not _p.exists(ipath):
    sys.exit(0)
try:
    items = json.load(open(ipath))
except Exception:
    sys.exit(0)

ti = data.get("tool_input") or {}
target = ""
for k in ("command", "file_path", "path", "url"):
    v = ti.get(k)
    if isinstance(v, str) and v:
        target = v
        break
cwd = data.get("cwd", "") or ""
proj = _p.basename(cwd.rstrip("/")) if cwd else ""
sid = data.get("session_id", "") or ""
content = str(ti.get("content") or ti.get("new_string") or "")

READS = {"rg", "grep", "cat", "head", "tail", "ls", "jq", "wc", "fd", "stat", "file", "date", "which", "pwd", "echo", "printf",
         "diff", "sort", "uniq", "cut", "tr", "basename", "dirname", "realpath", "tree", "glow", "bat", "awk", "sed", "find", "true", "cd"}
GIT_READS = {"status", "log", "diff", "show", "rev-parse", "blame", "ls-files", "rev-list", "shortlog", "describe"}

def _reads(words):
    # One command with no pipes or chains left in it.
    while words and re.match(r"^\w+=", words[0]):
        words = words[1:]
    if not words:
        return True
    verb, rest = _p.basename(words[0]), words[1:]
    if verb == "git":
        while rest[:1] == ["-C"]:
            rest = rest[2:]
        return bool(rest) and rest[0] in GIT_READS
    if verb == "gh":
        if rest[:1] == ["api"]:
            sends = {"-f", "-F", "--field", "--raw-field", "--input"}
            method = [rest[i + 1] for i, w in enumerate(rest[:-1]) if w in ("-X", "--method")]
            return not sends & set(rest) and all(m.upper() == "GET" for m in method)
        return len(rest) > 1 and rest[1] in ("view", "list", "diff", "checks", "status")
    if verb == "plutil":
        return bool({"-p", "-lint"} & set(rest))
    if verb == "launchctl":
        return rest[:1] in (["list"], ["print"])
    if verb == "sed":
        return not any(w.startswith("-i") or w == "--in-place" for w in rest)
    if verb == "find":
        return not {"-delete", "-exec", "-execdir", "-ok"} & set(rest)
    return verb in READS

def _only_reads(cmd):
    # True when a shell command changes nothing. Anything unclear counts as a change.
    import shlex
    bare = re.sub(r"\d?>&\d|\d?>\s*/dev/null", " ", cmd)
    if re.search(r"[>`]|\$\(|<<", re.sub(r"'[^']*'|\"[^\"$`]*\"", "", bare)):
        return False
    try:
        lex = shlex.shlex(bare, posix=True, punctuation_chars=";&|\n")
        lex.whitespace, lex.whitespace_split, lex.commenters = " \t", True, ""
        parts, words = [], []
        for w in lex:
            if w and set(w) <= set(";&|\n"):
                parts.append(words)
                words = []
            else:
                words.append(w)
        parts.append(words)
    except ValueError:
        return False
    return all(_reads(w) for w in parts)

SCRATCH = re.compile(r"^(/private)?/(tmp|var/folders)/|/scratchpad/")

# A note about a change has nothing to say to a call that changes nothing, or to a scratch file.
if tool in ("Write", "Edit") and SCRATCH.search(target):
    sys.exit(0)
reading = tool == "Bash" and _only_reads(target)

live, shadow = [], []
# ReDoS guard (validation MAJOR-1): a catastrophic compiler-authored pattern
# aborts the whole match loop within 2s — silent exit 0, no stdout — instead
# of stalling the tool call. Subject capped as the second belt.
import signal as _sig
def _rex_abort(_s, _f):
    raise TimeoutError()
_sig.signal(_sig.SIGALRM, _rex_abort)
_sig.alarm(2)
# What a heredoc writes is file content, not the command.
subject = re.sub(r"(<<-?\s*['\"]?(\w+)['\"]?[^\n]*\n).*?\n\s*\2\b", r"\1", target, flags=re.S)[:4000]
try:
    for it in items:
        if it.get("form") != "nudge":
            continue
        trg = it.get("trigger") or {}
        if trg.get("tool") != tool:
            continue
        tp = trg.get("project")
        if tp and tp != proj:
            continue
        if reading and not trg.get("reads"):
            continue
        pat = trg.get("input_pattern")
        if pat:
            # Point-of-use validation: a broken compiler-drafted pattern
            # skips silently rather than firing wrong.
            try:
                if not re.search(pat, subject, re.IGNORECASE):
                    continue
            except TimeoutError:
                raise
            except Exception:
                continue
        if trg.get("on_existing") and not _p.exists(_p.expanduser(target)):
            continue
        done, need = trg.get("done_pattern"), trg.get("content_pattern")
        said = (content or target)[:20000]
        try:
            if done and re.search(done, said, re.IGNORECASE):
                continue
            if need and not re.search(need, said, re.IGNORECASE | re.MULTILINE):
                continue
        except TimeoutError:
            raise
        except Exception:
            pass
        (live if it.get("state") == "live" else shadow).append(it)
except TimeoutError:
    sys.exit(0)
_sig.alarm(0)

if not live and not shadow:
    sys.exit(0)
def _first_time(it, kind="idream-nudge"):
    # Once per nudge per session: the same nudge on every Write was the bulk
    # of the noise. Atomic create, so concurrent tool calls cannot both win.
    sid8 = "".join(c for c in sid[:64] if c.isalnum() or c in "-_")
    if not sid8:
        return True
    d = _p.expanduser("~/.claude/.inject-once/%s/s-%s" % (kind, sid8))
    key = hashlib.sha1(str(it.get("id", "")).encode("utf-8", "replace")).hexdigest()[:16]
    try:
        os.makedirs(d, exist_ok=True)
        os.close(os.open(_p.join(d, key), os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    except FileExistsError:
        return False
    except Exception:
        pass
    return True


PRIMING_HOURS = 4
def _recent_path(it):
    key = hashlib.sha1(str(it.get("id", "")).encode("utf-8", "replace")).hexdigest()[:16]
    return _p.expanduser("~/.claude/.inject-once/idream-recent/" + key)

def _recently_shown(it):
    if PRIMING_HOURS <= 0:
        return False
    try:
        return time.time() - os.path.getmtime(_recent_path(it)) < PRIMING_HOURS * 3600
    except OSError:
        return False

def _mark_shown(it):
    path = _recent_path(it)
    try:
        os.makedirs(_p.dirname(path), exist_ok=True)
        with open(path, "a"):
            os.utime(path, None)
    except OSError:
        pass

held = [it for it in live if it.get("gate") and sid and _first_time(it, "idream-hold")]
shown = []
for it in live:
    if it in held:
        continue
    if not _recently_shown(it) and _first_time(it):
        shown.append(it)
        _mark_shown(it)
    if len(shown) == 2:
        break
# Every match is ledgered (display caps never gate telemetry).
try:
    with open(_p.expanduser("~/.claude/i-dream/would-fire.jsonl"), "a") as f:
        for it in shadow + live:
            row = {"id": it.get("id", ""), "sid": sid,
                "state": it.get("state", ""), "surface": "tool",
                "tool": tool, "ts": int(time.time())}
            if it in held or it in shown:
                row["shown"] = "held" if it in held else "note"
                if tool in ("Write", "Edit"):
                    row["file"] = target
            f.write(json.dumps(row) + "\n")
except Exception:
    pass
def _line(it):
    return "[i-dream:%s] %s" % (str(it.get("id", ""))[:8], it.get("body", ""))
out = {"hookEventName": "PreToolUse"}
if shown:
    out["additionalContext"] = "\n".join(_line(it) for it in shown)
if held:
    out["permissionDecision"] = "deny"
    out["permissionDecisionReason"] = "\n".join(
        [_line(it) for it in held]
        + ["Held once: this mistake came back after this note was shown. Fix the call, or send it again unchanged if the note does not apply."])
if shown or held:
    print(json.dumps({"hookSpecificOutput": out}))
PYEOF
exit 0
