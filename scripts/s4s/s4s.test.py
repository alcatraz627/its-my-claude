"""Checks who gets the screen and when, on a made-up clock, then one whole turn through the real command.

The whole turn uses a stand-in listener and a stand-in claude-ipc, so no real input is made and nobody is messaged.
Run: python3 ~/.claude/scripts/s4s/s4s.test.py
"""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "zrecover"))
from testlib import expect, finish  # noqa: E402

loader = importlib.machinery.SourceFileLoader("s4s", os.path.join(HERE, "s4s"))
spec = importlib.util.spec_from_loader("s4s", loader)
s = importlib.util.module_from_spec(spec)
loader.exec_module(s)

T = 1_000_000.0


def refused(do):
    try:
        do()
    except s.Refused as e:
        return str(e)
    return ""


CLASH = {("screen", "still"), ("apps", "screen"), ("emulator", "heavy,emulator"), ("mic,screen", "mic"), ("mic", "speaker"), ("webcam", "webcam")}
APART = {("heavy", "heavy"), ("screen", "emulator"), ("screen", "heavy"), ("screen", "mic,speaker"), ("mic", "webcam"), ("speaker", "webcam"), ("unlocked", "unlocked"), ("whole,heavy", "whole,screen")}


def person(here=False, last=T - 9999):
    return {"here": here, "last": last, "locked": False}


def desk(*names, secs=600, here=False, needs=None):
    """A state with these agents waiting, in order, and nobody at the counter."""
    state = {**s.fresh(), "owner": person(here)}
    for n, name in enumerate(names, 1):
        s.ask(state, name, n, secs, "test", T - 60, needs=(needs or {}).get(name, "screen").split(","))
    return state


def who(notes):
    return [w for w, _ in notes]


def run(state, t, dead=()):
    return s.step(state, t, lambda pid: pid not in dead)


def held(secs=600):
    state = desk("lm", "dream", secs=secs)
    run(state, T)
    s.take(state, "lm", T)
    return state




# The owner.
o = person(here=True, last=T)
s.tick(o, T + 299)
early = o["here"]
s.tick(o, T + 300)
expect("five minutes without input is away, and not a second sooner", early and not o["here"])
for i in range(40):
    s.sense(o, "move", T + 400 + i / 2)
expect("a mouse moved for 20 seconds does not bring an away owner back, and is kept as a nudge", not o["here"] and o["nudge"] == T + 419.5)
for i in range(6):
    s.sense(o, "act", T + 500 + i)
at_five = o["here"]
s.sense(o, "act", T + 505.5)
expect("typing for over five seconds does, and exactly five does not", not at_five and o["here"])
o = person()
for t in (0, 1, 6, 7, 12, 13):
    s.sense(o, "act", T + t)
expect("separate short bursts do not add up to being back", not o["here"])
o = person(here=True, last=T)
s.tick(o, T + 5000, busy="zoom.us")
expect("a call that keeps the screen on counts as here, however long the hands are still", o["here"])
o = person()
s.sense(o, "act", T)
s.tick(o, T + 20, busy="zoom.us", joined=True)
alone = person()
s.tick(alone, T + 20, busy="zoom.us", joined=True)
expect("a click and then a call is the owner joining it, and a call with nobody at the keys is not", o["here"] and not alone["here"])

# Turns.
state = desk("lm", "dream", here=True)
expect("nobody is offered the screen while the owner is here", run(state, T) == [] and not state["offers"])
state["owner"]["here"] = False
told = run(state, T)
expect("once they are away the first in the queue is told, and only the first", who(told) == ["lm"] and run(state, T + 1) == [])
expect("the second cannot jump in", "not your turn" in refused(lambda: s.take(state, "dream", T)))
s.take(state, "lm", T)
expect("a turn runs from when it is taken", state["slots"][0]["end"] == T + 600 and [e["who"] for e in state["queue"]] == ["dream"])
expect("the end cannot move early in the turn", "Too early" in refused(lambda: s.extend(state, "lm", 120, T + 500)))
s.extend(state, "lm", 120, T + 545)
expect("in the last tenth it can", state["slots"][0]["end"] == T + 720)
expect("but never past the longest turn", "at most" in refused(lambda: s.extend(state, "lm", 1200, T + 700)))
told = run(state, T + 720)
expect("at the end the holder is told to stop and the next agent gets its offer", who(told) == ["lm", "dream"] and not state["slots"])

