#!/usr/bin/env python3
"""Holds a UI report once when it says states look fine that no frame was read for.

Refuses a UI report that says a state looks fine when no frame was read for that state.

The lapse: "dark and light verified, opened and closed fine, 375px holds" after reading one
default-state screenshot (prop-20261104-145024-e3). Sibling of ui-verified-stop.py, which
asks whether ANY frame was read; this asks about each state the reply names, and has its
own matching.

Stop hook. Holds the turn once, listing the missing states, then lets it end. Acts only when
the turn touched a UI (edited a UI file, drove a browser, or read a frame), the reply makes a
positive claim about named states (dark or light theme, opened or closed, error, empty,
loading, hover, focus, a width such as 375px, mobile, tablet, desktop), and the tool log has
no frame for one of them. A state marked "not looked at" or UNCONFIRMED is left alone.

A frame is a Read of an image, a screenshot call that did not fail, a computer screenshot, an
`lm see` call, or any tool result carrying an image. It is credited to a state from the log,
never from the reply: its own file name and arguments, the calls since the previous frame
(click, hover, resize, emulate), and the width and colour scheme last set.
Loop safety: at most one hold per turn, none when stop_hook_active is set.
Mute: touch ~/.claude/.no-ui-states-gate (machine-wide until removed).
Test: python3 ~/.claude/scripts/hooks/ui-states-stop.test.py
"""
import hashlib
import json
import os
import re
import subprocess
import sys

HERE = os.environ.get("HOOKS_LIB_DIR") or os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

HOME = os.path.expanduser("~")

# A markup or style file is UI wherever it lives; plain .js only in a UI-looking folder.
UI_FILE = re.compile(r"\.(html?|css|scss|jsx|tsx|vue|svelte)$"
                     r"|/(src|components|pages|public|static|app|web|ui|frontend|views|kanban)/[^/]*\.js$", re.I)
IMAGE_FILE = re.compile(r"\.(png|jpe?g|gif|webp|bmp|tiff?|heic)$", re.I)
VISION_CMD = re.compile(r"(^|[\s;&|(])(lm\s+(gemini\s+)?see|claude-see)\b")
BROWSER_TOOL = re.compile(r"(playwright|chrome|devtools|browser|puppeteer)", re.I)
# Calls that can set up a state a later frame shows. Source edits and file reads are left
# out: a CSS edit that mentions "dark" does not mean a frame was taken in dark.
CONTEXT_TOOL = re.compile(r"(playwright|chrome|devtools|browser|puppeteer|computer)", re.I)
HARNESS = re.compile(r"^\s*(<system-reminder>|\[Image:|<command-name>|<local-command|Caveat:|<task-notification>"
                     r"|\[keepwarm\]|Base directory for this skill:|Stop hook feedback:)")

