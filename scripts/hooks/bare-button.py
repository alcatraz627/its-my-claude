#!/usr/bin/env python3
"""Refuse a boxed button with no colour of its own in the code an agent is about to write, unless the button says why.

Reads a tool call on stdin and prints one line naming each such button. Exit 3 means refuse the edit; exit 0 with
text is only a note, for a button whose icon or look was left to the default. Called by ui-brief-nudge.sh on every
screen edit in a project that uses the Versable kit. The owner corrected this look in at least 17 sessions across
nine repos (July to December 2026), with the rule written down and, later, a note on the edit.

`bare-button.py stop` is the same check at the end of a turn, run by stop-arbiter.py, for files written through the
shell, which no edit hook sees. It sends the turn back once.

A button counts when it is a kit `Button` or `MenuButton`, neutral (written or by default), and outline without both
an icon and a tooltip, or solid at all. The way past is a reason of three words or more on the button itself:
`bareReason="..."`, or `/* canon: ... */` inside the tag on a kit older than 0.8.8. It costs a sentence on purpose:
"not to outright block altogether but to make a inconvenience for the agent to be lazy" (owner, 2026-12-23).
Mute: touch ~/.claude/.no-ui-brief-nudge
"""
import json
import os
import re
import subprocess
import sys
from collections import Counter

CODE = (".tsx", ".jsx")
NOTHING = r"(?:undefined|null|false|\"\"|''|``)"
KIT = "@versable-git/ui"


REGEX = re.compile(r"/(?![*/>])(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\n\[])+/")


def regex_end(src, i):
    """Where a regular expression that starts at `i` ends, None when this slash is a division, a comment or part of a tag."""
    before = src[max(0, i - 80):i].rstrip()
    if before and not re.search(r"(?:[(,=:\[!&|?{;]|=>|\breturn)$", before):
        return None
    m = REGEX.match(src, i)
    return m.end() - 1 if m else None


def value_end(src, i):
    """Index of the character that closes the string, template or braces opening at `i`."""
    opened = src[i]
    j = i + 1
    while j < len(src):
        c = src[j]
        if opened in "\"'`":
            if c == "\\":
                j += 1
            elif opened == "`" and src.startswith("${", j):
                j = value_end(src, j + 1)
            elif c == opened:
                return j
        elif c == "}":
            return j
        elif c == "/" and regex_end(src, j) is not None:
            j = regex_end(src, j)
        elif c in "{\"`" or (c == "'" and not re.match(r"\w", src[j - 1])):
            j = value_end(src, j)
        j += 1
    return len(src)


def unread(src):
    """The strings and comments of a file, as (start, end): a tag written inside one is not drawn."""
    spans, i = [], 0
    while i < len(src):
        c, two, end = src[i], src[i:i + 2], None
        if two == "/*":
            end = src.find("*/", i + 2)
        elif two == "//" and src[i - 1:i] != ":":
            end = src.find("\n", i + 2)
        elif c == "/" and regex_end(src, i) is not None:
            end = regex_end(src, i)
        elif c == "`":
            end = value_end(src, i)
        elif c == '"' or (c == "'" and not re.match(r"\w", src[i - 1:i])):
            end = value_end(src, i)
            # A quote mark in the words between two tags closes on no line of its own.
            if end == len(src) or "\n" in src[i:end]:
                end = None
        if end is not None:
            end = len(src) if end == -1 else end
            spans.append((i, end))
            i = end
        i += 1
    return spans


def can_be_nothing(value):
    """Whether a prop's value is, or can come out as, nothing: `""`, `{undefined}`, `{on ? "x" : undefined}`, `{on && "x"}`."""
    v = re.sub(r"([\"'`])((?:\\.|(?!\1)[^\\])*)\1", lambda m: "words" if m[2] else m[0], value)
    v = re.sub(r"^\{\s*|\s*\}$", "", v)
    return v == "" or bool(re.search(r"^%s$|[?:]\s*%s" % (NOTHING, NOTHING), v)) or ("&&" in v and "?" not in v)


