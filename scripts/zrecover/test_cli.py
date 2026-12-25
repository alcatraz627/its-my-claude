#!/usr/bin/env python3
"""Drives the zrecover CLI as a subprocess: exit codes, --json shapes, colour
gating, help size, error hints. Nothing here kills or pauses anything; state
writes go to a scratch copy of the suite's files.

Run: /usr/bin/python3 ~/.claude/scripts/zrecover/test_cli.py
"""
import json, os, subprocess, sys, tempfile, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from testlib import expect, finish  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
CLI = os.path.join(HERE, "zrecover.py")
PY = "/usr/bin/python3"


def run(*args, env=None):
    e = {**os.environ, "NO_COLOR": "", **(env or {})}
    e.pop("NO_COLOR", None)
    if env and "NO_COLOR" in env:
        e["NO_COLOR"] = env["NO_COLOR"]
    return subprocess.run([PY, CLI, *args], capture_output=True, text=True, env=e)


# help and version
r = run()
expect("bare invocation prints help, exit 0", r.returncode == 0 and "USAGE" in r.stdout and "EXAMPLES" in r.stdout)
expect("help fits in 60 lines", len(r.stdout.splitlines()) <= 60)
expect("help has no ANSI when piped", "\033[" not in r.stdout)
r = run("--version")
expect("--version prints name and version", r.returncode == 0 and r.stdout.startswith("zrecover "))
r = run("help", "crash")
expect("help topic works", r.returncode == 0 and "restore" in r.stdout)
r = run("help", "nope")
expect("unknown help topic: exit 2 with the topic list", r.returncode == 2 and "topics:" in r.stderr)

# errors propose the fix
r = run("bogus")
expect("unknown command: exit 2 and a hint", r.returncode == 2 and "zrecover" in r.stderr)
r = run("stat")
expect("near-miss suggests the command", r.returncode == 2 and "status" in r.stderr)
r = run("explain")
expect("explain without args: usage, exit 2", r.returncode == 2 and "usage" in r.stderr)
r = run("explain", "zzz-no-such-process-zzz")
expect("explain with no match: exit 1 and a pointer", r.returncode == 1 and "zrecover top" in r.stderr)
r = run("revoke", "nope")
expect("revoke unknown id: exit 1, points at grants", r.returncode == 1 and "zrecover grants" in r.stderr)
r = run("top", "--by", "disk")
expect("bad --by value: exit 2", r.returncode == 2)
# No --open here: if the check ever broke, restore would only list, never open tabs.
r = run("restore", "--dry-runn")
expect("a mistyped restore flag is refused: exit 2", r.returncode == 2 and "--dry-runn" in r.stderr)
r = run("explain", "-zsh")
expect("a dash-led name is an argument, not an option", "unknown option" not in r.stderr)
r = run("restore", "--dry")
expect("--dry is accepted as --dry-run", "unknown option" not in r.stderr)
r = run("status", "--nope")
expect("unknown flag on a subcommand: exit 2", r.returncode == 2)
r = run("top", "-n", "3", "--json")
expect("known flags still pass", r.returncode == 0)

r = run("bogus", "--json")
expect("a refusal under --json is one JSON object", r.returncode == 2 and json.loads(r.stdout or "{}").get("ok") is False)

# --json shapes
r = run("status", "--json")
d = json.loads(r.stdout)
expect("status --json has readings, daemon, grants, top lists",
       all(k in d for k in ("readings", "daemon", "grants", "top_mem", "top_cpu")))
expect("status --json readings carry pressure and load_ratio", "pressure_name" in d["readings"] and "load_ratio" in d["readings"])
r = run("top", "--json", "-n", "3")
d = json.loads(r.stdout)
expect("top --json -n 3 returns 3 rows with verdicts", len(d) == 3 and all("class" in p for p in d))
r = run("rules", "--json")
d = json.loads(r.stdout)
expect("rules --json has globals, rules, protected", all(k in d for k in ("globals", "rules", "protected")))
r = run("plan", "--json")
expect("plan --json has a would list", isinstance(json.loads(r.stdout).get("would"), list))
child = subprocess.Popen([PY, "-c", "import time; time.sleep(30)", "zrecover-cli-test-child"])
r = run("explain", str(child.pid), "--json")
d = json.loads(r.stdout)
expect("explain --json on a python child: the servers rule with limits",
       d and d[0]["class"] == "rule" and d[0]["rule"] == "servers" and d[0]["limits"]["kill_proc_gb"] == 8)
