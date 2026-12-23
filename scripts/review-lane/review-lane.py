#!/usr/bin/env python3
"""Picks who reviews a change: codex first, then gemini-4-neon, then a Claude
sonnet seat, with opus when the work demands it (owner, 2026-10-24). Each outside
lane is probed with a one-word call before a seat is spent on it, so a lane that
is down, capped or refusing its model falls through instead of burning a dispatch.

  review-lane.py pick [--tier normal|smart] [--need opus] [--fresh]
                                                print the first usable lane and how to run it
  review-lane.py probe [--tier normal|smart] [--fresh]
                                                probe every lane, print each verdict

Two tiers per outside family: quick (also called normal) for everyday reviews, premium (also called smart)
for judgement-heavy and adversarial ones. Gemini runs hydrogen and neon. Codex runs whatever the owner's
review.quick_* and review.premium_* policy names (defaults: sol at high, astra at high).

A review that came back without its findings (a path, or a summary of a file) is marked
`pointer`, not `ok`: the run exits 1 and its full log is kept next to the archived report.
  review-lane.py ab                             two lanes to run on the same diff, to compare
  review-lane.py lead [<lane> | --reset]        put one lane first for now; --reset restores the default order
  review-lane.py record --lane L --change REF --found N --confirmed N --false-positive N [--note T]
  review-lane.py report [--days N]              findings per lane: found, confirmed, false positives
  review-lane.py review --lane L --repo DIR --range A..B [--out F] [--timeout S] [--focus T]
                                                run one outside reviewer on a diff, directly, and
                                                write its findings to a file (no Claude seat)

Probe results are cached for 30 minutes in /tmp/review-lane-probe.json.
Telemetry: ~/.claude/review-lane/telemetry.jsonl (gitignored: it names private repos).
Review runs (lane, seconds, outcome): ~/.claude/review-lane/runs.jsonl, shown by `report`.

Why `review` exists: the codex seat used to be a Sonnet forwarder (codex:codex-rescue)
whose one Bash call ended at the 2-minute default while a real review takes 3 to 6
minutes, so it returned nothing. Run `review` from the main session in the background.
"""
import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time

HOME = os.path.expanduser("~")
CACHE = "/tmp/review-lane-probe.json"
TTL = 1800
TELEMETRY = os.path.join(HOME, ".claude", "review-lane", "telemetry.jsonl")
CODEX_CONFIG = os.path.join(HOME, ".codex", "config.toml")
# A temporary "this lane goes first" preference, kept out of the code so it is
# one command to set and one to undo.
LEAD = os.path.join(HOME, ".claude", "review-lane", "lead.json")
RUNS = os.path.join(HOME, ".claude", "review-lane", "runs.jsonl")
# Every run's full text, so lanes from other model families can be compared later.
ARCHIVE = os.path.join(HOME, ".claude", "review-lane", "runs")
GEMINI_MODELS = ("gemini-4-hydrogen", "gemini-4-neon", "gemini-3.8-flash")
# Two tiers per outside family (owner, 2026-12-05). `normal` is the everyday PR review. `smart` is for the
# judgement-heavy ones: adversarial reviews, a risky change, a disputed finding. Codex astra is the default
# whenever Codex prosecutes an adversarial review.
TIERS = {
    "normal": {"codex": "gpt-6.2-sol", "gemini": "gemini-4-hydrogen"},
    "smart": {"codex": "gpt-6.3-astra", "gemini": "gemini-4-neon"},
}
# The name a smart Codex run is recorded under, so its precision is counted apart from sol's.
CODEX_SMART_LANE = "codex-astra"
# The owner names the two Codex review lanes quick and premium (2026-12-12); normal and smart stay
# accepted so existing callers keep working. Which model and effort each lane runs is the owner's
# policy (review.quick_* and review.premium_*), read at run time; TIERS holds the fallback.
TIER_ALIASES = {"quick": "normal", "premium": "smart"}
CODEX_MODELS = {"luna": "gpt-6-luna", "sol": "gpt-6.2-sol", "astra": "gpt-6.3-astra"}
POL_SH = os.path.join(HOME, ".claude", "scripts", "pol", "pol.sh")


