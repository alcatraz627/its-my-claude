#!/usr/bin/env python3
"""Checks ui-verified-stop: a UI claim with no image after the last UI edit is
refused; a looked-at change, a non-UI change and an honest "not looked at" pass."""
import json, os, subprocess, sys, tempfile
os.environ["HOOK_TEST"] = "1"  # keeps real hooks fired here out of the live ledger

HOOK = os.environ.get("UI_VERIFIED_HOOK", os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui-verified-stop.py"))
tmp = tempfile.mkdtemp(prefix="uiv-")
passed = failed = 0


def user(text):
    return {"type": "user", "message": {"content": text}}


def edit(path):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Edit", "input": {"file_path": path}}]}}


def image():
    return {"type": "user", "message": {"content": [{"type": "tool_result", "content": [{"type": "image", "source": {}}]}]}}


def say(text):
    return {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}


# The frame-description tests below are about that check, so their replies carry a named
# comparison after the verdict (it does not change what comes before the verdict).
SIB = " Compared with the settings page, the header height and padding are the same."


def look(text):
    return say(text + SIB)


LEDGER = os.path.join(tmp, "events.jsonl")


def write_ledger(rows):
    with open(LEDGER, "w") as f:
        f.write("".join(json.dumps(r) + "\n" for r in rows))


def ui_atone(days_ago, slug="shipping-css-ui-changes-without-visual-verification"):
    import datetime
    ts = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"id": f"mist-{days_ago}-{slug[:6]}", "ts": ts, "slug": slug}


write_ledger([])
HEED = os.path.join(tmp, "warn.jsonl")


RAIL_LOG = os.path.join(tmp, "soft-rails.jsonl")
STUBS = {}
for _name, _rc in (("open", 1), ("snoozed", 0)):   # hook-snooze.sh check: exit 0 means the owner snoozed the rail
    STUBS[_name] = os.path.join(tmp, f"snooze-{_name}.sh")
    with open(STUBS[_name], "w") as _f:
        _f.write(f"#!/bin/bash\nexit {_rc}\n")


def run(name, want, recs, sid, active=False, lam=None, keep=False, snooze="open"):
    """want: block | warn | pass. warn = a systemMessage, no block."""
    global passed, failed
    tp = os.path.join(tmp, name.replace(" ", "_") + ".jsonl")
    with open(tp, "w") as f:
        f.write("\n".join(json.dumps(r) for r in recs) + "\n")
    payload = {"transcript_path": tp, "session_id": sid, "stop_hook_active": active}
    if lam is not None:
        payload["last_assistant_message"] = lam
    proc = subprocess.run([sys.executable, HOOK], input=json.dumps(payload), capture_output=True, text=True,
        env={**os.environ, "WARN_LOG_STORE": HEED, "ATONE_EVENTS_FILE": LEDGER, "SOFT_RAIL_LOG": RAIL_LOG,
             "UI_VERIFIED_SNOOZE": STUBS[snooze]})
    out = proc.stdout
    if "Traceback" in proc.stderr:     # a crash prints nothing on stdout and would read as a pass
        failed += 1
        print(f"FAIL {name}: the hook crashed: {proc.stderr[-200:]}")
    got = "block" if '"block"' in out else ("warn" if "ui-verified" in out and "systemMessage" in out else "pass")
    if got == want:
        passed += 1
    else:
        failed += 1
        print(f"FAIL {name}: want {want} got {got} {out[:120]}")
    return out


def heed_count(verdict):
    if not os.path.exists(HEED):
        return 0
    return sum(1 for l in open(HEED) if '"kind":"heed"' in l.replace(" ", "") and f'"heeded":"{verdict}"' in l.replace(" ", ""))


def clear_state():
    import glob
    for f in glob.glob("/tmp/claude-uiverified-*uiv*") + glob.glob("/tmp/claude-uiverified-note-uiv*"):
        try:
            os.remove(f)
        except OSError:
            pass