r = run("explain", "zrecover-cli-test-child", "--json")
expect("explain by name finds the child and not the CLI itself", r.returncode == 0 and [x["pid"] for x in json.loads(r.stdout)] == [child.pid])
child.kill()
child.wait()
r = run("explain", "reaper.py", "--json")
expect("explain --json: the daemon is protected", r.returncode == 0 and all(x["class"] == "protected" for x in json.loads(r.stdout)))
r = run("sessions", "--json")
expect("sessions --json has a sessions list", isinstance(json.loads(r.stdout).get("sessions"), list))
r = run("screens", "--json")
expect("screens --json is a list", isinstance(json.loads(r.stdout), list))
r = run("config", "show", "--json")
d = json.loads(r.stdout)
expect("config show --json has effective + overrides + path", all(k in d for k in ("effective", "overrides", "path")))
r = run("daemon", "status", "--json")
expect("daemon status --json has loaded/alive/fresh", all(k in json.loads(r.stdout) for k in ("loaded", "alive", "fresh")))
r = run("doctor", "--json")
d = json.loads(r.stdout)
expect("doctor --json lists checks with fix hints", d["checks"] and all("fix" in c for c in d["checks"]))
expect("doctor exit code mirrors ok", (r.returncode == 0) == d["ok"])
with tempfile.NamedTemporaryFile("w", suffix=".jsonl") as f:
    import zrecover as z  # noqa: E402
    day = time.mktime(time.strptime("2026-12-25T14:00:00", "%Y-%m-%dT%H:%M:%S"))
    f.write('{"ts": "2026-12-25T09:00:00", "action": "start"}\n{"ts": "2026-12-25T14:20:30", "action": "start"}\n')
    f.flush()
    expect("a start just after the desktop appears counts, an hour later does not, and neither does one before the restart",
           z.started_at_login(f.name, day, day + 1200) is True and z.started_at_login(f.name, day, day - 3000) is False
           and z.started_at_login(f.name, day + 7200, day + 7300) is None)
expect("nothing here raises the password prompt", "sfl" + "tool" not in open(z.__file__).read())

