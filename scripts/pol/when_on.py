"""Whether conditional rules count right now: yes once the owner has saved one in the app.

The app writes the rule file on the first Apply. Until it exists, every setting reads exactly
as it did before rules came in. GCC_WHEN=0 keeps a process on the plain values, and GCC_WHEN=1
turns rules on without a file. The shell twin is when-on.sh.
"""
import os


def on():
    forced = os.environ.get("GCC_WHEN", "")
    if forced:
        return forced == "1"
    root = os.environ.get("POL_ROOT") or os.path.expanduser("~/.claude/policy")
    return os.path.exists(os.path.join(root, "when.json"))
