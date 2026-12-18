#!/usr/bin/env python3
"""May a Codex seat be dispatched right now? The Codex-side sibling of
scripts/cron/usage-gate.sh, same output contract.

Prints one TAB-separated line, VERDICT<TAB>detail, and exits:
  0  PASS   headroom in every window the account reports, or an honest UNKNOWN
            (a broken read must never silently kill the seats; the detail says so)
  1  GATED  a window's usedPercent is at or above the threshold; do not dispatch
  2  crashed, with the reason on stderr (the launcher refuses the seat and quotes it)

stdout carries the verdict line and nothing after it; stderr stays empty unless the gate
crashed, and any warning (an unreadable policy value, a cache that would not save) is a
"[note: ...]" suffix on the verdict line.

Reads the numbers from Codex itself: spawns `codex app-server` on stdio, sends
the JSON-RPC handshake (initialize, initialized) and `account/rateLimits/read`,
and parses the reply. There is no CLI flag that prints them (verified against
the 0.153.4 manual, App Server section; `codex app-server --listen stdio://`
and the live read re-checked on 0.177.4). The last good reading is cached at
$CODEX_GATE_CACHE (default ~/.claude/adapters/codex/state/limits.json) so hooks
that fire on every seat start can answer from the cache within its TTL instead
of spawning an app-server each time.

Env:
  CODEX_GATE_PCT         used-percent threshold, default 75 (owner default:
                         stand down at 25% remaining, ruled 2026-09-11)
  CODEX_GATE_CACHE       cache path
  CODEX_GATE_MAX_AGE_S   cache TTL, default 600
  CODEX_GATE_TIMEOUT_S   app-server round trip cap, default 20
  ~/.claude/.no-codex-usage-gate   owner mute (machine-wide, listed by muted-gates)
Flags:  --fresh (ignore cache)  --json (print the raw rateLimits object)
"""
import json
import os
import select
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../../scripts/pol"))
import when_on  # noqa: E402

HOME = Path.home()
POLICY_REASON = ""
# Problems found on the way to the verdict. They ride on the verdict line and never go to stderr:
# a caller that reads stdout and stderr as one stream takes the last line as the verdict, and a
# warning printed after it would hide a GATED.
NOTES = []


def _policy_pct():
    """The owner's threshold from the policy store (ops.codex_gate_pct), or None."""
    pol = os.environ.get("POL_SH") or str(HOME / ".claude/scripts/pol/pol.sh")
    try:
        if when_on.on():
            global POLICY_REASON
            r = subprocess.run(["bash", pol, "get", "ops.codex_gate_pct", "--decision"],
                               capture_output=True, text=True, timeout=5)
            threshold, _, POLICY_REASON = r.stdout.rstrip("\n").partition("\t")
            return int(threshold) if r.returncode == 0 else None
        r = subprocess.run(["bash", pol, "get", "ops.codex_gate_pct"], capture_output=True, text=True, timeout=5)
        return int(r.stdout.strip()) if r.returncode == 0 else None
    except Exception as e:  # noqa: BLE001 - a broken policy read falls back to the default, and says so
        NOTES.append(f"policy threshold unreadable ({type(e).__name__}: {e}); using 75")
        return None


def _threshold():
    """Used-percent at which a seat is refused. An explicit 0 is a value, not "unset"."""
    env = os.environ.get("CODEX_GATE_PCT")
    if env not in (None, ""):
        try:
            return int(env)
        except ValueError:
            NOTES.append(f"CODEX_GATE_PCT={env!r} is not a whole number; using the policy value")
    pol = _policy_pct()
    return 75 if pol is None else pol


# An explicit CODEX_GATE_PCT wins (tests, one-off runs); then the policy; then 75.
PCT = _threshold()
CACHE = Path(os.environ.get("CODEX_GATE_CACHE", HOME / ".claude/adapters/codex/state/limits.json"))
MAX_AGE = int(os.environ.get("CODEX_GATE_MAX_AGE_S", "600") or 600)
TIMEOUT = int(os.environ.get("CODEX_GATE_TIMEOUT_S", "20") or 20)
MUTE = HOME / ".claude/.no-codex-usage-gate"


def say(verdict, detail, code):
    if POLICY_REASON:
        detail += ". " + POLICY_REASON
    if NOTES:
        detail += " [note: " + "; ".join(NOTES) + "]"
    print(f"{verdict}\t{detail}")
    sys.exit(code)