# config set/unset round-trip on a scratch config file
scratch = tempfile.mkdtemp(prefix="zrecover-cli-")
cfgpath = os.path.join(scratch, "config.json")
# point the CLI at the scratch config by running reaper with a patched CONFIG via env? There is no env knob on purpose,
# so exercise the validators through the module directly.
import reaper  # noqa: E402
reaper.CONFIG = cfgpath
import zrecover  # noqa: E402
try:
    zrecover.cmd_config(["set", "kill_proc_gb", "20"])
    expect("config set writes the override", json.load(open(cfgpath))["kill_proc_gb"] == 20)
    try:
        zrecover.cmd_config(["set", "kill_proc_gb", "lots"])
        expect("config set rejects a wrong type", False)
    except SystemExit as e:
        expect("config set rejects a wrong type (exit 2)", e.code == 2)
    try:
        zrecover.cmd_config(["set", "no_such_key", "1"])
        expect("config set rejects an unknown key", False)
    except SystemExit as e:
        expect("config set rejects an unknown key (exit 2)", e.code == 2)
    zrecover.cmd_config(["unset", "kill_proc_gb"])
    expect("config unset removes the override", "kill_proc_gb" not in json.load(open(cfgpath)))
    zrecover.cmd_protect(["add", "TestApp"])
    expect("protect add lands in the override file", "TestApp" in json.load(open(cfgpath))["protected"])
    zrecover.cmd_protect(["rm", "TestApp"])
    expect("protect rm removes it", "TestApp" not in json.load(open(cfgpath))["protected"])

    # Grants, on a scratch file so this never touches the running daemon's.
    reaper.GRANTS = os.path.join(scratch, "grants.json")
    zrecover.cmd_allow(["--match", "someapp", "--class", "slow-only", "--for", "1h"])
    g = json.load(open(reaper.GRANTS))[0]
    expect("allow --class writes a class grant with no gb", g["class"] == "slow-only" and "gb" not in g and g["until"] > time.time())
    zrecover.print_grants(zrecover.active_grants())
    zrecover.cmd_revoke(["all"])
    zrecover.cmd_allow(["--match", "someapp", "--gb", "20", "--for", "1h"])
    g = json.load(open(reaper.GRANTS))[0]
    expect("allow --gb still writes a memory grant", g["gb"] == 20 and "class" not in g)
    zrecover.cmd_revoke(["all"])
    for bad, why in ((["--match", "x", "--class", "nope"], "an unknown class"),
                     (["--match", "x", "--class", "protected", "--gb", "5"], "both --gb and --class"),
                     (["--match", "x"], "neither --gb nor --class"),
                     (["--class", "protected"], "no target"),
                     (["--match", "x", "--gb", "5"], "a one-letter --match"),
                     (["--match", ".*", "--gb", "5"], "a catch-all --match")):
        try:
            zrecover.cmd_allow(bad)
            expect(f"allow refuses {why}", False)
        except SystemExit as e:
            expect(f"allow refuses {why} (exit 2)", e.code == 2)
    expect("refused grants wrote nothing", json.load(open(reaper.GRANTS)) == [])

    # a damaged overrides file is never read as empty and written over
    with open(cfgpath, "w") as f:
        f.write('{"protected": ["Finder", "Dock"')
    damaged = open(cfgpath).read()
    for what, call in (("protect add", lambda: zrecover.cmd_protect(["add", "X"])),
                       ("config set", lambda: zrecover.cmd_config(["set", "kill_proc_gb", "20"])),
                       ("profile clear", lambda: zrecover.cmd_profile(["clear"]))):
        try:
            call()
            expect(f"{what} on a damaged config refuses", False)
        except SystemExit as e:
            expect(f"{what} on a damaged config refuses (exit 1), names the file, leaves it as it was",
                   e.code == 1 and open(cfgpath).read() == damaged)
finally:
    for n in os.listdir(scratch):
        os.remove(os.path.join(scratch, n))
    os.rmdir(scratch)

# a typed value that is not a number or a time is a usage error, never a traceback
# (each of these stops before it writes anything)
for args, why in ((("top", "-n", "abc"), "top -n abc"), (("top", "-n", "0"), "top -n 0"),
                  (("allow", "--match", "x", "--gb", "abc"), "allow --gb abc"),
                  (("allow", "--match", "x", "--gb", "-3"), "allow --gb -3"),
                  (("allow", "--pid", "abc", "--gb", "1"), "allow --pid abc"),
                  (("restore", "--reconstruct", "--before", "nonsense"), "restore --before nonsense"),
                  (("restore", "--reconstruct", "--hours", "abc"), "restore --hours abc"),
                  (("log", "-n", "abc"), "log -n abc")):
    r = run(*args)
    expect(f"{why}: exit 2 and a sentence, no traceback", r.returncode == 2 and "Traceback" not in r.stderr and r.stderr.startswith("zrecover:"))
r = run("status", "-h")
expect("status -h shows the status line, not the whole page", r.returncode == 0 and "readings, daemon" in r.stdout and "EXAMPLES" not in r.stdout)

# end asks first. The session here is a plain sleep that find_session is told about; the holder
# socket does not exist, so a confirmed end falls back to SIGHUP, which is what we watch for.
import client  # noqa: E402


def lone_sleeper():
    """A sleep whose parent has exited, so it is not our child and leaves no zombie."""
    p = subprocess.Popen(["sh", "-c", "sleep 60 & echo $!"], stdout=subprocess.PIPE, text=True)
    pid = int(p.stdout.readline())
    p.wait()
    return pid


def pid_alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


