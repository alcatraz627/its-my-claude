#!/usr/bin/env python3
"""Keeps a living status doc current instead of letting it grow into a ledger.

A living status doc (a PR review or status page, a tracker, a DIRECTIONS file) is
read for what is true now. Agents kept prepending "Updated ~20:15" and "Status at
~22:10" lines, writing "updated 20:15" into table cells, and keeping finished
history sections ("What was pushed", "Your replies, checked") while the real
status cells went stale. The owner called it noise (2026-10-20) and ruled on
2026-12-18 to stop it for the whole class. Atone slug:
internal-process-leaked-into-reader-facing-doc.

PreToolUse on Edit, Write and MultiEdit. It denies an edit to a living status doc
that ADDS a dated update stamp, a dated entry line or a history heading, counted
as matches in the added lines against matches in the removed lines, so editing a
doc that already holds an old stamp, or replacing a stamp in place, passes.
A soft rail (conventions/soft-rails.md): the agent may step past it, once per
edit, by minting a skip with a written reason, which is logged:
  guard-living-doc.py --skip <file> --reason "<why, six words or more>"
Owner off-switch: hook-snooze.sh add living-doc ... (expiring, owner-approved).
No .no-* mute by design. Test: python3 guard-living-doc.test.py
"""
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
RAIL = "living-doc"
STATE = os.environ.get("LIVING_DOC_STATE", os.path.expanduser("~/.claude/state/soft-rail-skips"))
LOG = os.environ.get("SOFT_RAIL_LOG", os.path.expanduser("~/.claude/logs/soft-rails.jsonl"))
SNOOZE = os.environ.get("LIVING_DOC_SNOOZE", os.path.join(HERE, "hook-snooze.sh"))
SKIP_TTL = 600            # a minted skip is good for ten minutes and one edit
MIN_REASON_WORDS = 6
MIN_REASON_CHARS = 30

DOC_EXT = (".md", ".markdown", ".mdx")
# Point-in-time and log-shaped files, where dated entries ARE the content. A date
# prefix marks a point-in-time doc (conventions/doc-naming.md); checkpoints carry "_".
LOG_NAME = re.compile(r"^_?\d{4}-?\d{2}-?\d{2}|changelog|runtime-notes|journal|diary|(^|[-_.])(log|wal|channel|"
                      r"history|rca|adr|notes)([-_.]|$)", re.I)
TEST_PATH = re.compile(r"(\.test\.|_test\.|\.spec\.|/tests?/|/fixtures?/)")
# The names a living status doc usually carries. One signal of three, never the only one.
LIVING_NAME = re.compile(r"(^|[-_.])(status|tracker|tracking|review|directions|board|progress|todos?|hand-?off)"
                         r"([-_.]|$)", re.I)
FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.S)
LIVING_KEY = re.compile(r"^living:\s*(true|yes)\s*$", re.I | re.M)
STATUS_BALL = "🟢🟡🟠🔴⚪⚫🔵🟣✅❌⏳🚧"
BALL_ROW = re.compile(r"^\s*\|\s*(?:~~)?[" + STATUS_BALL + "]", re.M)
STATUS_HEADER = re.compile(r"^[ \t]*\|(?:[^|\n]*\|)*?[ \t]*(?:status|state)[ \t]*\|", re.I | re.M)

DATE = r"\d{4}-\d{2}-\d{2}"
TIME = r"~?\d{1,2}:\d{2}"
# What a ledger adds, by rule. Each pattern runs on one added line, outside code.
RULES = {
    # "Updated ~20:15", "Status at ~22:10", "as of 08:43", an "updated 20:15" cell,
    # "## Update ~02:52", "Updated 2026-10-20 ~20:15 IST".
    # "As of" with only a date is ordinary dating of a fact ("35 open as of 2026-04-23"),
    # so it counts only with a clock time.
    "update stamp": re.compile(
        r"\b(?:(?:last\s+)?(?:updated?|refreshed|last\s+checked|status\s+at)\b[\s:*_(]*(?:on\s+|at\s+)?"
        r"(?:" + DATE + r"(?:[ T,]+" + TIME + r")?|" + TIME + r")"
        r"|(?:status\s+)?as\s+of\s+(?:" + DATE + r"[ T,]+)?" + TIME + r")", re.I),
    # A dated entry line: "- 2026-11-05 02:30 IST: list created." The separator after the
    # stamp is required, because hard-wrapped prose often starts a line with a date.
    "dated entry": re.compile(
        r"^\s*(?:[-*+]\s+|\d+[.)]\s+|>\s*)?(?:\*\*|_|\[)?(?:" + DATE + r"(?:[ T]+" + TIME + r")?|" + TIME + r")"
        r"\s*(?:IST|UTC|Z|am|pm)?\s*(?:\*\*|_|\])?\s*[:\-–—]\s", re.I),
    # A finished-history section heading.
    "history heading": re.compile(
        r"^\s*#{1,6}\s*(?:what\s+(?:was|we|i|got)\s+(?:pushed|done|shipped|fixed|changed|merged)"
        r"|your\s+replies,?\s+checked|(?:update|status|change)\s*(?:log|history)\b|history\b|changelog"
        r"|(?:earlier|previous|past|older)\s+(?:updates|status)|done\s+so\s+far|timeline\b)", re.I),
}
# The one sanctioned freshness line in prose: "_Last updated: <date>_", kept by the
# /directions skill. Frontmatter (where "updated: 2026-09-01" lives) is cut out whole.
SANCTIONED = re.compile(r"^\s*_?\**last updated:?\**\s*" + DATE + r"\.?\s*_?\s*$", re.I)
FENCE = re.compile(r"^[ \t]*(```|~~~).*?^[ \t]*\1[^\n]*$", re.S | re.M)
INLINE_CODE = re.compile(r"`[^`\n]*`")


