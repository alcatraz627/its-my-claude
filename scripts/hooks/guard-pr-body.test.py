#!/usr/bin/env python3
"""Checks guard-pr-body: a pull request body with a Verdict line, "verification
boundary", "not verified by hand", a counted heading, a hard-wrapped paragraph,
or UI files changed with no image is held once with its offending lines, and the
same body goes through the second time. Bodies in the accepted shape, odd
commands and non-pull-request commands pass. Two inputs are real merged bodies
read from GitHub (speedway 81 and 172); without gh they are skipped and said so."""
import json, os, subprocess, sys, tempfile, textwrap
os.environ["HOOK_TEST"] = "1"  # keeps real hooks fired here out of the live ledger

HOOK = os.environ.get("GPB_HOOK", os.path.join(os.path.dirname(os.path.abspath(__file__)), "guard-pr-body.py"))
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


def sh(*args, cwd=None):
    return subprocess.run(list(args), cwd=cwd, capture_output=True, text=True, check=True).stdout


def make_repo(name, files):
    d = os.path.join(tmp, name)
    os.makedirs(d)
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com"]
    sh("git", "init", "-q", "-b", "main", cwd=d)
    with open(os.path.join(d, "README.md"), "w") as f:
        f.write("x\n")
    sh("git", "add", "-A", cwd=d)
    sh(*git, "commit", "-q", "-m", "init", cwd=d)
    sh("git", "checkout", "-q", "-b", "feat", cwd=d)
    for rel in files:
        os.makedirs(os.path.dirname(os.path.join(d, rel)), exist_ok=True)
        with open(os.path.join(d, rel), "w") as f:
            f.write("y\n")
    sh("git", "add", "-A", cwd=d)
    sh(*git, "commit", "-q", "-m", "change", cwd=d)
    return d


UI_REPO = make_repo("ui", ["app/components/Card.tsx"])
DOC_REPO = make_repo("doc", ["docs/notes.md"])


def fake_gh(name, names):
    p = os.path.join(tmp, name)
    with open(p, "w") as f:
        f.write("#!/bin/sh\nprintf '%s\\n' " + " ".join(names) + "\n")
    os.chmod(p, 0o755)
    return p


GH_UI = fake_gh("gh-ui", ["app/components/Card.tsx", "README.md"])
GH_DOC = fake_gh("gh-doc", ["docs/notes.md"])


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


def check(name, want, text, sid=None, cwd=DOC_REPO, cmd=None, env=None, expect=(), forbid=()):
    """want: block | allow | soft. `expect` names must appear in the block message, `forbid` must not."""
    global passed, failed
    command = cmd if cmd is not None else "gh pr create --title t --body-file " + body_file(text)
    payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd, "session_id": sid or "s%05d" % next(sid_n)}
    r = run_raw(json.dumps(payload), env)
    got = "block" if r.returncode == 2 else ("soft" if "systemMessage" in r.stdout else "allow")
    bad = ""
    if got == want and got == "block":
        for e in expect:
            if e not in r.stderr:
                bad = "message lacks %r" % e
        for e in forbid:
            if e in r.stderr:
                bad = "message wrongly has %r" % e
    if got == want and not bad:
        passed += 1
    else:
        failed += 1
        print("FAIL %s: want %s got %s %s %s" % (name, want, got, bad, (r.stderr or r.stdout)[:200].replace("\n", " | ")))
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
IMG = "\n![Sign-in with the offline error](https://host/signin-offline-error.png)\n"


def wrap(text, width):
    return "\n".join(textwrap.wrap(text, width=width))


LONG = ("The form catches the network failure when the request is sent and sets a single error state that the page reads, "
        "so the message appears at once without a reload and the typed email is kept in place for the next attempt, "
        "which matters on a train where the connection drops every few minutes and comes back.")

R81 = real_body(81)
R172 = real_body(172)

# Accepted shapes pass.
check("hand-written accepted shape", "allow", GOOD)
check("a table of images and a fenced block of long wrapped text", "allow",
      GOOD + "\n| Scenario | Shot |\n|---|---|\n| " + "x" * 90 + " | y |\n\n```\n" + wrap(LONG, 80) + "\n```\n")
