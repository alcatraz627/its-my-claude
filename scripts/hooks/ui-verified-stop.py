#!/usr/bin/env python3
"""Refuses a reply that calls a UI change verified, done or working when nobody
looked at it.

The failure it stops: an agent edits a page, checks properties it chose itself,
and reports "verified" while the defects the owner sees are on screen in the first
screenshot. Six S3 atones in one session (2026-08-26) had that shape, and the
advisory rule did not bind (prop-20260826-093335-6e).

Stop hook. Blocks once per distinct reply when all three hold in the current turn:
a UI file (html, css, scss, js, jsx, tsx, vue, svelte) was edited; no image reached
the model after the last such edit (a Read of an image, or a screenshot tool that
returns one); and the final reply claims verified, works, fixed or looks right.
Writing "not looked at" or "UNCONFIRMED" beside the claim is the honest way
through. Sibling: declared-ready-stop.sh only nudges on style edits and counts a
screenshot taken but never read as seen.

Second check (owner D5, 2026-10-15): when the image WAS read but the reply gives the
verdict without first describing what is on screen, that is a warning, not a block:
the frame description is what proves the image was read, and the owner wants the
agent to weigh it. The warning reaches the owner as a systemMessage now and the agent
as context on the next prompt (ui-verified-hint.sh), because a Stop hook has no
non-blocking channel to the agent. It escalates to a block once the atone ledger
holds 3 or more events in the UI-verification slugs (UI_SLUGS) within 14 days: the
slug of record is shipping-css-ui-changes-without-visual-verification, plus its
render-not-read siblings. A frame description is, before the claim, at least 80
characters of prose that carries a seeing word (screenshot, frame, on screen, I see,
shows, displays, visible, rendered).

Third check (review turns): a turn with no UI edit can still give a visual verdict, such
as a review that says a page "holds up at 360px" after reading CSS and computed styles.
It is judged only when the turn touched a UI: it read a UI file, or drove a browser
page. When the reply gives such a verdict and the turn never looked (no Read of an
image file, no image returned by a tool, no screenshot tool call, no `lm see` or
`claude-see` Bash call), it blocks once per distinct reply. A turn that touched no UI
stays silent however the reply is worded: "verified" about a scraper, a markdown file
or a migration was a false alarm in 14 of 24 classified fires (behaviour audit, F3).

Fourth check (owner ruling 2026-12-18; a read of winhere-pim found 126 of 263 owner
complaints in five UI classes that one frame does not catch): one frame proves a page
rendered, not that it fits beside its siblings or that its controls work. A done-claim
after a UI edit is held once when (a) fewer than two distinct frames were read this turn,
or the reply never names what the subject was compared with (a sibling surface, the kit
example, the last accepted frame, a before frame), or (b) the turn's edits added a button,
input, select or other control and the browser driver recorded no click, key or typed text
after the last edit for it. Each is a soft rail in Stop form (conventions/soft-rails.md):
once per distinct reply, and the agent steps past by writing `no sibling frame: <reason>` or
`not clicked: <reason>` in the reply, with a real reason (six words, thirty characters),
which is logged to soft-rails.jsonl. Only a claim about the UI itself is held; a "finding is
fixed" or "tests pass" claim in a UI-edit turn gets a note. Owner off-switch:
hook-snooze.sh add ui-compare (or ui-controls).

Heed: a later UI claim that carries the image, or a frame description, after a fire
records heeded:true; the same shortfall again records heeded:false.
Mute: touch ~/.claude/.no-ui-verified-gate
"""
import collections, datetime, hashlib, json, os, re, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hookpop  # noqa: E402
if not hookpop.should_run():
    sys.exit(0)

HOME = os.path.expanduser("~")
if os.path.exists(os.path.join(HOME, ".claude", ".no-ui-verified-gate")):
    sys.exit(0)
try:
    inp = json.load(sys.stdin)
except ValueError:
    sys.exit(0)
