#!/usr/bin/env bash
# guard-github-agent-marker.sh: no comment reaches GitHub under the owner's
# account without the owner's attribution marker in its body.
#
# Owner ruling 2026-08-24, after two S3s on the same slug
# (agent-comment-posted-without-agent-attribution): every agent-written comment
# posted via gh reads as the owner in a notification preview unless the marker
# is in the body. Since 2026-12-11 the bracket names the agent (its ipc alias,
# or its session id when it has none) and a readable date and time, in italics;
# the old joke phrases are retired (owner ruling 2026-12-11).
#
# NO BYPASS BY DESIGN. The owner asked for no mute file, so this guard has
# none; the only way past it is to add the marker, and the block message
# hands the agent the exact line to paste.
set -u

MARKER_HEAD="Generated via a 🤖 on @"
# The bracket: "_<agent>, <Mon D, YYYY HH:MM TZ>_", for example "_v-auth, Dec 11, 2026 21:58 IST_".
BRACKET_RE='machine \(_[^,_ ]+, [A-Z][a-z]{2} [0-9]{1,2}, [0-9]{4} [0-9]{1,2}:[0-9]{2}( [A-Z+0-9:-]+)?_\)'

command -v jq >/dev/null 2>&1 || exit 0
input=$(cat 2>/dev/null) || exit 0
tool=$(printf '%s' "$input" | jq -r '.tool_name // empty' 2>/dev/null)
case "$tool" in
  # The GitHub MCP posts the same comments without any gh command, so its
  # comment tools are checked on their body fields instead of a command line.
  mcp__github__add_issue_comment|mcp__github__create_pull_request_review)
    cmd=$(printf '%s' "$input" | jq -r '[.tool_input.body // empty, (.tool_input.comments // [])[].body // empty] | join("\n")' 2>/dev/null)
    ;;
  mcp__*) exit 0 ;;
  *) cmd=$(printf '%s' "$input" | jq -r '.tool_input.command // empty' 2>/dev/null) ;;
esac
[ -n "$cmd" ] || { case "$tool" in mcp__*) ;; *) exit 0 ;; esac; }

# Only a gh that would actually RUN counts. A heredoc that writes a script, an
# echo, or a commit message can name a gh posting command without posting
# anything, so the Bash command is reduced to its real gh commands first
# (shell-scan.py: heredoc bodies and quoted text are data; `bash -c "gh ..."` is
# a command). If the scanner is missing or fails, the raw command is judged as
# before.
gh_cmd="$cmd"
case "$tool" in
  mcp__*) ;;
  *) SHELL_SCAN="$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd)/shell-scan.py"
     if scanned=$(printf '%s' "$cmd" | python3 "$SHELL_SCAN" gh 2>/dev/null); then gh_cmd="$scanned"; fi ;;
esac

# Posting surfaces only. Reads (gh pr view, gh api GET) pass untouched, and so
# does everything that is not a comment/review write.
posts=0
case "$tool" in mcp__github__*) posts=1 ;; esac
if printf '%s' "$gh_cmd" | grep -qE 'gh (pr|issue) comment'; then posts=1; fi
# PR and issue bodies read as the owner too (a body-less `gh pr edit --title` is not gated).
if printf '%s' "$gh_cmd" | grep -qE 'gh (pr|issue) (create|edit)' \
   && printf '%s' "$gh_cmd" | grep -qE -- '(--body|--body-file|(^| )-b |(^| )-F )'; then posts=1; fi
if printf '%s' "$gh_cmd" | grep -qE 'gh api' \
   && printf '%s' "$gh_cmd" | grep -qE '(comments|reviews)' \
   && printf '%s' "$gh_cmd" | grep -qE '(-X|--method) *(POST|PATCH|PUT)|-F +body|-f +body|--field +body|--raw-field +body'; then posts=1; fi
[ "$posts" = "1" ] || exit 0

# Body text = the inline command plus every readable file it names as a body source.
body="$cmd"
cwd=$(printf '%s' "$input" | jq -r '.cwd // empty' 2>/dev/null)
# --body-file X, --body-file=X, -F X (gh pr/issue create), -F body=@X, --field body=@X
files=$(printf '%s' "$cmd" | grep -oE -- '(--body-file[= ]+[^ ]+|body=@[^ ]+|(^| )-F [^ =]+( |$))' \
        | sed -E 's/--body-file[= ]+//; s/body=@//; s/^ ?-F //' | tr -d '"'"'" )
for f in $files; do
  p="$f"
  case "$p" in /*) ;; *) p="${cwd:-.}/$f" ;; esac
  [ -f "$p" ] && body="$body
$(cat "$p")"
done

# The marker must be there AND its bracket must name the agent and the time.
problem="missing"
marker_line=$(printf '%s\n' "$body" | grep -F "$MARKER_HEAD" | head -1)
if [ -n "$marker_line" ]; then
  problem="bracket"
  printf '%s' "$marker_line" | grep -qE "$BRACKET_RE" && problem=""
fi
[ -z "$problem" ] && exit 0

# The agent's name: its ipc alias for this session, else the first part of the session id.
sid=$(printf '%s' "$input" | jq -r '.session_id // empty' 2>/dev/null)
agent=$(claude-ipc peers --by-session 2>/dev/null | jq -r --arg s "$sid" '.peers[] | select(.sessionId == $s) | .aliases[0]' 2>/dev/null | head -1)
[ -n "$agent" ] || agent="${sid%%-*}"
[ -n "$agent" ] || agent="agent"
when=$(date '+%b %-d, %Y %H:%M %Z')
GH_LOGIN=$(gh api user --jq .login 2>/dev/null || echo "the-logged-in-gh-user")
if [ "$problem" = "bracket" ]; then
  echo "⛔ AGENT MARKER BRACKET IS WRONG: it must name the agent and a readable date and time, not a phrase. Replace the whole marker line with the one below." >&2
fi
cat >&2 <<EOF
⛔ AGENT MARKER MISSING OR WRONG: this posts to GitHub under the owner's account,
and its body must carry the attribution marker (owner ruling 2026-08-24, no
bypass exists for this gate).

Add this line near the TOP of the comment body (line 2 of the body is the
ruled spot), as a markdown blockquote, then re-run the same command:

  > Generated via a 🤖 on @${GH_LOGIN} machine (_${agent}, ${when}_)

The bracket names the agent (its ipc alias, else its session id) and when it
wrote the text. If the body comes from a file, add the line to the file. Reads and non-comment gh commands are not
gated.

This marker is the owner's "an agent wrote this" disclosure, and it is
required even where an instruction says "no attribution lines". It is not a
Claude signature. Claude session attribution stays banned everywhere: a
claude.ai or session link, "Generated with Claude Code", a Claude-Session or
Co-Authored-By Claude trailer (guard-commit-signature.sh blocks those; owner
ruling 2026-12-11).
EOF
exit 2
