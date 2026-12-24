#!/usr/bin/env python3
"""Keeps what waits for the owner's OK, so that an approval covers the one push or call it was given for.

guard-git-push.sh and guard-policy.sh hold a push or a call until the owner approves it. This is their shared
record: a hold file names each thing that waits, with its own code, and an approval file holds the codes the
owner approved. An approval is used up only by the thing its code belongs to.

  approval-hold.py ask HOLD ID JSON APPROVED   register it, or find it again; prints its code
  approval-hold.py use HOLD APPROVED ID   exit 0 when it is approved, and use the approval up; 1 when it is not
  approval-hold.py list HOLD APPROVED     one line each: code, 1 when approved, what it is
  approval-hold.py approve HOLD APPROVED CODE

The newest hold is at the top level of the file, as Switchboard and the checkpoint tools read it; earlier ones
are under "others". An empty approval file, as a click or a `touch` leaves it, stands for the newest.
"""
import json
import os
import secrets
import sys
import time

KEEP = 6


def read(hold):
    try:
        with open(hold) as f:
            top = json.load(f)
        others = top.pop("others", [])
        return [e for e in [top] + (others if isinstance(others, list) else []) if isinstance(e, dict) and e.get("nonce")]
    except (OSError, ValueError, AttributeError):
        return []


def replace(path, text):
    tmp = "%s.%d.tmp" % (path, os.getpid())
    with open(tmp, "w") as f:
        f.write(text)
    os.replace(tmp, path)


def write(hold, entries):
    if entries:
        replace(hold, json.dumps(dict(entries[0], **({"others": entries[1:KEEP]} if entries[1:] else {}))) + "\n")
    else:
        drop(hold)


def drop(path):
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


def granted(approved, entries):
    """The approved codes, or None when there is no approval. An empty file means the newest hold."""
    try:
        with open(approved) as f:
            codes = f.read().split()
    except OSError:
        return None
    return codes or [e["nonce"] for e in entries[:1]]


def ask(hold, ident, fields, approved):
    entries = read(hold)
    # An approval that names nothing was given for what was newest until now, so it says so before that changes.
    codes = granted(approved, entries)
    if codes:
        replace(approved, "\n".join(codes) + "\n")
    mine = next((e for e in entries if e.get("id") == ident), None)
    if mine is None:
        mine = dict(fields, nonce=secrets.token_hex(4), id=ident, ts=int(time.time()))
    write(hold, [mine] + [e for e in entries if e is not mine])
    print(mine["nonce"])


def use(hold, approved, ident):
    entries = read(hold)
    codes = granted(approved, entries)
    if codes is None:
        return 1
    if not entries:
        drop(approved)
        # Nothing is on record: only the owner's own `touch` gives an approval without a code.
        return 1 if codes else 0
    mine = next((e for e in entries if e.get("id") == ident and e["nonce"] in codes), None)
    if mine is None:
        return 1
    left = [c for c in codes if c != mine["nonce"]]
    # The approval goes first: if anything after it fails, the push is asked for again and never let through twice.
    if left:
        replace(approved, "\n".join(left) + "\n")
    else:
        drop(approved)
    write(hold, [e for e in entries if e is not mine])
    return 0


def main():
    verb, hold = sys.argv[1], sys.argv[2]
    if verb == "ask":
        ask(hold, sys.argv[3], json.loads(sys.argv[4]), sys.argv[5])
    elif verb == "use":
        return use(hold, sys.argv[3], sys.argv[4])
    elif verb == "list":
        entries = read(hold)
        codes = granted(sys.argv[3], entries) or []
        for e in entries:
            print("%s\t%d\t%s" % (e["nonce"], e["nonce"] in codes, " ".join(str(e.get("call") or e.get("what") or e.get("target") or "").split())))
    elif verb == "approve":
        entries, code = read(hold), sys.argv[4]
        if code not in [e["nonce"] for e in entries]:
            return 1
        codes = granted(sys.argv[3], entries) or []
        replace(sys.argv[3], "\n".join(dict.fromkeys(codes + [code])) + "\n")
    else:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
