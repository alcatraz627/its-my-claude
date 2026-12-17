#!/usr/bin/env python3
"""Checks guard-pr-body: a pull request body with a Verdict line, "verification
boundary", "not verified by hand", a counted heading or a hard-wrapped paragraph
is held once with its offending lines, and the same body goes through the second
time with a note gcc-gh can pass on. Bodies in the accepted shape, odd commands
and non-pull-request commands pass. Two inputs are real merged bodies read from
GitHub (speedway 81 and 172); without gh they are skipped and said so."""
import hashlib, json, os, re, stat, subprocess, sys, tempfile, textwrap
os.environ["HOOK_TEST"] = "1"  # keeps real hooks fired here out of the live ledger

HOOK = os.environ.get("GPB_HOOK", os.path.join(os.path.dirname(os.path.abspath(__file__)), "guard-pr-body.py"))
CHECKS = os.environ.get("GPB_CHECKS", os.path.expanduser("~/.claude/scripts/gcc-gh/checks.json"))
tmp = tempfile.mkdtemp(prefix="gpb-")
STATE = os.path.join(tmp, "state")
os.makedirs(STATE)
passed = failed = skipped = 0
if os.path.exists(os.path.expanduser("~/.claude/.no-pr-body-gate")):
    print("mute file present, test would pass vacuously")
    sys.exit(2)

ENV = {k: v for k, v in os.environ.items() if k != "GUARD_PR_BODY_OFF"}
ENV.update({"GUARD_PR_BODY_STATE": STATE, "WARN_LOG_STORE": os.path.join(tmp, "warn.jsonl")})
sid_n = iter(range(1, 10000))


def real_body(n):
    try:
        out = subprocess.run(["gh", "pr", "view", str(n), "--repo", "versable-git/speedway", "--json", "body", "--jq", ".body"],
                             capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout if out.returncode == 0 and out.stdout.strip() else None


def body_file(text):
    p = os.path.join(tmp, "body%d.md" % next(sid_n))
    with open(p, "w") as f:
        f.write(text)
    return p


def run_raw(stdin, env=None):
    e = dict(ENV)
    e.update(env or {})
    return subprocess.run([sys.executable, HOOK], input=stdin, capture_output=True, text=True, env=e)


def verdict_of(r):
    """block (exit 2), soft (a note in additionalContext) or allow (silence). A systemMessage is not a note."""
    if r.returncode == 2:
        return "block"
    try:
        if json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]:
            return "soft"
    except (ValueError, KeyError, TypeError):
        pass
    return "allow"


def ok(name, cond, detail=""):
    global passed, failed
    if cond:
        passed += 1
    else:
        failed += 1
        print("FAIL %s %s" % (name, detail[:200].replace("\n", " | ")))


def check(name, want, text, sid=None, cwd=tmp, cmd=None, env=None, expect=(), forbid=()):
    """want: block | allow | soft. `expect` names must appear in the block message, `forbid` must not."""
    command = cmd if cmd is not None else "gh pr create --title t --body-file " + body_file(text)
    payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd, "session_id": sid or "s%05d" % next(sid_n)}
    r = run_raw(json.dumps(payload), env)
    got = verdict_of(r)
    bad = ""
    if got == want and got == "block":
        bad = "; ".join(["message lacks %r" % e for e in expect if e not in r.stderr] +
                        ["message wrongly has %r" % e for e in forbid if e in r.stderr])
    ok(name, got == want and not bad, "want %s got %s %s %s" % (want, got, bad, r.stderr or r.stdout))
    return r


GOOD = """The sign-in page now shows an offline error above the form and keeps the typed email.

## Offline sign-in

- The error appears the moment the request fails, not after a reload.
- The email stays in the field so the person does not retype it.

## Mechanism

- The form catches the network failure and sets one error state.

## Tested

- `scripts/smoke-signin.mjs`: the error state and the kept email.

Driven on the preview build by hand: turned the network off, submitted, read the error, turned it back on.

Covered by the scripts only:

- The retry after the network returns.

## Not in this PR

- The same error on the sign-up page.
"""
TAIL_LINE = len(GOOD.splitlines()) + 2   # the line a body gets when "\nVerdict: ..." is appended to GOOD


def wrap(text, width):
    return "\n".join(textwrap.wrap(text, width=width))


LONG = ("The form catches the network failure when the request is sent and sets a single error state that the page reads, "
        "so the message appears at once without a reload and the typed email is kept in place for the next attempt, "
        "which matters on a train where the connection drops every few minutes and comes back.")

R81 = real_body(81)
R172 = real_body(172)

# Accepted shapes pass.
check("hand-written accepted shape", "allow", GOOD)
check("a table and a fenced block of long wrapped text", "allow",
      GOOD + "\n| Scenario | Shot |\n|---|---|\n| " + "x" * 90 + " | y |\n\n```\n" + wrap(LONG, 80) + "\n```\n")
