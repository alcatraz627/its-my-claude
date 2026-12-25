#!/usr/bin/env bash
# guard-system-dir-writes.sh: PreToolUse(Bash): block DESTRUCTIVE WRITES to
# system directories while allowing reads, arguments, and user-writable paths.
#
# Replaces 13 over-broad permissions.deny substring rules (Bash(* /etc*) etc.)
# that denied ANY command merely naming a system path: reads, flag values,
# even an echo comment. This matches only write FORMS (redirect / tee / dd /
# rm / chmod|chown -R) aimed at a protected root, so `cat /etc/hosts` and
# `foo --tty /dev/ttys010` pass, while `echo x > /etc/hosts` is blocked.
#
# Protected roots: classic system dirs that should never take an agent write.
# Deliberately NOT protected (legit writes happen there): /usr/local, /tmp,
# /private, /Volumes, /dev, and anything under $HOME. macOS SIP already blocks
# writes to /System, /bin, /usr/bin regardless: this is the human-error net.
#
# Override (rare): touch ~/.claude/.allow-system-writes

set -uo pipefail

# Mute is applied AFTER detection (inside block()): a muted run that WOULD have fired
# is logged action:"muted", so the silence is dated and visible rather than an early
# exit that leaves no trace. Reads/args unaffected; muted still = no block.
input=$(cat 2>/dev/null)
# Most calls have nothing to do with this guard, and finding that out below takes
# some 25 processes. This answers those calls first, with quotes taken out by tr
# because bash 3.2 needs seconds for that on a long command. Its words are
# broader than what the checks below look for, never narrower, and anything spelled
# in escapes goes on to the full check.
flat=$(printf '%s' "$input" | LC_ALL=C tr -d "'\"\\\\")
roots='/(etc|System|Library|bin|sbin|boot|root|sys|proc)'
if [[ "$input" != *"\$'"* && ! "$flat" =~ $roots ]]; then exit 0; fi
[ "$(printf '%s' "$input" | jq -r '.tool_name // empty' 2>/dev/null)" = "Bash" ] || exit 0
cmd=$(printf '%s' "$input" | jq -r '.tool_input.command // empty' 2>/dev/null)
[ -n "$cmd" ] || exit 0

# Match against a de-quoted copy: a real redirect/rm target lives OUTSIDE quotes
# (`> /etc/hosts`), whereas a path named inside a string literal (a commit
# message, an echo, a comment) is data, not a write. Stripping single/double
# quoted spans first prevents false positives like `git commit -m "...tee /etc..."`.
#
# Heredoc BODIES need the same treatment and quotes can't reach them: prose fed
# through `<<EOF` (an RCA describing a system path, a doc block) is data, and it
# false-fired this guard on --rca-content passed to atone.sh. Drop body lines but
# KEEP the opener, so a real `cat <<EOF > /etc/hosts` is still caught by its
# redirect. Order matters: de-quoting first would eat the <<'EOF' marker and
# orphan the body. No perl → skip the strip (conservative: still blocks).
if command -v perl >/dev/null 2>&1; then
  cmd_nohd=$(printf '%s' "$cmd" | perl -ne 'if ($h) { $h="" if /^\s*\Q$h\E\s*$/; next } print; $h=$2 if /<<-?\s*(["\x27]?)([A-Za-z_]\w*)\1/;')
else
  cmd_nohd="$cmd"
fi
scan=$(printf '%s' "$cmd_nohd" | sed "s/'[^']*'//g; s/\"[^\"]*\"//g")
# Preferred reading: shellparse.py lists every command the shell would run, one
# per line, each followed by its write redirects ("> /etc/hosts"). That sees
# into bash -c and eval, which the de-quoting above erases, and every check
# below can anchor at a line start. The de-quoted scan stays as the fallback
# for a command the parser cannot read.
A=''
if norm=$(printf '%s' "$cmd" | python3 "$HOME/.claude/scripts/hooks/shellparse.py" lines --redirects 2>/dev/null); then
  scan="$norm"; A='^'
fi

# Protected system roots (regex alternation). Each followed by / or word-end so
# "/etcetera" or "/booth" do NOT match: only the real dir.
ROOTS='etc|System|Library|bin|sbin|boot|root|sys|proc'
END='(/|[[:space:]]|$)'

MUTED=0
[ -f "$HOME/.claude/.allow-system-writes" ] && MUTED=1
# The owner's policy switch (files.system_write) is the one-click form of the same override.
[ "$MUTED" = 0 ] && [ "$(bash "${POL_SH:-$HOME/.claude/scripts/pol/pol.sh}" get files.system_write 2>/dev/null)" = "allow" ] && MUTED=1
WARN="$HOME/.claude/scripts/hooks/warn-log.sh"

block() {
  if [ "$MUTED" = 1 ]; then
    bash "$WARN" --hook guard-system-dir-writes --action muted --heeded unknown >/dev/null 2>&1 || true
    exit 0
  fi
  bash "$WARN" --hook guard-system-dir-writes --action block --heeded unknown >/dev/null 2>&1 || true
  jq -cn --arg r "🛑 SYSTEM-DIR WRITE GUARD: refusing a destructive write to a system directory.

$1

Reads and arguments that name system paths are fine; this blocks ONLY writes
(> >> tee dd rm chmod/chown -R) to protected roots (/etc /System /Library /bin
/sbin /boot /root /sys /proc). If you truly intend this, run it yourself, or:
touch ~/.claude/.allow-system-writes" \
    '{decision:"block", reason:$r}' 2>/dev/null || true
  exit 0
}

# 1. redirect (>, >>, 2>, &>) into a protected root: zero-or-more spaces after op
printf '%s' "$scan" | rg -q "${A}>>?[[:space:]]*/($ROOTS)$END" \
  && block "redirect into a system dir: $cmd"
# 2. tee (any flags) writing a protected root
printf '%s' "$scan" | rg -q "${A}\btee\b[^|;&]*[[:space:]]/($ROOTS)$END" \
  && block "tee into a system dir: $cmd"
# 3. dd of= a protected root
printf '%s' "$scan" | rg -q "${A}\bdd\b[^|;&]*of=/($ROOTS)$END" \
  && block "dd writing a system dir: $cmd"
# 4. rm targeting a protected root
printf '%s' "$scan" | rg -q "${A}\brm\b[^|;&]*[[:space:]]/($ROOTS)$END" \
  && block "rm of a system path: $cmd"
# 5. recursive chmod/chown on a protected root
printf '%s' "$scan" | rg -q "${A}\b(chmod|chown)\b[^|;&]*-R[^|;&]*[[:space:]]/($ROOTS)$END" \
  && block "recursive perm change on a system dir: $cmd"

exit 0