state = held()
told = run(state, T + 5, dead={1})
expect("a holder that died frees the screen for the next", not state["slots"] and who(told) == ["dream"])

state = held()
state["owner"]["here"] = True
told = run(state, T + 100)
expect("the owner coming back ends the turn and offers it to nobody", who(told) == ["lm"] and not state["slots"] and not state["offers"])
expect("the holder that was cut off is first again, for the time it had left", state["queue"][0]["who"] == "lm" and state["queue"][0]["secs"] == 500)
expect("and it is told why it no longer holds the screen", "owner is back" in refused(lambda: s.mine(state, "lm")))

state = held()
state["owner"]["locked"] = True
run(state, T + 1)
expect("a locked screen ends the turn", not state["slots"])
state = desk("lm")
del state["owner"]["locked"]
expect("nothing is handed out before the listener has reported once", run(state, T) == [])

# Not now.
state = desk("lm", "dream")
run(state, T)
expect("a snooze is five minutes at most", "At most" in refused(lambda: s.snooze(state, "lm", 301, T)))
s.snooze(state, "lm", 120, T)
expect("while one snoozes the next is offered the screen", who(run(state, T + 1)) == ["dream"])
s.release(state, "dream", T + 2)
expect("the one that snoozed is asked again when its time is up", run(state, T + 60) == [] and who(run(state, T + 121)) == ["lm"])
expect("and cannot snooze the same turn twice", "already" in refused(lambda: s.snooze(state, "lm", 60, T + 122)))
state = desk("lm", "dream", "sm")
run(state, T)
s.down(state, "lm", 1)
expect("moving down lets one agent go first", [e["who"] for e in state["queue"]] == ["dream", "lm", "sm"])
state = desk("lm", "dream")
run(state, T)
told = run(state, T + 300)
expect("an offer nobody answers goes to the next, and the silent one goes last", who(told) == ["lm", "dream"] and [e["who"] for e in state["queue"]] == ["dream", "lm"])
expect("a turn is thirty minutes at most", "at most" in refused(lambda: s.ask(desk(), "lm", 1, 1801, "x", T)))

# What a turn needs.
both = lambda pair: [x.split(",") for x in pair]  # noqa: E731
expect("needs that share the desk, the sound, the webcam or the emulator clash, either way round",
       all(s.clash(*both(p)) and s.clash(*both(p[::-1])) for p in CLASH))