check("short lines in one paragraph are not a wrap", "allow", "One short line.\nAnother short line.\nA third short line.\nA fourth.\n")
check("one line filled to the margin is not a wrap", "allow", wrap(LONG, 80).split("\n")[0] + "\nshort tail.\n")
check("a UI change with no image is not this guard's call", "allow", GOOD, cmd="gh pr create --title t --body-file " + body_file(GOOD))
if R81:
    check("real body: speedway 81 as accepted", "allow", R81)
else:
    skipped += 1
    print("SKIP real body 81: gh unavailable (UNCONFIRMED against the real accepted body)")
if R172:
    check("real body: speedway 172 as merged", "allow", R172)
else:
    skipped += 1
    print("SKIP real body 172: gh unavailable")

# Each prose rule holds, on crafted bodies and on the real one with one tell added.
base = R81 or GOOD
check("verdict line", "block", GOOD + "\nVerdict: ready to merge\n", expect=("verdict", "line %d" % TAIL_LINE, "Verdict: ready to merge"))
check("bold verdict line", "block", GOOD + "\n**Verdict:** ready\n", expect=("verdict",))
check("verdict heading", "block", GOOD + "\n## Verdict\n\nFine.\n", expect=("verdict",))
check("a sentence that merely says verdict is fine", "allow", GOOD + "\nThe reviewer's verdict stays theirs.\n")
check("verdict added to the real 81 body", "block", base + "\nVerdict: ready\n", expect=("verdict",), forbid=("wrapped", "boundary"))
check("verification boundary", "block", GOOD + "\nThe verification boundary is the staging org.\n", expect=("boundary",))
check("verification boundary, mixed case, on the real body", "block", base + "\n## Verification Boundary\n", expect=("boundary",), forbid=("verdict",))
check("not verified by hand", "block", GOOD + "\nThe retry path is not verified by hand.\n", expect=("by-hand",))
check("not verified by hand, split across a line break", "allow", GOOD + "\nnot verified\nby hand\n")
check("counted heading, digits", "block", GOOD + "\n## 3 sentences on why\n", expect=("counted-heading", "3 sentences"))
check("counted heading, words", "block", GOOD + "\n### In two sentences\n", expect=("counted-heading",))
check("a heading naming a topic with a number in it is fine", "allow", GOOD + "\n## Plan limits for 3 plans\n")
check("hard wrap at 80", "block", GOOD + "\n" + wrap(LONG, 80) + "\n", expect=("wrapped",))
check("hard wrap at 72", "block", GOOD + "\n" + wrap(LONG, 72) + "\n", expect=("wrapped",))
check("hard wrap of exactly three lines", "block", GOOD + "\n" + wrap(LONG[:190], 80) + "\n", expect=("wrapped",))
check("hard-wrapped list item", "block", GOOD + "\n- " + wrap(LONG, 78).replace("\n", "\n  ") + "\n", expect=("wrapped",))
check("hard wrap added to the real body", "block", base + "\n" + wrap(LONG, 80) + "\n", expect=("wrapped",), forbid=("verdict",))
check("block message names every rule and the lines", "block",
      GOOD + "\nVerdict: ok\nThe verification boundary.\n## Two sentences\n",
      expect=("verdict", "boundary", "counted-heading", "line %d" % TAIL_LINE, "~/.claude/skills/pr-description/SKILL.md"))

# How the body arrives.
HEREDOC = "gh pr create --title t --body \"$(cat <<'EOF'\n" + GOOD + "\nVerdict: ok\nEOF\n)\""
check("heredoc body is read", "block", None, cmd=HEREDOC, expect=("verdict",))
check("--body inline", "block", None, cmd="gh pr create --title t --body 'Verdict: ok'", expect=("verdict",))
check("--body=inline", "block", None, cmd="gh pr create --title t --body='Verdict: ok'", expect=("verdict",))
check("-F body file", "block", None, cmd="gh pr edit 5 -F " + body_file("Verdict: ok\n"), expect=("verdict",))
check("-R repo flag before the verb", "block", None, cmd="gh -R o/r pr create --title t --body 'Verdict: ok'", expect=("verdict",))

# Only a heredoc fed to the gh command itself is its body.
NOTES = "cat > notes.md <<'EOF'\nVerdict: ready\nEOF\n"
check("a notes heredoc for another command is not the body", "allow", None,
      cmd=NOTES + "gh pr create --title t --body-file - <<'EOF2'\n" + GOOD + "EOF2\n")
check("the heredoc fed to gh is the body", "block", None,
      cmd=NOTES + "gh pr create --title t --body-file - <<'EOF2'\n" + GOOD + "\nVerdict: ok\nEOF2\n", expect=("verdict",))

# A relative body file is read where the command's own cd led.
TOPIC = os.path.join(tmp, "topic")
os.makedirs(TOPIC)
with open(os.path.join(TOPIC, "pr.md"), "w") as f:
    f.write(GOOD + "\nVerdict: ok\n")