clear_state()   # a previous run's once-per-reply markers must not leak in
ask = user("fix the navbar")
run("ui edit, claim, no image", "block", [ask, edit("/x/nav.css"), say("The navbar is verified at 800 and 1400.")], "uiv00001")
run("ui edit, two images read, claim with no frame: warns, never blocks", "warn", [ask, edit("/x/nav.css"), image(), image(), look("Verified, it looks right.")], "uiv00002")
run("image before the edit only", "block", [ask, image(), edit("/x/nav.tsx"), say("Fixed and verified.")], "uiv00003")
run("non-ui edit", "pass", [ask, edit("/x/server.py"), say("Fixed, the tests pass.")], "uiv00004")
run("honest not looked at", "pass", [ask, edit("/x/nav.css"), say("Fixed in code; not looked at in a browser.")], "uiv00005")
run("no claim", "pass", [ask, edit("/x/nav.css"), say("Changed the padding on the navbar.")], "uiv00006")
run("stop hook already active", "pass", [ask, edit("/x/nav.css"), say("Verified.")], "uiv00007", active=True)
same = [ask, edit("/x/nav.css"), say("Verified the hub page.")]
run("first time", "block", same, "uiv00008")
run("same reply again", "pass", same, "uiv00008")
run("edit in an earlier turn", "pass", [ask, edit("/x/nav.css"), image(), user("and the colours?"), say("They work.")], "uiv00009")
run("honest not verified", "pass", [ask, edit("/x/nav.css"), say("Changed the padding, but it is not verified yet.")], "uiv00010")
run("fixed width is not a claim", "pass", [ask, edit("/x/nav.css"), say("Set a fixed width of 320px on the nav.")], "uiv00011")
run("working tree is not a claim", "pass", [ask, edit("/x/nav.css"), say("The working tree is dirty.")], "uiv00012")
run("script .js is not UI", "pass", [ask, edit("/x/scripts/build.js"), say("It works now; the parser is fixed.")], "uiv00013")
run("ui .js under src is UI", "block", [ask, edit("/x/src/nav.js"), say("It works now.")], "uiv00014")
run("claim in inline code", "pass", [ask, edit("/x/nav.css"), say("Added a `.works` class.")], "uiv00015")
sh = {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash",
       "input": {"command": "sed -i '' 's/a/b/' /x/nav.css"}}]}}
run("ui edit through sed", "block", [ask, sh, say("Verified the nav.")], "uiv00017")
skill = {"type": "user", "message": {"content": "Base directory for this skill: /x"}}
run("skill text after the edit", "block", [ask, edit("/x/nav.css"), skill, say("Verified.")], "uiv00016")

# ---- the frame-description check (D5) ----
FRAME = "The screenshot shows the navbar at 800px: the logo sits left, three links centre, and the avatar right. "
imgs = [image(), image()]
a2 = user("fix the navbar")
run("looked, claim, no frame description: warns", "warn", [a2, edit("/x/nav.css"), *imgs, look("Verified, it looks right.")], "uiv00020")
note = "/tmp/claude-uiverified-note-uiv00020"
if os.path.exists(note) and "frame" in open(note).read():
    passed += 1
else:
    failed += 1
    print("FAIL the warning is queued for the agent in the note file")
run("same reply again stays silent", "pass", [a2, edit("/x/nav.css"), *imgs, look("Verified, it looks right.")], "uiv00020")
run("frame described first, then verdict", "pass", [a2, edit("/x/nav.css"), *imgs, look(FRAME + "Verified, it looks right.")], "uiv00021")
run("verdict first, frame after", "warn", [a2, edit("/x/nav.css"), *imgs, look("Verified. " + FRAME)], "uiv00022")
run("a seeing word but under 80 characters before the verdict", "warn", [a2, edit("/x/nav.css"), *imgs, look("The screenshot shows it. Verified.")], "uiv00023")
run("long text with no seeing word before the verdict", "warn", [a2, edit("/x/nav.css"), *imgs, look("I changed the padding on the navbar and reran the build twice with no complaints from the compiler. It looks right.")], "uiv00024")
run("honest wording still passes", "pass", [a2, edit("/x/nav.css"), *imgs, look("Changed the padding; not looked at in a browser.")], "uiv00025")
run("no claim still passes", "pass", [a2, edit("/x/nav.css"), *imgs, look("Changed the padding on the navbar.")], "uiv00026")
run("no UI edit still passes", "pass", [a2, edit("/x/server.py"), *imgs, look("Verified, it works.")], "uiv00027")

# Escalation by atone count.
write_ledger([ui_atone(1), ui_atone(3)])
run("two UI atones in 14 days: still a warning", "warn", [a2, edit("/x/nav.css"), *imgs, look("Verified, it looks right.")], "uiv00028")
write_ledger([ui_atone(1), ui_atone(3), ui_atone(9, "ui-verified-by-dom-read-not-render")])
out = run("three UI atones in 14 days: block", "block", [a2, edit("/x/nav.css"), *imgs, look("Verified, it looks right.")], "uiv00029")
if "3 UI-verification events" in out:
    passed += 1