# What the reply says about a state. Each term is a state the reply can name.
STATE_TERMS = {
    "default": r"\bdefault (state|view|render|frame)\b",
    "dark": r"\bdark\b(?!\s+(rings?|borders?|text|gr[ae]y|blue|red|green|backgrounds?|shadows?|colou?rs?|fill|stroke|lines?|overlay|bar|bg|tint))",
    "light": r"\blight (mode|theme|scheme|variant)\b|\b(dark|both)\s*(/|,|and|&|\+|or)\s*light\b|\blight\s*(/|and|&|\+)\s*dark\b"
             r"|\|\s*light\s*\||\blight (verified|ok|okay|fine|checked|looks?|renders?)\b|\b(in|under|on) light\b",
    "open": r"\b(opened|expanded)\b|\b(open|expanded)[ -](state|panel|menu|drawer|modal|dialog|dropdown|popover|sheet|row|view|card)s?\b"
            r"|\b(open|expanded)\s*(/|and|&)\s*(closed|collapsed)\b",
    "closed": r"\b(closed|collapsed)[ -](state|panel|menu|drawer|modal|dialog|dropdown|row|view|card)s?\b|\bcollapsed\b"
              r"|\b(open|expanded)\s*(/|and|&)\s*(closed|collapsed)\b",
    "error": r"\b(error|failed|failure|crash(ed)?|offline)[ -](state|view|banner|screen|page|case|read|message|panel)s?\b|\bfailed[- ]read\b",
    "empty": r"\b(empty|zero|no[- ]data|no[- ]results?)[ -](state|list|view|screen|table|case|results?|page|panel)s?\b|\bempty states?\b",
    "loading": r"\b(loading|busy)[ -](state|view|skeleton|spinner|screen)s?\b|\bskeletons?\b|\bspinners?\b",
    "hover": r"\bhover(ed)? states?\b|\bhovered\b",
    "focus": r"\bfocus(ed)?[ -](state|ring|styles?)\b",
    "mobile": r"\bmobile\b(?!\s+app)|\bphone[ -](views?|width|layout|viewport|screen)\b",
    "tablet": r"\btablet\b",
    "desktop": r"\bdesktop[ -](views?|width|layout|viewport|breakpoint|size)\b|\b(mobile|tablet)\s*(,|/|and|&)\s*desktop\b",
    "breakpoints": r"\bbreakpoints\b",
}
STATE_RE = {k: re.compile(v, re.I) for k, v in STATE_TERMS.items()}
# A px value is a viewport width when it is phrased as one ("at 375px", "768px wide", "width 900px");
# "a 900px mono document" or "2400px scroll depth" is a design measure, not a viewport.
WIDTH_PX = re.compile(r"(?:(?:^\W*|\bat|@|\bto|\bfrom|\bbelow|\bunder|\bacross|\band|,|/)\s*|(?:width|viewport|breakpoint)\W{0,3})"
                      r"(?<![\d.])(\d{3,4}) ?px\b(?!\s*(?:scroll|tall|high|height|long|deep|depth|of (?:padding|margin|gap)))"
                      r"|(?<![\d.\u2264\u2265<>-])(\d{3,4}) ?px (?:wide|width|viewports?|breakpoints?|screens?)\b", re.I)
CSS_TALK = re.compile(r"max-width|min-width|@media|media (rule|query|queries)", re.I)

CLAIM = re.compile(r"\b(verified|checked|confirmed|looked|looks?|(?<!re-)renders?|rendered|works?|working|fine|clean|correct"
                   r"|screenshots?|holds?|passes|tested|intact)\b|[\u2713\u2714]", re.I)
HONEST = re.compile(r"not (yet )?(looked|verified|checked|tested|read|screenshot(ted)?|covered|taken)|unverified|untested"
                    r"|unconfirmed|skipped|didn'?t|did not|haven'?t|have not|never looked|no frame|can'?t|cannot|couldn'?t"
                    r"|could not", re.I)
# How far from a state term (in characters) a claim word still speaks about it.
NEAR = 60
CLAUSE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+|;")
SUBPART_SPLIT = re.compile(r",|\bbut\b|\band\b|:|—|\(|\)")

# Evidence a frame shows a state, looked for in the frame's own text and the calls before it.
OPEN_EV = re.compile(r"open|expand|click|hover|dropdown|menu|modal|dialog|popover|drawer|toggle|accordion|disclosure|select_option|press")
CLOSED_EV = re.compile(r"closed|collaps")
ERROR_EV = re.compile(r"error|fail|crash|offline|invalid|reject|abort|\b5\d\d\b|throw|broken|denied")
EMPTY_EV = re.compile(r"empty|no[-_ ]?data|zero[-_ ]state|blank|no[-_ ]results")
LOADING_EV = re.compile(r"loading|skeleton|spinner|busy|slow|delay|throttl|pending")
FOCUS_EV = re.compile(r"focus|press_key|keyboard")
DARK_EV = re.compile(r"dark")
LIGHT_EV = re.compile(r"(^|[^a-z])light([^a-z]|$)")
MOBILE_EV = re.compile(r"mobile|phone|iphone|android|pixel")
TABLET_EV = re.compile(r"tablet|ipad")
DESKTOP_EV = re.compile(r"desktop|laptop|fullwidth")
SETS_WIDTH = re.compile(r"resize|emulate|viewport|window")
WIDTH_FORMS = [
    re.compile(r"(?:width|innerwidth|viewport|window-size|\bw)[\"'=:\s,\[]+(\d{3,4})"),
    re.compile(r"(?<![\d.])(\d{3,4})\s*[x×]\s*\d{3,4}"),
    re.compile(r"(?<![\d.])(\d{3,4})\s*px"),
]
IMAGE_NAME = re.compile(r"[^/\s\"']*\.(?:png|jpe?g|webp)", re.I)