check("cd to an absolute directory, then a relative body file", "block", None, cmd="cd %s && gh pr create --title t --body-file pr.md" % TOPIC, expect=("verdict",))
check("cd to a relative directory", "block", None, cmd="cd topic && gh pr create --title t --body-file pr.md", expect=("verdict",))
check("no cd, the file is not in the session directory", "allow", None, cmd="gh pr create --title t --body-file pr.md")
check("cd to a variable keeps the last known directory", "allow", None, cmd="cd $SOMEWHERE && gh pr create --title t --body-file pr.md")

# Held once per body, and the note reaches the agent.
sid = "once0001"
BAD = GOOD + "\nVerdict: once\n"
check("first send is held", "block", BAD, sid=sid)
r = check("same body again goes through with a note", "soft", BAD, sid=sid)
try:
    said = json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]
except (ValueError, KeyError):
    said = ""
ok("the note names the rule and says it was held once", "verdict" in said and "held once" in said, r.stdout)
check("a different bad body is held again", "block", GOOD + "\nVerdict: twice\n", sid=sid)
check("a different session holds the first body again", "block", BAD, sid="once0002")
check("a session sharing the first eight characters is a different session", "block", BAD, sid="samepref-A")
check("... and its twin is held too", "block", BAD, sid="samepref-B")

# The retry state is private and never follows a link.
LINK_SID = "link0001"
victim = os.path.join(tmp, "victim.conf")
with open(victim, "w") as f:
    f.write("KEEP=me\n")
os.symlink(victim, os.path.join(STATE, "prbody-%s.json" % hashlib.sha1(LINK_SID.encode()).hexdigest()))
r = check("a planted link at the state path lets the body through, never held on a lie", "soft", GOOD + "\nVerdict: link\n", sid=LINK_SID)
with open(victim) as f:
    ok("the file the link points at is left alone", f.read() == "KEEP=me\n")
fresh = os.path.join(tmp, "fresh-state")
r = run_raw(json.dumps({"tool_name": "Bash", "tool_input": {"command": "gh pr create --body 'Verdict: x'"}, "cwd": tmp, "session_id": "mode0001"}),
            {"GUARD_PR_BODY_STATE": fresh})
files = os.listdir(fresh) if os.path.isdir(fresh) else []
ok("state lives in a private directory, owner only", os.path.isdir(fresh) and stat.S_IMODE(os.stat(fresh).st_mode) == 0o700, oct(os.stat(fresh).st_mode) if os.path.isdir(fresh) else "no dir")
ok("state file is owner only", len(files) == 1 and stat.S_IMODE(os.stat(os.path.join(fresh, files[0])).st_mode) == 0o600, str(files))

# gcc-gh must run this guard for the forms of the command it can take.
row = next((r for r in json.load(open(CHECKS))["checks"] if r["id"] == "pr.body_shape"), {})
when = re.compile(row.get("when", "$^"))
for cmd in ("gh pr create --body x", "gh pr edit 5 -F f", "cd x && gh pr create --body x", "gh -R owner/repo pr create --body x",
            "gh --repo owner/repo pr edit 5 --body x", "gh --repo=owner/repo pr create --body x", "gh -R owner/repo -R o/r pr edit 1",
            "gh -Rowner/repo pr create -F f"):
    ok("gcc-gh row fires on: " + cmd, bool(when.search(cmd)), row.get("when", "no row"))
for cmd in ("gh pr view 5", "gh issue create --body x", "gh -R owner/repo pr view 5", "echo pr create"):
    ok("gcc-gh row stays quiet on: " + cmd, not when.search(cmd), row.get("when", "no row"))

# Odd input and things that are not a pull request body.
for name, stdin in (("empty stdin", ""), ("malformed json", "{not json"), ("empty object", "{}"), ("null command", '{"tool_name":"Bash","tool_input":{"command":null}}'),
                    ("non-Bash tool", json.dumps({"tool_name": "Edit", "tool_input": {"command": "gh pr create --body 'Verdict: ok'"}}))):
    r = run_raw(stdin)
    ok(name, r.returncode == 0 and not r.stdout.strip(), "exit %s %r" % (r.returncode, r.stdout[:100]))
check("quoted mention of the command is not the command", "allow", None, cmd="echo \"gh pr create --body 'Verdict: ok'\"")
check("commit message that mentions it", "allow", None, cmd="git commit -m \"guard gh pr create bodies with Verdict lines\"")
check("pr create with no body", "allow", None, cmd="gh pr create --title t --fill")
check("pr edit that leaves the body alone", "allow", None, cmd="gh pr edit 5 --add-label bug")
check("body file that does not exist", "allow", None, cmd="gh pr create --title t --body-file /nonexistent/body.md")
check("empty body", "allow", None, cmd="gh pr create --title t --body ''")
check("whitespace body file", "allow", "   \n\n")
check("body that is only a variable", "allow", None, cmd="gh pr create --title t --body \"$BODY\"")
check("another gh verb", "allow", None, cmd="gh issue create --body 'Verdict: ok'")
check("mute env", "allow", GOOD + "\nVerdict: ok\n", env={"GUARD_PR_BODY_OFF": "1"})

print("%d passed, %d failed, %d skipped" % (passed, failed, skipped))
sys.exit(1 if failed else 0)