else:
    failed += 1
    print("FAIL the escalated block names the atone count")
run("the escalated block is once per reply", "pass", [a2, edit("/x/nav.css"), *imgs, look("Verified, it looks right.")], "uiv00029")
write_ledger([ui_atone(1), ui_atone(3), ui_atone(20)])
run("an atone older than 14 days does not count", "warn", [a2, edit("/x/nav.css"), *imgs, look("Verified, it looks right.")], "uiv00030")
write_ledger([ui_atone(1, "dense-briefing-instead-of-a-direct-answer"), ui_atone(2, "dense-briefing-instead-of-a-direct-answer"),
              ui_atone(3, "dense-briefing-instead-of-a-direct-answer")])
run("three atones of an unrelated slug do not count", "warn", [a2, edit("/x/nav.css"), *imgs, look("Verified, it looks right.")], "uiv00031")
write_ledger([])

# The Stop input's reply beats a transcript that lags one message behind.
run("input reply is judged, not the stale transcript tail", "warn",
    [a2, edit("/x/nav.css"), *imgs, look("Changed the padding on the navbar.")], "uiv00032", lam="Verified, it looks right." + SIB)
run("input reply claims nothing, transcript tail did", "pass",
    [a2, edit("/x/nav.css"), *imgs, look("Verified, it looks right.")], "uiv00033", lam="Changed the padding on the navbar.")
run("input reply with no image read is still blocked", "block",
    [a2, edit("/x/nav.css"), say("Changed the padding.")], "uiv00034", lam="The navbar is verified at 800.")

# Heed: a warning, then a reply with the frame (true); a warning, then the same shortfall (false).
try:
    os.remove(HEED)
except OSError:
    pass
run("heed setup: warn", "warn", [a2, edit("/x/nav.css"), *imgs, look("Verified, it looks right.")], "uiv00035")
run("heed: next claim carries the frame", "pass", [a2, edit("/x/nav.css"), *imgs, look(FRAME + "Verified, it looks right.")], "uiv00035")
if heed_count("true") == 1 and heed_count("false") == 0:
    passed += 1
else:
    failed += 1
    print(f"FAIL heed true after a described frame (true={heed_count('true')} false={heed_count('false')})")
try:
    os.remove(HEED)
except OSError:
    pass
run("heed setup 2: warn", "warn", [a2, edit("/x/nav.css"), *imgs, look("Verified, it looks right.")], "uiv00036")
run("heed: the shortfall again", "warn", [a2, edit("/x/nav.css"), *imgs, look("Now it is verified, looks good.")], "uiv00036")
if heed_count("false") == 1 and heed_count("true") == 0:
    passed += 1
else:
    failed += 1
    print(f"FAIL heed false when the shortfall repeats (true={heed_count('true')} false={heed_count('false')})")

# ---- turns that edited no UI file: judged only when they touched a UI ----
def tool(name, **inp):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": name, "input": inp}]}}


rv = user("review the landing page across widths 360 to 1600")
LA = "/Users/alcatraz627/Code/Versable/landing-app"
# A review that reads CSS and then gives a visual verdict touched a UI, so it is still
# judged (atone mist-20261020-120344-a4: "holds up at 360px" from CSS alone).
css_only = [rv, tool("Bash", command=f"rg -n '@media|@container|grid-template' {LA}/src/styles/base.css"),
            tool("Read", file_path=f"{LA}/src/styles/base.css"),
            tool("Read", file_path=f"{LA}/src/components/module-extraction.tsx")]
verdict = "The layout holds up at 360, 390 and 400px: the extraction module looks right and nothing overflows."
run("review that read UI files: visual verdict from CSS alone blocks", "block", css_only + [say(verdict)], "uiv00040")
run("review that read UI files: the input reply is judged", "block", css_only + [say("Read base.css.")], "uiv00052", lam=verdict)
run("review that drove a page: visual verdict with no look blocks", "block",
    [rv, tool("mcp__plugin_playwright_playwright__browser_navigate", url="http://localhost:5173"), say(verdict)], "uiv00061")
run("review that read UI files and took a screenshot passes", "pass",
    css_only + [tool("mcp__plugin_playwright_playwright__browser_take_screenshot"), say(verdict)], "uiv00062")