def content_of(rec):
    c = (rec.get("message") or {}).get("content")
    return c if isinstance(c, list) else ([{"type": "text", "text": c}] if isinstance(c, str) else [])


def turn_start(recs):
    """Index of the owner's last real message, or None."""
    for i in range(len(recs) - 1, -1, -1):
        r = recs[i]
        if r.get("type") != "user":
            continue
        bs = [b for b in content_of(r) if isinstance(b, dict)]
        if any(b.get("type") == "tool_result" for b in bs):
            continue
        t = "".join(b.get("text", "") for b in bs if b.get("type") == "text").strip()
        if t and not HARNESS.match(t):
            return i
    return None


def widths_of(text):
    """Viewport widths a piece of tool-call text sets or names."""
    found = set()
    for form in WIDTH_FORMS:
        for m in form.finditer(text):
            found.add(int(m.group(1)))
    for name in IMAGE_NAME.finditer(text):
        for m in re.finditer(r"(?<![0-9])(\d{3,4})(?:px|w)?(?![0-9])", name.group(0)):
            found.add(int(m.group(1)))
    return {w for w in found if 200 <= w <= 4000}


def read_turn(recs, start):
    """The turn's tool calls in order, each tool result by call id, and the last reply text."""
    uses, results, reply = [], {}, ""
    for r in recs[start:]:
        for b in content_of(r):
            if not isinstance(b, dict):
                continue
            if r.get("type") == "assistant" and b.get("type") == "tool_use":
                uses.append(b)
            elif r.get("type") == "user" and b.get("type") == "tool_result":
                c = b.get("content")
                if isinstance(c, str):
                    text = c
                elif isinstance(c, list):
                    text = " ".join(x.get("text", "") for x in c if isinstance(x, dict))
                else:
                    text = ""
                image = isinstance(c, list) and any(isinstance(x, dict) and x.get("type") == "image" for x in c)
                failed = bool(b.get("is_error")) or text.lstrip().lower().startswith(("### error", "error", "file does not exist"))
                results[b.get("tool_use_id")] = {"image": image, "error": failed}
            elif r.get("type") == "assistant" and b.get("type") == "text" and b.get("text", "").strip():
                reply = b["text"]
    return uses, results, reply


def is_frame(use, res):
    """Did this call put a render in front of the model (or the vision model)?"""
    name, args = use.get("name") or "", use.get("input") or {}
    if res is not None and res["error"]:
        return False
    if name == "Read":
        return IMAGE_FILE.search(args.get("file_path") or "") is not None and (res is None or res["image"])
    if "screenshot" in name.lower():
        return True
    if name.endswith("__computer") and args.get("action") in ("screenshot", "zoom"):
        return True
    if name == "Bash" and VISION_CMD.search(args.get("command") or ""):
        return True
    return bool(res and res["image"])


def call_text(use):
    return ((use.get("name") or "") + " " + json.dumps(use.get("input") or {}, ensure_ascii=False)).lower()


def frames_of(uses, results):
    """One record per frame: the text that says what state it shows, and the widths in it.

    A frame's text is its own call plus every state-setting call since the previous frame,
    so a click, a resize or an emulate step right before it is credited to it.
    """
    frames, window, width_ever_set = [], [], False
    for use in uses:
        name = use.get("name") or ""
        text = call_text(use)
        if is_frame(use, results.get(use.get("id"))):
            full = text + " " + " ".join(window)
            frames.append({"text": full, "widths": widths_of(full)})
            window = []
            continue
        if not (name == "Bash" or CONTEXT_TOOL.search(name)):
            continue
        window.append(text)
        if SETS_WIDTH.search(text) and widths_of(text):
            width_ever_set = True
    return frames, width_ever_set


