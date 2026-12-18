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
# The hook writes the line itself when it can (owner, 2026-12-14: "fix the issue
# at the hook level"). Some sessions are told not to write attribution lines, so
# asking the agent to add one stopped the PR. When one gh command posts one body
# file, the line goes into that file and the call runs. Inline text, a file git
# tracks, and a command that does more than the one post are refused as before.
# This is the "an agent wrote this" line only. Claude session attribution stays
# banned by guard-commit-signature.sh.
#
# NO BYPASS BY DESIGN. The owner asked for no mute file, so this guard has
# none; no text is posted without the marker.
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
# A pull request opened with no description has no agent-written text to attribute (owner, 2026-12-19).
case "$tool" in mcp__*) ;; *) [ "$(printf '%s' "$cmd" | python3 "$SHELL_SCAN" empty-pr 2>/dev/null)" = yes ] && exit 0 ;; esac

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
# One file that carries the line twice gets cleaned up too, but is never refused:
# a review with several comments rightly has one line in each.
if [ -z "$problem" ] && [ "$(printf '%s\n' "$body" | grep -cE "^(> ?)?$MARKER_HEAD")" -gt 1 ]; then
  problem="double"
fi
[ -z "$problem" ] && exit 0

# The agent's name: its ipc alias for this session, else the first part of the session id.
sid=$(printf '%s' "$input" | jq -r '.session_id // empty' 2>/dev/null)
agent=$(claude-ipc peers --by-session 2>/dev/null | jq -r --arg s "$sid" '.peers[] | select(.sessionId == $s) | .aliases[0]' 2>/dev/null | head -1)
[ -n "$agent" ] || agent="${sid%%-*}"
[ -n "$agent" ] || agent="agent"
when=$(date '+%b %-d, %Y %H:%M %Z')
GH_LOGIN=$(gh api user --jq .login 2>/dev/null || echo "the-logged-in-gh-user")
LINE="> Generated via a 🤖 on @${GH_LOGIN} machine (_${agent}, ${when}_)"

# Write the line into the body file. Prints the file's path, or fails and changes nothing.
stamp() {
  HOOK_INPUT="$input" LINE="$LINE" MARKER_HEAD="$MARKER_HEAD" \
  HOOK_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd)" python3 -I - <<'PY'
import importlib.util, json, os, re, subprocess, sys

data = json.loads(os.environ["HOOK_INPUT"])
spec = importlib.util.spec_from_file_location("shell_scan", os.path.join(os.environ["HOOK_DIR"], "shell-scan.py"))
scan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scan)
commands = scan.shellparse.parse(data["tool_input"]["command"]).commands
# Another command in the same call could rewrite the file after this check.
if len(commands) != 1 or commands[0].name != "gh" or commands[0].via != "top":
    sys.exit(1)
words = commands[0].argv
argv = commands[0].words()
api = "api" in argv[1:3]
found, inline, i = [], False, 1
while i < len(argv):
    word, at = argv[i], i
    flag, eq, value = word.partition("=") if word.startswith("--") else (word, "", "")
    if flag in ("--body-file", "--body", "-b", "-F", "-f", "--field", "--raw-field"):
        if not eq:
            i += 1
            value, at = (argv[i] if i < len(argv) else ""), i
        if api:
            if value.startswith("body=@") and flag in ("-F", "--field"):
                found.append((value[len("body=@"):], at))
            elif value.startswith("body="):
                inline = True
        elif flag in ("--body-file", "-F"):
            found.append((value, at))
        elif flag in ("--body", "-b"):
            inline = True
    i += 1
if inline or len(found) != 1:
    sys.exit(1)
name, at = found[0]
if at >= len(words) or words[at].expands or words[at].substs or name in ("", "-"):
    sys.exit(1)
path = os.path.join(data.get("cwd") or os.getcwd(), os.path.expanduser(name))
if not os.path.isfile(path):
    sys.exit(1)
# A file kept in git was not written for this post, so it is never changed here.
if subprocess.run(["git", "-C", os.path.dirname(path), "ls-files", "--error-unmatch", "--", path],
                  capture_output=True).returncode == 0:
    sys.exit(1)
with open(path, encoding="utf-8", newline="") as f:
    text = f.read()
line, lines = os.environ["LINE"], text.split("\n")
old = next((n for n, l in enumerate(lines) if os.environ["MARKER_HEAD"] in l), None)
if old is not None:
    kept = lines[:old] + [line]
    for l in lines[old + 1:]:
        if re.match("(> ?)?" + re.escape(os.environ["MARKER_HEAD"]), l):
            continue
        if not l.strip() and len(kept) > 1 and not kept[-1].strip() and kept[-2] == line:
            continue      # the gap a dropped second line leaves
        kept.append(l)
    new = "\n".join(kept)
else:
    # Under the opening words, where a notification preview looks. A long or
    # structured opening is left whole, with the line above it.
    end = next((n for n, l in enumerate(lines) if not l.strip()), len(lines))
    if 1 <= end <= 3 and not re.match(r"\s*(```|~~~|<|\||>|[-*+] |\d+\. )", lines[0]):
        rest = "\n".join(lines[end:]).lstrip("\r\n")
        new = "\n".join(lines[:end]) + "\n\n" + line + "\n" + ("\n" + rest if rest else "")
    else:
        new = line + "\n\n" + text
with open(path, "w", encoding="utf-8", newline="") as f:
    f.write(new)
print(path)
PY
}
if [ "$GH_LOGIN" != "the-logged-in-gh-user" ] && printf '%s' "$LINE" | grep -qE "$BRACKET_RE" \
   && stamped=$(stamp 2>/dev/null) && grep -qF "$LINE" "$stamped"; then
  jq -nc --arg f "$stamped" '{hookSpecificOutput: {hookEventName: "PreToolUse", additionalContext:
    ("The hook added the owner'"'"'s agent marker line to " + $f + ". Leave it in. Never add Claude session attribution.")}}'
  exit 0
fi
[ "$problem" = "double" ] && exit 0
if [ "$problem" = "bracket" ]; then
  echo "⛔ AGENT MARKER BRACKET IS WRONG: it must name the agent and a readable date and time, not a phrase. Replace the whole marker line with the one below." >&2
fi
cat >&2 <<EOF
⛔ AGENT MARKER MISSING OR WRONG: this posts to GitHub under the owner's account,
and its body must carry the attribution marker (owner ruling 2026-08-24, no
bypass exists for this gate).

You do not need to write the line. Put the body in a new file that git does not
track, and run the gh command alone with --body-file <file> (gh api: -F body=@<file>).
The hook then adds this line to the file and the call runs:

  ${LINE}

The bracket names the agent (its ipc alias, else its session id) and when it
wrote the text. Reads and non-comment gh commands are not gated.

This marker is the owner's "an agent wrote this" disclosure, and it is
required even where an instruction says "no attribution lines". It is not a
Claude signature. Claude session attribution stays banned everywhere: a
claude.ai or session link, "Generated with Claude Code", a Claude-Session or
Co-Authored-By Claude trailer (guard-commit-signature.sh blocks those; owner
ruling 2026-12-11).
EOF
exit 2