def prose_lines(text):
    """The lines of a markdown text a reader sees as prose: code fences and inline code removed."""
    text = INLINE_CODE.sub("", FENCE.sub("", FRONTMATTER.sub("", text or "", count=1)))
    return [ln for ln in text.splitlines() if ln.strip() and not SANCTIONED.match(ln)]


def hits(lines):
    """Each rule's matching lines, as {rule: [line, ...]}."""
    out = {}
    for name, rx in RULES.items():
        found = [ln for ln in lines if rx.search(ln)]
        if found:
            out[name] = found
    return out


def multiset_diff(after, before):
    """Lines of `after` beyond those already in `before`, keeping repeats."""
    pool = {}
    for ln in before:
        pool[ln.strip()] = pool.get(ln.strip(), 0) + 1
    extra = []
    for ln in after:
        k = ln.strip()
        if pool.get(k):
            pool[k] -= 1
        else:
            extra.append(ln)
    return extra


def growth(before_text, after_text):
    """The ledger lines an edit adds: per rule, added matches beyond removed ones."""
    before, after = prose_lines(before_text), prose_lines(after_text)
    added, removed = hits(multiset_diff(after, before)), hits(multiset_diff(before, after))
    out = {}
    for name, lines in added.items():
        if len(lines) > len(removed.get(name, [])):
            out[name] = lines
    return out


def is_living(path, text):
    """Whether this file is a living status doc: read for what is true now.

    A `living: true` frontmatter key says so outright. Otherwise a log-shaped or
    point-in-time name says no, and two of three signals say yes: a status name,
    a status table (a Status column or three rows led by a status ball), a heading
    that names status. A name alone never classifies a file.
    """
    base = os.path.basename(path)
    if not base.lower().endswith(DOC_EXT) or TEST_PATH.search(path):
        return False
    fm = FRONTMATTER.match(text or "")
    if fm and LIVING_KEY.search(fm.group(1)):
        return True
    if LOG_NAME.search(base):
        return False
    body = text or ""
    table = bool(STATUS_HEADER.search(body)) or len(BALL_ROW.findall(body)) >= 3
    heading = bool(re.search(r"^#{1,6}\s.*\b(status|tracker|directions|where things stand|state of)\b", body,
                             re.I | re.M))
    name = bool(LIVING_NAME.search(os.path.splitext(base)[0]))
    return sum((name, table, heading)) >= 2


def read(path):
    try:
        with open(path, errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def apply_edit(text, old, new, replace_all=False):
    """The document after one Edit. When the old text is not found, the new text is judged appended."""
    if old and old in text:
        return text.replace(old, new) if replace_all else text.replace(old, new, 1)
    return text + "\n" + new


def before_after(tool, ti, path):
    """(text the file holds now, text it will hold) as whole documents, so fences and context survive."""
    current = read(path)
    if tool == "Write":
        return current, ti.get("content") or ""
    edits = ti.get("edits") if tool == "MultiEdit" else [ti]
    after = current
    for e in edits or []:
        if isinstance(e, dict):
            after = apply_edit(after, str(e.get("old_string") or ""), str(e.get("new_string") or ""),
                               bool(e.get("replace_all")))
    return current, after


def log(row):
    """Append one audit row. Returns False when it could not be written."""
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a") as f:
            f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "rail": RAIL, **row},
                               ensure_ascii=False) + "\n")
        return True
    except OSError:
        return False


