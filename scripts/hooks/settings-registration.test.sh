#!/usr/bin/env bash
export HOOK_TEST=1  # keeps real hooks fired here out of the live ledger
# Every hook this machine registers must actually be able to run.
#
# WHY THIS EXISTS. heed-writeback.sh was committed at mode 100644 and registered
# in settings.json as a bare path, so every Stop tried to exec it and got 126.
# It stayed dead for two days while looking completely alive: the registration was
# present, its callers were arming markers, markers were appearing on disk. The
# only artifact that disagreed was a mode bit, and nothing reads mode bits. Its
# entire tier: the heed instrument for advisory nudges: recorded nothing, and
# the silence was then read as "advisories do not convert".
#
# /doctor Step 3 already checks this and would have caught it. It only runs when a
# human types /doctor, and nobody did. This suite puts the same question where a
# hook edit already goes, so the answer arrives from work rather than from ritual.
#
# THE DISTINCTION THAT MATTERS. A command's first token decides whether the mode
# bit is load-bearing:
#     ~/.claude/scripts/hooks/x.sh          bare path: MUST be executable
#     bash ~/.claude/scripts/hooks/x.sh     interpreter reads it: mode is irrelevant
# Checking every .sh mentioned anywhere in the command conflates the two and warns
# about files that are working fine, which is how a real warning gets skimmed past.

set -uo pipefail
cd "$(dirname "$0")" || exit 1

SETTINGS="${SETTINGS_JSON:-$HOME/.claude/settings.json}"

pass=0; fail=0
ok()  { pass=$((pass+1)); echo "  ok   $1"; }
bad() { fail=$((fail+1)); echo "  FAIL $1"; }

# Prints one "<kind> <path>" line per broken registration; silent when all is well.
# Kinds: missing (no such file) | notexec (bare-path target without the user x bit).
audit() {
  python3 - "$1" <<'PY'
import json, os, stat, sys

INTERPRETERS = {"bash", "sh", "zsh", "python3", "python", "node", "/bin/bash",
                "/bin/sh", "/usr/bin/env", "/usr/bin/python3"}

try:
    doc = json.load(open(sys.argv[1]))
except Exception as e:
    print(f"unparseable {sys.argv[1]}"); sys.exit(0)

cmds = []
def walk(o):
    if isinstance(o, dict):
        if o.get("type") == "command" and "command" in o:
            cmds.append(o["command"])
        for v in o.values():
            walk(v)
    elif isinstance(o, list):
        for v in o:
            walk(v)
# The whole document, not only .hooks: statusLine.command is the same bare-path
# registration one key away, and was missed until the 2026-08-18 review (I1).
walk(doc)

for c in sorted(set(cmds)):
    tok = c.split()[0] if c.split() else ""
    # Only a bare-path invocation needs the bit. Anything handed to an interpreter
    # is read, not exec'd, and its mode says nothing about whether it works.
    if tok in INTERPRETERS:
        continue
    # Not a path at all (an inline jq/printf one-liner); nothing to check.
    if "/" not in tok:
        continue
    p = os.path.expanduser(tok)
    if not os.path.exists(p):
        print(f"missing {tok}")
    elif not (os.stat(p).st_mode & stat.S_IXUSR):
        print(f"notexec {tok}")
PY
}

# ── the live assertion: this machine's real settings.json ────────────────────
echo "== every bare-path hook in the real settings.json can execute =="
live=$(audit "$SETTINGS")
if [ -z "$live" ]; then
  ok "all bare-path registrations exist and are executable"
else
  bad "broken registrations found:"
  printf '       %s\n' $live
fi