if not isinstance(inp, dict):
    sys.exit(0)
# Set when this Stop follows one this hook (or another) already held. The reply is still
# read, to record a step past, but it is never held a second time.
active = bool(inp.get("stop_hook_active"))
tp =inp.get("transcript_path") or ""
if not os.path.isfile(tp):
    sys.exit(0)

recs = []
with open(tp, errors="replace") as fh:
    for line in fh.readlines()[-4000:]:
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if isinstance(rec, dict):
            recs.append(rec)


def content_of(r):
    c = (r.get("message") or {}).get("content")
    return c if isinstance(c, list) else ([{"type": "text", "text": c}] if isinstance(c, str) else [])


HARNESS = re.compile(r"^\s*(<system-reminder>|\[Image:|<command-name>|<local-command|Caveat:|<task-notification>"
                     r"|\[keepwarm\]|Base directory for this skill:|Stop hook feedback:)")
start = None
for i in range(len(recs) - 1, -1, -1):
    r = recs[i]
    if r.get("type") != "user":
        continue
    bs = [b for b in content_of(r) if isinstance(b, dict)]
    if any(b.get("type") == "tool_result" for b in bs):
        continue
    t = "".join(b.get("text", "") for b in bs if b.get("type") == "text").strip()
    if t and not HARNESS.match(t):
        start = i
        break
if start is None:
    sys.exit(0)

# Markup and style files are UI wherever they live; a .js file only in a UI-looking
# directory, because most .js here is scripts and hooks.
UI = re.compile(r"\.(html?|css|scss|jsx|tsx|vue|svelte)$"
                r"|/(src|components|pages|public|static|app|web|ui|frontend|views|kanban)/[^/]*\.js$", re.I)
# A shell command that rewrites a markup or style file: sed -i, a redirect, tee. The
# extension must end the file name, so `gzip -c page.html > fixture.html.gz` is no UI edit.
BASH_WRITE = re.compile(r"(sed\s+-i\S*\s[^;&|]*|>{1,2}\s*|\btee\s+(-a\s+)?)\S*\.(html?|css|scss|jsx|tsx|vue|svelte)(?=[\s\"'`;&|)]|$)", re.I)
IMAGE_FILE = re.compile(r"\.(png|jpe?g|gif|webp|bmp|tiff?|heic)$", re.I)
# A look at the render without an image coming back: the local vision model.
VISION_CMD = re.compile(r"(^|[\s;&|(])(lm\s+(gemini\s+)?see|claude-see)\b")
# A tool that drives a browser page: the turn touched a live UI even without editing one.
BROWSER_TOOL = re.compile(r"(playwright|chrome|devtools|browser|puppeteer)", re.I)

# Controls an edit adds. An element is a control when its tag is a form control or a kit
# control, it carries an interactive role, or it has a click or change handler.
# A `<` right after a word character is a type argument (`useState<Tab>`), not an element.
ELEMENT = re.compile(r"(?<![\w$])<([A-Za-z][\w.]*)((?:=>|[^<>])*)>")
HTML_CONTROLS = {"button", "input", "select", "textarea", "summary"}
KIT_CONTROL = re.compile(r"^(Icon)?Button$|^(Text|Number|Search)?Input$|^(Native)?Select$|^Checkbox$|^Radio(Group)?$|^Switch$"
                         r"|^Toggle(Group)?$|^Dropdown(Menu)?(Trigger|Item)?$|^Combobox$|^Tabs?(Trigger)?$|^DialogTrigger$"
                         r"|^Slider$|^TextField$")
CONTROL_ROLE = re.compile(r"""role=["'](button|tab|switch|checkbox|radio|menuitem|combobox|option|slider)["']""")
HANDLER = re.compile(r"\b(onClick|onChange|onKeyDown|onSubmit|@click|v-on:click|on:click)\b")
NAME_ATTR = re.compile(r"""\b(aria-label|title|data-testid|id|name|placeholder|value|alt)=["']([^"']{1,60})["']""")
MAX_CONTROLS = 4   # a page rewrite adds dozens; asking for a click on each would make the rail unusable