expect("and the others do not", not any(s.clash(*both(p)) for p in APART))
state = desk("lm", "clanky", "dream", "sb", needs={"clanky": "heavy", "sb": "heavy"})
expect("heavy jobs start beside each other and a screen job, and a second screen job waits", who(run(state, T)) == ["lm", "clanky", "sb"])
state = desk("clanky", "lm", here=True, needs={"clanky": "heavy"})
expect("a job that never touches the desk does not wait for the owner to leave", who(run(state, T)) == ["clanky"])
s.take(state, "clanky", T)
state["owner"].update(here=True, locked=True)
expect("nor does it stop when they come back or lock the screen", run(state, T + 10) == [] and s.mine(state, "clanky"))
state = desk("a", "b", "c", needs={"a": "emulator", "b": "emulator,screen", "c": "screen"})
run(state, T)
s.take(state, "a", T)
expect("the one kept out by somebody else is not overtaken by those behind it", run(state, T + 1) == [])
expect("and is told who is ahead and for how long", s.ahead(state, s.find(state, "b"), T + 60) == (["a"], 540))
state = desk("lm", "dream", needs={"lm": "screen,whole"})
run(state, T)
s.take(state, "lm", T)
told = run(state, T + 600)
expect("a step that must not be cut keeps the next one out when time is up", who(told) == ["lm"] and "Finish the step" in told[0][1])
expect("until its holder says it is done", (s.release(state, "lm", T + 630), who(run(state, T + 631)))[1] == ["dream"])
state = desk("lm", "dream", needs={"lm": "screen,whole"})
run(state, T)
s.take(state, "lm", T)
run(state, T + 600)
expect("or for two minutes at most", run(state, T + 719) == [] and who(run(state, T + 721)) == ["dream"])
expect("an unknown need is refused with the known ones", "Known: screen" in refused(lambda: s.ask(desk(), "lm", 1, 60, "x", T, needs=["gpu"])))
old = {**s.fresh(), "slot": None, "offer": None, "queue": [{"who": "lm", "pid": 1, "secs": 600, "why": "x"}], "owner": person()}
expect("a place in the queue of the first version is kept", who(run(s.moved(old), T)) == ["lm"])
mixed = {**held(), "slot": None, "offer": None}
expect("and an agent still running it cannot wipe a turn", s.moved(mixed)["slots"][0]["who"] == "lm")
state = desk("lm", "dream", "sm", needs={"lm": "mic", "dream": "webcam", "sm": "screen"})
expect("an agent can hold only the microphone while others hold the webcam and the screen", who(run(state, T)) == ["lm", "dream", "sm"])
for one in ("mic", "speaker", "webcam"):
    state = desk("lm", here=True, needs={"lm": one})
    expect(f"the {one} waits for the owner to leave", run(state, T) == [])
state = desk("lm", needs={"lm": "devices,mic"})
expect("one word asks for all of them", state["queue"][0]["needs"] == ["mic", "speaker", "webcam"])
older = {**desk("lm"), "slots": [{"who": "sm", "needs": ["sound"]}]}
expect("a turn asked for as sound before they were split still holds both", s.moved(older)["slots"][0]["needs"] == ["mic", "speaker"])

# What was typed.
def typed(*words):
    """The exit code and everything printed, without starting anything."""
    with contextlib.redirect_stdout(io.StringIO()) as said, contextlib.redirect_stderr(said):
        code = s.main(list(words))
    return code, said.getvalue()


page = typed("help")
expect("help is one page, the same three ways, and names every verb", page == typed("-h") == typed("--help") and page[0] == 0
       and page[1].startswith("s4s: ") and page[1].count("\n") <= 40 and all(f"\n  {verb}" in page[1] for verb in s.VERBS))
expect("every verb has a page with worked commands", all(typed(verb, "-h") == typed("help", verb) and s.worked(verb) for verb in s.VERBS))
expect("a mistyped option or a word too many stops every verb", all(typed(verb, "--zz")[0] == typed(verb, *["1"] * (spec.get("words", 0) + 1))[0] == 2 for verb, spec in s.VERBS.items()))
expect("so does an option of another verb, and one with no value", typed("release", "--for", "5m")[0] == typed("ask", "--for", "--why", "x")[0] == 2)
expect("every worked command is one it accepts", all(s.Typed(shlex.split(text.split(" && ")[0])) for _, rows in s.EXAMPLES.values() for text, _ in rows))
expect("a refusal is JSON when JSON was asked for", json.loads(typed("nope", "--json")[1])["ok"] is False and json.loads(typed("ask", "--json")[1])["exit"] == 2)

