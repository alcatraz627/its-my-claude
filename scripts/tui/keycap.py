#!/usr/bin/python3
"""Lets a terminal tool ask for a keyboard shortcut, and names shortcuts one way everywhere.

A terminal never sees ⌘ combinations or a modifier pressed alone, so `capture` opens a small window
that does (macOS only, no permission needed). A shortcut is written as ctrl+option+space, f6, or
right-option for one modifier alone. Guide: ~/.claude/conventions/tui-handbook.md §9.

# tui_keycap capture [TITLE]: ask for a key in a small window; prints its name, exit 1 when cancelled
# tui_keycap check NAME / show NAME: is this a usable global shortcut / the same shortcut as ⌃⌥Space

  keycap.py capture "Dictation key"     keycap.py check cmd+c     keycap.py show ctrl+option+space
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(HERE, "keycap.swift")
MODS = {"ctrl": "⌃", "option": "⌥", "shift": "⇧", "cmd": "⌘"}
ALIASES = {"control": "ctrl", "alt": "option", "opt": "option", "command": "cmd", "super": "cmd",
           "esc": "escape", "enter": "return", "backspace": "delete"}
# One modifier alone, by the physical key, so left and right can do different things.
BARE = {"left-ctrl": 59, "right-ctrl": 62, "left-option": 58, "right-option": 61,
        "left-shift": 56, "right-shift": 60, "left-cmd": 55, "right-cmd": 54, "fn": 63}
# macOS numbers keys by place on the keyboard, not by letter.
KEYS = {"a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9, "b": 11, "q": 12,
        "w": 13, "e": 14, "r": 15, "y": 16, "t": 17, "1": 18, "2": 19, "3": 20, "4": 21, "6": 22, "5": 23,
        "=": 24, "9": 25, "7": 26, "-": 27, "8": 28, "0": 29, "]": 30, "o": 31, "u": 32, "[": 33, "i": 34,
        "p": 35, "return": 36, "l": 37, "j": 38, "'": 39, "k": 40, ";": 41, "\\": 42, ",": 43, "/": 44,
        "n": 45, "m": 46, ".": 47, "tab": 48, "space": 49, "`": 50, "delete": 51, "escape": 53,
        "f1": 122, "f2": 120, "f3": 99, "f4": 118, "f5": 96, "f6": 97, "f7": 98, "f8": 100, "f9": 101,
        "f10": 109, "f11": 103, "f12": 111, "f13": 105, "f14": 107, "f15": 113, "f16": 106, "f17": 64,
        "f18": 79, "f19": 80, "f20": 90, "home": 115, "pageup": 116, "forward-delete": 117, "end": 119,
        "pagedown": 121, "left": 123, "right": 124, "down": 125, "up": 126}
# Shortcuts macOS or every app already uses; taking one breaks it everywhere.
TAKEN = {"cmd+" + k for k in "acvxzsqwnotpfhm"} | {"cmd+tab", "cmd+space", "cmd+`", "cmd+,", "shift+cmd+z",
         "shift+cmd+3", "shift+cmd+4", "shift+cmd+5", "ctrl+cmd+q", "ctrl+cmd+space"}


class BadKey(ValueError):
    """A shortcut that cannot be used, said in one plain sentence."""


def parse(name):
    """{"name", "code", "mods", "bare"} for a shortcut's name, in its one standard spelling."""
    text = (name or "").strip().lower()
    if text in BARE:
        return {"name": text, "code": BARE[text], "mods": [], "bare": True}
    parts = [ALIASES.get(p.strip(), p.strip()) for p in text.split("+")]
    *mods, key = parts
    unknown = [m for m in mods if m not in MODS]
    if unknown:
        raise BadKey(f"'{unknown[0]}' is not a modifier; use ctrl, option, shift or cmd")
    if key in MODS:
        raise BadKey(f"a modifier alone needs a side, such as right-{key}" if not mods else "a combination ends in a key, such as space")
    if key not in KEYS:
        raise BadKey(f"'{key}' is not a key name; write it like ctrl+option+space, f6 or right-option")
    mods = [m for m in MODS if m in mods]
    return {"name": "+".join(mods + [key]), "code": KEYS[key], "mods": mods, "bare": False}


def problem(name):
    """Why a shortcut should not be used everywhere, or "" when it is fine."""
    try:
        k = parse(name)
    except BadKey as e:
        return str(e)
    if k["name"] in TAKEN:
        return f"{show(name)} is already used by macOS or by most apps"
    last = k["name"].rsplit("+", 1)[-1]
    if not k["bare"] and not set(k["mods"]) - {"shift"} and not (last[0] == "f" and last[1:].isdigit()):
        return f"{show(name)} is a key you type with; add ctrl, option or cmd"
    return ""


def show(name):
    """A shortcut as macOS writes it: ⌃⌥Space, or "right ⌥" for one modifier alone."""
    k = parse(name)
    if k["name"] == "fn":
        return "fn"
    if k["bare"]:
        side, mod = k["name"].split("-")
        return f"{side} {MODS[mod]}"
    last = k["name"][len("+".join(k["mods"])) + 1:] if k["mods"] else k["name"]
    return "".join(MODS[m] for m in k["mods"]) + (last.upper() if len(last) == 1 else last.capitalize())


def name_of(pressed):
    """The name for what the window reported."""
    table = BARE if pressed["bare"] else KEYS
    key = next((n for n, code in table.items() if code == pressed["code"]), None)
    if key is None:
        raise BadKey("that key has no name here; choose another")
    return key if pressed["bare"] else "+".join([m for m in MODS if m in pressed["mods"]] + [key])


def helper():
    """The built window program. Built on first use, and again whenever its source changes."""
    with open(SOURCE, "rb") as f:
        stamp = hashlib.sha256(f.read()).hexdigest()[:12]
    folder = os.path.expanduser("~/.cache/gcc/keycap")
    built = os.path.join(folder, f"keycap-{stamp}")
    if not os.path.exists(built):
        os.makedirs(folder, exist_ok=True)
        part = f"{built}.{os.getpid()}"
        try:
            r = subprocess.run(["swiftc", "-O", "-o", part, SOURCE], capture_output=True, text=True)
        except FileNotFoundError:
            raise BadKey("the key window needs Apple's command line tools: xcode-select --install")
        if r.returncode:
            raise BadKey(f"the key window did not build: {r.stderr.strip()[:200]}")
        os.replace(part, built)
    return built


def capture(heading="Choose a shortcut"):
    """The name of the key the person pressed, or None when they cancelled. BadKey says why it could not ask."""
    if sys.platform != "darwin":
        raise BadKey("the key window is macOS only; type the name instead, such as ctrl+option+space")
    if os.environ.get("SSH_CONNECTION"):
        raise BadKey("the key window opens on the Mac's own screen; over SSH, type the name instead")
    r = subprocess.run([helper(), heading], capture_output=True, text=True)
    try:
        got = json.loads(r.stdout)
    except ValueError:
        raise BadKey("the key window closed without an answer")
    return None if got.get("cancelled") else name_of(got)


def main(argv):
    word, rest = (argv[0] if argv else ""), argv[1:]
    try:
        if word == "capture":
            name = capture(*rest[:1])
            if name is None:
                return 1
            print(name)
        elif word == "check" and rest:
            why = problem(rest[0])
            print(why or f"{show(rest[0])} is free to use")
            return 1 if why else 0
        elif word == "show" and rest:
            print(show(rest[0]))
        else:
            print(__doc__, file=sys.stderr if word not in ("-h", "--help") else sys.stdout)
            return 0 if word in ("-h", "--help") else 2
    except BadKey as e:
        print(f"keycap: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