def pol_get(key):
    try:
        p = subprocess.run(["bash", POL_SH, "get", key], capture_output=True, text=True, timeout=10)
        return p.stdout.strip() if p.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def codex_lane(tier):
    """The Codex model id and reasoning effort a tier runs, from the owner's review policy.

    Quick runs luna or sol at high, or astra at the quick effort (low to high). Premium runs sol at
    high or above, or astra at the premium effort (medium to max)."""
    if tier == "normal":
        name = pol_get("review.quick_model") or "sol"
        effort = (pol_get("review.quick_effort") or "medium") if name == "astra" else "high"
    else:
        name = pol_get("review.premium_model") or "astra"
        effort = pol_get("review.premium_effort") or "high"
        if name == "sol" and effort == "medium":
            effort = "high"
    return CODEX_MODELS.get(name, TIERS[tier]["codex"]), effort
REVIEW_ASK = (
    "Review the change {range} in this repository for correctness bugs: wrong results, crashes, data loss, "
    "security holes, broken callers. Read the surrounding code and the callers before you report anything. "
    "Report each finding as: severity (high, medium, low), file:line, the defect in one sentence, and a "
    "concrete failure scenario (inputs or state, then the wrong outcome). Skip style, naming and "
    "suggestions. Put the whole review, every finding in full, in your final message, because that "
    "message is the only thing anyone reads: write no handback or report file, and do not answer with "
    "a path or a summary. If nothing survives, answer exactly: no findings.{focus}"
)
PROBE = "Reply with the single word OK and nothing else."

SEVERITY = re.compile(r"\b(critical|high|medium|low)\b|\bP[0-3]\b", re.I)
# A place in the code: `app.py:12`, `bin/tool:12`, `#L12` or "line 12". A web port is not one.
LOCATION = re.compile(r"\.[A-Za-z]\w{0,7}\)?`?:\d+|(?<!/)/[\w.-]+:\d+|#L\d+|\blines? \d+", re.I)
# A table that gives the line in its own column has no `file:line` anywhere.
LINE_CELL = re.compile(r"\|\s*\d+(?:[-\u2013]\d+)?\s*(?=\|)")
NO_FINDINGS = re.compile(r"^[\s*_#>-]*no findings?(?:\s*[.!*_:]|\s*$)", re.I | re.M)


def is_whole_review(text):
    """Whether an answer holds the review itself, not just a path to it or a count of what it found."""
    if NO_FINDINGS.search(text):
        return True
    if not SEVERITY.search(text):
        return False
    return bool(LOCATION.search(text)) or any(
        line.startswith("|") and SEVERITY.search(line) and LINE_CELL.search(line) for line in text.splitlines())


def codex_model():
    try:
        m = re.search(r'^model\s*=\s*"([^"]+)"', open(CODEX_CONFIG).read(), re.M)
        return m.group(1) if m else None
    except OSError:
        return None


def run(argv, timeout, env=None):
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL,
                           env=env)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except FileNotFoundError:
        return 127, f"{argv[0]} is not installed"
    except subprocess.TimeoutExpired:
        return 124, f"no answer in {timeout}s"


def why(out):
    """The one line of a failed probe that says what went wrong."""
    for line in out.splitlines()[::-1]:
        if re.search(r"error|unsupported|not supported|limit|quota|refused|denied|not installed|no answer|429|401|403", line, re.I):
            return line.strip()[:200]
    return (out.strip().splitlines() or ["no output"])[-1][:200]


CODEX_GATE = os.path.join(HOME, ".claude", "adapters", "codex", "bin", "codex-gcc")


def codex_blocked():
    """Why the owner's switch refuses Codex, or ""."""
    return "Codex is off (model.codex = block)" if pol_get("model.codex") == "block" else ""