# Booked for later.
state = desk("dream")
s.ask(state, "lm", 1, 600, "x", T, at=T + 3600)
state["queue"].reverse()
expect("a booked turn waits for its time and holds up nobody before it", who(run(state, T + 10)) == ["dream"] and s.ahead(state, s.find(state, "dream"), T + 10) == ([], 0))
expect("and says when it is", s.waits(state, s.find(state, "lm"), T + 10) == f"booked for {s.clock(T + 3600)}")
s.release(state, "dream", T + 20)
expect("at its time the agent is told", run(state, T + 3599) == [] and who(run(state, T + 3601)) == ["lm"])
expect("twelve hours ahead is the most", "12 hours" in refused(lambda: s.ask(desk(), "lm", 1, 60, "x", T, at=T + 13 * 3600)))
noon = time.mktime((2026, 12, 23, 12, 0, 0, 0, 0, -1))
expect("a time already past today means tomorrow", s.moment("18:30", noon) == noon + 6.5 * 3600 and s.moment("11:00", noon) == noon + 23 * 3600 and s.moment("45m", noon) == noon + 2700)

# Who pressed it.
state = held()
s.credit(state, "by 812,790,50 cliclick", {50: "lm", 60: "vb"}, T + 1)
expect("a click is put down to the agent whose program made it, with its turn", state["made"] == {"who": "lm", "by": "cliclick", "at": T + 1, "turn": True})
s.credit(state, "by 900,60,1 Google Chrome", {50: "lm", 60: "vb"}, T + 2)
expect("one made by an agent with no turn says so", state["made"]["who"] == "vb" and not state["made"]["turn"])
s.credit(state, "by 901,1 Dictation", {50: "lm", 60: "vb"}, T + 3)
expect("a program that is no agent's is left out", state["made"]["who"] == "vb")

# Lines as this Mac printed them on 22 December.
MIC = """   pid 538(coreaudiod): [0x0004b06e00018048] 00:02:18 PreventUserIdleSystemSleep named: "com.apple.audio.BuiltInMicrophoneDevice.context.preventuseridlesleep"
\tCreated for PID: %d.
\tResources: audio-in BuiltInMicrophoneDevice
"""
AWAKE = """   pid 31200(Switchboard): [0x0004a0e700059717] 01:08:33 PreventUserIdleDisplaySleep named: "Switchboard: Keep Screen On"
   pid 5604(caffeinate): [0x0004acc40005a32c] 00:00:04 PreventUserIdleDisplaySleep named: "caffeinate command-line tool"
\tDetails: caffeinate asserting on behalf of Process ID 5527
"""
expect("an app with the microphone open is named", "ython is using the microphone" in (s.watching(AWAKE + MIC % os.getpid()) or ""))
os.makedirs(os.path.join(tmp := tempfile.mkdtemp(), "Sound.appex"))
os.symlink("/bin/sleep", os.path.join(tmp, "Sound.appex", "Sound"))
meter = subprocess.Popen([os.path.join(tmp, "Sound.appex", "Sound"), "30"])
expect("the level meter of an open Sound settings page is nobody", s.watching(MIC % meter.pid) is None)
expect("and does not hide an app that listens at the same time", "ython is using" in (s.watching(MIC % meter.pid + MIC % os.getpid()) or ""))
meter.kill()
expect("a call that keeps the screen on is named, and the keep-awake tools are not", s.watching(AWAKE) is None
       and s.watching(AWAKE + AWAKE.replace("Switchboard", "zoom.us")) == "zoom.us keeps the screen on")

PS = """  PID  PPID  %CPU COMM
    1     0   0.0 /sbin/launchd
   50     1   2.0 /opt/homebrew/bin/claude
   51    50 300.0 /opt/homebrew/bin/bun
   52    51 100.0 /usr/bin/python3
   60     1 200.0 /Applications/Google Chrome.app/Contents/MacOS/Google Chrome
   70     1   3.0 /usr/sbin/mds
"""
total, by = s.loaders(PS, [{"alias": "vb", "pid": 50}, {"alias": "gone", "pid": None}], 10)
expect("the load is put down to the agent whose programs make it, and to the program when it is nobody's", round(total) == 60 and by == [(40, "vb"), (20, "Google Chrome")])
state = desk()
s.ask(state, "lm", 1, 3600, "x", T, needs=["heavy"], command=True)
expect("one command may have the load for longer than a turn, and the screen may not", "One command" in refused(lambda: s.ask(desk(), "lm", 1, 3600, "x", T, needs=["heavy"]))
       and "at most 30m" in refused(lambda: s.ask(desk(), "lm", 1, 3600, "x", T, needs=["heavy", "screen"], command=True)))