def read_spread(text, props):
    """Add what a spread written out in place gives, `{...(big ? { size: "lg" } : {})}`. False when it cannot be read."""
    pair = r"([A-Za-z]\w*)\s*:\s*(\"[^\"]*\"|'[^']*'|[^,]+)"
    each, i = [], 0
    while i < len(text):
        # What a call gives back, or an object with a bare name in it, cannot be read here.
        if text[i] == "(" and re.search(r"[\w$)\]]\s*$", text[:i]):
            return False
        if text[i] in "\"'`":
            i = value_end(text, i)
        elif text[i] == "{":
            end, flat, j = value_end(text, i), "", i + 1
            # A function body or an object inside the object stands for one value.
            while j < end:
                inner = value_end(text, j) if text[j] in "\"'`{" else j
                flat += "0" if text[j] == "{" else text[j:inner + 1]
                j = inner + 1
            if re.search(r"[^\s,]", re.sub(pair, "", flat)):
                return False
            each.append({k: v.strip() for k, v in re.findall(pair, flat)})
            i = end
        i += 1
    if len(each) == 1 and re.search(r"&&|\|\||\?", text):
        each.append({})
    # The condition is kept, so props that change together can be read together.
    on = re.split(r"\?|&&|\|\|", re.sub(r"^[\s(]*\.\.\.[\s(]*", "", text))[0].strip()
    for key in {k for e in each for k in e}:
        props.setdefault(key, "{%s}" % each[0][key] if len(each) == 1 else "{%s ? %s}" % (on, " : ".join(e.get(key, "undefined") for e in each)))
    return bool(each)


def tags(src, name):
    """Every <name ...> tag: its props as written, its first words, and where it starts and ends."""
    hidden = unread(src)
    for m in re.finditer(r"<%s(?=[\s/>])" % name, src):
        if any(a < m.start() < b for a, b in hidden):
            continue
        props, i = {}, m.end()
        while i < len(src) and src[i] != ">":
            if src[i:i + 2] in ("/*", "//"):
                end = src.find("*/" if src[i + 1] == "*" else "\n", i + 2)
                i = len(src) if end == -1 else end + 2
                continue
            if src[i] == "{":
                end = value_end(src, i)
                if "..." in src[i:end] and not read_spread(src[i + 1:end], props):
                    props["..."] = "spread"
                i = end + 1
                continue
            key = re.match(r"[A-Za-z_][\w-]*", src[i:i + 80])
            if not key:
                i += 1
                continue
            i += key.end()
            equals = re.compile(r"\s*=\s*").match(src, i)
            if equals and equals.end() < len(src):
                end = value_end(src, equals.end())
                props[key.group()] = src[equals.end():end + 1]
                i = end + 1
            else:
                props[key.group()] = "true"
        words = "" if src[i - 1:i] == "/" else re.match(r"[^<]*", src[i + 1:]).group().strip()
        yield props, words, m.start(), i + 1


def two_sides(value):
    """`{on ? "a" : "b"}` or `{on && "a"}` as (condition, value when on, value when off); None for anything longer."""
    one = r"(\"[^\"]*\"|'[^']*'|[\w.]+)"
    v = (value or "").strip()
    m = re.fullmatch(r"\{\s*([^?:&|]+?)\s*\?\s*%s\s*:\s*%s\s*\}" % (one, one), v) or re.fullmatch(r"\{\s*([^?:&|]+?)\s*&&\s*%s\s*\}" % one, v)
    if not m:
        return None
    on, yes, no = m[1], m[2], m[3] if m.lastindex == 3 else "undefined"
    return (on[1:].strip(), no, yes) if on.startswith("!") else (on, yes, no)


