#!/usr/bin/env python3
"""Checks handed-page-stop: a reply that hands over a local page with a dead link on it is held, once."""
import http.server, json, os, subprocess, sys, tempfile, threading
os.environ["HOOK_TEST"] = "1"  # keeps real hooks fired here out of the live ledger

HOOK = os.environ.get("HANDED_PAGE_HOOK", os.path.join(os.path.dirname(os.path.abspath(__file__)), "handed-page-stop.py"))
tmp = tempfile.mkdtemp(prefix="handed-")
PAGES = {"/good": '<a href="/fine">a</a><a href="#top">b</a><a href="https://example.invalid/x">c</a><a href="/logout">d</a>', "/fine": "ok",
         "/bad": '<a href="/fine">a</a><a href="/gone">b</a>', "/deep": '<a href="/bad">list</a>', "/guarded": '<a href="/private">a</a>',
         "/drawn": '<script>document.body.innerHTML = "<a href=/gone>x</a>"</script>', "/dp/week/": "<script></script>", "/dp/fine/": "<script></script>",
         "/dp/seen/": "<script>fetch('/api/seen', {method: 'POST'})</script>"}
asked = []


class Site(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        asked.append(self.path)
        code = 200 if self.path in PAGES else 403 if self.path == "/private" else 404
        self.send_response(code)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(("<html><body>" + PAGES.get(self.path, "")).encode())

    do_POST = do_GET

    def log_message(self, *a):
        pass


site = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
threading.Thread(target=site.serve_forever, daemon=True).start()
AT = f"http://127.0.0.1:{site.server_port}"
for slug, to in (("week", "/dp/week/page.html"), ("fine", "/fine")):   # the recorded case: the write-up was never rendered
    os.makedirs(os.path.join(tmp, slug))
    json.dump({"intro": f"The full write-up: {AT}{to} ."}, open(os.path.join(tmp, slug, "config.json"), "w"))
os.makedirs(os.path.join(tmp, "seen"))
json.dump({"intro": "No links here."}, open(os.path.join(tmp, "seen", "config.json"), "w"))
passed = failed = 0


def check(name, want, reply, sid=None, active=False):
    global passed, failed
    r = subprocess.run([sys.executable, HOOK], capture_output=True, text=True, env=dict(os.environ, HANDED_PAGE_STATE=tmp, HANDED_PAGE_DECISIONS=tmp),
                       input=json.dumps({"last_assistant_message": reply, "session_id": sid or f"h{passed + failed:07d}", "stop_hook_active": active}))
    held = '"decision": "block"' in r.stdout
    good = r.returncode == 0 and held == (want is not None) and (not want or want in r.stdout)
    passed, failed = passed + good, failed + (not good)
    print(("  ok    " if good else "  FAIL  ") + name + ("" if good else f": {r.stdout}{r.stderr}"))


check("a page with a dead link is held, naming the link and where it is", f"/gone: HTTP 404, linked from {AT}/bad", f"The page is ready: {AT}/bad", sid="same")
check("the same dead link is named once a session", None, f"The page is ready: {AT}/bad", sid="same")
check("a dead link one page further in is found", "/gone: HTTP 404", f"Open [the list]({AT}/deep).")
check("a decision page whose write-up was never made is held", "/dp/week/page.html: HTTP 404", f"The decision page is ready: {AT}/dp/week/")
check("one whose write-up is there passes", None, f"The decision page is ready: {AT}/dp/fine/")
check("a decision page with no links passes", None, f"The decision page is ready: {AT}/dp/seen/")
check("and is not marked as opened by the owner", None, "nothing to open") if "/api/seen" not in asked else check("marked as opened", "", "x")
check("a page with every link alive passes", None, f"The page is ready: {AT}/good")
check("and no address that acts was opened", None, "nothing to open") if "/logout" not in asked else check("signed out while checking", "", "x")
check("a page behind a sign-in is not a dead one", None, f"Ready: {AT}/guarded")
check("a server that is not running is named", "nothing answers there", "It is up at http://127.0.0.1:9/ now.")
check("a reply that says it is broken passes", None, f"{AT}/bad still has a dead link, which I am fixing.")
check("so does one in a code block", None, f"```\n{AT}/bad\n```")
check("a missing file is named", "no such file", f"Report: file://{tmp}/none.html")
check("a turn already held is not held again", None, f"Ready: {AT}/bad", active=True)
check("a link the page builds in the browser is found", "/gone: HTTP 404", f"Ready: {AT}/drawn")
print(f"---- pass={passed} fail={failed}")
sys.exit(1 if failed else 0)