def codex_gated():
    """Why Codex is refused right now, or "". The owner's switch comes first. The gcc's usage gate stops
    a Codex session at its SessionStart hook once the 5-hour window passes the gate line, and Codex then
    exits with no final message and no reason, so the gate is asked first."""
    blocked = codex_blocked()
    if blocked:
        return blocked
    if not os.path.exists(CODEX_GATE):
        return ""
    rc, out = run(["bash", CODEX_GATE, "gate"], 30)
    line = out.strip().splitlines()[-1] if out.strip() else ""
    return line.split("\t", 1)[-1] if line.startswith("GATED") else ""


def probe_codex(model):
    gated = codex_gated()
    if gated:
        return {"ok": False, "detail": f"gated by the gcc usage gate: {gated}"}
    argv = ["codex", "exec", "--ephemeral", "--skip-git-repo-check", "-s", "read-only", "--color", "never",
            "-m", model]
    rc, out = run(argv + [PROBE], 90)
    ok = rc == 0 and re.search(r"\bOK\b", out) is not None
    return {"ok": ok, "detail": f"model {model}" if ok else why(out)}


def probe_gemini(model):
    rc, out = run(["lm", "gemini", "-m", model, PROBE], 90)
    ok = rc == 0 and re.search(r"\bOK\b", out) is not None
    return {"ok": ok, "detail": model if ok else why(out)}


def lanes(tier="normal"):
    """The lanes in the order they are tried, for one tier: Codex, then Gemini, then the Claude seats."""
    codex, gemini = codex_lane(tier)[0], TIERS[tier]["gemini"]
    codex_name = "codex" if tier == "normal" else CODEX_SMART_LANE
    flag = "" if tier == "normal" else " --tier smart"
    return [
        (codex_name, lambda: probe_codex(codex),
         f"review-lane.py review --lane codex{flag} --repo DIR --range BASE..HEAD ({codex}), run in the "
         "background; sample-check every finding"),
        (gemini, lambda: probe_gemini(gemini),
         f"review-lane.py review --lane {gemini} --repo DIR --range BASE..HEAD; untrusted output, "
         "sample-check every finding"),
        ("sonnet", None, "Claude seat: Agent model sonnet, built with /subagent (shape review)"),
        ("opus", None, "Claude seat: Agent model opus, effort medium, built with /subagent (shape review)"),
    ]


LANES = lanes("normal")
ALL_LANE_NAMES = sorted({n for t in TIERS for n, _, _ in lanes(t)})


def probes(fresh, tier="normal"):
    cache = {}
    if not fresh:
        try:
            cache = json.load(open(CACHE))
        except (OSError, ValueError):
            cache = {}
    now = time.time()
    out = {}
    for name, fn, _ in lanes(tier):
        if fn is None:
            out[name] = {"ok": True, "detail": "always available", "at": now}
            continue
        # The switch can turn while an answer is cached, so it is read every time and never cached.
        blocked = codex_blocked() if name.startswith("codex") else ""
        if blocked:
            cache.pop(name, None)
            out[name] = {"ok": False, "detail": blocked, "at": 0}
            continue
        c = cache.get(name)
        if c and now - c.get("at", 0) < TTL:
            out[name] = c
            continue
        r = fn()
        r["at"] = now
        out[name] = r
    try:
        # Merged, so probing one tier keeps the other tier's answers.
        json.dump({**cache, **out}, open(CACHE, "w"))
    except OSError:
        pass
    return out


def read_lead():
    try:
        return json.load(open(LEAD)).get("lead")
    except (OSError, ValueError):
        return None


def cmd_lead(a):
    if a.reset:
        try:
            os.remove(LEAD)
        except FileNotFoundError:
            pass
        print("lead reset: the default order applies (" + ", ".join(n for n, _, _ in LANES if n != "opus") + ")")
        return 0
    if not a.lane:
        cur = read_lead()
        print(f"lead: {cur}" if cur else "no lead set: the default order applies")
        return 0
    os.makedirs(os.path.dirname(LEAD), exist_ok=True)
    json.dump({"lead": a.lane, "set": dt.datetime.now().isoformat(timespec="seconds"), "note": a.note or ""},
              open(LEAD, "w"))
    print(f"lead: {a.lane} goes first until `review-lane.py lead --reset`")
    return 0