run("review that only grepped a stylesheet is silent", "pass", css_only[:2] + [say(verdict)], "uiv00063")
# Real misfires, each from a turn that edited a scraper or a data file.
scrape = [user("fix the sku parsing"), tool("Edit", file_path="/x/scrape/parse_sku.py")]
run("scraper turn: 'is fixed' about code is silent", "pass", scrape + [say("The SKU parser is fixed and the layout of the output file is correct on all 40 rows.")], "uiv00054")
run("scraper turn: 'verified' about a markdown file is silent", "pass",
    [user("update the notes"), tool("Edit", file_path="/x/notes/README.md"), say("Verified: the css and ui sections of the notes read well.")], "uiv00055")
run("no edit at all: plain 'verified' is silent", "pass", [rv, say("Verified the migration ran and the tests pass.")], "uiv00049")
# The same verdict words in a turn that DID edit a UI file are still judged.
run("ui edit then the same verdict: still blocks", "block", css_only[:1] + [edit(f"{LA}/src/styles/base.css"), say(verdict)], "uiv00056")
run("ui edit via sed then the same verdict: still blocks", "block",
    css_only[:1] + [tool("Bash", command=f"sed -i '' 's/1px/2px/' {LA}/src/styles/base.css"), say("It is verified at 360px.")], "uiv00057")
run("ui edit, honest about not looking: passes", "pass",
    css_only[:1] + [edit(f"{LA}/src/styles/base.css"), say("The CSS suggests it holds up at 360px, but I have not looked at a render, so this is not verified.")], "uiv00050")

# A redirect into a compressed fixture is no UI edit (real: f34d2405, gzip of a scraped page to .html.gz).
gz = tool("Bash", command="gzip -9 -c /tmp/pages/a.html > /x/tests/fixtures/dealer_pages/a-list.html.gz")
run("gzip redirect to .html.gz is not a UI edit", "pass", [user("add the fixture"), gz, say("Done and verified: the parser tests pass.")], "uiv00058")
run("redirect into a real .html file is a UI edit", "block",
    [user("write the page"), tool("Bash", command="cat /tmp/a > /x/site/index.html"), say("Done and verified.")], "uiv00059")
run("tee into a .css file is a UI edit", "block",
    [user("write the style"), tool("Bash", command="printf 'a{}' | tee /x/site/app.css"), say("Done and verified.")], "uiv00060")

# ---- a second named frame, and a recorded interaction per added control (soft rails) ----
def use(name, tid, **inp):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": tid, "name": name, "input": inp}]}}


def got(tid, image=False, error=False):
    block = {"type": "tool_result", "tool_use_id": tid, "content": [{"type": "image", "source": {}}] if image else "ok"}
    if error:
        block["is_error"] = True
    return {"type": "user", "message": {"content": [block]}}


def frame_of(tid, path):
    return [use("Read", tid, file_path=path), got(tid, image=True)]


def edit_text(path, old, new, name="Edit"):
    return use(name, "e" + path[-6:], file_path=path, old_string=old, new_string=new)


PW = "mcp__plugin_playwright_playwright__"
def click(tid, element, error=False):
    return [use(PW + "browser_click", tid, element=element, ref="e5"), got(tid, error=error)]


gu = user("tidy the settings header")
OK = FRAME + "Verified, it looks right. " + SIB
CSS = edit("/x/nav.css")
one = frame_of("t1", "/shots/nav-dark.png")
two = frame_of("t1", "/shots/nav-dark.png") + frame_of("t2", "/shots/settings-dark.png")

out = run("one frame only, described: held for a comparison", "block", [gu, CSS, *one, say(FRAME + "Verified, it looks right.")], "uivg0001")
if "Only one frame was read" in out and "no sibling frame:" in out:
    passed += 1
else:
    failed += 1
    print("FAIL the comparison hold says why and names the way past")
run("same reply again: the hold is once per reply", "pass", [gu, CSS, *one, say(FRAME + "Verified, it looks right.")], "uivg0001")
run("two frames, named comparison", "pass", [gu, CSS, *two, say(OK)], "uivg0002")
out = run("two frames, comparison never named", "block", [gu, CSS, *two, say(FRAME + "Verified, it looks right.")], "uivg0003")
if "never says what the subject was compared with" in out:
    passed += 1
else:
    failed += 1
    print("FAIL an unnamed comparison gets its own message")