def missing(props, boxed_by_default, words=""):
    """What a neutral boxed button lacks: a list, empty when it has both, None when it is not one."""
    # A toggle that is solid primary when on and plain text when off is judged once per state, never on a mix of the two.
    toggle = two_sides(props.get("variant"))
    if toggle:
        for side in (1, 2):
            now = {}
            for key, value in props.items():
                both = two_sides(value)
                if not both or both[0] != toggle[0]:
                    now[key] = value
                elif both[side] != "undefined":
                    now[key] = "{%s}" % both[side]
            lacks = missing(now, boxed_by_default, words)
            if lacks:
                return lacks
        return None
    variant = props.get("variant", '"solid"' if boxed_by_default and "..." not in props and not re.search("quiet|new|icon", props.get("presets", "")) else "")
    # Props spread in from elsewhere may bring all it needs.
    if "..." in props or not re.search("outline|solid", variant):
        return None
    preset = props.get("presets", props.get("preset", ""))
    colour = props.get("color")
    # A colour worked out elsewhere is taken as one; only a value that says neutral, or can be nothing, is not.
    if ("neutral" not in colour and not can_be_nothing(colour)) if colour else re.search("new|delete|save", preset):
        return None
    # Solid is the main action's, so no icon or tooltip makes up for a neutral one.
    if "solid" in props.get("variant", ""):
        return ["solid"]
    icon = not can_be_nothing(props["Icon"]) if "Icon" in props else re.search("new|add|edit|delete|save|download|back|refresh|rerun|copy", preset)
    own, rich, why = props.get("tooltip"), props.get("tooltipProps"), props.get("disabledReason", "")
    tip = (
        (own and not can_be_nothing(own))
        # Props written out in place count only when one of them is something to read.
        or (rich and (not re.match(r"\{\s*\{", rich) or re.search(r"\b(title|terms|render|footer)\b|\.\.\.", rich)))
        # A reason worked out at run time is empty while the button works, so only a written-out one counts.
        or re.fullmatch(r"""\{?["'][^"']+["']\}?""", why)
        or (not own and "content" not in props and not words and re.search("add|refresh|rerun", preset))
    )
    return [w for w, there in (("icon", icon), ("tooltip", tip)) if not there]


def pin(folder):
    """The kit version the nearest package.json asks for, () when it names none a number can be read from, None without the kit."""
    while folder != os.path.dirname(folder):
        try:
            with open(os.path.join(folder, "package.json")) as f:
                d = json.load(f)
        except (OSError, ValueError):
            d = {}
        asked = "workspace" if d.get("name") == KIT else {**d.get("devDependencies", {}), **d.get("dependencies", {})}.get(KIT)
        if asked:
            v = re.search(r"(\d+)\.(\d+)\.(\d+)", asked)
            return tuple(int(n) for n in v.groups()) if v else ()
        folder = os.path.dirname(folder)
    return None


def after(tool, file):
    """(the file as this call leaves it, the parts of it this call wrote)."""
    if tool.get("content") is not None:
        return tool["content"], [(0, len(tool["content"]))]
    try:
        with open(file, errors="replace") as f:
            src = f.read()
    except OSError:
        src = ""
    spans = []
    for e in tool.get("edits") or [tool]:
        old, new = e.get("old_string") or "", e.get("new_string") or ""
        at = src.find(old) if old else -1
        if at < 0:
            src, at = src + "\n" + new, len(src) + 1
        else:
            src = src[:at] + new + src[at + len(old):]
        spans.append((at, at + len(new)))
    return src, spans


def inside_tooltips(src):
    """(start, end) of what sits between each Tooltip's two tags: a button there has its tip from it."""
    edges = [(end, True) for _, _, _, end in tags(src, "Tooltip") if src[end - 2] != "/"]
    edges += [(m.start(), False) for m in re.finditer(r"</Tooltip\s*>", src)]
    spans, opened = [], []
    for at, start in sorted(edges):
        if start:
            opened.append(at)
        elif opened:
            spans.append((opened.pop(), at))
    # An edit can hold the opening tag alone.
    return spans + [(at, len(src)) for at in opened]


BUTTONS = ("Button", "MenuButton")
SKIP = re.compile(r"\.(test|spec|stories)\.|/(node_modules|dist|build|\.next|vendor|coverage|tests|__tests__|fixtures|scratchpad)/|/\.claude/output/")


def own_button(src, name="Button"):
    """Whether this file's button by that name is its own or comes from anywhere but the kit."""
    if re.search(r"\b(?:function|const|class)\s+%s\b" % name, src):
        return True
    return any(re.search(r"\b%s\b(?!\s+as\b)" % name, names) and not origin.startswith(KIT)
               for names, origin in re.findall(r"\bimport\s+(?:type\s+)?([^;\"']*?)\s*\bfrom\s*[\"']([^\"']+)[\"']", src))