def controls_in(text):
    """The controls an edit's text holds, as (kind, lowercase name) pairs; name is "" when unreadable."""
    found = []
    for m in ELEMENT.finditer(text if isinstance(text, str) else ""):
        tag, attrs = m.group(1), m.group(2)
        if tag.lower() == "input" and re.search(r"""type=["']hidden["']""", attrs):
            continue
        if not (tag.lower() in HTML_CONTROLS or KIT_CONTROL.match(tag) or CONTROL_ROLE.search(attrs) or HANDLER.search(attrs)):
            continue
        n = NAME_ATTR.search(attrs)
        name = n.group(2) if n else (re.match(r"\s*([^<{}]{1,40})", text[m.end():]) or [None, ""])[1]
        found.append((tag.lower(), " ".join(name.split()).lower()))
    return found


def controls_added(name, args):
    """The controls this Edit, MultiEdit or Write put in the file that its old text did not hold."""
    pairs = []
    if name == "Write":
        pairs = [("", args.get("content"))]
    elif name == "MultiEdit":
        edits = args.get("edits") if isinstance(args.get("edits"), list) else []
        pairs = [(e.get("old_string"), e.get("new_string")) for e in edits if isinstance(e, dict)]
    else:
        pairs = [(args.get("old_string"), args.get("new_string"))]
    added = collections.Counter()
    for old, new in pairs:
        added.update(collections.Counter(controls_in(new)) - collections.Counter(controls_in(old)))
    return list(added.elements())


# A click, key or typed text sent through a browser driver. Reading a frame does not count.
DRIVE_TOOL = re.compile(r"(browser_(click|type|press_key|fill_form|select_option|drag|drop)$"
                        r"|chrome-devtools__(click|fill|fill_form|press_key|type_text|drag|upload_file)$|__form_input$)")
CODE_TOOL = re.compile(r"(browser_evaluate|browser_run_code|evaluate_script|javascript_tool)")
DRIVE_CODE = re.compile(r"\.(click|press|fill|check|selectOption|requestSubmit|submit)\(|dispatchEvent|keyboard\.")
COMPUTER_ACTS = {"left_click", "right_click", "double_click", "triple_click", "key", "type", "left_click_drag", "hold_key"}


def drives(name, args):
    """One lowercase text blob per control interaction this tool call performs, or []."""
    if not isinstance(args, dict):
        return []
    whole = json.dumps(args, ensure_ascii=False).lower()
    if DRIVE_TOOL.search(name):
        many = [x for k in ("fields", "elements") for x in (args.get(k) or []) if isinstance(args.get(k), list)]
        return [json.dumps(x, ensure_ascii=False).lower() for x in many] or [whole]
    if name.endswith("__computer") and args.get("action") in COMPUTER_ACTS:
        return [whole]
    if CODE_TOOL.search(name) and DRIVE_CODE.search(whole.replace("\\n", " ")):
        return [whole]
    return []


# What a reply says to name the comparison behind a UI claim.
NAMED_COMPARE = re.compile(
    r"\b(compar(ed|ing|e)\b[^.\n]{0,60}\b(to|with|against)\b|against the|(alongside|next to|beside) the [\w -]{0,30}"
    r"(page|screen|frame|screenshot|view|panel|table|sibling|kit|reference)|same as|sibling|kit (example|version|component)"
    r"|last accepted|accepted (frame|version|round|render)|previous (render|frame|screenshot|round|version)"
    r"|before and after|before/after|reference (frame|page|screenshot|render))", re.I)