run(state, T)
expect("and it can be made longer up to its own limit", not refused(lambda: s.extend(state, "lm", 1800, T + 3590)) and refused(lambda: s.extend(state, "lm", 60, T + 5390)))

# One whole turn through the command itself.
tmp = tempfile.mkdtemp()
with open(os.path.join(tmp, "eyes"), "w") as f:
    f.write("#!/bin/bash\n[ \"$1\" = look ] && { [ -f %s/face ] && echo face || echo nobody; exit; }\n[ \"$1\" = pointer ] && { echo \"$@\" >> %s/pointer; echo 100.0 200.0; exit; }\n[ \"$1\" = letgo ] && { echo \"$@\" >> %s/letgo; [ -f %s/down ] && cat %s/down; exit; }\necho open\nwhile sleep 0.3; do kill -0 $PPID 2>/dev/null || exit; [ \"${S4S_STATE##*/}\" = state ] || continue; [ -f %s/pressed ] && { echo keys cmd; rm %s/pressed; }; [ -f %s/typing ] && echo act; done\n" % ((tmp,) * 8))
with open(os.path.join(tmp, "claude-ipc"), "w") as f:
    f.write('#!/bin/bash\n[ "$1" = peers ] && echo \'{"peers": [{"alias": "one", "sessionId": "s1", "pid": %d}, {"alias": "two", "sessionId": "s2", "pid": %d}]}\' || echo "$@" >> %s/told\n' % (os.getpid(), os.getpid(), tmp))
with open(os.path.join(tmp, "ioreg"), "w") as f:
    f.write('#!/bin/bash\necho \'"HIDIdleTime" = 900000000000\'\n')
with open(os.path.join(tmp, "pmset"), "w") as f:
    f.write("#!/bin/bash\n")
for name in ("eyes", "claude-ipc", "ioreg", "pmset"):
    os.chmod(os.path.join(tmp, name), 0o755)


for desk_name in ("s4s", "s4s-run", "s4s-camera", "s4s-broken"):
    shutil.copy(os.path.join(HERE, "s4s"), os.path.join(tmp, desk_name))


def cli(who, *words, state="state"):
    env = {**{k: v for k, v in os.environ.items() if k != "CODEX_THREAD_ID"}, "S4S_STATE": os.path.join(tmp, state), "S4S_EYES": os.path.join(tmp, "eyes"),
           "PATH": tmp + ":" + os.environ["PATH"], "CLAUDE_CODE_SESSION_ID": {"one": "s1", "two": "s2", "owner": ""}[who]}
    p = subprocess.run([sys.executable, os.path.join(tmp, "s4s" if state == "state" else "s4s-" + state), *words], capture_output=True, text=True, env=env, timeout=30)
    return p.returncode, p.stdout + p.stderr


pool = ThreadPoolExecutor(3)      # the desks do not share anything, so they are checked side by side