def explained(tag):
    """Whether the button carries its reason: three words or more, or one worked out elsewhere."""
    m = re.search(r"\b(?:bareReason|data-canon-deviation)\s*[=:]\s*(?:\{\s*)?([\"'`])(.*?)\1|/[/*]\s*canon:\s*()([^*\n]+)", tag, re.S)
    return len((m[2] or m[4] or "").split()) >= 3 if m else bool(re.search(r"\bbareReason=\{\s*[A-Za-z_]", tag))


def judge(src, spans, version, before=""):
    """(buttons to refuse, buttons only to mention), each as (line, label, what is wrong), among those the given parts of the file touch.

    A tag that stood word for word in `before` is not this edit's doing; a second copy of it is."""
    wrapped = inside_tooltips(src)
    old = Counter(before[a:b] for name in BUTTONS for _, _, a, b in tags(before, name))
    refuse, mention = [], []
    for name in BUTTONS:
        # The app's own Button may still draw the kit's, so it is spoken of; its own menu button is left alone.
        if name != "Button" and own_button(src, name):
            continue
        for props, words, start, end in tags(src, name):
            tag = src[start:end]
            if old[tag] > 0:
                old[tag] -= 1
                continue
            if not any(start < b and end > a for a, b in spans) or explained(tag):
                continue
            if props.get("skeleton") in ("true", "{true}"):
                continue
            if any(a <= start < b for a, b in wrapped):
                props = {**props, "tooltip": "wrapped"}
            lacks = missing(props, bool(version) and version < (0, 6), words)
            into = refuse
            if not lacks and "..." not in props and "presets" not in props:
                # A kit that warns about these in the console says it here too, where an agent reads it.
                asks_look = version == () or version >= (0, 8, 8)
                lacks = [w for w, left in (("icon picked", "Icon" not in props), ("look picked", asks_look and "variant" not in props and "shade" not in props)) if left]
                into = mention
            if lacks:
                label = props.get("content") or words or props.get("aria-label") or ""
                into.append((src.count("\n", 0, start) + 1, re.sub(r"\s+", " ", label)[:40].strip("\"'{}` "), lacks))
    return refuse, mention


def rows(found):
    said = ['line %d%s %s' % (n, ' "%s"' % label if label else "", "is solid with no colour" if lacks == ["solid"] else "has no " + " and no ".join(lacks)) for n, label, lacks in found[:6]]
    return "; ".join(said) + (" and %d more" % (len(found) - 6) if len(found) > 6 else "")


def advice(version):
    reason = 'bareReason="..."' if version == () or version >= (0, 8, 8) else "/* canon: ... */ inside the tag"
    return ('Use variant="text" with an Icon, shade on the one that matters most in its group, and the color of what it does. Solid is only for the main action, '
            'in color="primary" or the colour of what it does. A neutral outline stays only with both an icon and a tooltip that adds to the label. '
            "If this one has to stay as it is, say why on the button in a few words: %s" % reason)


def on_edit(d):
    tool = d.get("tool_input") or {}
    file = tool.get("file_path") or ""
    if not file.endswith(CODE) or SKIP.search(file):
        return 0
    version = pin(os.path.dirname(os.path.abspath(file)))
    if version is None:
        return 0
    src, spans = after(tool, file)
    refuse, mention = judge(src, spans, version, read(file))
    if refuse:
        own = own_button(src)
        print("BARE NEUTRAL BUTTON%s, the owner's most repeated UI correction: %s. %s." % (", if this Button draws the kit's" if own else ", edit refused", rows(refuse), advice(version)))
        return 0 if own else 3
    if mention and not own_button(src):
        print('BUTTON LEFT TO ITS DEFAULT: %s. Pick an Icon (or Icon={null} on a Cancel), and say shade, variant="text", or solid primary.' % rows(mention))
    return 0