def covered(key, frames, width_ever_set):
    """Does some frame carry evidence of this state? `key` is a state key or ("width", px)."""
    if not frames:
        return False
    if isinstance(key, tuple):
        return any(key[1] in f["widths"] for f in frames)
    if key == "default":
        return True
    if key == "dark":
        return any(DARK_EV.search(f["text"]) for f in frames)
    if key == "light":
        return any(LIGHT_EV.search(f["text"]) for f in frames)
    if key == "open":
        return any(OPEN_EV.search(f["text"]) for f in frames)
    if key == "closed":
        return any(CLOSED_EV.search(f["text"]) or not OPEN_EV.search(f["text"]) for f in frames)
    if key == "error":
        return any(ERROR_EV.search(f["text"]) for f in frames)
    if key == "empty":
        return any(EMPTY_EV.search(f["text"]) for f in frames)
    if key == "loading":
        return any(LOADING_EV.search(f["text"]) for f in frames)
    if key == "hover":
        return any("hover" in f["text"] for f in frames)
    if key == "focus":
        return any(FOCUS_EV.search(f["text"]) for f in frames)
    if key in ("mobile", "tablet", "desktop"):
        ev = {"mobile": MOBILE_EV, "tablet": TABLET_EV, "desktop": DESKTOP_EV}[key]
        lo, hi = {"mobile": (0, 480), "tablet": (481, 1100), "desktop": (1101, 4000)}[key]
        if any(ev.search(f["text"]) or any(lo <= w <= hi for w in f["widths"]) for f in frames):
            return True
        # No resize or emulate call all turn: the browser's default viewport is a desktop one.
        return key == "desktop" and not width_ever_set
    if key == "breakpoints":
        return len(set().union(*[f["widths"] for f in frames])) >= 2
    return True


def claimed_states(reply):
    """States the reply says are fine: {key: label}. A state marked as not looked at is left out."""
    prose = re.sub(r"```.*?```", "", reply, flags=re.S).replace("`", "")
    claimed = {}

    def near_claim(clause, m):
        # The claim word must sit next to the state term: a sentence that lists features
        # ("variants, dark and light, all working") is not a claim about each of them.
        return CLAIM.search(clause[max(0, m.start() - NEAR): m.end() + NEAR]) is not None

    def note(clause):
        for key, rx in STATE_RE.items():
            if any(near_claim(clause, m) for m in rx.finditer(clause)):
                claimed[key] = key
        if CSS_TALK.search(clause):
            return
        for m in WIDTH_PX.finditer(clause):
            w = int(m.group(1) or m.group(2))
            if 280 <= w <= 3000 and near_claim(clause, m):
                claimed[("width", w)] = f"{w}px"

    for clause in CLAUSE_SPLIT.split(prose):
        if not clause.strip() or not CLAIM.search(clause):
            continue
        if not HONEST.search(clause):
            note(clause)
            continue
        # A clause that disclaims something may still claim the rest of its states.
        for part in SUBPART_SPLIT.split(clause):
            if CLAIM.search(part) and not HONEST.search(part):
                note(part)
    return claimed


def hint_for(key):
    if isinstance(key, tuple):
        return f"{key[1]}px: no frame read at that width (resize, then screenshot; or put {key[1]} in the file name)"
    return {
        "default": "default state: no frame read at all",
        "dark": "dark theme: no frame read with a dark scheme set or named dark",
        "light": "light theme: no frame read with a light scheme set or named light",
        "open": "opened or expanded state: no frame read after a click or open step, or named open",
        "closed": "closed or collapsed state: no frame read of it",
        "error": "error state: no frame read of an induced error, or named error",
        "empty": "empty state: no frame read of an empty or no-data case",
        "loading": "loading state: no frame read of a loading, skeleton or slow case",
        "hover": "hover state: no frame read after a hover step",
        "focus": "focus state: no frame read after a focus or key step",
        "mobile": "mobile: no frame read at a phone width (480px or less)",
        "tablet": "tablet: no frame read at a tablet width (481 to 1100px)",
        "desktop": "desktop: no frame read at a desktop width (over 1100px)",
        "breakpoints": "breakpoints: frames read at fewer than two widths",
    }.get(key, str(key))