def cmd_pick(a):
    tiered = lanes(a.tier)
    res = probes(a.fresh, a.tier)
    order = [n for n, _, _ in tiered if n != "opus"]
    lead = read_lead()
    if lead and lead in order:
        order = [lead] + [n for n in order if n != lead]
        # The lead is a temporary preference, so say when the default leader is back.
        default = tiered[0][0]
        if lead != default and res[default]["ok"]:
            print(f"note: {default} is answering again; `review-lane.py lead --reset` puts it back first")
    if a.need == "opus":
        order = ["opus"]
    for name in order:
        if res[name]["ok"]:
            how = dict((n, h) for n, _, h in tiered)[name]
            print(f"lane: {name} ({a.tier} tier)\nhow: {how}")
            skipped = [f"{n} ({res[n]['detail']})" for n in order[:order.index(name)]]
            if skipped:
                print("skipped: " + "; ".join(skipped))
            return 0
    print("no lane available", file=sys.stderr)
    return 1


def cmd_probe(a):
    for name, r in probes(a.fresh, a.tier).items():
        print(f"{'ok  ' if r['ok'] else 'DOWN'} {name:16} {r['detail']}")
    return 0


def cmd_ab(a):
    res = probes(False)
    up = [n for n, _, _ in LANES if res[n]["ok"] and n != "opus"]
    if len(up) < 2:
        up = up + ["opus"]
    print(f"A: {up[0]}\nB: {up[1]}\nRun both on the same diff, then record each with: review-lane.py record --lane <L> ...")
    return 0


def cmd_record(a):
    os.makedirs(os.path.dirname(TELEMETRY), exist_ok=True)
    row = {"ts": dt.datetime.now().isoformat(timespec="seconds"), "lane": a.lane, "change": a.change,
           "found": a.found, "confirmed": a.confirmed, "false_positive": a.false_positive, "note": a.note or ""}
    with open(TELEMETRY, "a") as f:
        f.write(json.dumps(row) + "\n")
    print(f"recorded {a.lane} on {a.change}")
    return 0


def review_codex(a, prompt):
    gated = codex_gated()
    if gated:
        return 3, "", f"gated by the gcc usage gate: {gated}", codex_model() or "default"
    model, effort = codex_lane(a.tier)
    if model == CODEX_MODELS["astra"]:
        # Advisory, as for fable: past the owner's astra lines the run says so and still goes ahead.
        rc, out = run(["bash", os.path.join(HOME, ".claude", "scripts", "policy.sh"), "astra"], 30)
        if rc in (1, 2):
            print(f"astra: {out.strip()}", file=sys.stderr)
    argv = ["codex", "exec", "-C", a.repo, "-s", "read-only", "--ephemeral", "--color", "never",
            "-o", a.out + ".last", "-m", model, "-c", f'model_reasoning_effort="{effort}"']
    # The Codex stop check that reformats file links makes Codex answer a second time with only the
    # links, and that second answer replaces the review. It is off for this one run.
    env = dict(os.environ, CODEX_GCC_DISABLE_LOCAL_LINK_GUARD="1")
    rc, log = run(argv + [prompt], a.timeout, env)
    try:
        text = open(a.out + ".last").read().strip()
    except OSError:
        text = ""
    return rc, text, log, model


def review_gemini(a, prompt):
    diff = subprocess.run(["git", "-C", a.repo, "diff", a.range, "--", *(a.paths or [])],
                          capture_output=True, text=True).stdout
    if not diff.strip():
        return 2, "", f"git diff {a.range} is empty in {a.repo}", a.lane
    argv = ["lm", "gemini", "-m", a.lane, "--json", "--quiet", "--timeout", str(a.timeout), prompt]
    try:
        p = subprocess.run(argv, input=diff, capture_output=True, text=True, timeout=a.timeout * 2 + 60,
                           cwd=a.repo)
        rc, out = p.returncode, (p.stdout or "") + (p.stderr or "")
    except FileNotFoundError:
        return 127, "", "lm is not installed", a.lane
    except subprocess.TimeoutExpired:
        return 124, "", f"no answer in {a.timeout * 2 + 60}s", a.lane
    try:
        j = json.loads(p.stdout.strip().splitlines()[-1])
        return (0 if j.get("ok") else 1), (j.get("text") or "").strip(), out, j.get("model") or a.lane
    except (ValueError, IndexError):
        return rc or 1, "", out, a.lane


