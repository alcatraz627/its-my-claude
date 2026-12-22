#!/usr/bin/python3
"""Turn a terminal screen with its colours into a picture, on a dark and on a light background.

A text copy of a screen cannot show whether the green key looks green, a dim note can be read, or a
drawn icon looks like the icon. This can. It reads what `tmux capture-pane -e -p` prints, and
smoke.sh --image calls it, so most callers never run it by hand.

# tui_screenshot PREFIX [dark|light] < SCREEN: writes PREFIX-dark.png and PREFIX-light.png, or the one named

  tmux capture-pane -e -p | picture.py /tmp/mytool

Needs Google Chrome, which draws the page out of sight in a profile of its own.
Exit: 0 written, 1 a picture could not be made, 2 wrong use.
"""
from __future__ import annotations

import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
# The sixteen colours, then the page and the plain text. Ordinary terminal defaults for each background.
DARK = ("#1d1f21 #cc6666 #b5bd68 #f0c674 #81a2be #b294bb #8abeb7 #c5c8c6 "
        "#666666 #d54e53 #b9ca4a #e7c547 #7aa6da #c397d8 #70c0b1 #eaeaea").split() + ["#282c34", "#ffffff"]
LIGHT = ("#24292f #cf222e #116329 #4d2d00 #0969da #8250df #1b7c83 #6e7781 "
         "#57606a #a40e26 #1a7f37 #633c01 #218bff #a475f9 #3192aa #8c959f").split() + ["#ffffff", "#1f2328"]
CODE = re.compile(r"\x1b\[([0-9;:]*)m|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[()][A-Z0-9]|\x1b\[[0-9;?]*[A-Za-ln-z]|[\x0e\x0f]")


def colour(n, sixteen):
    """One of the 256 numbered colours as #rrggbb."""
    if n < 16:
        return sixteen[n]
    if n < 232:
        n -= 16
        return "#%02x%02x%02x" % tuple(0 if v == 0 else 55 + 40 * v for v in (n // 36, n // 6 % 6, n % 6))
    return "#%02x%02x%02x" % ((8 + 10 * (n - 232),) * 3)


def restyle(style, codes, sixteen):
    """The style after one colour sequence. A style is a dict; an unset part is simply not in it."""
    numbers = [int(c) if c else 0 for c in re.split("[;:]", codes)] if codes else [0]
    i = 0
    while i < len(numbers):
        n = numbers[i]
        if n == 0:
            style = {}
        elif n in (1, 2, 3, 4, 7, 9):
            style = dict(style, **{{1: "bold", 2: "dim", 3: "italic", 4: "under", 7: "swap", 9: "strike"}[n]: True})
        elif n in (22, 23, 24, 27, 29, 39, 49):
            gone = {22: ("bold", "dim"), 23: ("italic",), 24: ("under",), 27: ("swap",), 29: ("strike",), 39: ("fg",), 49: ("bg",)}[n]
            style = {k: v for k, v in style.items() if k not in gone}
        elif n in (38, 48):
            part, kind = "fg" if n == 38 else "bg", numbers[i + 1] if i + 1 < len(numbers) else 0
            if kind == 5 and i + 2 < len(numbers):
                style, i = dict(style, **{part: colour(numbers[i + 2], sixteen)}), i + 2
            elif kind == 2 and i + 4 < len(numbers):
                style, i = dict(style, **{part: "#%02x%02x%02x" % tuple(numbers[i + 2:i + 5])}), i + 4
        elif 30 <= n <= 37 or 90 <= n <= 97:
            style = dict(style, fg=sixteen[n - 30 if n < 90 else n - 82])
        elif 40 <= n <= 47 or 100 <= n <= 107:
            style = dict(style, bg=sixteen[n - 40 if n < 100 else n - 92])
        i += 1
    return style


def css(style, page, ink):
    fg, bg = style.get("fg"), style.get("bg")
    if style.get("swap"):
        fg, bg = bg or page, fg or ink
    out = ["color:" + fg] if fg else []
    out += ["background:" + bg] if bg else []
    for name, rule in (("bold", "font-weight:700"), ("dim", "opacity:.55"), ("italic", "font-style:italic"),
                       ("under", "text-decoration:underline"), ("strike", "text-decoration:line-through")):
        out += [rule] if style.get(name) else []
    return ";".join(out)


def page(screen, palette):
    """The screen as a web page. The style carries over line ends, as it does in a terminal."""
    sixteen, (paper, ink) = palette[:16], palette[16:]
    style, rows = {}, []
    for line in screen.rstrip("\n").split("\n"):
        out, at = [], 0
        for m in list(CODE.finditer(line)) + [None]:
            text = line[at:m.start() if m else len(line)]
            if text:
                out.append('<span style="%s">%s</span>' % (css(style, paper, ink), html.escape(text)))
            if m:
                at = m.end()
                if m.group(1) is not None:
                    style = restyle(style, m.group(1), sixteen)
        rows.append("<div>%s</div>" % ("".join(out) or "&nbsp;"))
    return ('<!doctype html><meta charset="utf-8"><style>body{margin:0;padding:12px;background:%s;color:%s;'
            'font:13px/17px Menlo,monospace;white-space:pre}div{height:17px}span{display:inline-block;height:17px}</style>%s'
            % (paper, ink, "".join(rows)))


def draw(screen, palette, target):
    """Write one picture. Returns "" or a sentence saying why there is none."""
    plain = [CODE.sub("", line) for line in screen.rstrip("\n").split("\n")]
    wide, tall = max(map(len, plain)) * 7.83 + 24, len(plain) * 17 + 24
    folder = Path(tempfile.mkdtemp(prefix="tui-picture-"))
    try:
        (folder / "screen.html").write_text(page(screen, palette))
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--force-device-scale-factor=2",
                        "--user-data-dir=%s" % (folder / "profile"), "--window-size=%d,%d" % (wide + 1, tall),
                        "--screenshot=%s" % Path(target).resolve(), (folder / "screen.html").as_uri()],
                       capture_output=True, timeout=40)
    except (OSError, subprocess.TimeoutExpired) as e:
        return "Chrome could not draw it: %s" % e
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return "" if os.path.exists(target) else "Chrome drew nothing"


def main(argv):
    if len(argv) not in (1, 2) or argv[0].startswith("-") or argv[1:] not in ([], ["dark"], ["light"]):
        print(__doc__)
        return 0 if argv[:1] in (["-h"], ["--help"]) else 2
    screen, failed = sys.stdin.read(), 0
    if not screen.strip():
        print("picture: nothing to draw, the screen is empty", file=sys.stderr)
        return 1
    Path(argv[0]).resolve().parent.mkdir(parents=True, exist_ok=True)
    for name, palette in (("dark", DARK), ("light", LIGHT)):
        if argv[1:] and argv[1] != name:
            continue
        target = "%s-%s.png" % (argv[0], name)
        Path(target).unlink(missing_ok=True)   # an old picture must not pass for a new one
        problem = draw(screen, palette, target)
        print("picture: %s" % (problem or target), file=sys.stderr if problem else sys.stdout)
        failed |= bool(problem)
    return int(failed)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
