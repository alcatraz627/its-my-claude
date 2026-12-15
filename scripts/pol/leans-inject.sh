#!/usr/bin/env bash
# Tells a starting or just-compacted session the owner's leans.
# The session-start lane runs each of its scripts through bash with no arguments, so this forwards the payload.
exec python3 "$(dirname "${BASH_SOURCE[0]}")/leans.py" hook-start