run("the same file read twice is one frame", "block", [gu, CSS, *frame_of("t1", "/shots/a.png"), *frame_of("t2", "/shots/a.png"), say(OK)], "uivg0004")
run("a frame is named by its file name", "pass",
    [gu, CSS, *two, say(FRAME + "Verified, it looks right. The settings-dark capture has the same header.")], "uivg0005")
run("a before frame then an after frame, named", "pass",
    [gu, *frame_of("t1", "/shots/before.png"), CSS, *frame_of("t2", "/shots/after.png"), say(FRAME + "Verified. Before and after, only the padding moved.")], "uivg0006")
RAIL_ROWS = lambda: [json.loads(l) for l in open(RAIL_LOG)] if os.path.exists(RAIL_LOG) else []
n0 = len(RAIL_ROWS())
run("step past with a real reason", "pass", [gu, CSS, *one, say(FRAME + "Verified. No sibling frame: this is the only settings screen in the app.")], "uivg0007")
if any(r["rail"] == "ui-compare" and r["action"] == "step-past" for r in RAIL_ROWS()[n0:]):
    passed += 1
else:
    failed += 1
    print("FAIL a step past is written to the soft-rails log")
run("step past with a thin reason is refused", "block", [gu, CSS, *one, say(FRAME + "Verified. No sibling frame: none.")], "uivg0008")
run("owner snooze lets the single frame through", "pass", [gu, CSS, *one, say(FRAME + "Verified, it looks right.")], "uivg0009", snooze="snoozed")
if any(r["rail"] == "ui-compare" and r["action"] == "snoozed" for r in RAIL_ROWS()):
    passed += 1
else:
    failed += 1
    print("FAIL a snoozed rail is logged")
run("honest not looked at needs no comparison", "pass", [gu, CSS, *one, say("Changed the padding; not looked at beside the other pages.")], "uivg0010")
run("a review turn is not asked for a comparison", "pass", [gu, *one, say("Looked at the nav frame.")], "uivg0011")

# A review or code claim in a UI-edit turn is a note, never a hold (real: winhere-pim 69b5d9f1, f25cf823, 21964d1e).
out = run("review claim after a UI edit with one frame: a note, not a hold", "warn",
          [gu, CSS, *one, say("Clanky's one finding on PR #49 is fixed and pushed in 676d3c0.")], "uivg0012")
note = "/tmp/claude-uiverified-note-uivg0012"
if "systemMessage" in out and os.path.exists(note) and "Only one frame" in open(note).read():
    passed += 1
else:
    failed += 1
    print("FAIL the review claim leaves a note that names the missing comparison")
run("test-status claim after a UI edit with one frame: a note", "warn",
    [gu, CSS, *one, say("Fixed the thrown redirect, and the new test failed before the fix and passes after.")], "uivg0013")
run("a UI claim beside a test mention is still held", "block",
    [gu, CSS, *one, say(FRAME + "The tests pass and the navbar looks right.")], "uivg0014")
run("the nudge is once per reply", "pass",
    [gu, CSS, *one, say("Clanky's one finding on PR #49 is fixed and pushed in 676d3c0.")], "uivg0012")

# Controls: the edit adds one, so a frame is not enough.
SAVE = '<button aria-label="Save draft">Save</button>'
TSX = "/x/src/Panel.tsx"
add_btn = edit_text(TSX, "<div>x</div>", f"<div>x</div>{SAVE}")
out = run("button added, no interaction: held", "block", [gu, add_btn, *two, say(OK)], "uivg0020")
if 'button "save draft"' in json.loads(out or '{}').get('reason', '') and "no click, key or typed text" in out:
    passed += 1
else:
    failed += 1
    print("FAIL the control hold names the control")
run("button added, clicked after the edit", "pass", [gu, add_btn, *two, *click("c1", "Save draft button"), say(OK)], "uivg0021")
run("a click before the edit that added the control does not count", "block",
    [gu, *click("c1", "Save draft button"), add_btn, CSS, *two, say(OK)], "uivg0022")
# A later style edit does not undo the click: only an edit that added a control moves the line.
run("a click after the control was added still counts through a later CSS edit", "pass",
    [gu, add_btn, *click("c1", "Save draft button"), CSS, *two, say(OK)], "uivg0044")