check("short lines in one paragraph are not a wrap", "allow", "One short line.\nAnother short line.\nA third short line.\nA fourth.\n")
check("one line filled to the margin is not a wrap", "allow", wrap(LONG, 80).split("\n")[0] + "\nshort tail.\n")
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

# Each prose rule holds, on crafted bodies and on the real ones with one tell added.
base = R81 or GOOD
check("verdict line", "block", GOOD + "\nVerdict: ready to merge\n", expect=("verdict", "line %d" % (len(GOOD.splitlines()) + 2), "Verdict: ready to merge"))
check("bold verdict line", "block", GOOD + "\n**Verdict:** ready\n", expect=("verdict",))
check("verdict heading", "block", GOOD + "\n## Verdict\n\nFine.\n", expect=("verdict",))
check("a sentence that merely says verdict is fine", "allow", GOOD + "\nThe reviewer's verdict stays theirs.\n")
check("verdict added to the real 81 body", "block", base + "\nVerdict: ready\n", expect=("verdict",), forbid=("wrapped", "boundary"))
check("verification boundary", "block", GOOD + "\nThe verification boundary is the staging org.\n", expect=("boundary", "Verification boundary".lower()))
check("verification boundary, mixed case, on the real body", "block", base + "\n## Verification Boundary\n", expect=("boundary",), forbid=("verdict",))
check("not verified by hand", "block", GOOD + "\nThe retry path is not verified by hand.\n", expect=("by-hand",))
check("not verified by hand, wrapped across a line break in the phrase", "allow", GOOD + "\nnot verified\nby hand\n")
check("counted heading, digits", "block", GOOD + "\n## 3 sentences on why\n", expect=("counted-heading", "3 sentences"))
check("counted heading, words", "block", GOOD + "\n### In two sentences\n", expect=("counted-heading",))
check("a heading naming a topic with a number in it is fine", "allow", GOOD + "\n## Plan limits for 3 plans\n")
check("hard wrap at 80", "block", GOOD + "\n" + wrap(LONG, 80) + "\n", expect=("wrapped",))
check("hard wrap at 72", "block", GOOD + "\n" + wrap(LONG, 72) + "\n", expect=("wrapped",))
check("hard wrap of exactly three lines", "block", GOOD + "\n" + wrap(LONG[:190], 80) + "\n", expect=("wrapped",))
check("hard-wrapped list item", "block", GOOD + "\n- " + wrap(LONG, 78).replace("\n", "\n  ") + "\n", expect=("wrapped",))
check("hard wrap added to the real body", "block", base + "\n" + wrap(LONG, 80) + "\n", expect=("wrapped",), forbid=("verdict",))
r = check("block message names every rule and the lines", "block",
          GOOD + "\nVerdict: ok\nThe verification boundary.\n## Two sentences\n",
          expect=("verdict", "boundary", "counted-heading", "line %d" % (len(GOOD.splitlines()) + 2), "~/.claude/skills/pr-description/SKILL.md"))

# The image rule.
check("UI change, no image", "block", GOOD, cwd=UI_REPO, expect=("no-image",))
check("UI change, markdown image", "allow", GOOD + IMG, cwd=UI_REPO)
check("UI change, html image in a table", "allow", GOOD + '\n<table><tr><td><img width="900" src="https://x/y.png"></table>\n', cwd=UI_REPO)
check("UI change, waiver line", "allow", GOOD + "\nScreenshots: none, a refactor with nothing visible\n", cwd=UI_REPO)
check("UI change, waiver without a reason", "block", GOOD + "\nScreenshots: none\n", cwd=UI_REPO, expect=("no-image",))
check("docs-only change needs no image", "allow", GOOD, cwd=DOC_REPO)
if R172:
    check("real body 172 on a UI branch has no image", "block", R172, cwd=UI_REPO, expect=("no-image",))
check("--base names the base branch", "block", GOOD, cwd=UI_REPO,
      cmd="gh pr create --base main --title t --body-file " + body_file(GOOD), expect=("no-image",))
