#!/usr/bin/env python3
"""Run svc's verbs on the Pi from this Mac.

The Pi runs its services under PM2, the same as svc on the Mac, so `svc pi up NAME`
starts one there and `svc pi down NAME` stops it. The Pi is reached by its tailnet
name first and by csync's ssh route when the tailnet is down (owner, 2026-12-18:
"tailnet name is to be preferred but keep the ssh as a fallback"). On the Pi it runs
svc itself when the gcc is there, and PM2 directly otherwise.

Usage: svc-pi.py route | status | up NAME | down NAME | need NAME
Settings: SVC_PI_NAME (tailnet machine name, default raspberrypi), SVC_PI_CSYNC (csync host, default csync-rpi).
"""
import json
import os
import shlex
import subprocess
import sys

NAME = os.environ.get("SVC_PI_NAME", "raspberrypi")
CSYNC_HOST = os.environ.get("SVC_PI_CSYNC", "csync-rpi")
CSYNC_CONFIG = os.path.expanduser(os.environ.get("SVC_PI_CSYNC_CONFIG", "~/.config/csync/ssh_config"))
SSH = os.environ.get("SVC_PI_SSH", "ssh")
TAILSCALE = os.environ.get("SVC_PI_TAILSCALE", "tailscale")
OPTS = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=5"]
REMOTE_SVC = "$HOME/.claude/scripts/dev-servers/svc.sh"


def tailnet_target():
    """The Pi's tailnet name when the tailnet is up and the Pi is online on it, else None and why."""
    try:
        r = subprocess.run([TAILSCALE, "status", "--json"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, "tailscale did not answer (%s)" % e.__class__.__name__
    if r.returncode != 0:
        return None, (r.stderr or r.stdout).strip() or "tailscale is not running"
    try:
        state = json.loads(r.stdout)
    except ValueError:
        return None, "tailscale gave no status"
    # A stopped tailscale still answers, with an empty peer list, so its state says why.
    if state.get("BackendState", "Running") != "Running":
        return None, "tailscale is %s on this Mac" % str(state.get("BackendState")).lower()
    peers = (state.get("Peer") or {}).values()
    for p in peers:
        host = str(p.get("HostName") or "")
        dns = str(p.get("DNSName") or "").split(".")[0]
        if NAME in (host, dns):
            return (dns or host, None) if p.get("Online") else (None, "%s is offline on the tailnet" % NAME)
    return None, "no tailnet device is named %s" % NAME


def routes():
    """The ways to reach the Pi, in the owner's order: tailnet name, then csync's ssh."""
    target, why = tailnet_target()
    out = []
    if target:
        out.append(("tailnet", [SSH, *OPTS, target]))
    out.append(("csync ssh", [SSH, "-F", CSYNC_CONFIG, *OPTS, CSYNC_HOST]))
    return out, why


def run(remote):
    """Run a command on the Pi by the first route that connects. ssh exits 255 when it cannot connect."""
    tried, (ways, why) = [], routes()
    if why:
        tried.append("tailnet: " + why)
    for name, base in ways:
        r = subprocess.run(base + [remote], capture_output=True, text=True, timeout=60)
        if r.returncode != 255:
            return name, r
        tried.append("%s: %s" % (name, (r.stderr.strip().splitlines() or ["could not connect"])[-1]))
    print("svc pi: the Pi cannot be reached.\n  " + "\n  ".join(tried), file=sys.stderr)
    sys.exit(3)


def main(argv):
    verb = argv[0] if argv else ""
    if verb not in ("route", "status", "up", "down", "need") or (verb in ("up", "down", "need") and len(argv) < 2):
        print(__doc__.strip().split("\n\n")[-1], file=sys.stderr)
        return 2
    if verb == "route":
        name, r = run("echo ok")
        print("reached the Pi by " + name)
        return 0
    svc_verb = {"status": "status", "up": "up", "down": "down", "need": "need"}[verb]
    pm2 = {"status": "pm2 jlist", "up": "pm2 start", "down": "pm2 stop", "need": "pm2 start"}[verb]
    arg = " " + shlex.quote(argv[1]) if len(argv) > 1 else ""
    remote = 'if [ -x "%s" ]; then bash "%s" %s%s; else %s%s; fi' % (REMOTE_SVC, REMOTE_SVC, svc_verb, arg, pm2, arg)
    name, r = run(remote)
    sys.stdout.write(r.stdout)
    sys.stderr.write(r.stderr)
    print("(by %s)" % name, file=sys.stderr)
    return r.returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