def cmd_review(a):
    """Run one reviewer and write what it found, so a quiet lane shows as empty or timed out, never as nothing."""
    a.repo = os.path.abspath(a.repo)
    # A smart Codex run is counted apart from sol's; a Gemini lane already names its model.
    label = CODEX_SMART_LANE if a.lane == "codex" and a.tier == "smart" else a.lane
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    if not a.out:
        a.out = os.path.join("/tmp", f"review-{label}-{stamp}.md")
    elif a.out.endswith("/") or os.path.isdir(a.out):
        # A folder gets a file inside it; writing to the folder itself once cost a whole paid review.
        a.out = os.path.join(a.out, f"review-{label}-{stamp}.md")
    focus = f" Focus: {a.focus}" if a.focus else ""
    if a.paths:
        focus += " Review only the changes to these paths: " + ", ".join(a.paths) + "."
    prompt = REVIEW_ASK.format(range=a.range, focus=focus)
    # The report folder may not exist yet; Codex writes into it too, so make it first.
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    t0 = time.time()
    rc, text, log, model = (review_codex if a.lane == "codex" else review_gemini)(a, prompt)
    secs = round(time.time() - t0)
    outcome = "timeout" if rc == 124 else "gated" if rc == 3 and a.lane == "codex" else "ok" if text else "empty"
    if outcome == "ok" and not is_whole_review(text):
        outcome = "pointer"
    report = (f"<!-- review-lane: {label} ({model}) on {a.range} in {a.repo}, {secs}s, {outcome} -->\n\n"
              + (text + "\n" if text else f"No final message. Exit {rc}. Last output:\n\n{log.strip() if outcome == 'gated' else why(log)}\n"))
    # The archive copy is written first, so the answer survives a bad --out.
    os.makedirs(ARCHIVE, exist_ok=True)
    kept = os.path.join(ARCHIVE, f"{dt.datetime.now():%Y%m%d-%H%M%S}-{label}-{os.path.basename(a.repo)}.md")
    with open(kept, "w") as dst:
        dst.write(report)
    if outcome == "pointer":
        # The findings are often in the log, from the answer Codex gave before this one.
        kept_log = kept[: -len(".md")] + ".log"
        with open(kept_log, "w") as dst:
            dst.write(log)
        print(f"the answer holds no findings, so this review counts as lost; full log: {kept_log}", file=sys.stderr)
    try:
        with open(a.out, "w") as f:
            f.write(report)
    except OSError as e:
        print(f"could not write {a.out} ({e.strerror}); the review is kept at {kept}", file=sys.stderr)
        a.out = kept
    try:
        os.remove(a.out + ".last" if a.out != kept else "")
    except OSError:
        pass
    # The commit that was read, so the check before `gh pr create` knows this branch was reviewed.
    end = a.range.split("..")[-1].lstrip(".") or "HEAD"
    _, head = run(["git", "-C", a.repo, "rev-parse", "--verify", "--quiet", end + "^{commit}"], 10)
    with open(RUNS, "a") as f:
        f.write(json.dumps({"ts": dt.datetime.now().isoformat(timespec="seconds"), "lane": label, "head": head.strip(),
                            "model": model, "range": a.range, "seconds": secs, "outcome": outcome,
                            "repo": a.repo, "focus": a.focus or "", "paths": a.paths or [], "kept": kept}) + "\n")
    print(f"{outcome} {label} ({model}) in {secs}s: {a.out}")
    return 0 if outcome == "ok" else 1


def run_stats(cut):
    """Per lane: runs, how many ended with no answer, and the median seconds."""
    stats = {}
    try:
        for line in open(RUNS):
            r = json.loads(line)
            if r.get("ts", "") >= cut:
                s = stats.setdefault(r["lane"], {"runs": 0, "failed": 0, "secs": []})
                s["runs"] += 1
                s["failed"] += r.get("outcome") != "ok"
                s["secs"].append(r.get("seconds") or 0)
    except (OSError, ValueError):
        pass
    return stats