# Words that make a claim about how a UI looks or works, and words that make it about review or code.
UI_WORD = re.compile(r"\b(pages?|screens?|layouts?|headers?|footers?|buttons?|panels?|dialogs?|drawers?|toolbars?|sidebars?|tables?"
                     r"|cards?|chips?|icons?|toasts?|modals?|menus?|dropdowns?|tabs?|navbar|nav|padding|margins?|spacing|colou?rs?"
                     r"|fonts?|themes?|dark|light|widths?|\d+ ?px|responsive|renders?|rendered|visual(ly)?|styles?|css|ui|forms?"
                     r"|inputs?|fields?|badges?|logo|banner|hover|focus|alignment|aligned|overflow|clicks?|clicked|browsers?|viewports?"
                     r"|breakpoints?|mobile|desktop|on[- ]screen|screenshots?)\b", re.I)
NOT_UI = re.compile(r"\b(clanky|codex|argon|findings?|reviews?|reviewed|PR ?#?\d+|CI|typecheck|tests?|lint|commits?|merged?|pushed|deploy(ed|ment)?)\b", re.I)
# A step past a rail is a sentence with a real reason, as conventions/soft-rails.md asks.
STEP_COMPARE = re.compile(r"\bno (sibling|comparison|reference|second)( frame| surface| page| screen)?\b", re.I)
STEP_CLICK = re.compile(r"\b(not (clicked|driven|exercised|interacted)|no (click|interaction)s?)\b", re.I)
RAIL_LOG = os.environ.get("SOFT_RAIL_LOG", os.path.expanduser("~/.claude/logs/soft-rails.jsonl"))
SNOOZE = os.environ.get("UI_VERIFIED_SNOOZE", os.path.join(os.path.dirname(os.path.abspath(__file__)), "hook-snooze.sh"))


def stepped_past(pattern, text):
    """The reason the reply gives for skipping a check (six words, thirty characters), or None."""
    for m in pattern.finditer(text):
        tail = re.split(r"[.\n]", text[m.end():], maxsplit=1)[0].strip(" :,;-")
        if len(tail.split()) >= 6 and len(tail) >= 30:
            return tail
    return None


last_edit, last_seen, reply = -1, -1, ""
last_ctl_edit = -1   # the last edit that added a control: a click before it tested a page without that control
uses, errored = {}, set()   # tool_use id -> (name, args); ids whose result was an error
frames = []    # (record index, label) for each image handed to the model
added = []     # (kind, name) of each control this turn's UI edits added
acts = []      # (record index, tool_use id, text) of each click, key or typing driven through a browser
looked = False   # anything this turn that put a render in front of the model or the vision model
touched_ui = False   # the turn read a UI file or drove a page, so a visual verdict is about a real UI
for i, r in enumerate(recs[start:], start):
    for b in content_of(r):
        if not isinstance(b, dict):
            continue
        kind = (r.get("type"), b.get("type"))
        if kind == ("assistant", "tool_use"):
            name, args = b.get("name") or "", b.get("input") or {}
            if (name == "Read" and IMAGE_FILE.search(args.get("file_path") or "")) \
                    or "screenshot" in name.lower() \
                    or (name.endswith("__computer") and args.get("action") in ("screenshot", "zoom")) \
                    or (name == "Bash" and VISION_CMD.search(args.get("command") or "")):
                looked = True
            if (name == "Read" and UI.search(args.get("file_path") or "")) or BROWSER_TOOL.search(name):
                touched_ui = True
        elif kind == ("user", "tool_result"):
            c = b.get("content")
            if isinstance(c, list) and any(isinstance(x, dict) and x.get("type") == "image" for x in c):
                looked = True
        if kind == ("assistant", "tool_use"):
            uses[b.get("id")] = (b.get("name") or "", b.get("input") or {})
            if b.get("name") in ("Edit", "Write", "MultiEdit") and isinstance(b.get("input"), dict) \
                    and UI.search(b["input"].get("file_path") or ""):
                new_controls = controls_added(b["name"], b["input"])
                added.extend(new_controls)
                if new_controls:
                    last_ctl_edit = i
            acts.extend((i, b.get("id"), t) for t in drives(b.get("name") or "", b.get("input")))
        elif kind == ("user", "tool_result"):
            if b.get("is_error"):
                errored.add(b.get("tool_use_id"))
            c = b.get("content")
            if isinstance(c, list) and any(isinstance(x, dict) and x.get("type") == "image" for x in c):
                used = uses.get(b.get("tool_use_id"))
                path = (used[1].get("file_path") or "") if used and used[0] == "Read" and isinstance(used[1], dict) else ""
                frames.append((i, os.path.basename(path) if path else f"image#{i}"))
        if kind == ("assistant", "tool_use") and b.get("name") in ("Edit", "Write", "MultiEdit") \
                and UI.search((b.get("input") or {}).get("file_path") or ""):
            last_edit = i
        elif kind == ("assistant", "tool_use") and b.get("name") == "Bash" \
                and BASH_WRITE.search((b.get("input") or {}).get("command") or ""):
            last_edit = i
        elif kind == ("user", "tool_result"):
            c = b.get("content")
            if isinstance(c, list) and any(isinstance(x, dict) and x.get("type") == "image" for x in c):
                last_seen = i
        elif kind == ("assistant", "text") and b.get("text", "").strip():
            reply = b["text"]