sleeper = lone_sleeper()
client.find_session = lambda want: {"pid": sleeper, "alias": "cli-test", "cwd": "/tmp", "sock": "/nonexistent/zr.sock"}
real_isatty = client.os.isatty
client.os.isatty = lambda fd: False
try:
    client.end_session([str(sleeper)])
    expect("end with no terminal and no -y is refused", False)
except SystemExit as e:
    expect("end with no terminal and no -y is refused (exit 1), session untouched", e.code == 1 and pid_alive(sleeper))
import io, contextlib  # noqa: E402
with contextlib.redirect_stdout(io.StringIO()) as cap:
    client.end_session([str(sleeper), "--dry-run"])
expect("end --dry-run says what it would end and ends nothing", "would end session" in cap.getvalue() and pid_alive(sleeper))
try:
    client.end_session(["-x"])
    expect("end refuses an unknown option", False)
except SystemExit as e:
    expect("end refuses an unknown option (exit 2)", e.code == 2 and pid_alive(sleeper))
with contextlib.redirect_stdout(io.StringIO()):
    client.end_session([str(sleeper), "-y"])
time.sleep(0.3)
expect("end -y ends it (the refusals above were not just a broken end)", not pid_alive(sleeper))
client.os.isatty = real_isatty

# the resume command restore prints and opens: ids are quoted, and a missing folder means home
import sessions as sess  # noqa: E402
evil = "abc; touch /tmp/zrecover-pwned-by-test"
cmd = sess.resume_command("/tmp", evil)
shown = subprocess.run(["bash", "-c", 'zrecover() { for a in "$@"; do echo "[$a]"; done; }; ' + cmd],
                       capture_output=True, text=True).stdout.splitlines()
expect("a session id with a shell metacharacter reaches zrecover as one argument", shown == ["[run]", "[claude]", "[--resume]", f"[{evil}]"])
expect("and nothing in it ran", not os.path.exists("/tmp/zrecover-pwned-by-test"))
expect("no folder means cd ~, which the shell expands", sess.resume_command(None, "abc123").startswith("cd ~ &&"))
home_out = subprocess.run(["bash", "-c", "zrecover() { pwd; }; " + sess.resume_command(None, None)], capture_output=True, text=True,
                          cwd="/").stdout.strip()
expect("and it lands in the home folder", os.path.realpath(home_out) == os.path.realpath(os.path.expanduser("~")))

# pause file with expiry, on a scratch path
reaper.PAUSE_FILE = os.path.join(tempfile.gettempdir(), "zrecover-cli-pause")
zrecover.cmd_pause(["--for", "1h"])
expect("pause --for writes an expiry", reaper.paused_until() is not None and reaper.paused_until() != float("inf"))
zrecover.cmd_resume([])
expect("resume clears it", reaper.paused_until() is None)
with open(reaper.PAUSE_FILE, "w") as f:
    f.write("1")
expect("an expired pause file reads as not paused and is removed",
       reaper.paused_until() is None and not os.path.exists(reaper.PAUSE_FILE))

