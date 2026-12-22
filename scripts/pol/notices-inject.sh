#!/usr/bin/env bash
# Tells a starting session the owner's messages to every agent, and this project's old leftovers.
# The session-start lane runs each of its scripts through bash with no arguments, so this forwards the payload.
exec python3 "$(dirname "${BASH_SOURCE[0]}")/notices.py" hook-start