# The Stop input carries the reply that just ended the turn; the transcript tail lags
# one message at Stop time, so a reply read from it is the previous one.
reply = inp.get("last_assistant_message") or reply
if not reply:
    sys.exit(0)
review_turn = last_edit < 0     # no UI file edited: only a visual verdict can trip the hook
if review_turn and (looked or not touched_ui):
    sys.exit(0)

LOG = os.path.join(HOME, ".claude/scripts/hooks/warn-log.sh")
sid8 = (inp.get("session_id") or "x")[:8]
state = f"/tmp/claude-uiverified-{sid8}"
fired = f"/tmp/claude-uiverified-fired-{sid8}"     # the last fire, for heed: "block" or "frame"
reply_hash = hashlib.sha1(reply.encode()).hexdigest()[:12]


def log_row(*args):
    subprocess.run(["bash", LOG, "--hook", "ui-verified", *args], capture_output=True)


def record_heed(verdict):
    log_row("--heed-of", f"ui-verified:{sid8}", "--heeded", verdict)
    try:
        os.remove(fired)
    except OSError:
        pass


def already_said(path):
    try:
        return open(path).read().strip() == reply_hash
    except OSError:
        return False


def remember(path):
    with open(path, "w") as f:
        f.write(reply_hash)


def rail_log(rail, action, detail):
    try:
        os.makedirs(os.path.dirname(RAIL_LOG), exist_ok=True)
        with open(RAIL_LOG, "a") as f:
            f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "rail": rail, "action": action,
                                "session": inp.get("session_id") or "", "detail": detail}, ensure_ascii=False) + "\n")
    except OSError:
        pass


def log_step_past(rail, reason):
    """Log a step past once per reply, however many Stops that reply goes through."""
    marker = f"{state}-step-{rail}"
    if not already_said(marker):
        remember(marker)
        rail_log(rail, "step-past", reason)


def snoozed(rail):
    try:
        return subprocess.run(["bash", SNOOZE, "check", rail], capture_output=True, timeout=5).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def compare_gap():
    """Why the turn holds no named comparison for its subject frame, or None when it does."""
    labels = list(dict.fromkeys(label for _, label in frames))
    if len(labels) < 2:
        return "Only one frame was read this turn"
    stems = [os.path.splitext(l)[0].lower() for l in labels if not l.startswith("image#") and len(os.path.splitext(l)[0]) >= 4]
    if NAMED_COMPARE.search(reply_text) or any(s in reply_text.lower() for s in stems):
        return None
    return f"{len(labels)} frames were read, but the reply never says what the subject was compared with"