def read_live():
    """One app-server round trip. Returns the rateLimits result dict or raises.

    The wait is a real deadline (select on the pipe), so an app-server that stays
    silent cannot hang the caller. Its stderr is kept and quoted in the error, so
    a changed flag or a crash shows up in the verdict instead of vanishing.
    """
    errf = tempfile.TemporaryFile()
    proc = subprocess.Popen(
        ["codex", "app-server", "--listen", "stdio://"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errf,
    )

    def why():
        errf.seek(0)
        tail = errf.read().decode("utf-8", "replace").strip()
        return f"; codex stderr: {tail[-400:]}" if tail else ""

    msgs = [
        {"method": "initialize", "id": 0, "params": {"clientInfo": {"name": "gcc_codex_usage_gate", "title": "gcc codex usage gate", "version": "1.0.0"}}},
        {"method": "initialized", "params": {}},
        {"method": "account/rateLimits/read", "id": 1},
    ]
    try:
        try:
            for m in msgs:
                proc.stdin.write((json.dumps(m) + "\n").encode())
            proc.stdin.flush()
        except OSError:
            pass  # the server already exited; the read below reports why
        deadline = time.time() + TIMEOUT
        fd, buf = proc.stdout.fileno(), b""
        while True:
            left = deadline - time.time()
            if left <= 0 or not select.select([fd], [], [], left)[0]:
                raise TimeoutError(f"no rateLimits reply within {TIMEOUT}s{why()}")
            chunk = os.read(fd, 65536)
            if not chunk:
                raise RuntimeError(f"codex app-server closed before replying (exit {proc.poll()}){why()}")
            buf += chunk
            *lines, buf = buf.split(b"\n")
            for line in lines:
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if rec.get("id") == 1:
                    if "error" in rec:
                        raise RuntimeError(f"rpc error: {rec['error']}")
                    return rec.get("result", {})
    finally:
        try:
            proc.kill()
        except OSError:
            pass
        proc.wait()
        errf.close()


def windows(result):
    """Yield (label, usedPercent, resetsAt) for every window the account reports."""
    seen = []
    def add(label, w):
        if not isinstance(w, dict):
            return
        try:
            pct = int(float(w.get("usedPercent")))  # a numeric string counts too (validator minor)
        except (TypeError, ValueError):
            return
        seen.append((label, pct, w.get("resetsAt"), w.get("windowDurationMins")))
    rl = result.get("rateLimits") or {}
    add("primary", rl.get("primary")); add("secondary", rl.get("secondary"))
    for lid, obj in (result.get("rateLimitsByLimitId") or {}).items():
        if lid == rl.get("limitId"):
            continue
        add(f"{lid}.primary", (obj or {}).get("primary")); add(f"{lid}.secondary", (obj or {}).get("secondary"))
    return seen


def main():
    fresh = "--fresh" in sys.argv
    want_json = "--json" in sys.argv
    if MUTE.exists():
        say("PASS", f"MUTED: {MUTE} present (owner mute)", 0)
    result, source = None, "cache"
    if not fresh and CACHE.exists() and time.time() - CACHE.stat().st_mtime < MAX_AGE:
        try:
            result = json.loads(CACHE.read_text())
        except (OSError, ValueError):
            result = None
    if result is None:
        source = "live"
        try:
            result = read_live()
        except Exception as e:  # noqa: BLE001 - any failure is an honest UNKNOWN
            say("PASS", f"UNKNOWN: could not read rate limits ({type(e).__name__}: {e})", 0)
        try:
            CACHE.parent.mkdir(parents=True, exist_ok=True)
            CACHE.write_text(json.dumps(result))
        except OSError as e:  # the live reading still counts; only the cache is lost
            NOTES.append(f"cache not written to {CACHE} ({e})")
    if want_json:
        print(json.dumps(result, indent=2))
    ws = windows(result)
    if not ws:
        say("PASS", f"UNKNOWN: no usedPercent windows in reply ({source})", 0)
    detail = " ".join(f"{l}={p}%" + (f"/{d}m" if d else "") for l, p, _, d in ws)
    reached = (result.get("rateLimits") or {}).get("rateLimitReachedType")
    hot = [l for l, p, _, _ in ws if p >= PCT]
    if hot or reached:
        say("GATED", f"{detail} (threshold {PCT}% used{', reached=' + str(reached) if reached else ''}; {source})", 1)
    say("PASS", f"{detail} ({source})", 0)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001 - exit 2, so a crash is never mistaken for GATED (exit 1)
        print(f"codex-usage-gate: crashed ({type(e).__name__}: {e})", file=sys.stderr)
        sys.exit(2)
