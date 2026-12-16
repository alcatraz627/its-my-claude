# Sourced. when_on succeeds when conditional rules count right now: once the owner has saved
# one in the app, or when GCC_WHEN=1. GCC_WHEN=0 keeps a process on the plain values.
# The Python twin is when_on.py.
when_on() {
  case "${GCC_WHEN:-}" in
    1) return 0;;
    '') [ -f "${POL_ROOT:-$HOME/.claude/policy}/when.json" ];;
    *) return 1;;
  esac
}
