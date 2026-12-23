#!/usr/bin/env python3
"""Opens a local page a reply hands over, and holds the reply when a link on it is dead.

The case it stops: the owner was told a decision page was ready, and its main link
returned 404. The agent had read the log line that said so and passed it on as a side
note (mist-20261216-072626-90). A reader's first click is a check nobody has to
remember to make, so this makes it.

Stop hook. For up to three local pages named in the final reply (localhost, 127.0.0.1 or
an .html file) it reads the page and the pages it links to, and follows their links on
the same server: two steps, under ninety addresses, three seconds in all. A handed page that
builds its links in the browser is drawn first, in Playwright's own headless build, never
the owner's Chrome. A decision page's links are read from its config and it is never drawn. A page that does
not answer, or a link that gives 404, 410 or a server error, is listed back. It only
reads, and leaves alone any address that could do something (sign out, delete, run).

A reply that already says something is broken or switched off is left alone. Each dead
address is named once a session. Owner off-switch: hook-snooze.sh add handed-page.
Test: handed-page-stop.test.py
"""
import concurrent.futures as futures
import glob
import html
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hookpop  # noqa: E402

DECISIONS = os.environ.get("HANDED_PAGE_DECISIONS", os.path.expanduser("~/.claude/assets/decision-pages"))
SHELLS = os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-*/*/*headless*shell")
STATE = os.environ.get("HANDED_PAGE_STATE", "/tmp")
# Most addresses read at each step: the pages handed over, what they link to, what those link to.
PAGES, STEPS, SECONDS, ONE_READ = 3, (3, 25, 60), 3.0, 1.5
PAGE = re.compile(r"(?:https?://(?:localhost|127\.0\.0\.1)(?::\d+)?(?:/[^\s)\]>\"'`|*]*)?|file:///[^\s)\]>\"'`|*]+\.html?(?:#[^\s)\]>\"'`|*]*)?)", re.I)
# A decision page tells its server the owner has opened it as soon as it is drawn, so it is never drawn here.
DECISION = re.compile(r"https?://[^/]+/dp/([\w.-]+)/?(?:\?.*)?$")
HREF = re.compile(r"""<a\b[^>]*?\bhref\s*=\s*["']([^"'#][^"']*)["']""", re.I)
ACTS = re.compile(r"(log-?out|sign-?out|delete|remove|run|start|stop|restart|kill|clear|reset|toggle|approve|dismiss|send|undo)(?![a-z])", re.I)
SAID = re.compile(r"\b(40[34]|50\d|dead|broken|down|unreachable|not (?:running|up|loading|served|there)|isn.?t (?:running|up)"
                  r"|stopped|shut|(?:does|do|did)(?:n.?t| not) (?:load|open|answer|work)|removed|switched off|once (?:it|you))\b", re.I)


def read(url):
    """(problem or None, the page's text). A problem is a dead address, never a slow or guarded one."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme == "file":
        path = urllib.parse.unquote(parts.path)
        if not os.path.exists(path):
            return "no such file", ""
        if not re.search(r"\.html?$", path, re.I) or os.path.getsize(path) > 3_000_000:
            return None, ""
        with open(path, errors="replace") as f:
            return None, f.read()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "gcc-page-check"}), timeout=ONE_READ) as r:
            is_page = "html" in (r.headers.get("Content-Type") or "")
            return None, r.read(3_000_000).decode("utf-8", "replace") if is_page else ""
    except urllib.error.HTTPError as e:
        return (f"HTTP {e.code}", "") if e.code in (404, 410) or e.code >= 500 else (None, "")
    except urllib.error.URLError as e:
        return ("nothing answers there", "") if isinstance(e.reason, ConnectionRefusedError) else (None, "")
    except (OSError, ValueError):
        return None, ""


def drawn(url):
    """The page's text once its scripts have run, or "" when there is no headless build to draw it with."""
    shells = sorted(glob.glob(SHELLS), key=os.path.getmtime)
    if not shells:
        return ""
    try:
        return subprocess.run([shells[-1], "--headless", "--disable-gpu", "--virtual-time-budget=2500", "--dump-dom", url],
                              capture_output=True, text=True, errors="replace", timeout=8).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def config_links(url):
    """The local addresses in a decision page's config, as link tags: the page itself is drawn from that file."""
    m = DECISION.match(url)
    try:
        with open(os.path.join(DECISIONS, m.group(1), "config.json")) as f:
            return "".join(f'<a href="{html.escape(u.rstrip(".,;:"))}">' for u in PAGE.findall(f.read().replace("\\n", "\n")))
    except (OSError, AttributeError):
        return ""


def links(base, text):
    """The addresses a page links to on its own server, or beside it for a file. Safe to read, in page order."""
    here = urllib.parse.urlsplit(base)
    text = re.sub(r"<script\b.*?</script>|<template\b.*?</template>|<!--.*?-->", "", text, flags=re.S | re.I)
    found = []
    for raw in HREF.findall(text):
        raw = html.unescape(raw).strip()
        if "${" in raw or "{{" in raw:
            continue
        to = urllib.parse.urlsplit(urllib.parse.urljoin(base, raw))
        if to.scheme != here.scheme or to.netloc != here.netloc or ACTS.search(to.path + "?" + to.query):
            continue
        found.append(urllib.parse.urlunsplit((to.scheme, to.netloc, to.path or "/", to.query, "")))
    return list(dict.fromkeys(found))


def dead_links(pages):
    """[(address, problem, page it is on)] for the pages and two steps of links from them."""
    end, seen, dead = time.monotonic() + SECONDS, {}, []
    step = [(p.split("#")[0], None) for p in pages]
    pool = futures.ThreadPoolExecutor(12)
    try:
        for depth in range(3):
            step = list({u: (u, on) for u, on in reversed(step) if u not in seen}.values())[::-1][:STEPS[depth]]
            seen.update((u, on) for u, on in step)
            jobs = {pool.submit(read, u): (u, on) for u, on in step}
            following = {}
            try:
                for job in futures.as_completed(jobs, timeout=max(0.05, end - time.monotonic())):
                    (url, on), (problem, text) = jobs[job], job.result()
                    if problem:
                        dead.append((url, problem, on))
                    elif text and depth < 2:
                        text += config_links(url)
                        if on is None and url.startswith("http") and not DECISION.match(url) and "<script" in text and not links(url, text):
                            began = time.monotonic()
                            text = drawn(url)
                            end += time.monotonic() - began    # drawing has its own limit
                        following[url] = links(url, text)
            except futures.TimeoutError:
                break
            # Page order, so the newest entries of a long list are the ones read.
            step = list(dict.fromkeys((to, u) for u, _ in step for to in following.get(u, ())))
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    return dead


def main():
    if not hookpop.should_run():
        return 0
    try:
        inp = json.load(sys.stdin)
        reply, sid = inp.get("last_assistant_message") or "", inp.get("session_id") or ""
    except (ValueError, AttributeError):
        return 0
    if not reply or not sid or inp.get("stop_hook_active"):
        return 0
    prose = re.sub(r"```.*?```", "", reply, flags=re.S)
    pages = []
    for line in prose.split("\n"):
        if not SAID.search(PAGE.sub("", line)):
            pages += [m.group(0).rstrip(".,;:") for m in PAGE.finditer(line)]
    pages = list(dict.fromkeys(pages))[:PAGES]
    if not pages:
        return 0
    told_file = os.path.join(STATE, f"claude-handed-page-{sid[:8]}")
    try:
        told = set(open(told_file).read().split("\n"))
    except OSError:
        told = set()
    dead = [d for d in dead_links(pages) if d[0] not in told]
    if not dead:
        return 0
    if subprocess.run(["bash", os.path.join(HERE, "hook-snooze.sh"), "check", "handed-page"], capture_output=True, timeout=5).returncode == 0:
        return 0
    with open(told_file, "a") as f:
        f.write("".join(d[0] + "\n" for d in dead))
    subprocess.run(["bash", os.path.join(HERE, "warn-log.sh"), "--hook", "handed-page", "--action", "block", "--heeded", "unknown"],
                   capture_output=True, timeout=5)
    rows = "\n".join(f"- {url}: {problem}" + (f", linked from {on}" if on else "") for url, problem, on in dead[:8])
    more = f"\nand {len(dead) - 8} more" if len(dead) > 8 else ""
    print(json.dumps({"decision": "block", "reason": (
        f"[handed-page] The reply hands the owner a page with a dead address on it:\n{rows}{more}\nFix it and open it again, or say in "
        "the reply that it does not work yet. A fault you have seen on a page is yours to fix before you hand the page over, "
        "whoever made it. Each is named once a session. Owner off-switch: hook-snooze.sh add handed-page")}))
    return 0


if __name__ == "__main__":
    sys.stdout.flush()
    code = main()
    sys.stdout.flush()
    os._exit(code)   # a read still waiting on a slow server must not hold the turn