def main():
    import hookpop
    if not hookpop.should_run():
        return 0
    if os.path.exists(os.path.join(HOME, ".claude", ".no-ui-states-gate")):
        return 0
    try:
        inp = json.load(sys.stdin)
    except ValueError:
        return 0
    if not isinstance(inp, dict):
        return 0
    tp = inp.get("transcript_path") or ""
    if not os.path.isfile(tp):
        return 0
    recs = []
    with open(tp, errors="replace") as fh:
        for line in fh.readlines()[-4000:]:
            try:
                recs.append(json.loads(line))
            except ValueError:
                pass
    start = turn_start(recs)
    if start is None:
        return 0
    uses, results, last_text = read_turn(recs, start)
    # The Stop input carries the reply that just ended the turn; the transcript tail lags.
    reply = inp.get("last_assistant_message") or last_text
    if not reply:
        return 0

    ui_edit = any((u.get("name") in ("Edit", "Write", "MultiEdit")
                   and UI_FILE.search((u.get("input") or {}).get("file_path") or "")) for u in uses)
    driven = any(BROWSER_TOOL.search(u.get("name") or "") for u in uses)
    frames, width_ever_set = frames_of(uses, results)
    if not (ui_edit or driven or frames):
        return 0
    claimed = claimed_states(reply)
    if not claimed:
        return 0
    missing = [k for k in claimed if not covered(k, frames, width_ever_set)]

    sid = inp.get("session_id") or ""
    sid8 = (sid or "nosid")[:8]
    held = f"/tmp/claude-uistates-{sid8}"
    fired = f"/tmp/claude-uistates-fired-{sid8}"
    log = os.path.join(HERE, "warn-log.sh")

    def log_row(*args):
        env = {**os.environ, "CLAUDE_SESSION_ID": sid} if sid else os.environ
        subprocess.run(["bash", log, "--hook", "ui-states", *args], capture_output=True, env=env)

    def settle(heeded):
        log_row("--heed-of", f"ui-states:{sid8}", "--heeded", "true" if heeded else "false")
        try:
            os.remove(fired)
        except OSError:
            pass

    if inp.get("stop_hook_active") or not missing:
        if os.path.exists(fired):
            settle(not missing)
        return 0

    start_rec = recs[start]
    turn_key = hashlib.sha1((str(start_rec.get("uuid") or "") + json.dumps(start_rec.get("message"), sort_keys=True,
                                                                           default=str)).encode()).hexdigest()[:12]
    try:
        if open(held).read().strip() == turn_key:
            return 0
    except OSError:
        pass
    if os.path.exists(fired):
        settle(False)
    with open(held, "w") as f:
        f.write(turn_key)
    open(fired, "w").write("block")
    names = ", ".join(claimed[k] if isinstance(k, tuple) else k for k in missing)
    log_row("--action", "block", "--heeded", "unknown", "--detail", f"missing: {names}")
    lines = "\n".join(f"- {hint_for(k)}" for k in missing)
    print(json.dumps({"decision": "block", "reason":
        "[ui-states] The reply says these states look right, but this turn's tool log holds no frame read for them:\n"
        f"{lines}\n"
        "Take and read a frame for each, and make the frame say which state it is (a file name such as dark-375.png, "
        "or an emulate, resize or click step right before it); or write \"not looked at\" beside the state. "
        "This holds once. rules/ui-visual-verification.md. Mute: touch ~/.claude/.no-ui-states-gate"}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
