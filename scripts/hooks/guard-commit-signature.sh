#!/bin/bash
# Hard gate: nothing an agent sends to GitHub carries an AI signature or a link
# to the Claude website, and nobody skips the git-level check.
#
# Reads one PreToolUse call on stdin. To refuse it, it prints the reason on
# stderr and exits 2; gcc-gh and the codex adapter both honour that, while a
# {"decision":"block"} reply is ignored by gcc-gh. Covered:
#   - git commit, merge, tag, notes: the command and every message file it reads
#   - git push: messages and added lines of every commit no remote has yet
#   - gh and curl writes to GitHub: the command and every body file it reads
#   - GitHub MCP write tools: their text fields (file contents: the link only)
#   - skipping the commit-msg hook (--no-verify, -n, core.hooksPath)
#
# Owner rulings 2026-07-28 (hard block, no silent strip) and 2026-12-01 (the
# link too). Not covered: text GitHub writes itself (squash, Actions), a script
# that posts on its own, and text put together on purpose to dodge the match.
# Mute (owner only): touch ~/.claude/.no-commit-signature-gate
[ -f "$HOME/.claude/.no-commit-signature-gate" ] && exit 0
command -v python3 >/dev/null 2>&1 || exit 0
exec python3 -I /dev/fd/3 "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)" 3<<'PY'
import importlib.util
import json
import os
import re
import subprocess
import sys

CO = r"(?i)(co-authored|co-developed|signed-off|assisted)-by\s*[:=][^\n]{0,60}?(?<![\w-])(claude|anthropic)\b"
LINK = r"(?i)claude\.ai(?![a-z])"
SIGNATURES = [re.compile(p) for p in (
    CO, "Claude" + "-Session:", r"(?i)claude-session\s*[:=]\s*https?://",
    r"(?i)generated with\s+\[?\s*claude code", LINK)]
HOW = ("The owner bans AI signatures and any link to the Claude website (claude dot ai) in everything "
       "sent to GitHub, in every repo (rules/git.md). Delete those lines and rerun.")
NO_SKIP = ("This skips the commit-msg hook that enforces the no-AI-signature ban. Run git without "
           "--no-verify, -n or core.hooksPath. If a repo's own hooks are the obstacle, fix the message "
           "or ask the owner.")
MCP_WRITES = {"create_pull_request", "update_issue", "create_issue", "add_issue_comment",
              "create_pull_request_review", "merge_pull_request", "create_or_update_file",
              "push_files", "create_repository"}
WRAPPERS = {"with-token", "env", "timeout", "gtimeout", "xargs", "nohup", "command", "time", "nice"}
GH_WRITES = {"pr": {"create", "edit", "comment", "review", "merge", "close", "reopen"},
             "issue": {"create", "edit", "comment", "close", "reopen"},
             "release": {"create", "edit"}, "gist": {"create", "edit"}, "repo": {"create", "edit"}}


def signed(text):
    return any(p.search(text) for p in SIGNATURES)