def warn_log(action, target, detail):
    try:
        subprocess.run(["bash", os.path.join(HERE, "warn-log.sh"), "--hook", "guard-living-doc", "--action", action,
                        "--target", target, "--detail", detail[:79]], capture_output=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        pass


def skip_path(path):
    key = hashlib.sha256(os.path.realpath(os.path.expanduser(path)).encode()).hexdigest()[:20]
    return os.path.join(STATE, f"{RAIL}-{key}.json")


def mint_skip(path, reason):
    """The agent's own way past the rail: one edit to one file, with a reason on record."""
    reason = (reason or "").strip()
    if len(reason.split()) < MIN_REASON_WORDS or len(reason) < MIN_REASON_CHARS:
        print(f"living-doc skip refused: the reason must say why this file needs the stamp or history, in at "
              f"least {MIN_REASON_WORDS} words. It is logged and read in the weekly hook review.")
        return 2
    target = os.path.realpath(os.path.expanduser(path))
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    tok = skip_path(target)
    try:
        os.makedirs(STATE, exist_ok=True)
        with open(tok, "w") as f:
            json.dump({"file": target, "reason": reason, "ts": time.time(), "session": sid}, f)
    except OSError as e:
        print(f"living-doc skip NOT minted: cannot write the skip state in {STATE} ({e.strerror or e}).")
        return 1
    if not log({"action": "skip-minted", "file": target, "reason": reason, "session": sid}):
        try:
            os.remove(tok)
        except OSError:
            pass
        print(f"living-doc skip refused: its reason cannot be logged to {LOG}, and a skip with no audit row "
              f"is not allowed. Fix the log folder, then mint it again.")
        return 1
    print(f"living-doc skip minted for {target}: the next edit to it passes once, within ten minutes. "
          f"Reason logged.")
    return 0


def take_skip(path, sid):
    """Consume a live skip for this file, returning its reason, or None.

    Another session's token is left alone, and the claim is a rename, which only one
    of two racing edits can win.
    """
    sp = skip_path(path)
    try:
        with open(sp) as f:
            tok = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(tok, dict):
        return None
    try:
        expired = time.time() - float(tok.get("ts") or 0) > SKIP_TTL
    except (TypeError, ValueError):
        expired = True
    if expired:
        try:
            os.remove(sp)
        except OSError:
            pass
        return None
    if tok.get("session") and sid and tok["session"] != sid:
        return None
    claim = f"{sp}.used-{os.getpid()}"
    try:
        os.rename(sp, claim)
    except OSError:
        return None
    try:
        os.remove(claim)
    except OSError:
        pass
    return tok.get("reason") or ""


def snoozed():
    try:
        return subprocess.run(["bash", SNOOZE, "check", RAIL], capture_output=True, timeout=5).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def deny(reason):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}}, ensure_ascii=False))


def gate(inp):
    tool = inp.get("tool_name")
    ti = inp.get("tool_input")
    if tool not in ("Edit", "Write", "MultiEdit") or not isinstance(ti, dict):
        return
    path = ti.get("file_path") or ""
    if not path:
        return
    before, after = before_after(tool, ti, path)
    if not is_living(path, after):
        return
    found = growth(before, after)
    if not found:
        return
    sid = inp.get("session_id") or ""
    first = next(iter(found.values()))[0].strip()[:120]
    kinds = ", ".join(found)
    reason = take_skip(path, sid)
    if reason is not None:
        log({"action": "skip-used", "file": os.path.realpath(path), "reason": reason, "found": kinds,
             "line": first, "session": sid})
        warn_log("soft", path, f"skipped: {kinds}")
        return
    if snoozed():
        log({"action": "snoozed", "file": os.path.realpath(path), "found": kinds, "session": sid})
        return
    if not log({"action": "block", "file": os.path.realpath(path), "found": kinds, "line": first, "session": sid}):
        # A gate that cannot keep its audit row must not hold the owner's work.
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext":
              f"living-doc: this edit adds a ledger line ({kinds}) to {os.path.basename(path)}, but the audit log "
              f"{LOG} is not writable, so the edit was let through. Prefer a current-state edit with no stamp."}},
              ensure_ascii=False))
        return
    warn_log("block", path, kinds)
    deny(f"living-doc: {os.path.basename(path)} is a living status doc, and this edit adds a ledger line ({kinds}) "
         f"(\"{first}\"). Readers want what is true now, not when you last looked. Update the status cell or "
         f"sentence in place to say the current state, with no time stamp, and delete finished history (git "
         f"keeps it). If this file truly needs it, step past once: python3 {shlex.quote(os.path.abspath(__file__))} --skip "
         f"{shlex.quote(os.path.abspath(path))} --reason \"<why, {MIN_REASON_WORDS}+ words>\"; the reason is logged and "
         f"reviewed.")


def main(argv):
    if len(argv) > 1 and argv[1] == "--skip":
        path = argv[2] if len(argv) > 2 else ""
        reason = argv[argv.index("--reason") + 1] if "--reason" in argv[:-1] else ""
        if not path or path.startswith("--"):
            print("usage: guard-living-doc.py --skip <file> --reason \"<why, six words or more>\"")
            return 2
        return mint_skip(path, reason)
    try:
        inp = json.load(sys.stdin)
    except ValueError:
        return 0
    try:
        if isinstance(inp, dict):
            gate(inp)
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
