#!/bin/bash
# Keep a Claude Remote Control server running, so claude.ai/code and the
# Claude mobile app can start sessions on this Mac.
#
# Runs under pm2 (process name "claude-rc"), started and stopped from the
# Switchboard Services section. Sessions run in CLAUDE_RC_DIR. Capacity and
# permission mode are fixed here on purpose: the owner chose bypass mode for
# spare-capacity sessions, so edit these lines to change them.

CLAUDE_RC_DIR="${CLAUDE_RC_DIR:-$HOME/Code/Claude}"
CLAUDE_RC_BIN="$HOME/.local/bin/claude"

cd "$CLAUDE_RC_DIR" || { echo "claude-rc: cannot enter $CLAUDE_RC_DIR" >&2; exit 1; }
exec "$CLAUDE_RC_BIN" remote-control \
  --capacity 3 \
  --permission-mode bypassPermissions \
  --remote-control-session-name-prefix rc-spare
