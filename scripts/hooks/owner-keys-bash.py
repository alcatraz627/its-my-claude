#!/usr/bin/env python3
"""Says whether a Bash command would change the owner keys folder, read the way the shell reads it.

guard-owner-keys.sh calls this for Bash. A command asks only when it would
write to a path that resolves inside the keys folder, or runs code that names
that folder. Text that merely mentions the folder (a commit message, an ipc
message) and files that merely share the name (guard-owner-keys.sh) pass,
per the shared ruling of 2026-09-10: a word mention is not a command.

- a write redirect whose target resolves inside the folder asks;
- an argument that resolves inside the folder asks, unless the command is a
  plain read (ls, cat, stat ...);
- code an interpreter runs (python -c, node -e, a heredoc fed to python) that
  spells the folder's path asks.

Usage: owner-keys-bash.py <keys_dir_resolved> <cwd_resolved_or_empty> [keys_dir_as_configured],
command on stdin.
Prints the ask reason on a match, nothing otherwise. Exit 2 when the command
cannot be read, so the caller falls back to its strict check.
"""
import importlib.util
import os
import sys

READS = {"ls", "cat", "head", "tail", "stat", "file", "rg", "grep", "wc", "shasum",
         "sha256sum", "md5", "bat", "less", "test", "["}
INTERPRETERS = {"python", "python3", "node", "perl", "ruby", "osascript", "deno", "bun", "swift", "php"}
HOME = os.path.expanduser("~")


def load_shellparse():
    here = os.path.dirname(os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location("shellparse", os.path.join(here, "shellparse.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def resolves_inside(text, keys_real, cwd_real):
    "True when `text`, read as a path, lands in the keys folder."
    if not text or any(ch.isspace() for ch in text):
        return False
    t = text.replace("${HOME}", HOME).replace("$HOME", HOME)
    t = os.path.expanduser(t)
    if not os.path.isabs(t):
        if not cwd_real:
            return False
        t = os.path.join(cwd_real, t)
    real = os.path.realpath(t)
    return real == keys_real or real.startswith(keys_real + "/")


def spellings(keys_real, keys_given=""):
    "The ways code could write the folder's path: as configured, resolved, ~/..., $HOME/..."
    out = {keys_real, keys_given.rstrip("/")} - {""}
    if keys_real.startswith(HOME + "/"):
        rel = keys_real[len(HOME) + 1:]
        out |= {"~/" + rel, "$HOME/" + rel, "${HOME}/" + rel}
    return out


def main() -> int:
    keys_real = sys.argv[1] if len(sys.argv) > 1 else ""
    cwd_real = sys.argv[2] if len(sys.argv) > 2 else ""
    if not keys_real:
        return 0
    cmd = sys.stdin.read()
    try:
        sp = load_shellparse()
        p = sp.parse(cmd)
        if not p.ok:
            return 2
    except Exception:  # noqa: BLE001  unreadable: the caller stays strict
        return 2

    names = spellings(keys_real, sys.argv[3] if len(sys.argv) > 3 else "")
    in_keys_cwd = bool(cwd_real) and (cwd_real == keys_real or cwd_real.startswith(keys_real + "/"))
    hits = []
    for c in p.commands:
        name = os.path.basename(c.name or "")
        for r in c.redirects:
            if r.target is not None and r.op in sp.WRITE_OPS and resolves_inside(r.target.text, keys_real, cwd_real):
                hits.append(f"{name or 'a redirect'} writes to {r.target.text}")
        if in_keys_cwd and name and name not in READS:
            hits.append(f"{name} runs inside the owner keys folder")
            continue
        for w in c.argv[1:]:
            if name in INTERPRETERS and any(n in w.text for n in names):
                hits.append(f"{name} code names the owner keys folder")
            elif name not in READS and resolves_inside(w.text, keys_real, cwd_real):
                hits.append(f"{name} {w.text}")
    for h in p.heredocs:
        owner = p.commands[h.owner] if h.owner is not None else None
        if owner is not None and os.path.basename(owner.name or "") in INTERPRETERS \
                and any(n in (h.body or "") for n in names):
            hits.append(f"{owner.name} heredoc names the owner keys folder")
    if hits:
        print("; ".join(dict.fromkeys(hits))[:300])
    return 0


sys.exit(main())