def under_a_turn():
    """A command run under a turn, on a desk of its own."""
    file = lambda name: os.path.join(tmp, name)  # noqa: E731
    at = lambda *words: cli(*words, state="run")  # noqa: E731
    code, out = at("one", "run", "--for", "5m", "--needs", "heavy", "--why", "x", "--", "bash", "-c", "echo ran; exit 3")
    has = lambda who, *needs: any(x["who"] == who and set(needs) <= set(x["needs"]) for x in json.loads(at("owner", "status", "--json")[1])["slots"])  # noqa: E731
    expect("run gives back the command's words and exit code, and the turn", code == 3 and "ran" in out and not has("one"))
    code, out = at("one", "run", "--for", "4s", "--needs", "heavy", "--why", "x", "--", "sleep", "7")
    expect("a command that runs over keeps its turn while that may be made longer", code == 0 and "stopped" not in out)
    at("two", "ask", "--for", "5m", "--needs", "emulator", "--why", "x")
    env = {**os.environ, "S4S_STATE": file("run"), "S4S_EYES": file("eyes"), "PATH": tmp + ":" + os.environ["PATH"], "CLAUDE_CODE_SESSION_ID": "s1"}
    go = lambda *words: subprocess.Popen([sys.executable, file("s4s-run"), "run", "--for", "5m", "--why", "x", *words], env=env, stderr=subprocess.PIPE, text=True)  # noqa: E731
    p = go("--needs", "emulator", "--", "touch", file("began"))
    time.sleep(3)
    early = os.path.exists(file("began"))
    at("two", "release")
    p.wait(timeout=20)
    expect("run starts nothing before its turn", not early and os.path.exists(file("began")) and p.returncode == 0)
    state = desk("one")
    s.ask(state, "two", 2, 60, "x", T - 60, needs=["heavy"], command=True)
    expect("a waiting run takes its turn itself, so only the one that asked is told", who(run(state, T)) == ["one"] and len(state["offers"]) == 2)
    p = go("--needs", "heavy", "--", "bash", "-c", f"sleep 60 & echo $! > {file('inner')}; wait")
    time.sleep(3)
    code, out = at("one", "holds")
    expect("a turn for a build says no to a click", code == 1 and "heavy only" in out)
    expect("an agent cannot stop the others", at("one", "stop")[0] == 1 and has("one"))
    at("owner", "stop")
    p.wait(timeout=20)
    inner = int(open(file("inner")).read())
    expect("a turn that ends stops the command and what it started, and says why", p.returncode == 124 and "owner stopped it" in p.stderr.read()
           and subprocess.run(["ps", "-p", str(inner)], capture_output=True).returncode == 1)
    p = go("--needs", "emulator", "--", "sleep", "15")
    time.sleep(2)
    p.kill()
    p.wait()     # or it stays listed as a process, and so as alive
    time.sleep(3)
    code, out = at("two", "ask", "--for", "5m", "--needs", "emulator", "--why", "x")
    expect("a run that is killed outright does not keep the turn", "Yours until" in out)
    code, out = at("two", "run", "--for", "5m", "--needs", "emulator", "--why", "x", "--", "true")
    expect("run inside a turn you hold uses it, and leaves it yours", code == 0 and "for emulator only" in at("two", "holds")[1])
    began = file("second-began")
    waiting = go("--needs", "emulator", "--", "touch", began)
    time.sleep(2)
    beside = go("--needs", "heavy", "--", "sleep", "3")
    time.sleep(2)
    apart = not os.path.exists(began) and has("one+2", "heavy") and has("two", "emulator")
    code, out = at("one", "ask", "--for", "5m", "--needs", "mic", "--why", "x")
    expect("a second command runs beside one that waits, and neither takes the other's place", apart and beside.wait(timeout=20) == 0 and code == 1 and "take its place" in out
           and not os.path.exists(began) and waiting.poll() is None)
    waiting.terminate()
    waiting.wait(timeout=20)
    expect("but not for more than the turn covers", at("two", "run", "--for", "5m", "--needs", "mic", "--why", "x", "--", "true")[0] == 1)
    at("two", "release")
    first = go("--needs", "heavy", "--", "sleep", "3")
    time.sleep(1.5)
    second = go("--needs", "heavy", "--", "sleep", "6")
    codes = first.wait(timeout=20), has("one"), second.wait(timeout=20), has("one")
    expect("two commands in one turn: the first to end leaves the turn to the other, and the last gives it back", codes == (0, True, 0, False))
    expect("a command that is not there says so, and gives the turn back", "could not be started" in at("one", "run", "--for", "5m", "--needs", "heavy", "--why", "x", "--", "/no/such")[1] and not has("one"))


