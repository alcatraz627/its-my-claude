"""suites.py picks the right checks, tells a busy Mac from a real fault, and proves a check can fail."""
import datetime as dt
import importlib.util
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "zrecover"))
from testlib import expect, finish  # noqa: E402

TOOL = os.path.join(HERE, "suites.py")
spec = importlib.util.spec_from_file_location("suites", TOOL)
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)
T = os.path.realpath(tempfile.mkdtemp())
os.environ["SUITES_LOG"] = os.path.join(T, "times.jsonl")


def commit():
    for args in (["add", "."], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"]):
        subprocess.run(["git", *args], cwd=T, check=True, capture_output=True)


def go(*args):
    r = subprocess.run([sys.executable, TOOL, *args, "--repo", T], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def write(name, text):
    os.makedirs(os.path.dirname(os.path.join(T, name)), exist_ok=True)
    with open(os.path.join(T, name), "w") as f:
        f.write(text)


def row(name, run, group="core", **more):
    return {"name": name, "run": run, "set": group, "proves": "x", "when": [name + "/**"], **more}


def suites(*rows, breaks=()):
    write("tests/suites.json", json.dumps({"suites": rows, "breaks": list(breaks)}))


code, out = go("list")
expect("no table says how to start one", code == 2 and "suites.py new" in out)
suites(row("a", "true"), {"name": "b", "run": "true", "set": "keys", "proves": "x"})
expect("a set with no files is refused", go("list")[0] == 2)

suites(row("core1", "echo 3 passed", count=r"(\d+) passed"), row("one", "true", "one"), row("two", "true", "two"), row("rel", "true", "full"))
subprocess.run(["git", "init", "-q"], cwd=T, check=True)
commit()
expect("with nothing changed, only the core runs", "1 of 1 green" in go("changed")[1])
write("two/x", "1")
out = go("changed")[1]
expect("a new file brings in its set", "2 of 2 green" in out and "two" in out)
expect("a release runs everything", "4 of 4 green" in go("all")[1])
expect("the weekly run leaves the release checks out", "rel" not in go("week")[1])

rows = [{"set": n} for n in ("a", "b", "c", "d", "e", "f", "core", "full")]
monday = dt.date(2026, 12, 21)
weeks = [set(s.this_week(rows, monday + dt.timedelta(weeks=w))) for w in range(6)]
expect("two sets a week, all six in three weeks, none twice running", set.union(*weeks[:3]) == set("abcdef") and all(not a & b for a, b in zip(weeks, weeks[1:])))
expect("the choice holds from Monday to Sunday", len({tuple(s.this_week(rows, monday + dt.timedelta(days=d))) for d in range(7)}) == 1)

suites(row("empty", "echo 0 passed", count=r"(\d+) passed"))
code, out = go("run", "empty")
expect("a run that checked nothing is red", code == 1 and "checked nothing" in out)
suites(row("flaky", "test -f seen && echo fine now || { touch seen; echo the port was taken; exit 1; }"), row("fine", "true"))
code, out = go("all")
expect("red beside the others and green alone is called busy", code == 0 and "BUSY flaky" in out)
busy = next(line for line in out.splitlines() if line.startswith("BUSY"))
with open(busy.split("log ")[-1]) as f:
    expect("its log still says why it was red", "the port was taken" in f.read())
suites(row("bad", "exit 3"), row("fine", "true"))
code, out = go("all")
expect("red twice is red, with its log", code == 1 and "red: bad" in out and "log /" in out)
code, out = go("run", "nope")
expect("an unknown name lists the real ones", code == 2 and "bad, fine" in out)

write("src/price.sh", "price=2\n")
suites(row("price", "grep -q 'price=2' src/price.sh"), row("lax", "test -f src/price.sh"), row("sick", "false"),
       breaks=[{"name": n, "file": "src/price.sh", "find": find, "replace": "price=3", "suite": suite} for n, find, suite in
               (("the price is 2", "price=2", "price"), ("nobody checks this", "price=2", "lax"), ("gone", "price=9", "price"), ("on a sick check", "price=2", "sick"))])
commit()
code, out = go("breaks")
expect("a break its check sees, and one it misses", code == 1 and "seen   the price is 2" in out and "MISSED nobody" in out and "1 of 4" in out)
expect("a line that moved, or a check already red, proves nothing and says so", "STALE  gone" in out and "RED    sick" in out)
with open(os.path.join(T, "src/price.sh")) as f:
    expect("the real file is never touched, and the copy is gone", f.read() == "price=2\n" and "suites-breaks" not in s.git(T, "worktree", "list"))

# A red that is not the promise's own: the check cannot start, another test failed, or it never ends.
write("run.sh", "bash -n src/price.sh || exit 2\n. src/price.sh\necho 'test 1: it loads ok'\n[ $price = 2 ] && echo 'test 2: the price ok' || { echo 'test 2: the price FAILED'; bad=1; }\n"
      "[ ${price} != 7 ] || { echo 'test 3: seven FAILED'; bad=1; }\n[ $price != 9 ] || sleep 20\necho 2 passed\nexit $bad\n")
suites(row("named", "bash run.sh", count=r"(\d+) passed", timeout=3),
       breaks=[dict({"name": n, "file": "src/price.sh", "find": "price=2", "replace": to, "suite": "named"}, **more) for n, to, more in
               (("its own test", "price=3", {"notices": "test 2: the price"}), ("only another test", "price=7", {"notices": "test 3: six"}), ("cannot start, named", "price=2)", {"notices": "test 2: the price"}),
                ("cannot start", "price=2)", {}), ("never ends", "price=9", {"notices": "test 2: the price"}))])
commit()
code, out = go("breaks")
expect("a named test that fails is seen; another one, or a check that cannot start, is not",
       "seen   its own test" in out and "OTHER  only another test" in out and "OTHER  cannot start, named" in out)
expect("with no name given, a check that counted nothing says so", "seen?  cannot start: red with nothing counted" in out)
expect("a check that never ends has noticed nothing", code == 1 and "HUNG   never ends" in out and "2 of 5" in out)

write("built.sh", "price=2\n")
suites(row("build", "cp src/price.sh built.sh; grep -q 'price=2' built.sh"), row("reader", "grep -q 'price=2' built.sh"),
       breaks=[{"name": n, "file": "src/price.sh", "find": "price=2", "replace": "price=3", "suite": n} for n in ("build", "reader")])
commit()
out = go("breaks")[1]
expect("what one check built from a broken line is not left for the next", "seen   build" in out and "MISSED reader" in out)

write("app/tests/suites.json", json.dumps({"suites": [row("price", "grep -q 'price=2' ../src/price.sh")],
                                           "breaks": [{"name": "from a folder", "file": "src/price.sh", "find": "price=2", "replace": "price=3", "suite": "price"}]}))
commit()
r = subprocess.run([sys.executable, TOOL, "breaks", "--repo", os.path.join(T, "app")], capture_output=True, text=True)
expect("a table in a folder of the repo runs its checks from that folder", "seen   from a folder" in r.stdout)
finish()
