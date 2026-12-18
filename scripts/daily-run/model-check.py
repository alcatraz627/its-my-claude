#!/usr/bin/env python3
"""Says when a model family we use has a newer version, or a new family appears.

Asks lm what the Gemini key and the GPT login offer, and compares that with the models lm is set
to use. Claude models are not checked: Claude Code's own names (opus, sonnet) follow new versions
by themselves. Prints one line per finding, or one line saying everything is current. Exit 1 when
a provider could not be asked, so a silent failure never reads as "nothing new".

  model-check.py            look now (the first-Tuesday job runs this)
"""
import json
import os
import re
import subprocess
import sys

LM = os.environ.get("MODEL_CHECK_LM") or os.path.expanduser("~/.local/bin/lm")
SEEN = os.environ.get("MODEL_CHECK_SEEN") or os.path.expanduser("~/.claude/state/daily-run/models-seen.json")
ASKS = {"Gemini": ["gemini", "models", "discover", "--json"], "GPT": ["gpt", "models", "--discover", "--json"]}
# Text models only: lm uses none of these for agent work.
OTHER_JOBS = re.compile(r"tts|image|banana|lyria|robotics|transcribe|computer-use|omni|antigravity|deep-research|gemma|"
                        r"preview|latest")


def split(name):
    """("gemini-neon", (4,)) from gemini-4-neon: the family, and the version as numbers to compare."""
    m = re.match(r"^([a-z]+)-(\d+(?:\.\d+)*)(?:-(.+))?$", name)
    if not m:
        return name, ()
    return "-".join(x for x in (m.group(1), m.group(3)) if x), tuple(int(n) for n in m.group(2).split("."))


def findings(provider, listed, offered, seen):
    """Plain lines: a family in use with a newer version, then families first offered since the last look."""
    ours, theirs = {}, {}
    for names, into in ((listed, ours), (offered, theirs)):
        for name in names:
            family, version = split(name)
            if version >= into.get(family, ((), ""))[0]:
                into[family] = (version, name)
    out = ["%s: %s is out; lm uses %s" % (provider, theirs[f][1], ours[f][1])
           for f in sorted(ours) if f in theirs and theirs[f][0] > ours[f][0]]
    if seen is not None:
        known = {split(n)[0] for n in seen} | set(ours)
        out += ["%s: new family, %s" % (provider, theirs[f][1]) for f in sorted(theirs) if f not in known]
    return out


def main():
    try:
        with open(SEEN) as f:
            seen = json.load(f)
    except (OSError, ValueError):
        seen = {}
    lines, failed = [], []
    for provider, ask in ASKS.items():
        try:
            r = subprocess.run([LM] + ask, capture_output=True, text=True, timeout=120)
            reply = json.loads(r.stdout)
            offered = [m["model"] for m in reply["offered"] if not OTHER_JOBS.search(m["model"])]
            if not offered:
                raise ValueError("no models offered")
            lines += findings(provider, reply["listed"], offered, seen.get(provider))
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as e:
            failed.append("%s: could not ask (%s)" % (provider, str(e)[:120] or type(e).__name__))
            continue
        seen[provider] = sorted(set(offered) | set(seen.get(provider) or []))
    os.makedirs(os.path.dirname(SEEN), exist_ok=True)
    with open(SEEN + ".tmp", "w") as f:
        json.dump(seen, f, indent=1)
    os.replace(SEEN + ".tmp", SEEN)
    print("\n".join(lines + failed) or "Every model lm uses is the newest of its family.")
    if lines:
        print("To switch: the lists are GEMINI_MODELS and GPT_MODELS in ~/Code/local-models/config.sh")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
