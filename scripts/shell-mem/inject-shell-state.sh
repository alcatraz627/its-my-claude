#!/usr/bin/env bash
# Retired: listed background commands before each prompt. Claude Code reports its own background commands now.
#
# It read two days of shell logs on every prompt, up to 12 seconds, and its answer was in a shape no session
# received. It stays as a quick yes because a session keeps the hooks it started with, and a missing script
# here would block that session's prompts.
cat > /dev/null 2>&1
exit 0