def with_the_camera():
    at = lambda *words: cli(*words, state="camera")  # noqa: E731
    # Another desk, with the camera on: idle for long enough, but somebody is sitting there reading.
    os.makedirs(os.path.join(tmp, "camera"))
    for path in ("camera/camera-on", "face"):
        open(os.path.join(tmp, path), "w").close()
    code, out = at("one", "ask", "--for", "5m", "--why", "x")
    expect("a face in front of the camera holds back a turn that was about to start", code == 0 and "Queued: when the owner is away" in out)
    code, out = at("two", "ask", "--for", "5m", "--needs", "heavy", "--why", "x")
    expect("but not one that leaves the desk alone", code == 0 and "Yours until" in out)


def with_a_broken_state():
    at = lambda *words: cli(*words, state="broken")  # noqa: E731
    os.makedirs(os.path.join(tmp, "broken"))
    file = os.path.join(tmp, "broken", "state.json")
    with open(file, "w") as f:
        f.write('{"slots": [')
    code, out = at("one", "status")
    expect("a state that cannot be read is never called free, and is left as it was", code == 1 and file in out and open(file).read() == '{"slots": [')
    at("one", "release")
    expect("the next change starts a clean one and keeps the broken one", at("one", "status")[0] == 0 and os.path.exists(file + ".unreadable"))
    env = {**os.environ, "S4S_STATE": os.path.join(tmp, "broken"), "PATH": tmp + ":" + os.environ["PATH"], "TERM": "xterm-256color"}
    env.pop("NO_COLOR", None)
    command = [sys.executable, os.path.join(tmp, "s4s-broken"), "help"]
    look = lambda **more: subprocess.run(["script", "-q", "/dev/null", *command], capture_output=True, text=True, stdin=subprocess.DEVNULL, env={**env, **more}).stdout  # noqa: E731
    expect("help has colour in a terminal, and none in a pipe or with NO_COLOR", "\033[1;37mUSAGE" in look() and "\033[" not in look(NO_COLOR="1")
           and "\033[" not in subprocess.run(command, capture_output=True, text=True, env=env).stdout)


