#!/usr/bin/env python3
"""Checks ui-states-stop: a UI report that names states with no frame read for them is held
once; a looked-at state, an honest "not looked at", a non-UI turn and a repeat all pass.

Transcript shapes come from real sessions: playwright browser_take_screenshot with a
filename (which can fail with "### Error ... File access denied"), chrome-devtools
resize_page {pageId, width, height}, Read of a .png returning an image block, Read of a
missing file returning "File does not exist".

The second half mutation-tests the hook: each mutation breaks one check in a copy of the
source, and the suite must go red on that copy.

Run: python3 ~/.claude/scripts/hooks/ui-states-stop.test.py
"""
import glob
import json
import os
import subprocess
import sys
import tempfile

os.environ["HOOK_TEST"] = "1"  # keeps real hooks fired here out of the live ledger
HERE = os.path.dirname(os.path.abspath(__file__))
REAL_HOOK = os.environ.get("UI_STATES_HOOK", os.path.join(HERE, "ui-states-stop.py"))
PW = "mcp__plugin_playwright_playwright__"
CD = "mcp__plugin_chrome-devtools-mcp_chrome-devtools__"
SCRATCH = "/private/tmp/claude-501/-Users-x/scratch"

_n = [0]


def user(text):
    return {"type": "user", "uuid": "u-" + text[:6], "message": {"content": text}}