def control_gap():
    """The controls this turn added that no browser interaction after the edit that added them covers."""
    need = list(dict.fromkeys(added))[:MAX_CONTROLS]
    pool = [t for j, tid, t in acts if j > last_ctl_edit and tid not in errored]
    left = []
    for kind, name in need:
        hit = next((k for k, t in enumerate(pool) if name and name in t), None)
        if hit is None:
            left.append((kind, name))
        else:
            pool.pop(hit)
    return left[len(pool):]    # an interaction that names no control is credited to the next uncovered one


reply_text = re.sub(r"```.*?```", "", reply, flags=re.S)
if active:
    # The reply after a hold. The agent steps past a rail by writing a reason in it, so it is
    # read for that and logged; nothing is held a second time.
    if not review_turn:
        if compare_gap() and stepped_past(STEP_COMPARE, reply_text):
            log_step_past("ui-compare", stepped_past(STEP_COMPARE, reply_text))
        if control_gap() and stepped_past(STEP_CLICK, reply_text):
            log_step_past("ui-controls", stepped_past(STEP_CLICK, reply_text))
    sys.exit(0)

prose = re.sub(r"`[^`\n]*`", "", re.sub(r"```.*?```", "", reply, flags=re.S))
if review_turn:
    # A verdict about how a UI looks, paired with a sign the reply is about a UI, so
    # "verified the migration" or "the tests pass" do not count.
    verdict = re.search(r"\b((?<!not )(?<!un)verified|looks? (right|good|correct|clean|fine|great|intended|balanced|aligned)"
                        r"|renders? (correctly|cleanly|fine|properly)|reads? (cleanly|fine|well)|holds? up"
                        r"|(is|are|now) (fixed(?! (in|at|to|width|height|size|position|by)\b)|aligned|centred|centered)|(layout|alignment) (is |are )?(fixed|clean|correct)"
                        r"|no (overflow|clipping|truncation|sideways scroll|horizontal scroll|layout shift)"
                        r"|(fine|clean|correct|fits?|passes) (at|on|across) )", prose, re.I)
    ui_sign = re.search(r"(\b\d{3,4} ?px|\b(breakpoints?|viewports?|responsive|layouts?|alignment|overflow|navbar"
                        r"|(mobile|phone|tablet|desktop) (view|width|layout|screen)|on screen|rendered|css|ui|visual(ly)?"
                        r"|screenshots?|widths?)\b)", prose, re.I)
    claim = verdict if (verdict and ui_sign) else None
else:
    claim = re.search(r"\b((?<!not )(?<!un)verified|(it|this|that|now|everything) works|works now|is working"
                      r"|(is|are|now) fixed|fixed (it|the|this|that)|fixed(?=[.!])|looks (right|good|correct)"
                      r"|renders (correctly|fine))\b", prose, re.I)
honest = re.search(r"not looked at|UNCONFIRMED|not (yet )?(verified|looked|checked)|unverified"
                   r"|ha(ve|s)( not|n't) (been )?(verified|looked|checked)", prose, re.I)
if not claim or honest:
    sys.exit(0)

if review_turn:
    # A visual verdict with no look this turn: block once per distinct reply.
    if already_said(state):
        sys.exit(0)
    remember(state)
    if os.path.exists(fired):
        record_heed("false")
    open(fired, "w").write("block")
    log_row("--action", "block", "--heeded", "unknown", "--detail", "review turn, no look")
    print(json.dumps({"decision": "block", "reason":
        f"[ui-verified] The reply gives a visual verdict (\"{claim.group(0)}\") about a UI, but this turn never looked at "
        "a render: no image file was read, no screenshot was taken and `lm see` was not run. CSS and computed styles "
        "do not show how it looks. Take a screenshot, read it, and run `lm see <png> \"<pointed question>\"` as a "
        "second reader (crop first), then give the verdict from what you saw; or say \"not looked at\" beside it. "
        "rules/ui-visual-verification.md. Mute: touch ~/.claude/.no-ui-verified-gate"}))
    sys.exit(0)