def read(file):
    try:
        with open(file, errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def git(root, *args):
    r = subprocess.run(["git", "-C", root, *args], capture_output=True, text=True, errors="replace", timeout=10)
    return r.stdout if r.returncode == 0 else ""


# Commands that write no file. Anything else a turn ran may have.
READS = re.compile(r"(?:\w+=\S+ )*(?:cat|ls|rg|grep|fd|find|head|tail|wc|jq|stat|diff|sed -n|git (?:-C \S+ )?(?:status|log|diff|show|branch|rev-parse|ls-files))\b[^>|;&]*")


def this_turn(transcript):
    """(when the last turn ended, every absolute path the tool calls since then name, what the calls that may write a file said).

    A background job's report arrives as a user row in the middle of a turn, so the last finished turn is the mark."""
    with open(transcript, "rb") as f:
        f.seek(0, os.SEEK_END)
        f.seek(max(0, f.tell() - 12_000_000))
        lines = f.read().decode("utf-8", "replace").split("\n")
    began, paths, wrote = "", set(), []
    for line in reversed(lines):
        try:
            row = json.loads(line)
        except ValueError:
            continue
        content = (row.get("message") or {}).get("content") if isinstance(row.get("message"), dict) else None
        began = row.get("timestamp") or began
        if row.get("subtype") == "stop_hook_summary":
            break
        if row.get("type") == "assistant":
            for b in content or []:
                if isinstance(b, dict) and b.get("type") == "tool_use":
                    given = b.get("input") or {}
                    paths.update(re.findall(r"/Users/[\w./@+-]+", json.dumps(given)))
                    if b.get("name") in ("Edit", "Write", "MultiEdit", "Agent", "Task") or (b.get("name") == "Bash" and not READS.fullmatch((given.get("command") or "").strip())):
                        wrote.append(json.dumps(given))
    return began, paths, "\n".join(wrote)


def on_stop(d):
    # Sent back once; a second stop goes through, so this never holds a turn for good.
    if d.get("stop_hook_active") or os.path.exists(os.path.expanduser("~/.claude/.no-ui-brief-nudge")):
        return
    began, paths, wrote = this_turn(d["transcript_path"])
    # A turn that only read files wrote none of what changed meanwhile: another session shares the checkout.
    if not began or not wrote:
        return
    import datetime
    since = datetime.datetime.fromisoformat(began.replace("Z", "+00:00")).timestamp()
    roots = set()
    for path in {d.get("cwd") or ""} | paths:
        while path and path != "/" and not os.path.exists(os.path.join(path, ".git")):
            path = os.path.dirname(path)
        if path and path != "/":
            roots.add(path)
    said, versions = [], []
    for root in sorted(roots):
        # Against the last commit from before the turn, so what the turn already committed still counts.
        base = git(root, "rev-list", "-1", "--before=%d" % since, "HEAD").strip()
        names = git(root, "diff", "--name-only", "-z", base or "HEAD", "--", "*.tsx", "*.jsx") + git(root, "ls-files", "-z", "-o", "--exclude-standard", "--", "*.tsx", "*.jsx")
        for name in {n for n in names.split("\0") if n}:
            file = os.path.join(root, name)
            if SKIP.search(file) or not os.path.exists(file) or os.path.getmtime(file) < since:
                continue
            version = pin(os.path.dirname(file))
            src = read(file)
            if version is None or own_button(src):
                continue
            refuse, _ = judge(src, [(0, len(src))], version, git(root, "show", "%s:%s" % (base or "HEAD", name)))
            if refuse:
                other = "" if os.path.basename(file) in wrote else " (none of your commands names this file: if another session is writing it, leave it)"
                said.append("%s %s%s" % (file, rows(refuse), other))
                versions.append(version)
    if said:
        print(json.dumps({"decision": "block", "reason": "[bare-button] Written this turn, the owner's most repeated UI correction:\n%s\n%s. Said once." % ("\n".join(said[:8]), advice(min(versions, key=lambda v: v or (9,))))}))
        log = os.path.expanduser("~/.claude/scripts/hooks/warn-log.sh")
        subprocess.run(["bash", log, "--hook", "bare-button-stop", "--action", "block", "--heeded", "unknown", "--detail", "%d files" % len(said)],
                       capture_output=True, env=dict(os.environ, CLAUDE_SESSION_ID=d.get("session_id") or ""))


if __name__ == "__main__":
    try:
        event = json.load(sys.stdin)
        sys.exit(on_stop(event) if sys.argv[1:] == ["stop"] else on_edit(event))
    except (OSError, ValueError, IndexError, KeyError, RecursionError, subprocess.SubprocessError):
        pass
