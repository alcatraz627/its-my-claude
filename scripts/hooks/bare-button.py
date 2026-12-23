#!/usr/bin/env python3
"""Notice a boxed button with no colour of its own in the code an agent is about to write.

Reads a tool call on stdin and prints one line naming each such button; prints nothing when there is none.
Called by ui-brief-nudge.sh on every screen edit in a project that uses the Versable kit. The owner corrected
this look in at least 17 sessions across nine repos (July to December 2026), with the rule written down.

A button counts when it is kit `Button`, neutral (written or by default), and outline or solid. The cure the owner
asks for is the quiet look, so the line says that first. A box may stay with an icon and a tooltip.
"""
import json
import os
import re
import sys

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
            v = re.search(r"(\d+)\.(\d+)\.\d+", asked)
            return (int(v[1]), int(v[2])) if v else ()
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


def bare(src, spans, boxed_by_default=False):
    """[(line, label, what is missing)] for the bare buttons the given parts of the file touch."""
    wrapped = inside_tooltips(src)
    out = []
    for props, words, start, end in tags(src, "Button"):
        if not any(start < b and end > a for a, b in spans):
            continue
        if any(a <= start < b for a, b in wrapped):
            props = {**props, "tooltip": "wrapped"}
        lacks = missing(props, boxed_by_default, words)
        if lacks:
            label = props.get("content") or words or props.get("aria-label") or ""
            out.append((src.count("\n", 0, start) + 1, re.sub(r"\s+", " ", label)[:40].strip("\"'{}` "), lacks))
    return out


def main():
    d = json.load(sys.stdin)
    tool = d.get("tool_input") or {}
    file = tool.get("file_path") or ""
    if not file.endswith(CODE) or re.search(r"\.(test|spec|stories)\.", file):
        return
    version = pin(os.path.dirname(os.path.abspath(file)))
    if version is None:
        return
    src, spans = after(tool, file)
    found = bare(src, spans, bool(version) and version < (0, 6))
    if not found:
        return
    rows = "; ".join('line %d%s has no %s' % (n, ' "%s"' % label if label else "", " and no ".join(lacks)) for n, label, lacks in found[:6])
    more = " and %d more" % (len(found) - 6) if len(found) > 6 else ""
    print("BARE NEUTRAL BUTTON, the owner's most repeated UI correction: %s%s. A box with no colour is the look they reject: use variant=\"text\" with an Icon, "
          "shade on the one that matters most in its group, and the color of what it does. Only a box you can defend stays, with both an icon and a tooltip "
          "that adds to the label. Fix it in this edit, not later." % (rows, more))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, IndexError, KeyError, RecursionError):
        pass