if last_seen <= last_edit:
    # Nobody looked. Unchanged: block once per distinct reply.
    if already_said(state):
        sys.exit(0)
    remember(state)
    if os.path.exists(fired):
        record_heed("false")
    open(fired, "w").write("block")
    log_row("--action", "block", "--heeded", "unknown")
    print(json.dumps({"decision": "block", "reason":
        f"[ui-verified] The reply says \"{claim.group(0)}\" about a UI change, but no image reached you after the last "
        "UI edit this turn. Take a screenshot and read it (describe the frame first), or write \"not looked at\" beside "
        "the claim. rules/ui-visual-verification.md. Mute: touch ~/.claude/.no-ui-verified-gate"}))
    sys.exit(0)



gaps = []     # (rail, why, how to step past)
why = compare_gap()
if why and not stepped_past(STEP_COMPARE, reply_text):
    gaps.append(("ui-compare", f"{why}. One frame shows the page rendered; it does not show whether it sits right beside its "
                 "siblings. Read a second frame (the nearest sibling surface, the kit example, the last accepted frame of this "
                 "surface, or a before frame) and name it beside the subject, for example \"compared with the Settings page, the "
                 "header height and padding are the same\"",
                 "`no sibling frame: <why none exists, six words or more>`"))
elif why:
    log_step_past("ui-compare", stepped_past(STEP_COMPARE, reply_text))
loose = control_gap()
if loose and not stepped_past(STEP_CLICK, reply_text):
    names = ", ".join(f"{k} \"{n}\"" if n else k for k, n in loose)
    gaps.append(("ui-controls", f"This turn's edits added {names}, and the browser driver recorded no click, key or typed "
                 "text for it after the edit that added it. A frame shows a control, not that it works. Click or press each one "
                 "(browser_click, browser_press_key, browser_fill_form) and read what changed",
                 "`not clicked: <why you could not drive it, six words or more>`"))
elif loose:
    log_step_past("ui-controls", stepped_past(STEP_CLICK, reply_text))
held = []
for g in gaps:
    if snoozed(g[0]):
        rail_log(g[0], "snoozed", g[1][:80])
    else:
        held.append(g)
gaps = held
# A claim like "Clanky's finding is fixed" or "tests pass" in a UI-edit turn is about review or code,
# not about how the page looks. Only a claim about the UI itself is held; the rest gets a nudge.
first = max(prose.rfind(c, 0, claim.start()) for c in ".!?\n|") + 1
stops = [k for k in (prose.find(c, claim.end()) for c in ".!?\n|") if k >= 0]
sentence = prose[first:min(stops) if stops else len(prose)]
near = prose[max(0, claim.start() - 200):claim.end() + 200]
ui_bound = bool(re.search(r"\b(looks (right|good|correct)|renders (correctly|fine))\b", prose, re.I)) or (
    bool(UI_WORD.search(near)) and (bool(UI_WORD.search(sentence)) or not NOT_UI.search(sentence)))
pending = ""
if gaps and not ui_bound:
    if not already_said(state + "-gapnudge"):
        remember(state + "-gapnudge")
        pending = ("⚠ ui-verified: the UI edit this turn has no named comparison frame or recorded click for what it added "
                   "(" + ", ".join(g[0] for g in gaps) + "); the reply's claim reads as about review or code, so this is a note, not a hold.")
        for rail, text, _ in gaps:
            rail_log(rail, "nudge", text[:120])
        try:
            open(f"/tmp/claude-uiverified-note-{sid8}", "a").write("[ui-verified] " + " ".join(g[1] + "." for g in gaps) + "\n")
        except OSError:
            pass
    gaps = []