check("edit of a numbered PR asks gh for its files: UI", "block", GOOD, cwd=DOC_REPO, env={"GUARD_PR_BODY_GH": GH_UI},
      cmd="gh pr edit 12 --body-file " + body_file(GOOD), expect=("no-image",))
check("edit of a numbered PR asks gh for its files: docs", "allow", GOOD, cwd=UI_REPO, env={"GUARD_PR_BODY_GH": GH_DOC},
      cmd="gh pr edit 12 --body-file " + body_file(GOOD))
check("edit by URL", "block", GOOD, cwd=DOC_REPO, env={"GUARD_PR_BODY_GH": GH_UI},
      cmd="gh pr edit https://github.com/o/r/pull/12 --body-file " + body_file(GOOD), expect=("no-image",))

# How the body arrives.
HEREDOC = "gh pr create --title t --body \"$(cat <<'EOF'\n" + GOOD + "\nVerdict: ok\nEOF\n)\""
check("heredoc body is read", "block", None, cmd=HEREDOC, expect=("verdict",))
check("--body inline", "block", None, cmd="gh pr create --title t --body 'Verdict: ok'", expect=("verdict",))
check("--body=inline", "block", None, cmd="gh pr create --title t --body='Verdict: ok'", expect=("verdict",))
check("-F body file", "block", None, cmd="gh pr edit 5 -F " + body_file("Verdict: ok\n"), env={"GUARD_PR_BODY_GH": GH_DOC}, expect=("verdict",))
check("-R repo flag before the verb", "block", None, cmd="gh -R o/r pr create --title t --body 'Verdict: ok'", expect=("verdict",))

# Held once per body.
sid = "once0001"
BAD = GOOD + "\nVerdict: once\n"
check("first send is held", "block", BAD, sid=sid)
check("same body again goes through with a note", "soft", BAD, sid=sid)
check("a different bad body is held again", "block", GOOD + "\nVerdict: twice\n", sid=sid)
check("a different session holds the first body again", "block", BAD, sid="once0002")

# Odd input and things that are not a pull request body.
for name, stdin in (("empty stdin", ""), ("malformed json", "{not json"), ("empty object", "{}"), ("null command", '{"tool_name":"Bash","tool_input":{"command":null}}')):
    r = run_raw(stdin)
    if r.returncode == 0 and not r.stdout.strip():
        passed += 1
    else:
        failed += 1
        print("FAIL %s: exit %s %r" % (name, r.returncode, r.stdout[:100]))
r = run_raw(json.dumps({"tool_name": "Edit", "tool_input": {"command": "gh pr create --body 'Verdict: ok'"}}))
if r.returncode == 0 and not r.stdout.strip():
    passed += 1
else:
    failed += 1
    print("FAIL non-Bash tool is ignored: exit %s" % r.returncode)
check("quoted mention of the command is not the command", "allow", None, cmd="echo \"gh pr create --body 'Verdict: ok'\"")
check("commit message that mentions it", "allow", None, cmd="git commit -m \"guard gh pr create bodies with Verdict lines\"")
check("pr create with no body", "allow", None, cmd="gh pr create --title t --fill")
check("pr edit that leaves the body alone", "allow", None, cmd="gh pr edit 5 --add-label bug")
check("body file that does not exist", "allow", None, cmd="gh pr create --title t --body-file /nonexistent/body.md")
check("empty body", "allow", None, cmd="gh pr create --title t --body ''")
check("whitespace body file", "allow", "   \n\n")
check("body that is only a variable", "allow", None, cmd="gh pr create --title t --body \"$BODY\"")
check("another gh verb", "allow", None, cmd="gh issue create --body 'Verdict: ok'")
check("outside a git repo, UI rule cannot tell", "allow", GOOD, cwd=tmp)
check("mute env", "allow", GOOD + "\nVerdict: ok\n", env={"GUARD_PR_BODY_OFF": "1"})

print("%d passed, %d failed, %d skipped" % (passed, failed, skipped))
sys.exit(1 if failed else 0)