def call(name, args):
    _n[0] += 1
    cid = f"toolu_{_n[0]:04d}"
    return cid, {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": cid, "name": name, "input": args}]}}


def result(cid, image=False, text="ok", is_error=False):
    if image:
        content = [{"type": "image", "source": {}}]
    else:
        content = text
    b = {"type": "tool_result", "tool_use_id": cid, "content": content}
    if is_error:
        b["is_error"] = True
    return {"type": "user", "message": {"content": [b]}}


def step(name, args, **res):
    """A tool call and its result, as two transcript records."""
    cid, use = call(name, args)
    return [use, result(cid, **res)]


def edit(path):
    return step("Edit", {"file_path": path, "old_string": "a", "new_string": "b"})


def shot(filename="shot.png"):
    return step(PW + "browser_take_screenshot", {"scale": "device", "filename": f"{SCRATCH}/{filename}"}, image=True)


def shot_failed():
    return step(PW + "browser_take_screenshot", {"scale": "device", "filename": f"{SCRATCH}/x.png"},
                text="### Error\nError: File access denied: /private/tmp/x.png is outside allowed roots", is_error=True)


def read_png(name):
    return step("Read", {"file_path": f"{SCRATCH}/{name}"}, image=True)


def read_missing(name):
    return step("Read", {"file_path": f"{SCRATCH}/{name}"}, text="File does not exist. Note: your current working directory is /x", is_error=True)


def emulate(scheme):
    return step(PW + "browser_emulate_media", {"colorScheme": scheme}, text="### Ran Playwright code")


def resize(width):
    return step(CD + "resize_page", {"pageId": 7, "width": width, "height": 900}, text="## Pages\n7: demo")


def click(target):
    return step(PW + "browser_click", {"target": target}, text="### Ran Playwright code")


def say(text):
    return [{"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}]


def flat(*parts):
    out = []
    for p in parts:
        out.extend(p if isinstance(p, list) else [p])
    return out


ASK = user("polish the list page")


class Suite:
    def __init__(self, hook):
        self.hook = hook
        self.tmp = tempfile.mkdtemp(prefix="uis-")
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(os.path.join(self.home, ".claude"))
        self.ledger = os.path.join(self.tmp, "warn.jsonl")
        self.failures = []
        self.count = 0
        for f in set(glob.glob("/tmp/claude-uistates-*uis*")):
            try:
                os.remove(f)
            except OSError:
                pass

    def run(self, name, want, recs, active=False, lam=None, sid=None, contains=(), absent=()):
        """want: block | pass. `contains` must all appear in a block reason; `absent` none."""
        self.count += 1
        sid = sid or f"uis{self.count:05d}-0000-0000"
        tp = os.path.join(self.tmp, f"t{self.count}.jsonl")
        with open(tp, "w") as f:
            f.write("\n".join(json.dumps(r) for r in recs) + "\n")
        payload = {"transcript_path": tp, "session_id": sid, "stop_hook_active": active}
        if lam is not None:
            payload["last_assistant_message"] = lam
        env = {**os.environ, "HOME": self.home, "WARN_LOG_STORE": self.ledger, "HOOKS_LIB_DIR": HERE}
        out = subprocess.run([sys.executable, self.hook], input=json.dumps(payload), capture_output=True, text=True, env=env).stdout
        got = "block" if '"block"' in out else "pass"
        problems = []
        if got != want:
            problems.append(f"want {want} got {got}")
        if got == "block":
            reason = json.loads(out).get("reason", "")
            problems += [f"reason lacks {c!r}" for c in contains if c not in reason]
            problems += [f"reason has {a!r}" for a in absent if a in reason]
        if problems:
            self.failures.append(f"{name}: {'; '.join(problems)} {out[:160]}")
        return out

    def ledger_rows(self):
        if not os.path.exists(self.ledger):
            return []
        return [json.loads(l) for l in open(self.ledger) if l.strip()]


def suite(hook):
    s = Suite(hook)
    css = "/x/list.css"

    # ---- held: the reply names states nobody looked at ----
    s.run("default frame only, dark and light claimed", "block",
          flat(ASK, edit(css), shot("list.png"), say("Dark and light themes are both verified, it looks right.")),
          contains=("dark theme", "light theme"))
    s.run("375px claimed, frames only at 1300", "block",
          flat(ASK, step(PW + "browser_resize", {"width": 1300, "height": 900}), shot(), say("Holds at 375px, verified.")),
          contains=("375px",))
    s.run("inline-code width claimed, frames only at 1300", "block",
          flat(ASK, resize(1300), shot(), say("`375px` verified, nothing overflows.")),
          contains=("375px",))
    s.run("opened menu claimed, no click before the frame", "block",
          flat(ASK, shot(), say("The opened menu looks fine.")), contains=("opened or expanded",))
    s.run("error state claimed, the screenshot failed", "block",
          flat(ASK, edit(css), shot_failed(), say("Error state verified.")), contains=("error state",))
    s.run("dark claimed, the image Read failed", "block",
          flat(ASK, edit(css), read_missing("dark.png"), say("Dark theme verified.")), contains=("dark theme",))
    s.run("edit, no frame at all, dark and light claimed", "block",
          flat(ASK, edit("/x/nav.tsx"), say("Dark and light verified.")), contains=("dark theme",))
    s.run("table rows claiming states", "block",
          flat(ASK, shot(), say("| state | result |\n|---|---|\n| dark | verified |\n| light | verified |")),
          contains=("dark theme", "light theme"))
    s.run("desktop claimed, only a 375px frame", "block",
          flat(ASK, resize(375), shot(), say("Desktop view looks fine.")), contains=("desktop",))
    s.run("only the unlooked state is listed", "block",
          flat(ASK, emulate("dark"), shot(), say("Dark and light both verified.")),
          contains=("light theme",), absent=("dark theme",))

    # ---- passes: evidence in the log, or an honest scope ----
    s.run("emulate dark and light, a frame each", "pass",
          flat(ASK, edit(css), emulate("dark"), shot(), emulate("light"), shot(), say("Dark and light verified.")))
    s.run("frames named dark-375 and light-375", "pass",
          flat(ASK, read_png("dark-375.png"), read_png("light-375.png"), say("Dark and light themes verified at 375px.")))
    s.run("resize to 375 then frames", "pass",
          flat(ASK, resize(375), shot("a.png"), shot("b.png"), say("375px looks right, verified.")))
    s.run("click then frame backs the opened state", "pass",
          flat(ASK, click("role=button[name=\"Menu\"]"), shot(), say("The opened menu verified.")))
    s.run("lm see counts as a frame", "pass",
          flat(ASK, step("Bash", {"command": f"lm see {SCRATCH}/dark.png \"is it dark?\""}, text="the page is dark"),
               say("Dark theme verified.")))
    s.run("desktop claimed with no resize at all", "pass",
          flat(ASK, shot(), say("Desktop view looks fine.")))
    s.run("honest scope: dark checked, light not looked at", "pass",
          flat(ASK, emulate("dark"), shot(), say("Dark theme verified; light theme not looked at.")))
    s.run("honest scope: UNCONFIRMED beside a state", "pass",
          flat(ASK, emulate("dark"), shot(), say("Dark verified. Light is UNCONFIRMED.")))
    s.run("turn touched no UI", "pass",
          flat(ASK, step("Bash", {"command": "pytest -q"}, text="3 passed"), say("The empty state works, verified.")))
    s.run("no state named", "pass",
          flat(ASK, edit(css), shot(), say("Verified, it looks right.")))
    s.run("a px value that is a height, not a width", "pass",
          flat(ASK, edit(css), shot(), say("The hero card is 500px tall and looks right.")))
    s.run("a feature list with a distant claim word", "pass",
          flat(ASK, edit(css), shot(), say("The reader has dark and light palettes, a sidebar, a search box, a find modal, a "
                                          "status strip and keyboard shortcuts, and the build works.")))
    s.run("dark as a colour word, not a theme", "pass",
          flat(ASK, edit(css), shot(), say("The border fix is verified on-screen: heavy dark rings gone, ghost buttons transparent-bordered.")))
    s.run("a design measure, not a viewport width", "pass",
          flat(ASK, edit(css), shot(), say("The tty direction re-renders the session as a 900px mono document, verified at 2400px scroll depth.")))
    s.run("a media-query bug report is not a width claim", "pass",
          flat(ASK, edit(css), shot(), say("Found and fixed a bug: at 1200px viewports the old media rule hid the rail, now verified.")) ,
          lam="Fixed: the max-width: 1200px media rule hid the rail, and it looks right now.")
    s.run("stop hook already active", "pass",
          flat(ASK, edit(css), shot(), say("Dark and light verified.")), active=True)
    s.run("reply comes from last_assistant_message", "pass",
          flat(ASK, edit(css), shot(), say("Dark and light verified.")), lam="Changed the padding on the list.")

    # ---- the mute file ----
    mute = os.path.join(s.home, ".claude", ".no-ui-states-gate")
    open(mute, "w").close()
    s.run("mute file silences it", "pass", flat(ASK, edit(css), shot(), say("Dark and light verified.")))
    os.remove(mute)

    # ---- once per turn, again on a new turn ----
    sid = "uis99001-0000-0000"
    first = flat(ASK, edit(css), shot(), say("Dark and light verified."))
    s.run("first reply in the turn is held", "block", first, sid=sid)
    s.run("a reworded reply in the same turn passes", "pass", first, sid=sid, lam="Dark and light themes verified, fine.")
    s.run("a new turn is held again", "block",
          flat(user("now the detail page"), edit(css), shot(), say("Dark and light verified.")), sid=sid)

    # ---- ledger: the row carries the hook's own session id, and heed is settled ----
    sid = "uis99002-aaaa-bbbb"
    s.run("block for the ledger", "block", first, sid=sid)
    rows = [r for r in s.ledger_rows() if r.get("sid") == sid and r.get("hook_id") == "ui-states"]
    if not any(r.get("action") == "block" and "dark" in r.get("detail", "") for r in rows):
        s.failures.append(f"ledger: no block row with the full session id and the missing states: {rows}")
    good = flat(ASK, edit(css), emulate("dark"), shot(), emulate("light"), shot(), say("Dark and light verified."))
    s.run("heeded reply passes", "pass", good, sid=sid, active=True)
    if not any(r.get("kind") == "heed" and r.get("heeded") == "true" and r.get("sid") == sid for r in s.ledger_rows()):
        s.failures.append("ledger: no heeded:true row after a reply that now has the frames")
    sid = "uis99003-aaaa-bbbb"
    s.run("block for the unheeded case", "block", first, sid=sid)
    s.run("unheeded reply still passes (held once)", "pass", first, sid=sid, active=True)
    if not any(r.get("kind") == "heed" and r.get("heeded") == "false" and r.get("sid") == sid for r in s.ledger_rows()):
        s.failures.append("ledger: no heeded:false row after a reply that still lacks the frames")
    return s


MUTATIONS = [
    ("a dark claim is always covered",
     'return any(DARK_EV.search(f["text"]) for f in frames)', "return True"),
    ("a failed call counts as a frame",
     'if res is not None and res["error"]:\n        return False', "pass"),
    ("an honest clause is still claimed",
     "if not HONEST.search(clause):\n            note(clause)\n            continue", "note(clause)\n        continue"),
    ("the once-per-turn marker is ignored",
     "if open(held).read().strip() == turn_key:\n            return 0", "if False:\n            return 0"),
    ("stop_hook_active is ignored",
     'if inp.get("stop_hook_active") or not missing:', "if not missing:"),
    ("a non-UI turn is checked",
     "if not (ui_edit or driven or frames):\n        return 0", "if False:\n        return 0"),
    ("widths in the setup calls are not read",
     'frames.append({"text": full, "widths": widths_of(full)})', 'frames.append({"text": full, "widths": widths_of(text)})'),
    ("the settle row is never written",
     'log_row("--heed-of", f"ui-states:{sid8}", "--heeded", "true" if heeded else "false")', "pass"),
    ("the ledger row loses the session id",
     'env = {**os.environ, "CLAUDE_SESSION_ID": sid} if sid else os.environ', "env = os.environ"),
    ("a px value in a design measure is a width",
     "if CSS_TALK.search(clause):\n            return", "if False:\n            return"),
    ("a claim word anywhere in the clause counts",
     "return CLAIM.search(clause[max(0, m.start() - NEAR): m.end() + NEAR]) is not None", "return CLAIM.search(clause) is not None"),
]


def main():
    real = suite(REAL_HOOK)
    print(f"real hook: {real.count} cases, {len(real.failures)} failed")
    for f in real.failures:
        print("FAIL", f)
    bad = len(real.failures)
    src = open(REAL_HOOK).read()
    for label, old, new in MUTATIONS:
        if old not in src:
            print(f"MUTATION NOT APPLIED: {label}")
            bad += 1
            continue
        tmp = tempfile.mkdtemp(prefix="uis-mut-")
        path = os.path.join(tmp, "ui-states-stop.py")
        with open(path, "w") as f:
            f.write(src.replace(old, new, 1))
        m = suite(path)
        status = "caught" if m.failures else "SURVIVED"
        print(f"mutation {status}: {label} ({len(m.failures)} cases red)")
        if not m.failures:
            bad += 1
    print("pass" if bad == 0 else f"{bad} problems")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