# mine, on scratch files, with a daemon that is only said to be there
keep = (reaper.MINE, reaper.ROOT, reaper.read_state, zrecover.daemon_state)
with tempfile.TemporaryDirectory() as d:
    reaper.MINE, reaper.ROOT = os.path.join(d, "mine.json"), d
    reaper.read_state = lambda: {"mine": {"game": None, "slowed": 3}}
    zrecover.daemon_state = lambda: {"alive": True}

    def mine(*words):
        said = io.StringIO()
        sys.argv = ["zrecover", "mine", *words]
        with contextlib.redirect_stdout(said):
            zrecover.cmd_mine(list(words))
        return said.getvalue().strip()

    state = lambda: json.loads(mine("--json"))
    expect("asking for the state claims nothing", state() == {"on": False, "why": None, "from": None, "until": None, "booked": None, "slowed": 0})
    mine()
    expect("mine holds until it is turned off, and counts the jobs", state()["on"] and state()["until"] is None and state()["slowed"] == 3)
    mine("1h")
    expect("a second one takes the first one's place", 3590 < state()["until"] - time.time() <= 3600)
    mine("1h", "--at", "22:00")
    got = state()
    expect("one booked for later stands beside it", got["on"] and got["booked"]["until"] - got["booked"]["from"] == 3600 and got["booked"]["from"] > time.time())
    mine("off")
    expect("off ends the one that holds and keeps the booking", not state()["on"] and state()["booked"])
    expect("off again takes the booking away", mine("off") == "Off" and state()["booked"] is None)
    for bad, code in ((["soon"], 2), (["1h", "--at", "25:00"], 2), (["1h", "2h"], 2), (["0m"], 2)):
        try:
            mine(*bad)
            expect(f"mine {' '.join(bad)} is refused", False)
        except SystemExit as e:
            expect(f"mine {' '.join(bad)} is refused, and claims nothing", e.code == code and not state()["on"] and state()["booked"] is None)
    zrecover.daemon_state = lambda: {"alive": False}
    try:
        mine("1h")
        expect("with no daemon a claim is refused", False)
    except SystemExit as e:
        expect("with no daemon a claim is refused", e.code == 1 and not state()["on"])
reaper.MINE, reaper.ROOT, reaper.read_state, zrecover.daemon_state = keep

# screens: a wrap record left by a session that is gone is not called live
import zrecover  # noqa: E402
keep = (reaper.SCREENS, reaper.WRAPS, reaper.SESSIONS)
with tempfile.TemporaryDirectory() as d:
    reaper.SCREENS, reaper.WRAPS, reaper.SESSIONS = os.path.join(d, "screens"), os.path.join(d, "wraps"), os.path.join(d, "s.json")
    os.makedirs(reaper.SCREENS)
    os.makedirs(reaper.WRAPS)
    gone = subprocess.Popen(["true"])
    gone.wait()
    for pid in (gone.pid, os.getpid()):
        open(os.path.join(reaper.SCREENS, "%d.txt" % pid), "w").close()
        with open(os.path.join(reaper.WRAPS, "%d.json" % pid), "w") as f:
            json.dump({"pid": pid, "split": True}, f)
    seen = {s["pid"]: (s["live"], s["detached"]) for s in zrecover.screens_list()}
    expect("screens: a dead process is neither live nor detached", seen[gone.pid] == (False, False) and seen[os.getpid()] == (True, True))
    reaper.prune_wraps()
    expect("the reaper drops the dead wrap record and keeps the live one", sorted(os.listdir(reaper.WRAPS)) == ["%d.json" % os.getpid()])
reaper.SCREENS, reaper.WRAPS, reaper.SESSIONS = keep

# daemon: macOS may take 30 s to start the new one, and a restart must neither call that dead nor report the old one
import contextlib, io  # noqa: E402
calls, ticks = [], []


def fake_launchctl(*args):
    calls.append(args[0])
    return subprocess.CompletedProcess(args, 0, "", "")


def fake_state():
    """The old daemon (pid 1) until launchd is asked for a restart, then nothing for a while, then pid 2."""
    if not calls:
        return {"state": {"pid": 1}, "alive": True, "fresh": True}
    ticks.append(1)
    return {"state": {"pid": 1 if len(ticks) < 4 else 2}, "alive": len(ticks) == 1 or len(ticks) >= 4, "fresh": True}


def daemon(sub):
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        zrecover.cmd_daemon([sub])
    return said.getvalue()


held = (zrecover.launchctl, zrecover.daemon_state)
zrecover.launchctl, zrecover.daemon_state = fake_launchctl, fake_state
expect("daemon restart waits for the new daemon and names it", "restarted, pid 2" in daemon("restart") and len(ticks) == 4)
calls.clear()
expect("daemon start leaves a running daemon alone", "already running, pid 1" in daemon("start") and calls == [])
zrecover.daemon_state = lambda: {"state": None, "alive": False, "fresh": False}
said = daemon("status")
expect("a loaded daemon between starts reads as starting, not dead", "starting" in said and "no live daemon" not in said)
zrecover.launchctl, zrecover.daemon_state = held

finish()