def cmd_report(a):
    cut = (dt.datetime.now() - dt.timedelta(days=a.days)).isoformat()
    stats = run_stats(cut)
    if stats:
        print(f"{'lane':18} runs  no-answer  median-s")
        for lane, s in sorted(stats.items()):
            print(f"{lane:18} {s['runs']:4}  {s['failed']:9}  {sorted(s['secs'])[len(s['secs']) // 2]:8}")
        print()
    agg = {}
    try:
        for line in open(TELEMETRY):
            r = json.loads(line)
            if r.get("ts", "") < cut:
                continue
            g = agg.setdefault(r["lane"], {"reviews": 0, "found": 0, "confirmed": 0, "false_positive": 0})
            g["reviews"] += 1
            for k in ("found", "confirmed", "false_positive"):
                g[k] += int(r.get(k) or 0)
    except (OSError, ValueError):
        pass
    if not agg:
        print(f"no reviews recorded in the last {a.days} days")
        return 0
    print(f"{'lane':16} reviews  found  confirmed  false+  precision")
    for lane, g in sorted(agg.items()):
        prec = f"{100 * g['confirmed'] / g['found']:.0f}%" if g["found"] else "-"
        print(f"{lane:16} {g['reviews']:7}  {g['found']:5}  {g['confirmed']:9}  {g['false_positive']:6}  {prec:>9}")
    return 0


def main(argv):
    p = argparse.ArgumentParser(prog="review-lane", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    tier_help = "quick (normal): everyday review. premium (smart): judgement-heavy and adversarial. Codex model and effort come from review.quick_* and review.premium_* policy"
    pk = sub.add_parser("pick"); pk.add_argument("--need", choices=["opus"]); pk.add_argument("--fresh", action="store_true")
    pk.add_argument("--tier", choices=sorted(TIERS) + sorted(TIER_ALIASES), default="normal", help=tier_help)
    pr = sub.add_parser("probe"); pr.add_argument("--fresh", action="store_true")
    pr.add_argument("--tier", choices=sorted(TIERS) + sorted(TIER_ALIASES), default="normal", help=tier_help)
    sub.add_parser("ab")
    ld = sub.add_parser("lead"); ld.add_argument("lane", nargs="?", choices=[n for n, _, _ in LANES if n != "opus"])
    ld.add_argument("--reset", action="store_true"); ld.add_argument("--note")
    rc = sub.add_parser("record")
    rc.add_argument("--lane", required=True, choices=sorted(set(ALL_LANE_NAMES) | set(GEMINI_MODELS))); rc.add_argument("--change", required=True)
    for k in ("--found", "--confirmed", "--false-positive"):
        rc.add_argument(k, type=int, required=True)
    rc.add_argument("--note")
    rp = sub.add_parser("report"); rp.add_argument("--days", type=int, default=30)
    rv = sub.add_parser("review")
    rv.add_argument("--lane", required=True, choices=("codex",) + GEMINI_MODELS)
    rv.add_argument("--tier", choices=sorted(TIERS) + sorted(TIER_ALIASES), default="normal",
                    help="which Codex lane runs: quick or premium (premium is the default for adversarial review)")
    rv.add_argument("--repo", default=".")
    rv.add_argument("--range", required=True, help="git range, e.g. origin/main...HEAD")
    rv.add_argument("--out"); rv.add_argument("--timeout", type=int, default=900); rv.add_argument("--focus")
    rv.add_argument("--paths", nargs="+", help="limit the diff to these paths (a large diff can exceed a lane's context)")
    a = p.parse_args(argv)
    if getattr(a, "tier", None):
        a.tier = TIER_ALIASES.get(a.tier, a.tier)
    return {"pick": cmd_pick, "probe": cmd_probe, "ab": cmd_ab, "record": cmd_record, "report": cmd_report,
            "lead": cmd_lead, "review": cmd_review}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