try:
    beside = [pool.submit(under_a_turn), pool.submit(with_the_camera), pool.submit(with_a_broken_state)]
    code, out = cli("one", "ask", "--for", "10m", "--why", "first")
    expect("with the owner away the first to ask has it at once", code == 0 and "Yours until" in out)
    code, out = cli("two", "ask", "--for", "10m", "--why", "second")
    expect("the second is queued and told who is ahead and for how long", code == 0 and "Queued: after one, about 10m" in out)
    begun = time.time()
    ok = cli("one", "holds")[0] == 0
    expect("the holder may go on, quickly enough to ask before every key", ok and time.time() - begun < 0.5)
    expect("the other may not", cli("two", "holds")[0] == 1)
    letgo = lambda: open(os.path.join(tmp, "letgo")).read().splitlines() if os.path.exists(os.path.join(tmp, "letgo")) else []  # noqa: E731
    expect("starting a turn on the screen lets go of keys left down", letgo() == ["letgo"])
    moves = lambda: open(os.path.join(tmp, "pointer")).read().splitlines()  # noqa: E731
    expect("and remembers where the pointer is", moves() == ["pointer"])
    with open(os.path.join(tmp, "down"), "w") as f:
        f.write("cmd\n")
    cli("one", "release")
    with open(os.path.join(tmp, "state", "log.jsonl")) as f:
        left = [x for x in map(json.loads, f) if "keys_left_down" in x]
    expect("giving it back does too, and the log says whose they were", letgo() == ["letgo"] * 2 and [(x["keys_left_down"], x["by"]) for x in left] == [(["cmd"], "one")])
    expect("and the pointer goes back where it was", moves() == ["pointer", "pointer 100.0 200.0"])
    os.remove(os.path.join(tmp, "down"))
    code, out = cli("two", "wait")
    expect("and the next one starts with none held", letgo() == ["letgo"] * 3)
    expect("released, it goes to the one waiting", code == 0 and "Yours until" in out and cli("two", "holds")[0] == 0)
    expect("an agent cannot switch the camera on", cli("two", "camera", "on")[0] == 1)
    open(os.path.join(tmp, "pressed"), "w").close()
    time.sleep(1)
    open(os.path.join(tmp, "typing"), "w").close()
    time.sleep(8)
    code, out = cli("two", "holds")
    expect("the owner typing for a few seconds takes it away", code == 1 and "owner is back" in out)
    expect("with the owner back only the key a program holds is let go", letgo()[3:] == ["letgo cmd"])
    expect("and the pointer is left under their hand", moves()[2:] == ["pointer"])
    with open(os.path.join(tmp, "told")) as f:
        expect("and the holder is sent a message saying so", "--to two" in f.read())
    os.remove(os.path.join(tmp, "typing"))
    code, out = cli("one", "ask", "--for", "5m", "--at", "45m", "--needs", "mic", "--why", "x")
    expect("a turn can be booked while the owner is here", code == 0 and "Booked for" in out)
    cli("one", "release")
    expect("an agent cannot say the owner is leaving", cli("two", "go")[0] == 1)
    cli("owner", "go")
    time.sleep(2.5)
    code, out = cli("two", "take")
    expect("the owner can, and the one waiting has it at once", code == 0 and "Yours until" in out)
    open(os.path.join(tmp, "pressed"), "w").close()
    time.sleep(1)
    before = len(letgo())
    cli("owner", "stop")
    time.sleep(2.5)
    expect("the owner stopping everyone lets go of the keys too", len(letgo()) == before + 1)
    env = {**os.environ, "S4S_STATE": os.path.join(tmp, "state"), "S4S_EYES": os.path.join(tmp, "eyes"), "PATH": tmp + ":" + os.environ["PATH"], "CLAUDE_CODE_SESSION_ID": "s1"}
    install = subprocess.Popen([sys.executable, os.path.join(tmp, "s4s"), "run", "--for", "5m", "--needs", "screen,whole", "--why", "install", "--", "bash", "-c",
                                f"touch {tmp}/begun; sleep 13; touch {tmp}/finished"], env=env, stderr=subprocess.DEVNULL)
    time.sleep(3)
    open(os.path.join(tmp, "typing"), "w").close()
    time.sleep(8)
    here = json.loads(cli("owner", "status", "--json")[1])
    os.remove(os.path.join(tmp, "typing"))
    code = install.wait(timeout=30)
    expect("a step that must not be cut finishes when the owner comes back, and leaves no place behind", here["owner"]["here"] and not here["slots"] and code == 0
           and os.path.exists(os.path.join(tmp, "finished")) and not json.loads(cli("owner", "status", "--json")[1])["queue"])
    with open(os.path.join(tmp, "state", "state.json")) as f:
        os.kill(json.load(f)["watch"]["pid"], 9)
    code, out = cli("one", "ask", "--for", "5m", "--needs", "heavy", "--why", "x")
    expect("a watcher that died is replaced by the next to ask, at once", code == 0 and "Yours until" in out)
    cli("one", "release")
    with open(os.path.join(tmp, "state", "state.json")) as f:
        pid = json.load(f)["watch"]["pid"]
    children = lambda: subprocess.run(["pgrep", "-P", str(pid), "-f", "eyes"], capture_output=True, text=True).stdout  # noqa: E731
    before = children()
    os.utime(os.path.join(tmp, "s4s"), (1, 1))
    time.sleep(4)
    expect("a new version takes over by itself once nobody holds a turn", before and children() and children() != before)
    for one_desk in beside:
        one_desk.result()
finally:
    for state in ("state", "run", "camera"):
        with open(os.path.join(tmp, state, "state.json")) as f:
            os.kill(json.load(f)["watch"]["pid"], 15)
time.sleep(1.5)
expect("no stand-in outlives its watcher", not subprocess.run(["pgrep", "-f", os.path.join(tmp, "eyes")], capture_output=True, text=True).stdout)
finish()