if gaps:
    if already_said(state + "-gap"):
        sys.exit(0)
    remember(state + "-gap")
    if os.path.exists(fired):
        record_heed("false")
    open(fired, "w").write("gap")
    for rail, text, _ in gaps:
        rail_log(rail, "block", text[:120])
    log_row("--action", "block", "--heeded", "unknown", "--detail", "+".join(g[0] for g in gaps))
    print(json.dumps({"decision": "block", "reason":
        f"[ui-verified] The reply says \"{claim.group(0)}\" about a UI change, but the check behind it is incomplete. "
        + " ".join(f"{text}." for _, text, _ in gaps)
        + " To step past with a reason instead, write in the reply: " + " or ".join(g[2] for g in gaps)
        + ". The hold is once per reply. rules/ui-visual-verification.md, conventions/soft-rails.md. "
          "Owner off-switch: hook-snooze.sh add " + gaps[0][0]}))
    sys.exit(0)
if os.path.exists(fired) and open(fired).read().strip() == "gap":
    record_heed("true")

# An image was read after the last UI edit. Did the reply describe the frame first?
before = prose[:claim.start()]
SEEING = re.compile(r"\b(screenshots?|screen ?shots?|frames?|on[- ]screen|i (can )?see|i saw|i read|shows?|showing|shown"
                    r"|displays?|displaying|visible|rendered|renders)\b", re.I)
if len(before.strip()) >= 80 and SEEING.search(before):
    if os.path.exists(fired):
        record_heed("true")
    if pending:
        print(json.dumps({"systemMessage": pending}))
    sys.exit(0)

if already_said(state + "-frame"):
    if pending:
        print(json.dumps({"systemMessage": pending}))
    sys.exit(0)
remember(state + "-frame")
if os.path.exists(fired):
    record_heed("false")

UI_SLUGS = {"shipping-css-ui-changes-without-visual-verification", "ui-verified-by-dom-read-not-render",
            "ui-verified-by-console-not-by-reading-the-render", "ui-verdict-from-clipped-screenshot",
            "ui-claim-without-comparing-against-the-previous-render",
            "documented-gesture-as-working-without-driving-it"}
ESCALATE_AT, WINDOW_DAYS = 3, 14
cutoff = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=WINDOW_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
n_atones = 0
try:
    for line in open(os.environ.get("ATONE_EVENTS_FILE") or os.path.join(HOME, ".claude/atone/events.jsonl"), errors="replace"):
        if '"slug"' not in line:
            continue
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("slug") in UI_SLUGS and (ev.get("ts") or "") >= cutoff:
            n_atones += 1
except OSError:
    pass

say = (f"The reply says \"{claim.group(0)}\" about a UI change and the image was read, but it does not describe what "
       "is on screen before saying so. Write the frame first (what you see, in your own words, 80 characters or more), "
       "then the verdict; the description is what shows the image was read. rules/ui-visual-verification.md.")
open(fired, "w").write("frame")
if n_atones >= ESCALATE_AT:
    log_row("--action", "block", "--heeded", "unknown", "--detail", f"{n_atones} UI atones in {WINDOW_DAYS}d")
    print(json.dumps({"decision": "block", "reason":
        f"[ui-verified] {say} Blocking this time because the atone ledger holds {n_atones} UI-verification events in "
        f"the last {WINDOW_DAYS} days (shipping-css-ui-changes-without-visual-verification and siblings). "
        "Mute: touch ~/.claude/.no-ui-verified-gate" + (" " + pending if pending else "")}))
else:
    log_row("--action", "nudge", "--heeded", "unknown", "--detail", f"{n_atones} UI atones in {WINDOW_DAYS}d")
    note = f"[ui-verified] {say} Weigh it; it is a warning. It turns into a block at {ESCALATE_AT} UI-verification atones in {WINDOW_DAYS} days (now {n_atones})."
    try:
        open(f"/tmp/claude-uiverified-note-{sid8}", "a").write(note)
    except OSError:
        pass
    print(json.dumps({"systemMessage": f"⚠ ui-verified: UI claim without a frame description first ({n_atones} UI atones in {WINDOW_DAYS}d; blocks at {ESCALATE_AT}).{' ' + pending if pending else ''}"}))