run("a click that errored does not count", "block", [gu, add_btn, *two, *click("c1", "Save draft button", error=True), say(OK)], "uivg0023")
run("an existing button moved is not an added control", "pass",
    [gu, edit_text(TSX, SAVE, f"<div>{SAVE}</div>"), *two, say(OK)], "uivg0024")
run("a div added is not a control", "pass", [gu, edit_text(TSX, "", "<div class='card'>hello</div>"), *two, say(OK)], "uivg0025")
run("a hidden input is not a control", "pass", [gu, edit_text(TSX, "", '<input type="hidden" name="csrf" />'), *two, say(OK)], "uivg0026")
two_ctl = edit_text(TSX, "", f'{SAVE}<input placeholder="Search notes" />')
out = run("two controls, one click: the second is named", "block", [gu, two_ctl, *two, *click("c1", "Save draft button"), say(OK)], "uivg0027")
if "search notes" in out and "save draft" not in out:
    passed += 1
else:
    failed += 1
    print("FAIL only the uncovered control is named")
out = run("two controls, the click names the second: the first is reported", "block",
          [gu, two_ctl, *two, *click("c1", "Search notes textbox"), say(OK)], "uivg0045")
if "save draft" in out and "search notes" not in out:
    passed += 1
else:
    failed += 1
    print("FAIL a click is credited to the control it names")
run("two controls, two clicks", "pass",
    [gu, two_ctl, *two, *click("c1", "Save draft button"), *click("c2", "Search notes textbox"), say(OK)], "uivg0028")
run("a div with a click handler is a control: never clicked", "block",
    [gu, edit_text(TSX, "", "<div className='tile' onClick={open}>Open</div>"), *two, say(OK)], "uivg0046")
fill = use(PW + "browser_fill_form", "f1", fields=[{"name": "a", "ref": "e1"}, {"name": "b", "ref": "e2"}])
run("one fill_form over two unnamed controls", "pass",
    [gu, edit_text(TSX, "", "<input /><select><option>a</option></select>"), *two, fill, got("f1"), say(OK)], "uivg0029")
run("kit Button with an arrow handler, never clicked", "block",
    [gu, edit_text(TSX, "", "<Button onClick={() => save()}>Publish</Button>"), *two, say(OK)], "uivg0030")
run("kit Button with an arrow handler, clicked", "pass",
    [gu, edit_text(TSX, "", "<Button onClick={() => save()}>Publish</Button>"), *two, *click("c1", "Publish button"), say(OK)], "uivg0031")
run("step past a control with a real reason", "pass",
    [gu, add_btn, *two, say(OK + " Not clicked: the dev server would not start in this sandbox.")], "uivg0032")
run("step past a control with a thin reason", "block", [gu, add_btn, *two, say(OK + " Not clicked: skipped.")], "uivg0033")
cc = "mcp__claude-in-chrome__computer"
run("a computer left_click counts", "pass",
    [gu, add_btn, *two, use(cc, "k1", action="left_click", coordinate=[10, 10]), got("k1"), say(OK)], "uivg0034")
run("a computer screenshot is not an interaction", "block",
    [gu, add_btn, *two, use(cc, "k1", action="screenshot"), got("k1"), say(OK)], "uivg0035")
ev = use(PW + "browser_evaluate", "v1", function="() => document.querySelector('button').click()")
run("evaluate that clicks counts", "pass", [gu, add_btn, *two, ev, got("v1"), say(OK)], "uivg0036")
run("evaluate that only reads is not an interaction", "block",
    [gu, add_btn, *two, use(PW + "browser_evaluate", "v1", function="() => document.title"), got("v1"), say(OK)], "uivg0037")
many = use("Write", "w1", file_path=TSX, content="".join(f'<button aria-label="b{i}">x</button>' for i in range(6)))
run("a rewrite adding six buttons asks for four interactions", "block",
    [gu, many, *two, *[x for k in range(3) for x in click(f"m{k}", f"b{k} button")], say(OK)], "uivg0038")
run("four interactions cover a six-button rewrite", "pass",
    [gu, many, *two, *[x for k in range(4) for x in click(f"m{k}", f"b{k} button")], say(OK)], "uivg0039")
out = run("both holds in one message", "block", [gu, add_btn, *one, say(FRAME + "Verified, it looks right.")], "uivg0040")
if "Only one frame was read" in out and "added" in out and "not clicked:" in out and out.count('"decision"') == 1:
    passed += 1
else:
    failed += 1
    print("FAIL both holds are reported together")