# ── the hinter registry: hint-injector.sh silently skips a non-executable hinter ─
echo "== every ~/.claude/hinters/*.sh is executable (the injector skips 644 silently) =="
# Test suites sit beside their hinter and are skipped by hint-injector.sh, so
# their mode does not matter.
badh=$(for h in "$HOME"/.claude/hinters/*.sh; do [[ "$h" == *.test.sh ]] && continue; [ -x "$h" ] || echo "notexec $h"; done)
[ -z "$badh" ] && ok "all hinters carry the x bit" || { bad "non-executable hinters:"; printf '       %s\n' $badh; }

# ── a hook that steers a session must leave a ledger row ─────────────────────
# A hook with no row is invisible to tuning, however often it blocks. A hook on
# audit/no-ledger.txt has said why it is exempt; a new one must log or say so.
echo "== every hook that blocks or injects writes to the ledger =="
unlogged=$(python3 "$HOME/.claude/scripts/hooks/audit/ledger_coverage.py" "$SETTINGS")
[ -z "$unlogged" ] && ok "every steering hook logs or is listed as exempt" || { bad "steering hooks with no ledger call:"; printf '       %s\n' $unlogged; }

# ── the prose gates must stay bound to their events ──────────────────────────
# features/prose-and-voice.md maps these. A settings edit that drops one leaves no
# error anywhere: the reply or file simply stops being checked.
PROSE_GATES="Stop:format-gate-stop.sh Stop:bare-id-cluster-stop.sh Stop:named-next-work-stop.sh
Stop:owner-ask-content-stop.py Stop:doc-voice-gate.py PostToolUse:doc-voice-gate.py
PreToolUse:guard-prose-quality.sh PreToolUse:guard-gh-prose.py PreToolUse:guard-commit-signature.sh
PreToolUse:guard-ai-signature.sh UserPromptSubmit:format-reminder-ups.sh"

# Prints "unbound <event>:<script>" for each required gate absent from that event.
unbound() {
  python3 - "$1" $PROSE_GATES <<'PY'
import json, os, sys
try:
    hooks = json.load(open(sys.argv[1])).get("hooks", {})
except Exception:
    print("unparseable"); sys.exit(0)
for pair in sys.argv[2:]:
    event, script = pair.split(":", 1)
    cmds = [h.get("command", "") for g in hooks.get(event, []) for h in g.get("hooks", [])]
    # A gate the arbiter runs is bound through it, so read its list only when it is registered.
    if any("stop-arbiter.py" in c for c in cmds):
        cmds += open(os.environ.get("STOP_ARBITER_GATES", os.path.expanduser("~/.claude/scripts/hooks/stop-gates.txt"))).read().split("\n")
    # Likewise a check gcc-gh runs is bound through its table, unless its row is switched off.
    if any("gcc-gh/gcc-gh hook" in c for c in cmds):
        table = os.environ.get("GCC_GH_TABLE", os.path.expanduser("~/.claude/scripts/gcc-gh/checks.json"))
        cmds += [r.get("run", "") for r in json.load(open(table)).get("checks", []) if r.get("level") != "off"]
    if not any(script in c for c in cmds):
        print(f"unbound {pair}")
PY
}

echo "== every prose gate is still bound to its event in the real settings.json =="
miss=$(unbound "$SETTINGS")
[ -z "$miss" ] && ok "all $(echo $PROSE_GATES | wc -w | tr -d ' ') prose gates registered" \
  || { bad "prose gates missing from settings.json:"; printf '       %s\n' $miss; }

# ── fixtures: prove the checker can fail, and does not over-fire ─────────────
fixture() {
  local dir="$1" cmd="$2"
  mkdir -p "$dir"
  jq -n --arg c "$cmd" '{hooks:{Stop:[{hooks:[{type:"command",command:$c}]}]}}' > "$dir/settings.json"
}

T=$(mktemp -d "${TMPDIR:-/tmp}/hookreg-XXXXXX")
mkdir -p "$T/bin"
printf '#!/usr/bin/env bash\nexit 0\n' > "$T/bin/good.sh"; chmod 755 "$T/bin/good.sh"
printf '#!/usr/bin/env bash\nexit 0\n' > "$T/bin/nox.sh";  chmod 644 "$T/bin/nox.sh"

echo "== a bare-path target without the x bit is caught =="
fixture "$T/a" "$T/bin/nox.sh resolve"
[ "$(audit "$T/a/settings.json")" = "notexec $T/bin/nox.sh" ] \
  && ok "flags notexec: the exact shape that shipped dead for two days" \
  || bad "did not flag a 644 bare-path hook, got: $(audit "$T/a/settings.json")"

echo "== a bare-path statusLine.command without the x bit is caught (I1) =="
mkdir -p "$T/s"; jq -n --arg c "$T/bin/nox.sh" '{statusLine:{type:"command",command:$c},hooks:{}}' > "$T/s/settings.json"
[ "$(audit "$T/s/settings.json")" = "notexec $T/bin/nox.sh" ] \
  && ok "statusLine.command is audited too" \
  || bad "statusLine.command not audited, got: $(audit "$T/s/settings.json")"

echo "== the same file invoked through bash is NOT flagged =="
fixture "$T/b" "bash $T/bin/nox.sh resolve"
[ -z "$(audit "$T/b/settings.json")" ] \
  && ok "mode is irrelevant when an interpreter reads the file" \
  || bad "false positive on an interpreter-invoked 644 script"

# The row above passes for the wrong reason on its own: the bare word "bash" has
# no "/" in it, so the not-a-path branch already skipped it and the interpreter
# list was never consulted. Four live registrations use a FULL-PATH interpreter
# (`/bin/bash ~/.claude/scripts/hooks/subagent-box.sh`), which only the
# interpreter list can handle. This is the row that actually exercises it.
fixture "$T/b2" "/bin/bash $T/bin/nox.sh resolve"
[ -z "$(audit "$T/b2/settings.json")" ] \
  && ok "a FULL-PATH interpreter is recognised, and its 644 target is not flagged" \
  || bad "flagged a script that /bin/bash reads rather than execs"

echo "== a registration pointing at nothing is caught =="
fixture "$T/c" "$T/bin/vanished.sh"
[ "$(audit "$T/c/settings.json")" = "missing $T/bin/vanished.sh" ] \
  && ok "flags missing" \
  || bad "did not flag a registration with no file behind it"

echo "== a healthy registration is silent =="
fixture "$T/d" "$T/bin/good.sh --flag"
[ -z "$(audit "$T/d/settings.json")" ] \
  && ok "no output when everything is fine" \
  || bad "flagged a working hook: $(audit "$T/d/settings.json")"

echo "== an inline one-liner is not mistaken for a path =="
fixture "$T/e" "jq -n '{systemMessage: \"hi\"}'"
[ -z "$(audit "$T/e/settings.json")" ] \
  && ok "an inline jq command is not treated as a missing script" \
  || bad "inline command flagged as a broken path: $(audit "$T/e/settings.json")"

echo "== a settings.json that will not parse says so, rather than passing =="
printf '{"hooks": {"Stop": [ {"hooks": [ {"type":"comm' > "$T/broken.json"
case "$(audit "$T/broken.json")" in
  unparseable*) ok "an unreadable settings file is reported, never silently green" ;;
  *)            bad "a corrupt settings.json produced no finding" ;;
esac

echo "== a prose gate dropped from settings is caught =="
jq 'del(.hooks.Stop[] | select(any(.hooks[]?; .command | test("stop-arbiter"))))' "$SETTINGS" > "$T/noarbiter.json"
unbound "$T/noarbiter.json" | rg -q "unbound Stop:format-gate-stop.sh" \
  && ok "removing the arbiter from Stop is reported" \
  || bad "dropped arbiter not reported, got: $(unbound "$T/noarbiter.json")"
rg -v "format-gate-stop" "$HOME/.claude/scripts/hooks/stop-gates.txt" > "$T/gates.txt"
[ "$(STOP_ARBITER_GATES="$T/gates.txt" unbound "$SETTINGS")" = "unbound Stop:format-gate-stop.sh" ] \
  && ok "removing format-gate from the arbiter's list is reported, and nothing else is" \
  || bad "dropped format-gate not reported exactly, got: $(STOP_ARBITER_GATES="$T/gates.txt" unbound "$SETTINGS")"

# ── a Stop hook must judge the reply it is handed, not the transcript's tail ─
# The transcript lags one message at Stop time (hook_last_assistant_text in
# hook-common.sh). A Stop hook that reads transcript_path must use that helper,
# read last_assistant_message, or be listed with a reason in
# audit/stop-transcript-exempt.txt.
echo "== every Stop hook that reads the transcript uses the Stop input's reply or says why not =="
STR="$HOME/.claude/scripts/hooks/audit/stop_transcript_readers.py"
stale=$(python3 "$STR" "$SETTINGS")
[ -z "$stale" ] && ok "no registered Stop hook tails the transcript for the reply" || { bad "Stop hooks reading the transcript without the Stop input's reply:"; printf '       %s\n' $stale; }

printf '#!/usr/bin/env bash\ntp=$(jq -r .transcript_path)\ntail -n 5 "$tp"\n' > "$T/bin/tail-reader.sh"
printf '#!/usr/bin/env bash\ntp=$(jq -r .transcript_path)\ntext=$(hook_last_assistant_text "$in" "$tp")\n' > "$T/bin/helper-reader.sh"
printf '#!/usr/bin/env bash\necho nothing\n' > "$T/bin/no-reader.sh"
fixture "$T/f" "$T/bin/tail-reader.sh"
[ "$(python3 "$STR" "$T/f/settings.json")" = "$T/bin/tail-reader.sh" ] \
  && ok "flags a Stop hook that tails the transcript with no helper" \
  || bad "did not flag a transcript tail reader, got: $(python3 "$STR" "$T/f/settings.json")"
fixture "$T/g" "$T/bin/helper-reader.sh"
[ -z "$(python3 "$STR" "$T/g/settings.json")" ] \
  && ok "a hook using hook_last_assistant_text passes" \
  || bad "flagged a hook that uses the helper"
fixture "$T/h" "$T/bin/no-reader.sh"
[ -z "$(python3 "$STR" "$T/h/settings.json")" ] \
  && ok "a hook that never reads the transcript passes" \
  || bad "flagged a hook with no transcript read"

rm -rf "$T"
echo "---"; echo "pass=$pass fail=$fail"
[ "$fail" -eq 0 ]