def block(reason):
    try:
        subprocess.run(["bash", os.path.expanduser("~/.claude/scripts/hooks/warn-log.sh"), "--hook",
                        "commit-signature", "--action", "block", "--heeded", "unknown"],
                       capture_output=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        pass
    print(reason, file=sys.stderr)
    sys.exit(2)


def strings(value, key=""):
    """Every (field name, string) pair inside a tool's input."""
    if isinstance(value, str):
        yield key, value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from strings(v, k)
    elif isinstance(value, list):
        for v in value:
            yield from strings(v, key)


def check_mcp(tool, args):
    if tool.split("__")[-1] not in MCP_WRITES:
        return
    for key, text in strings(args):
        # A file's own content may rightly describe a trailer; only the link is banned in it.
        if re.search(LINK, text) if key == "content" else signed(text):
            block(f"The {key} field of this GitHub call carries an AI signature or a Claude web link. {HOW}")


def git_parts(argv):
    """(global options, subcommand, its arguments) of a git argv."""
    i, opts = 1, []
    while i < len(argv) and argv[i].startswith("-"):
        step = 2 if argv[i] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env") else 1
        opts.append(argv[i:i + step])
        i += step
    return opts, argv[i] if i < len(argv) else "", argv[i + 1:]


def skips_hooks(opts, sub, args):
    if any(o[0] == "-c" and o[-1].lower().startswith("core.hookspath") for o in opts):
        return True
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--":
            return False
        if a.startswith("--no-veri"):
            return True
        # In a commit, -n is --no-verify, alone or inside a cluster like -anm.
        if sub == "commit" and re.match(r"-[^-mFCctSu=]*n", a):
            return True
        if a in ("--message", "--file") or re.match(r"-[a-zA-Z]*[mFCct]$", a):
            i += 1
        i += 1
    return False


def gh_words(argv):
    words, i = [], 1
    while i < len(argv) and len(words) < 2:
        if argv[i] in ("-R", "--repo", "--hostname"):
            i += 1
        elif not argv[i].startswith("-"):
            words.append(argv[i])
        i += 1
    return (words + ["", ""])[:2]


def gh_writes(argv):
    group, verb = gh_words(argv)
    if group != "api":
        return verb in GH_WRITES.get(group, ())
    for i, a in enumerate(argv):
        if re.match(r"(-f|-F|--field|--raw-field|--input)", a):
            return True
        method = argv[i + 1] if a in ("-X", "--method") and i + 1 < len(argv) else None
        method = method or (re.match(r"(?:-X|--method=)(\w+)$", a) or [None, None])[1]
        if method and method.upper() != "GET":
            return True
    return False


def named_files(argv):
    """The files a git, gh or curl command reads its message or body from."""
    tool, found = argv[0], []
    api = tool == "gh" and gh_words(argv)[0] == "api"
    long_flags = ("--body-file", "--notes-file", "--file", "--template", "--input")
    for i, a in enumerate(argv[1:], 1):
        nxt = argv[i + 1] if i + 1 < len(argv) else ""
        flag, eq, value = a.partition("=")
        if flag in long_flags:
            found.append(value if eq else nxt)
        elif tool == "curl":
            m = re.match(r"(?:-d|-F|-T|--data[a-z-]*=?|--json=?)(.*)$", a)
            if m:
                value = m.group(1) or nxt
                if a.startswith("-T"):
                    found.append(value)
                elif re.search(r"(^|=)[@<]", value):
                    found.append(re.split(r"[@<]", value, maxsplit=1)[1].split(";")[0])
        elif api:
            m = re.match(r"(?:-F|--field=?)(.*)$", a)
            value = (m.group(1) or nxt) if m else ""
            if "=@" in value:
                found.append(value.split("=@", 1)[1])
        else:
            m = re.match(r"-[aesvqd]*[FTt](.*)$", a)
            # -t is a title for gh and a template file for git.
            if m and not (tool == "gh" and "t" in a[:len(a) - len(m.group(1))]):
                found.append(m.group(1).lstrip("=") or nxt)
    if tool == "gh" and gh_words(argv)[0] == "gist":
        found += [a for a in argv[3:] if not a.startswith("-")]
    return [f for f in found if f and f != "-"]


def sent_refs(args):
    """The local refs a `git push` with these arguments would send."""
    if "-d" in args or "--delete" in args:
        return []
    names, i = [], 0
    while i < len(args):
        if args[i] in ("-o", "--push-option", "--repo", "--receive-pack"):
            i += 1
        elif not args[i].startswith("-"):
            names.append(args[i])
        i += 1
    if {"--all", "--mirror", "--branches"} & set(args):
        return ["--branches"]
    # The first name is the remote. With no refspec, git sends the current branch.
    specs = [n.lstrip("+").split(":")[0] for n in names[1:]]
    refs = [r for r in specs if r] if specs else ["HEAD"]
    return refs + (["--tags"] if {"--tags", "--follow-tags"} & set(args) else [])


def check_push(where, refs):
    def git(*a):
        return subprocess.run(["git", "-C", where, *a], capture_output=True, text=True, errors="replace")

    # A name only the shell can work out (a variable, a substitution) falls back to the current branch.
    refs = [r if r.startswith("--") or git("rev-parse", "-q", "--verify", r + "^{commit}").returncode == 0
            else "HEAD" for r in refs]
    if not refs:
        return

    def log(*extra):
        r = subprocess.run(["git", "-C", where, "log", *refs, "--not", "--remotes", *extra],
                           capture_output=True, text=True, errors="replace")
        return r.stdout if r.returncode == 0 else ""

    if signed(log("--format=%B")):
        block(f"A commit about to be pushed from {where} has an AI signature or a Claude web link in its "
              f"message. {HOW} Reword it with a new commit or an amend before it is pushed.")
    if any(line.startswith("+") and re.search(LINK, line) for line in log("-p", "--format=").split("\n")):
        block(f"A commit about to be pushed from {where} adds a line with a Claude web link. {HOW} "
              f"A later commit that removes the line is not enough, since every unpushed commit is checked: squash or reword the unpushed commits so none adds it.")


def check_bash(cmd, cwd, parser_dir):
    path = os.path.join(parser_dir, "shellparse.py")
    if not os.path.isfile(path):
        path = os.path.expanduser("~/.claude/scripts/hooks/shellparse.py")
    spec = importlib.util.spec_from_file_location("shellparse", path)
    shellparse = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(shellparse)
    commands = [c for c in shellparse.parse(cmd).commands if c.via != "ssh"]

    # NAME=value anywhere in the command, so a body path held in a variable still resolves.
    env = dict(os.environ)
    for name, value in re.findall(r"""(?:^|[;&\n]|\bexport)\s*(\w+)=("[^"]*"|'[^']*'|[^\s;&|]*)""", cmd):
        env[name] = value.strip("\"'")

    def resolve(where, name):
        name = re.sub(r"\$\{?(\w+)\}?", lambda m: env.get(m.group(1), m.group(0)), name)
        return os.path.normpath(os.path.join(where, os.path.expanduser(name)))

    here, files, piped, pushes = cwd, [], [], []
    publishes = gh_publishes = False
    for c in commands:
        argv = [c.name] + c.words()[1:] if c.name else []
        # What may be fed to a publishing command: the files a reader prints, and input redirects.
        piped += [resolve(here, r.target.text) for r in c.redirects if r.op in ("<", "<>") and r.target]
        if not argv:
            continue
        if argv[0] in WRAPPERS:
            at = next((i for i, a in enumerate(argv[1:], 1) if os.path.basename(a) in ("git", "gh", "curl")), None)
            argv = [os.path.basename(argv[at])] + argv[at + 1:] if at else argv
        if argv[0] == "cd" and len(argv) > 1:
            here = resolve(here, argv[1])
        elif argv[0] in ("cat", "head", "tail", "sed", "awk"):
            piped += [resolve(here, a) for a in argv[1:] if not a.startswith("-")]
        elif argv[0] == "git":
            opts, sub, args = git_parts(argv)
            where = here
            for o in opts:
                if o[0] == "-C" and len(o) > 1:
                    where = resolve(where, o[1])
            if sub in ("commit", "merge") and skips_hooks(opts, sub, args):
                block(NO_SKIP)
            if sub in ("commit", "merge", "tag", "notes", "commit-tree"):
                publishes = True
                files += [resolve(where, f) for f in named_files(["git"] + args)]
            elif sub == "push":
                pushes.append((where, sent_refs(args)))
        elif (argv[0] == "gh" and gh_writes(argv)) or \
                (argv[0] == "curl" and any("api.github.com" in a for a in argv)):
            publishes = True
            gh_publishes = gh_publishes or argv[0] == "gh"
            files += [resolve(here, f) for f in named_files(argv)]

    if (publishes or pushes) and signed(cmd):
        block(f"The command text carries an AI signature or a Claude web link. {HOW}")
    if publishes:
        for f in files + piped:
            if os.path.isfile(f):
                with open(f, errors="replace") as fh:
                    if signed(fh.read()):
                        block(f"The body file {f} carries an AI signature or a Claude web link. {HOW}")
    for where, refs in pushes:
        check_push(where, refs)
    if gh_publishes and " \u2014 " in cmd:
        block("PR body carries a connective em-dash. PR descriptions are docs register "
              "(rules/audience-aware-writing.md): owner budget is zero. Reword and rerun.")


def main():
    try:
        call = json.load(sys.stdin)
        tool = call.get("tool_name") or "Bash"
        args = call.get("tool_input") or {}
    except (ValueError, AttributeError):
        return
    if tool.startswith("mcp__github__"):
        return check_mcp(tool, args)
    cmd = args.get("command") or ""
    if not re.search(r"git|gh|curl", cmd):
        return
    try:
        check_bash(cmd, call.get("cwd") or os.getcwd(), sys.argv[1])
    except Exception as err:  # noqa: BLE001  a command we cannot read is still checked as text
        if re.search(r"\b(git|gh)\b", cmd) and signed(cmd):
            block(f"The command text carries an AI signature or a Claude web link. {HOW}")
        print(f"commit-signature gate could not read this command: {err!r}", file=sys.stderr)


main()
PY