# A type argument is not an element: `useState<Tab>` is code, `(<Button onClick=..>)` is a control.
generics = "const [tab, setTab] = useState<Tab>('home'); const m = new Map<string, Input>(); const b = useRef<Button>(null);"
run("a TypeScript generic is not a control", "pass", [gu, edit_text(TSX, "", generics), *two, say(OK)], "uivg0060")
run("a control after a paren or space is still a control", "block",
    [gu, edit_text(TSX, "", "return (<Button onClick={go}>Go</Button>)"), *two, say(OK)], "uivg0061")

# The reply after a hold arrives with stop_hook_active set. It is read only to log the step
# past, and it is never held a second time.
n0 = len(RAIL_ROWS())
run("hold, first time", "block", [gu, CSS, *one, say(FRAME + "Verified, it looks right.")], "uivg0070")
STEP = FRAME + "Verified. No sibling frame: this is the only settings screen in the app."
run("the reply after the hold steps past: no second hold", "pass", [gu, CSS, *one, say(STEP)], "uivg0070", active=True)
rows = [r for r in RAIL_ROWS()[n0:] if r["session"] == "uivg0070" and r["action"] == "step-past"]
if len(rows) == 1 and "only settings screen" in rows[0]["detail"]:
    passed += 1
else:
    failed += 1
    print(f"FAIL the step past written after a hold is logged once with its reason ({rows})")
run("the same reply again does not log a second step past", "pass", [gu, CSS, *one, say(STEP)], "uivg0070", active=True)
if len([r for r in RAIL_ROWS()[n0:] if r["session"] == "uivg0070" and r["action"] == "step-past"]) == 1:
    passed += 1
else:
    failed += 1
    print("FAIL a repeated Stop logs the same step past again")
n1 = len(RAIL_ROWS())
run("a reply after a hold with no step past: silent, no second hold", "pass",
    [gu, CSS, *one, say(FRAME + "Verified, it looks right, really.")], "uivg0071", active=True)
if len(RAIL_ROWS()) == n1:
    passed += 1
else:
    failed += 1
    print("FAIL a second look after a hold wrote a rail row")

# Odd input must not crash the hook (run() fails on a traceback).
run("malformed edits: no crash, no control found", "pass",
    [gu, use("MultiEdit", "m1", file_path=TSX, edits=None), use("Edit", "m2", file_path=TSX), use("Write", "m3", file_path=TSX, content=7),
     use("Edit", "m4", file_path=TSX, old_string=None, new_string=["x"]), *two, say(OK)], "uivg0041")
run("rows that are not objects inside the turn", "pass", [gu, CSS, [], None, 3, *two, say(OK)], "uivg0047")
run("tool_use with no id and a result with no tool_use_id", "pass",
    [gu, {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Edit", "input": {"file_path": "/x/a.css"}}]}},
     image(), image(), say(OK)], "uivg0042")
run("a click with empty args is credited like any unnamed interaction", "pass", [gu, add_btn, *two, use(PW + "browser_click", "z1"), {"type": "user", "message": {"content": [{"type": "tool_result", "content": "x"}]}}, say(OK)], "uivg0043")

# Heed: a hold, then a reply that carries the comparison (true); the same shortfall again (false).
try:
    os.remove(HEED)
except OSError:
    pass
run("heed setup: held for the comparison", "block", [gu, CSS, *one, say(FRAME + "Verified, it looks right.")], "uivg0050")
run("heed: the next reply names the comparison", "pass", [gu, CSS, *two, say(OK)], "uivg0050")
if heed_count("true") == 1 and heed_count("false") == 0:
    passed += 1
else:
    failed += 1
    print(f"FAIL heed true after the comparison arrives (true={heed_count('true')} false={heed_count('false')})")
# The hold was heeded even when the reply still lacks a frame description: that is a different warning.
try:
    os.remove(HEED)
except OSError:
    pass
run("heed setup 2: held for the comparison", "block", [gu, CSS, *one, say("Verified, it looks right.")], "uivg0051")
run("heed: comparison named, frame still undescribed", "warn", [gu, CSS, *two, say("Verified, it looks right." + SIB)], "uivg0051")
if heed_count("true") == 1 and heed_count("false") == 0:
    passed += 1
else:
    failed += 1
    print(f"FAIL the comparison fix counts as heeded (true={heed_count('true')} false={heed_count('false')})")

clear_state()
print(f"{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
