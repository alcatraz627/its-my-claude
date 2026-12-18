#!/usr/bin/env python3
"""Holds a document written for people to the shape a person can read.

Two failures it catches. A doc meant for a person (a plan, a spec, a
directions file) comes out as the agent's own ledger: internal ids, commit
shas, file:line references, dated rulings, "the spec says X, but". Or it comes
out as a wall of text: table cells and paragraphs hundreds of characters long.

A note during an edit was not enough: clanky-opus got it three times on
DIRECTIONS.md (2026-10-22), decided the file was for agents, kept writing, and
told the owner it had written a better doc. So the check now runs again when
the turn ends, on the file as it stands. While a doc written this turn still
fails, the turn may not end (twice), and never on a reply that calls that doc
better or fixed. If the agent ends the turn anyway, the owner is told. A decline
that also gives a reason ("it's a live checklist, the ids belong next to the steps")
is remembered for the session: the doc is not flagged again, at edit time or at the
end of a turn, unless it later gets worse than it was when the agent declined.

A third failure is a doc that is hard to skim: dense paragraphs, lines spliced
with semicolons, runs of sentences that only name code and paths. Those checks
are shared with the GitHub prose gate through the prose engine
(scripts/style/prose-lint.py, surface "doc"), with a few more
allowed here because a doc is longer than a comment.

Runtime contract:
  doc-voice-gate.py          PostToolUse on Write/Edit/MultiEdit: note + record
  doc-voice-gate.py stop     Stop: re-check this turn's docs, block or tell
  doc-voice-gate.py --check FILE
                             judge one file now, from a shell: prints what is
                             wrong and exits 1, or says it passes and exits 0
Scope: .md files under a `docs/` folder, a repo's root README.md and AGENTS.md
(judged as developer docs unless they name another reader), or any .md whose
frontmatter names a non-agent `reader:` (that includes a file under `.claude/`). Skips `archive/`,
other `.claude/` files, and changelogs, RCAs and ADRs. `reader: agent` exempts
a file outside `docs/` only; under `docs/` only the owner's list does
(~/.claude/doc-voice-exempt.txt, one path glob per line). Fenced code and
everything after a final Sources / References / Appendix heading are not
counted.
A doc under `.claude/output/` that names no reader is judged only when the
reply at the end of the turn points the owner at it by its full path, because
that is the moment it becomes something a person reads. A seat's own output is
never judged this way. `reader: agent` at the top of the file clears it. An
agent ledger there (a plan, status, progress or fixes file) gets the same
treatment even when it names a reader.

A doc is judged against how it stood before this session first touched it
(the pre-edit snapshot, else the committed file), so a merge that only
removed conflict markers from an old doc does not fail it, and only what got
worse holds the turn. A new file is judged whole. A note during editing is
sent once per change in the set of faults, not once per edit.

A fourth failure is a new doc written as a comparison against its neighbour: a "what
changes" table first, "unchanged" lines, a link to the sibling for the real content
(atone chased-last-correction-and-dropped-the-original-spec, repeated after a same-session
correction). It applies to any new .md that is not a log, changelog, RCA, ADR, index or
agent working file (so a notes/ page counts, with or without a reader line), whose first two
blocks both name a sibling file in the same folder and use a diff word ("what changes",
"unchanged", "differs from", "compared to"). It is a soft rail (conventions/soft-rails.md):
the agent may step past once, with a reason on record:
  doc-voice-gate.py --skip <file> --reason "<why, six words or more>"
Over 13,769 existing docs (agent folders and index pages left out) that rule would flag 27
(0.2%), about half of them copies in worktrees, so a new doc trips it about once in 500: a
true comparison page or a glossary that names a neighbour. That is why it holds and carries
a skip. Owner off-switch: hook-snooze.sh add sibling-doc (expiring). A skip bypasses only
this check; the others still judge the doc.

The checks are reader-aware. A doc is judged for the reader its `reader:` line names, and
for a developer when it names none (the default for repo docs). A developer or an agent
reads dense reference, so file:line and shas alone do not make a ledger (it takes the agent's
own marks too: internal ids, dated rulings, update stamps) and runs of sentences that only
name code, paths and numbers are allowed. Those pushes apply to a reader who is not an
engineer. Two checks fire the other way. For a developer or agent reader, a
doc that reads as if explaining to a beginner fails: second-person narration with no
command, number or path, reassurance lines, sentences that announce the next part,
paragraphs that restate the table beside them (the owner, 2026-11-20: "ARE YOU WRITING LIKE
YOU ARE CODDLING ME AS A KID"). Not counted as coddling: second-person sentences in a doc for
an agent (that is how a guide to an agent is written), a team's "We will" plan voice, and a
note or navigation line that names a command, flag or path or only points at another part
of the page ("See the exit codes below"). A reader line that negates the role ("non-engineer",
"not an engineer", "non-technical owner") names a non-engineer; a blank one names nobody.
For any reader, a doc that narrates its own draft history fails ("the earlier draft", "earlier
versions of this doc", "re-read at commit", "you called this too short", "revised after
feedback"): history belongs in git or PR text. Only phrases that name a draft or review of
this doc count; wording that also describes code or a product ("was rewritten to use epoll",
"you called the API", "got it wrong", "as of commit", "this draft" in an RFC) does not, and
neither does a phrase in quotes or code. Both are numbers, judged against the doc's baseline
like the rest, and a reasoned decline in the reply still ends the turn.

Mute: touch ~/.claude/.no-doc-voice-gate · One-shot: DOC_VOICE_OFF=1
Test: bash ~/.claude/scripts/hooks/doc-voice-gate.test.sh
"""
import fnmatch
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hookpop  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SURFACE = "doc"          # the style/profiles.json row for documents
SKIM_TELLS = ("dense-block", "spliced-line", "mechanism-run")
_ENGINE = None


def engine():
    """The prose engine (scripts/style/prose-lint.py), loaded on first use."""
    global _ENGINE
    if _ENGINE is None:
        spec = importlib.util.spec_from_file_location("prose_lint", os.path.join(HERE, "..", "style", "prose-lint.py"))
        _ENGINE = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_ENGINE)
    return _ENGINE

# Planning shorthand alone (V1, T3) is common and mild; the ledger voice shows
# as several kinds at once (ids plus shas, file:line or dated rulings).
THRESHOLD = 8
MIN_KINDS = 2
# The ledger signals only an agent writes. Shas and file:line are the other two kinds.
AGENT_MARKS = ("internal id", "ledger framing", "update stamp")
# Measured on DIRECTIONS.md: the wall version had 13 table cells over 160
# characters and 2 paragraphs over 400; its rewrite had none. A plain doc the
# owner approved has 2 long cells, so one or two are allowed.
LONG_CELL, LONG_BLOCK, HUGE_BLOCK = 160, 400, 900
MAX_LONG_CELLS, MAX_LONG_BLOCKS = 3, 2
# Skim checks (the engine's dense-block, spliced-line and mechanism-run tells). Across the docs/ folders on this machine
# the approved plain docs have none of the three, and the ledger-style ones have
# several, so a few of each are allowed before the doc is called hard to skim.
MAX_DENSE, MAX_SPLICED, MAX_MECHANISM = 2, 2, 2
MAX_STOP_BLOCKS = 2
# Shape signals from doc-writing.md section 6b. Agent codes in running text are a
# ledger on their own once there are this many (a table's id column does not count).
MAX_PROSE_CODES = 10
# Sentences over this many words, more than this many times.
LONG_SENTENCE_WORDS, MAX_LONG_SENTENCES = 40, 3
# A page this long needs a heading at least this often, or it is one flat wall.
FLAT_PAGE_WORDS, WORDS_PER_HEADING = 2000, 600

SNAP_DIR = os.environ.get("DOC_VOICE_SNAP", "/tmp")
STATE_DIR = os.environ.get("DOC_VOICE_STATE", "/tmp")
EXEMPT = os.environ.get("DOC_VOICE_EXEMPT", os.path.expanduser("~/.claude/doc-voice-exempt.txt"))
MUTE = os.path.expanduser("~/.claude/.no-doc-voice-gate")

# Names a reader already knows, which the id pattern would otherwise count as an
# agent's code: cloud services, percentiles, encodings, hashes and paper sizes.
# Codes agents use with each other (A4, D2, S1, V1) stay counted.
KNOWN_TOKENS = {"S3", "EC2", "P50", "P90", "P95", "P99", "UTF-8", "UTF-16", "SHA-1", "SHA-256", "SHA-512",
                "ISO-8601", "IPV4", "IPV6", "H1", "H2", "H3", "H4", "H5", "H6", "MP3", "MP4", "K8S", "E2E"}
# The source-file extensions a file:line can point into, so host:port and times do not count.
CODE_EXT = (r"(?:py|pyi|ts|tsx|js|jsx|mjs|cjs|go|rs|rb|java|kt|swift|c|h|cc|cpp|hpp|cs|php|sh|bash|zsh|sql|"
            r"ya?ml|json|toml|md|mdx|html|css|scss|vue|svelte|tf|lua|ex|exs)")
_ID = re.compile(r"\b[A-Z]{2,5}-\d{1,4}\b|\b[A-Z]\d{1,2}[a-z]?\b(?=[\s,.;:)\]|])")
# A version label (V1, V2, and V1 of V1.5) names a release, which every reader knows.
_VERSION = re.compile(r"V\d{1,2}$")


class _Ids:
    """The internal-id pattern, minus tokens a reader already knows (S3, P95, UTF-8, V1)."""

    def findall(self, text):
        return [t for t in _ID.findall(text) if t.upper() not in KNOWN_TOKENS and not _VERSION.match(t)]


SIGNALS = {
    "internal id": _Ids(),
    "commit sha": re.compile(r"\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}\b"),
    "file:line": re.compile(r"[\w./\[\]-]+\." + CODE_EXT + r":\d+\b|`:\d+`"),
    # "Used to", "no longer" and "previously" read as plain history in ordinary prose
    # ("the key used to sign"), so only dated rulings and spec-arguing count here.
    "ledger framing": re.compile(
        r"\(\d{4}-\d{2}-\d{2}\b|\b(?:standing|owner) (?:decision|ruling)s?\b|\bruling\b"
        r"|\b(?:accepted|decided|ruled|agreed) (?:on )?\d{4}-\d{2}-\d{2}"
        r"|\bpre-fix\b|\bpost-fix\b|\bsuperseded\b"
        r"|\bcontrary to\b|\bthe (?:spec|doc|cprd|prd|plan|source|brief) (?:says|said|claims|asked)\b",
        re.IGNORECASE,
    ),
    # A living status doc is rewritten to be current, so "Updated 20:15" or
    # "Status at ~22:10" is an audit trail about the doc, not information in it.
    "update stamp": re.compile(
        r"\b(?:updated|status at|as of|refreshed|checked at|verified at)\s*(?:on\s+|at\s+)?~?\s*"
        r"(?:\d{4}-\d{2}-\d{2}|\d{1,2}:\d{2})",
        re.IGNORECASE,
    ),
}
TAIL = re.compile(r"^#{1,6}\s*(sources|references|appendix|evidence)\b", re.IGNORECASE | re.MULTILINE)
# A fence may be indented under a list item and may use tildes, as in readability_core.
FENCE = re.compile(r"^[ \t]*(```|~~~).*?^[ \t]*\1", re.DOTALL | re.MULTILINE)
# A raw HTML block (badges, a centred logo, an inline SVG) runs from a line that opens
# with a tag to the next blank line, and a comment ends where it closes. Both are markup.
# A line that opens with an autolink (<https://…>) or an inline tag (<kbd>, <strong>) is prose.
INLINE_TAGS = r"abbr|b|code|del|em|i|ins|kbd|mark|q|s|samp|small|span|strong|sub|sup|u|var"
HTML_COMMENT = re.compile(r"^[ \t]*<!--.*?-->[^\n]*", re.DOTALL | re.MULTILINE)
HTML_BLOCK = re.compile(
    r"^[ \t]*<(?!(?:%s)\b)(?:[A-Za-z][\w-]*[\s/>]|/[A-Za-z])[^\n]*(?:\n(?![ \t]*\n)[^\n]*)*" % INLINE_TAGS,
    re.MULTILINE)
SEPARATOR_CELL = re.compile(r"^:?-+:?$")
SKIP_NAME = re.compile(r"changelog|(^|[-_/])rca([-_./]|$)|(^|[-_/])adr([-_./]|$)", re.IGNORECASE)
LIST_ITEM = re.compile(r"[-*+]\s|\d+[.)]\s|>\s?")
# A reply that tells the owner a doc got better, and one that admits it still fails.
CLAIM = re.compile(r"\b(better|cleaner|clearer|plainer|tighter|shorter|rewrote|rewritten|reworked|fixed|"
                   r"simplified|readable|reads (?:well|cleanly|better))\b", re.IGNORECASE)
ADMIT = re.compile(r"\bstill (?:fails?|flagged|reads like|has|have)|\bdoc(?:-| )voice\b|\bwall of text\b"
                   r"|\bfails? the doc check\b", re.IGNORECASE)
# A reply that says it is leaving the doc as it is, without the words "still fails".
LEAVE = re.compile(r"\b(?:leav(?:e|ing)|keep(?:ing)?|stay(?:s|ing)?|left)\b(?:[^.!?\n]|[.](?=\S))*\b(?:as is|as-is|as it is|on purpose|deliberately)\b",
                   re.IGNORECASE)
# What makes a decline reasoned: the gate's message asks for "why", so the decline sentence
# or the one right after it must give a reason (a because-word, or what kind of file it is).
REASON = re.compile(r"\b(?:because|since|so that|so (?:it|they|whoever|the|a)\b|as (?:it|they)(?:'s|'re| is| are)\b|"
                    r"it(?:'s| is) an? |they(?:'re| are) |not (?:a )?(?:prose|doc for a person)|not meant|meant for|"
                    r"for (?:the )?agents?|agent notes?|internal|fixtures?|checklist|needs? to|need to)",
                    re.IGNORECASE)
SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")


def names_doc(sentence, path):
    """Whether one sentence names this doc. The file name with its extension
    always counts. The bare stem counts as a whole word only when it cannot be an
    ordinary word (DIRECTIONS, user-org-access, ADR-004), so "testing" in "fixed the
    testing job" does not name testing.md."""
    name = os.path.basename(path)
    stem = os.path.splitext(name)[0]
    distinct = bool(re.search(r"[A-Z0-9_-]", stem))
    stem_rx = re.compile(r"(?<![\w.-])%s(?![\w-])" % re.escape(stem)) if distinct else None
    return name.lower() in sentence.lower() or bool(stem_rx and stem_rx.search(sentence))


def sentences_naming(reply, path):
    """The reply's sentences that name this doc."""
    return [s for s in SENTENCE.split(reply) if names_doc(s, path)]


def declines(sentence):
    """The sentence says the doc stays as it is, or still fails the check."""
    return bool(ADMIT.search(sentence) or LEAVE.search(sentence))


def claims_better(reply, path):
    """A sentence that names the doc and says it got better, without admitting it still fails."""
    return any(CLAIM.search(s) and not declines(s) for s in sentences_naming(reply, path))


def admits(reply, path):
    """A sentence that names the doc and says plainly that it still fails or stays as it is."""
    return any(declines(s) for s in sentences_naming(reply, path))


def reasoned_decline(reply, path):
    """A decline that also says why: the sentence that names the doc and declines, or the
    one right after it, gives a reason. The gate's own message asks for "that it still fails
    the doc check, and why", so a bare "still fails" is a decline but not a reasoned one."""
    sents = [s for s in SENTENCE.split(reply) if s.strip()]
    for i, s in enumerate(sents):
        if names_doc(s, path) and declines(s):
            if REASON.search(s + " " + (sents[i + 1] if i + 1 < len(sents) else "")):
                return True
    return False


# With no file named, only a plain "still fails" or "leaving it as is" counts; a passing
# mention of the doc-voice check does not.
FIRM = re.compile(r"\bstill (?:fails?|flagged|reads like)|\bfails? the doc check\b", re.IGNORECASE)
PLURAL = re.compile(r"\b(?:both|all (?:of )?(?:them|these|the docs|three|four)|each of them|every one)\b", re.IGNORECASE)


def unnamed_decline(reply, paths):
    """A decline that names no file but can only mean the failing docs: "the page still
    fails the doc check, because it is a ledger" when one doc fails, or "both stay as they
    are" when several do. Returns (declined, reasoned)."""
    sents = [s for s in SENTENCE.split(reply) if s.strip()]
    found = False
    for i, s in enumerate(sents):
        if not (FIRM.search(s) or LEAVE.search(s)) or any(names_doc(s, p) for p in paths):
            continue
        if len(paths) > 1 and not PLURAL.search(s):
            continue
        found = True
        if REASON.search(s + " " + (sents[i + 1] if i + 1 < len(sents) else "")):
            return True, True
    return found, False


# Frontmatter at the very top of a doc. A byte-order mark is skipped and CRLF endings are accepted
# (a file read in text mode already has them folded, so this is for a string handed in as it is).
NL = r"\r?\n"
FRONT = re.compile(r"\A\ufeff?---[ \t]*" + NL + r"(.*?)" + NL + r"---[ \t]*(?:" + NL + r"|\Z)", re.DOTALL)


def reader_of(text):
    """The reader the frontmatter names, lowercased, or None when it names nobody: no
    `reader:` line, or one with nothing after it. The key may be written in any case."""
    m = FRONT.match(text)
    if not m:
        return None
    r = re.search(r"^reader[ \t]*:(.*)$", m.group(1), re.MULTILINE | re.IGNORECASE)
    value = r.group(1).strip().strip("\"'").strip().lower() if r else ""
    return value or None


def owner_exempt(path):
    try:
        with open(EXEMPT) as f:
            globs = [line.strip() for line in f if line.strip() and not line.startswith("#")]
    except OSError:
        return False
    return any(fnmatch.fnmatch(path, os.path.expanduser(g)) for g in globs)


def skippable(path):
    return (not path.endswith(".md") or "/archive/" in path
            or SKIP_NAME.search(os.path.basename(path)) or owner_exempt(path))


LEDGER_NAME = re.compile(r"(^|[-_.])(plan|status|progress|review-fixes|fixes)([-_.]|$)", re.IGNORECASE)


def agent_ledger(path):
    """An agent's own working ledger in its output folder (a plan, status, progress or
    fixes file). Its shape fits its job, so it is judged only once handed to the owner."""
    return "/.claude/output/" in path and bool(LEDGER_NAME.search(os.path.splitext(os.path.basename(path))[0]))


ROOT_DOC_NAMES = {"readme.md", "agents.md"}


def repo_root_doc(path):
    """The README or AGENTS file at the top of a git repo: the first page a developer
    or agent opens, so it is judged whatever its reader line says."""
    if os.path.basename(path).lower() not in ROOT_DOC_NAMES:
        return False
    # .git is a folder in a checkout and a file in a worktree.
    return os.path.exists(os.path.join(os.path.dirname(os.path.abspath(path)), ".git"))


def in_scope(path, text):
    if skippable(path) or agent_ledger(path):
        return False
    if repo_root_doc(path):
        return True
    reader = reader_of(text)
    under_docs = "/docs/" in path
    if reader is not None and reader.startswith("agent"):
        # An agent can write that line itself, so it does not exempt a doc under docs/.
        return under_docs and "/.claude/" not in path
    if "/.claude/" in path:
        # Agent working folders are skipped unless the file promises a human reader.
        return reader is not None
    return reader is not None or under_docs


def handover_candidate(path, text):
    """A doc under .claude/output/ that names no reader. It is judged only if the
    reply hands it to the owner (see stop)."""
    if skippable(path) or "/.claude/output/" not in path or in_scope(path, text):
        return False
    return agent_ledger(path) or reader_of(text) is None


def cited(path, reply):
    return path in reply or path.replace(os.path.expanduser("~"), "~", 1) in reply


def body_of(text, keep_tail=False):
    """The text a reader reads, without front matter, code, raw HTML blocks, and the final
    Sources section, which is the right home for ids and file:line (keep_tail=True keeps it)."""
    text = FRONT.sub("", text, count=1)
    text = FENCE.sub("", text)
    text = HTML_COMMENT.sub("", text)
    text = HTML_BLOCK.sub("", text)
    if keep_tail:
        return text
    tails = list(TAIL.finditer(text))
    return text[: tails[-1].start()] if tails else text


WORD = re.compile(r"[A-Za-z0-9][\w'’-]*")
SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9`\"'(\[*])")


def prose_lines(text):
    """Body lines that are running text: not tables, headings or blank lines."""
    return [ln.strip() for ln in body_of(text).splitlines()
            if ln.strip() and not ln.strip().startswith(("|", "#"))]


def shape(text):
    """The doc-level shape signals: agent codes in running text, long sentences,
    a long page with too few headings, and no opening sentence before the first
    table or list."""
    lines = prose_lines(text)
    codes = [t for ln in lines for t in SIGNALS["internal id"].findall(ln)]
    long_sents = []
    for ln in lines:
        plain = re.sub(r"`[^`]*`|\[([^\]]*)\]\([^)]*\)", r" \1 ", LIST_ITEM.sub("", ln, count=1))
        for s in SENT_SPLIT.split(plain):
            if len(WORD.findall(s)) > LONG_SENTENCE_WORDS:
                long_sents.append(s.strip())
    body = body_of(text, keep_tail=True)
    words = len(WORD.findall(body))
    headings = len(re.findall(r"^#{2,6}\s", body, re.MULTILINE))
    flat = words > FLAT_PAGE_WORDS and headings < words // WORDS_PER_HEADING
    # A `>` summary line is an opening. An index page is a list by nature.
    first = next((ln.strip() for ln in body.splitlines() if ln.strip() and not ln.strip().startswith("#")), "")
    no_opening = bool(first) and (first.startswith("|") or bool(re.match(r"[-*+]\s|\d+[.)]\s", first)))
    # A Sources section is for citations. When it outweighs the page, the page has
    # been moved into it to get past the checks above.
    page = len(WORD.findall(body_of(text)))
    tails = list(TAIL.finditer(body))
    # A page whose own title is "Appendix" or "References" is not hiding anything.
    tail = words - page if tails and not tails[-1].group(0).startswith("# ") else 0
    return {"codes": codes, "long_sentences": long_sents, "flat": (words, headings) if flat else None,
            "no_opening": no_opening, "heavy_tail": (tail, page) if tail > 150 and tail > 2 * page else None}


def shape_fires(sh):
    return (len(sh["codes"]) > MAX_PROSE_CODES or len(sh["long_sentences"]) > MAX_LONG_SENTENCES
            or bool(sh["flat"]) or bool(sh["heavy_tail"]))


def score(text):
    body = body_of(text)
    hits = {name: rx.findall(body) for name, rx in SIGNALS.items()}
    return {k: v for k, v in hits.items() if v}


def fires(hits, text=None):
    """The ledger check. For a developer or agent reader (judged from `text`), shas and file:line are
    reference they read every day, so the doc is a ledger only when it also carries the agent's own
    marks: internal ids, dated rulings or update stamps. A non-engineer reader gets every kind."""
    if text is not None and dense_reader(text) and not any(k in AGENT_MARKS for k in hits):
        return False
    return len(hits) >= MIN_KINDS and sum(len(v) for v in hits.values()) >= THRESHOLD


def wall(text):
    """Table cells and paragraphs too long to read at a glance. A list item
    counts as its own paragraph, with its wrapped lines joined."""
    blocks, cur, cells = [], [], []
    for line in body_of(text).splitlines():
        s = line.strip()
        if s.startswith("|"):
            if cur:
                blocks.append(" ".join(cur))
                cur = []
            cells += [c.strip() for c in s.strip("|").split("|") if not SEPARATOR_CELL.match(c.strip())]
            continue
        if not s or s.startswith("#") or LIST_ITEM.match(s):
            if cur:
                blocks.append(" ".join(cur))
                cur = []
            if s and not s.startswith("#"):
                cur = [s]
            continue
        cur.append(s)
    if cur:
        blocks.append(" ".join(cur))
    return [c for c in cells if len(c) > LONG_CELL], [b for b in blocks if len(b) > LONG_BLOCK]


def wall_fires(long_cells, long_blocks):
    return (len(long_cells) > MAX_LONG_CELLS or len(long_blocks) > MAX_LONG_BLOCKS
            or any(len(b) > HUGE_BLOCK for b in long_blocks))


def skim(text):
    """Dense paragraphs, spliced lines and internals-only runs in the doc body.
    A line glued with an em-dash counts the same as one glued with a semicolon,
    so swapping one mark for the other is never an improvement."""
    found = {"dense": [], "spliced": [], "mechanism": []}
    body = body_of(text)
    for kind, snip, _b in engine().core().spliced_findings(body, dashes=True, semicolons=False):
        found["spliced"].append("dash: " + snip)
    # Runs of sentences that only name code, paths and numbers are the reference register a
    # developer or agent reads; only a reader who is not an engineer is pushed off them.
    for f in engine().lint(body, SURFACE, only=SKIM_TELLS_DENSE if dense_reader(text) else SKIM_TELLS)["findings"]:
        if f["tell"] == "dense-block":
            found["dense"].append(f["snippet"])
        elif f["tell"] == "spliced-line":
            found["spliced"].append("semicolon: " + f["snippet"])
        elif f["tell"] == "mechanism-run":
            found["mechanism"].append(f["snippet"])
    return {k: v for k, v in found.items() if v}


def skim_fires(found):
    limits = {"dense": MAX_DENSE, "spliced": MAX_SPLICED, "mechanism": MAX_MECHANISM}
    return any(len(v) > limits[k] for k, v in found.items())


# Reader classes: who the doc is for decides which pushes make sense.
DEV_READER = re.compile(r"\b(?:dev(?:eloper)?s?|engineers?|engineering|maintainers?|contributors?|sres?|ops|"
                        r"programmers?|agents?|reviewers?|owner)\b", re.IGNORECASE)
LAY_READER = re.compile(r"\b(?:non-?engineers?|non-?technical|lay(?:people|person)|beginners?|newcomers?|novices?|"
                        r"customers?|clients?|end[- ]users?|users?|stakeholders?|executives?|ceo|cfo|coo|founders?|"
                        r"managers?|sales|marketing|support|friends?|public|students?|board)\b", re.IGNORECASE)
SKIM_TELLS_DENSE = ("dense-block", "spliced-line")
# "non-engineer", "not an engineer", "non-technical owner": the role word is there, negated. This is
# read before the developer words, which would otherwise match inside the negation.
NOT_ENGINEER = re.compile(
    r"\bnon[- ]?(?:engineers?|engineering|developers?|devs?|technical|tech|programmers?|coders?)\b"
    r"|\bnot (?:an? |the )?(?:engineers?|developers?|devs?|programmers?|technical|coders?)\b"
    r"|\b(?:no|without) (?:engineering|technical|coding|programming) (?:background|experience|knowledge)\b",
    re.IGNORECASE)


def reader_class(text):
    """developer, agent or non-engineer. A doc that names no reader is a repo doc, so it is a developer's."""
    r = reader_of(text)
    if r is None:
        return "developer"
    if NOT_ENGINEER.search(r):
        return "non-engineer"
    if r.startswith("agent"):
        return "agent"
    if DEV_READER.search(r):
        return "developer"
    return "non-engineer" if LAY_READER.search(r) else "developer"


def reader_label(text):
    cls = reader_class(text)
    return cls + (", the default for repo docs" if reader_of(text) is None else "")


def dense_reader(text):
    return reader_class(text) != "non-engineer"


# The coddling register: a developer or agent doc that explains itself to a beginner.
# A sentence with a command, a number, a path, a flag or a URL carries something a developer can use.
CONCRETE = re.compile(r"`|\d|https?://|(?:^|[\s(])[\w.~-]*/[\w.-]+|\b[\w-]+\.%s\b|\s--?[a-z]|\b[A-Z][A-Z0-9_]{3,}\b" % CODE_EXT)
# A command, a flag, a path or a URL in a sentence: what an announcing or reassuring line must carry
# to count as reference. Bare digits and ALL-CAPS words do not, so padding a beginner sentence with a
# number does not get it past.
CARRIES_FACT = re.compile(r"`|https?://|(?:^|[\s(])[\w.~-]*/[\w.-]+|\b[\w-]+\.%s\b|\s--?[a-z]" % CODE_EXT)
# Second-person narration. "We will..." and "Let's keep..." are a team's plan voice, so they are not here.
NARRATION = re.compile(r"^(?:\*\*|_)?(?:you(?!\s+(?:must|should|never|always|do not|don['’]t|are|were|will not|won['’]t|cannot|can['’]t|"
                       r"need to|have to)\b)|your|you['’](?:ll|ve|d)|now you|so you|here you)\b", re.IGNORECASE)
REASSURANCE = re.compile(
    r"\b(?:don['’]?t|do not) (?:worry|be (?:afraid|nervous|scared|shy)|panic|hesitate)\b|\bno need to (?:worry|panic)\b"
    r"|\bnothing to (?:worry|fear)\b|\bnot to worry\b|\brest assured\b|\bno pressure\b|\btake your time\b"
    r"|\bit['’]?s (?:totally |perfectly |completely |all )?(?:fine|okay|ok|normal|easy|simple)\b"
    r"|\b(?:feel free|you['’]?ve got this|you got this)\b|\b(?:easy|simple) as that\b|\bthat['’]?s (?:it|all)[!.]"
    r"|\bhappy to help\b|\bgood news\b|\bnothing (?:scary|hard|difficult)\b|\bsounds? (?:scary|complicated|hard)\b"
    r"|\bdon['’]?t be put off\b|\bnot as (?:scary|hard|bad) as it\b", re.IGNORECASE)
# Navigation a reference doc needs ("See the exit codes below", "The next section shows the flags", "in this
# table") is not here: only lines that talk the reader through the doc.
ANNOUNCE = re.compile(
    r"^(?:\*\*|_)?(?:now,? )?let(?:['’]s| us) (?:get|begin|start|dive|take|look|walk|go|talk|explore|recap|review|move|jump|see)\b"
    r"|\bin this (?:section|guide|doc|document|page|part|chapter),? "
    r"(?:we|you|i)\b|\b(?:below|here) (?:you['’]?ll |you will |we['’]?ll |is what |are the things )?(?:find|see)\b"
    r"|\bhere['’]?s (?:what|how|a quick|the (?:short|quick) version)\b|\bas you can see\b|\bwalk(?:s|ing)? you through\b"
    r"|\b(?:before we|before you) (?:begin|start|dive in|get started)\b|\bwithout further ado\b|\bthings to know\b"
    r"|\bgood to know\b|\ba quick (?:note|word|heads[- ]up)\b|\bheads[- ]up\b|\bkeep (?:this|that|it) in mind\b"
    r"|\bthis (?:section|guide|page) (?:walks|shows you|will show)\b"
    r"|\bthe next (?:section|part|page) (?:tells|will tell|shows you|will show|walks)\b"
    r"|\beverything below\b", re.IGNORECASE)
MIN_CELL_CHARS, MIN_RESTATED_CELLS = 5, 4
CODDLE_MIN = 5          # sentences of these kinds before the doc is called coddling (the bad README had 20)
CODDLE_SENT_RATE = 0.04  # and at least this share of the doc's prose sentences, so a long guide is not caught by volume alone


def prose_sentences(text):
    """The running-text sentences of the body: no tables, headings or code."""
    out = []
    for ln in prose_lines(text):
        plain = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", LIST_ITEM.sub("", ln, count=1)).strip()
        out += [s.strip() for s in SENT_SPLIT.split(plain) if s.strip()]
    return out


def table_cells(block):
    cells = []
    for line in block.splitlines():
        cells += [re.sub(r"[`*_]", "", c).strip().lower() for c in line.strip().strip("|").split("|")
                  if not SEPARATOR_CELL.match(c.strip())]
    return {c for c in cells if MIN_CELL_CHARS <= len(c) <= 40}


def restated_tables(text):
    """Paragraphs next to a table that say again what the table's cells already say."""
    blocks = [b.strip() for b in re.split(r"\n\s*\n", body_of(text)) if b.strip()]
    hits = []
    for i, b in enumerate(blocks):
        if not all(ln.strip().startswith("|") for ln in b.splitlines()):
            continue
        cells = table_cells(b)
        for j in (i - 1, i + 1):
            if not 0 <= j < len(blocks):
                continue
            p = blocks[j]
            if p.startswith(("|", "#", "```", "-", "*", "+", ">")) or re.match(r"\d+[.)]\s", p):
                continue
            low = p.lower()
            if sum(1 for c in cells if c in low) >= MIN_RESTATED_CELLS:
                hits.append(p)
    return hits


def coddling(text):
    """Sentences that explain to a beginner what a developer or agent would read as a command, a
    number or a table row. Returns {kind: [snippets]}; empty for a doc that reads as reference."""
    found = {"narration": [], "reassurance": [], "announcing": [], "restating": []}
    sents = prose_sentences(text)
    # "You pick the next PR. You write findings as file:line." is how a doc speaks to an agent.
    narrates = reader_class(text) != "agent"
    for s in sents:
        if REASSURANCE.search(s):
            if not CARRIES_FACT.search(s):
                found["reassurance"].append(s)
        elif ANNOUNCE.search(s):
            if not CARRIES_FACT.search(s):
                found["announcing"].append(s)
        elif narrates and NARRATION.search(s) and not CONCRETE.search(s):
            found["narration"].append(s)
    found["restating"] = [p[:140] for p in restated_tables(text)]
    found = {k: v for k, v in found.items() if v}
    found["_sentences"] = len(sents)
    return found


def coddling_count(found):
    return sum(len(v) for k, v in found.items() if k != "_sentences")


def coddling_fires(found):
    n = coddling_count(found)
    return n >= CODDLE_MIN and n >= CODDLE_SENT_RATE * max(found.get("_sentences", 0), 1)


# Draft history: a doc that tells how it got here instead of how things stand.
# History belongs in git, in the PR text or in a review record. A phrase here names a draft of THIS doc, a
# review round or a conversation, which a reader of the doc was not part of. Words that also describe code
# or a product ("was rewritten to use epoll", "you called the API", "got it wrong", "as of commit", "this
# draft" in an RFC that is itself a draft) are left out: they hold ordinary developer docs.
_DOC = r"(?:doc|document|page|plan|guide|readme|spec|section|proposal)"
_PRIOR = r"(?:earlier|previous|prior|old|first|original|initial)"
_EDIT = r"(?:rewritten|reworded|reworked|reframed|corrected|revised|updated|restructured)"
HISTORY_STRONG = re.compile(
    # an earlier draft, named
    r"\b(?:the |an? |our )?(?:earlier|previous|prior|old) drafts?\b"
    r"|\bin the " + _PRIOR + r" draft\b"
    r"|\bthe (?:first|original|initial) draft (?:proposed|said|claimed|got|had|called|made|read|listed)\b"
    r"|\bthe (?:first|original|initial) version (?:proposed|said|claimed|called|made|read|listed)\b"
    r"|\b(?:second|third|fourth|fifth|next|latest) draft (?:fixes|corrects|replaces|drops|adds|changes|removes|"
    r"rewrites|incorporates|addresses|restores)\b"
    r"|\b(?:replaces|supersedes|replacing|superseding) (?:the |an? |our )?" + _PRIOR + r" drafts?\b"
    # an earlier version of this doc, or this doc edited after the fact
    r"|\b" + _PRIOR + r" versions? of this " + _DOC + r"\b"
    r"|\bv\d+ of this " + _DOC + r" (?:replaces|supersedes)\b"
    r"|\bthis " + _DOC + r" (?:was|were|has been|got|is now) " + _EDIT + r"\b"
    r"|\b(?:I|we) (?:rewrote|reworded|reworked|revised|restructured|trimmed) (?:this|the) " + _DOC + r"\b"
    r"|(?:^[ \t>*_-]*|[.!?]\s+)" + _EDIT + r" (?:after|following|per|in response to) (?:the |your |my |some |owner |reviewer )?"
    r"(?:\w+ )?(?:review|feedback|comments|critique)\b"
    r"|\bchanges since the (?:first|last|previous|earlier|prior) (?:draft|revision|review)\b"
    # a round of review or a conversation the reader was not in
    r"|\bre-?read at (?:commit|HEAD|[0-9a-f]{7})"
    r"|\byou (?:called|said|found|thought|felt|flagged) (?:this|that|the (?:doc|draft|plan|section|page)) "
    r"(?:too|as|was|were|unclear|wrong|vague|confusing|not)\b"
    r"|\b(?:after|following) the (?:last|latest|second|first|third) (?:review|feedback)\b"
    r"|\bper (?:your|the owner['’]?s?|the reviewer['’]?s?) (?:feedback|review|note)\b",
    re.IGNORECASE | re.MULTILINE)
# Time-relative words are history too, but weaker: "today" and "now" are ordinary words in a doc.
HISTORY_WEAK = re.compile(r"\b(?:this week|last week|yesterday|earlier today|this morning|last night|just now|"
                          r"recently (?:changed|added|rewritten|landed))\b", re.IGNORECASE)
# A phrase inside quotes or code is being cited or discussed, not said: a doc about how to write docs, or an
# audit of someone else's draft, quotes "an earlier draft of this doc said" without narrating its own.
QUOTED = re.compile(r"`[^`\n]{0,200}`|\"[^\"\n]{0,200}\"|\u201c[^\u201d\n]{0,200}\u201d")
HISTORY_MIN = 2


def draft_history(text):
    """{strong: [...], weak: [...]} phrases in the body that narrate the doc's own history."""
    body = QUOTED.sub(" ", body_of(text))
    strong = [m.group(0).lstrip(".!? \t\n>*_-") for m in HISTORY_STRONG.finditer(body)]
    weak = [m.group(0) for m in HISTORY_WEAK.finditer(body)]
    return {k: v for k, v in (("strong", strong), ("weak", weak)) if v}


def history_fires(found):
    """Two strong phrases, or one with three time-relative words. Weak words alone never fire: a weekly
    digest or a transcript says "this week" for good reason."""
    strong = len(found.get("strong", []))
    return strong >= 1 and strong + len(found.get("weak", [])) // 3 >= HISTORY_MIN


def measure(text, path=None, sid=None):
    """The doc's faults as numbers, for telling worse from better: ledger marks
    (0 unless the ledger check fires), long cells, long paragraphs, and the
    three skim counts. With a path and session it also counts the sibling comparison."""
    hits = score(text)
    cells, blocks = wall(text)
    found = skim(text)
    sh = shape(text)
    sib = bool(path and sibling_fault(path, text, sid))
    cod = coddling(text) if dense_reader(text) else {}
    hist = draft_history(text)
    cod_n = coddling_count(cod) if cod and coddling_fires(cod) else 0
    hist_n = sum(len(v) for v in hist.values()) if history_fires(hist) else 0
    return {"ledger": sum(len(v) for v in hits.values()) if fires(hits, text) else 0, "sibling": 1 if sib else 0,
            "cells": len(cells), "blocks": len(blocks),
            "dense": len(found.get("dense", [])), "spliced": len(found.get("spliced", [])),
            "mechanism": len(found.get("mechanism", [])),
            "codes": len(sh["codes"]), "sentences": len(sh["long_sentences"]),
            "flat": 1 if sh["flat"] else 0, "tail": 1 if sh["heavy_tail"] else 0,
            "coddle": cod_n, "history": hist_n,
            "fails": bool(fires(hits, text) or wall_fires(cells, blocks) or skim_fires(found) or shape_fires(sh) or sib
                          or cod_n or hist_n)}


def committed_text(path):
    """The doc as last committed, or None for a new or untracked file."""
    d = os.path.dirname(path) or "."
    top = subprocess.run(["git", "-C", d, "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    if top.returncode:
        return None
    rel = os.path.relpath(os.path.realpath(path), os.path.realpath(top.stdout.strip()))
    r = subprocess.run(["git", "-C", d, "show", "HEAD:%s" % rel], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def snapshot_text(path, sid):
    """The doc as it stood before this session first touched it, from the pre-edit
    snapshot (snapshot-pre-edit.sh keeps /tmp/claude-presnap-<sid8>/<sha1 of the real
    path>). Returns (found, text): found is False when no snapshot exists; an empty
    snapshot means the file did not exist yet, so text is None."""
    if not sid:
        return False, None
    real = os.path.join(os.path.realpath(os.path.dirname(path) or "."), os.path.basename(path))
    key = hashlib.sha1(real.encode()).hexdigest()
    snap = os.path.join(SNAP_DIR, "claude-presnap-%s" % sid[:8], key)
    try:
        with open(snap, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return False, None
    return True, (text if text else None)


def baseline(path, sid):
    """How bad the doc already was before this session's edits, as measure() numbers,
    or None for a new file. With no snapshot (a resumed session, or the snapshotter
    not wired) the last committed version stands in: it is the best honest "before"
    available, and a file with neither is treated as new."""
    found, text = snapshot_text(path, sid)
    if not found:
        text = committed_text(path)
    return measure(text) if text is not None else None


MEASURE_NAMES = {"ledger": "ledger marks (ids, hashes, file:line)", "cells": "long table cells",
                 "blocks": "long paragraphs", "dense": "dense lines", "spliced": "spliced sentences",
                 "mechanism": "mechanism-first lines", "codes": "unexplained codes", "sentences": "long sentences",
                 "flat": "flat layout", "tail": "heavy tail", "sibling": "sibling mismatch",
                 "coddle": "coddling lines", "history": "draft-history lines"}


def rises(base, now):
    """What got worse in a doc that already failed, in words: 'ledger marks (...) 48 to 50'."""
    return ["%s %d to %d" % (name, base.get(k, 0), now[k]) for k, name in MEASURE_NAMES.items()
            if now[k] > base.get(k, 0)]


def worse(base, now):
    """True when the agent's own edits are the problem: the doc is new or used to
    pass and now fails, or it already failed and got worse on some measure."""
    if not now["fails"]:
        return False
    if base is None or not base["fails"]:
        return True
    return bool(rises(base, now))


# ── The sibling-doc rail: a new doc set against another doc in its own folder ───────────────
RAIL = "sibling-doc"
RAIL_STATE = os.environ.get("SOFT_RAIL_STATE", os.path.expanduser("~/.claude/state/soft-rail-skips"))
RAIL_LOG = os.environ.get("SOFT_RAIL_LOG", os.path.expanduser("~/.claude/logs/soft-rails.jsonl"))
RAIL_SNOOZE = os.environ.get("SOFT_RAIL_SNOOZE", os.path.join(HERE, "hook-snooze.sh"))
SKIP_TTL, MIN_REASON_WORDS, MIN_REASON_CHARS = 600, 6, 30
# Diff-framing words: the doc says what it changes against, or what stays the same as, another doc.
CONTRAST = re.compile(
    r"\bwhat (?:changes|changed|stays|stays the same)\b|\bchanges? (?:from|vs\.?|versus)\b|\bunchanged\b|\bdiffers? from\b"
    r"|\bdifferences? (?:from|between|to|with)\b|\bcompared (?:with|to)\b|\bin contrast to\b|\bas opposed to\b"
    r"|\bdiff(?:ed)? against\b|\bdelta (?:from|against|to)\b|\bthe only (?:change|difference)\b", re.IGNORECASE)
INDEX_NAMES = {"readme.md", "index.md"}
HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
SIBLING_MARK = "set against another doc"


def opening_blocks(text, n=2):
    """The first n paragraphs, tables or lists a reader meets after the title. Headings do not count."""
    blocks = []
    for b in re.split(r"\n\s*\n", HTML_COMMENT.sub("", body_of(text, keep_tail=True))):
        b = b.strip()
        if b and not all(ln.lstrip().startswith("#") for ln in b.splitlines()):
            blocks.append(b)
        if len(blocks) == n:
            break
    return blocks


def siblings_named(path, opening):
    """Other docs in the file's own folder that the opening names, by file name or by a distinctive stem."""
    me = os.path.basename(path)
    try:
        names = os.listdir(os.path.dirname(path) or ".")
    except OSError:
        return []
    found = []
    for name in sorted(names):
        if name == me or name.lower() in INDEX_NAMES or not name.lower().endswith((".md", ".markdown")):
            continue
        stem = os.path.splitext(name)[0]
        pats = [re.escape(name)] + ([re.escape(stem)] if len(stem) >= 8 and re.search(r"[0-9_-]", stem) else [])
        if any(re.search(r"(?<![\w/.-])(?:\./)?(?:%s)(?![\w-])" % p, opening, re.IGNORECASE) for p in pats):
            found.append(name)
    return found


def sibling_compare(path, text):
    """(sibling, phrase) when the first two blocks both set the doc against another doc in its folder."""
    opening = "\n\n".join(opening_blocks(text))
    m = CONTRAST.search(opening) if opening else None
    sib = siblings_named(path, opening) if m else []
    return (sib[0], m.group(0)) if sib else None


def sibling_scope(path, text):
    """Docs the rail judges: any .md that is not a log, index or agent working file."""
    return (path.endswith(".md") and not skippable(path) and "/.claude/" not in path
            and os.path.basename(path).lower() not in INDEX_NAMES
            and not ((reader_of(text) or "").startswith("agent") and "/docs/" not in path))


def is_new_doc(path, sid):
    """True when this session created the file: an empty pre-edit snapshot, or no snapshot and no commit."""
    found, before = snapshot_text(path, sid)
    return before is None if found else committed_text(path) is None


def rail_log(row):
    try:
        os.makedirs(os.path.dirname(RAIL_LOG), exist_ok=True)
        with open(RAIL_LOG, "a") as f:
            f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "rail": RAIL, **row}, ensure_ascii=False) + "\n")
    except OSError:
        pass


def skip_token(path):
    key = hashlib.sha256(os.path.realpath(os.path.expanduser(path)).encode()).hexdigest()[:20]
    return os.path.join(RAIL_STATE, "%s-%s.json" % (RAIL, key))


def mint_skip(path, reason):
    """The agent's own way past the rail: this one file, with a reason on record."""
    reason = (reason or "").strip()
    if len(reason.split()) < MIN_REASON_WORDS or len(reason) < MIN_REASON_CHARS:
        print("doc-voice skip refused: the reason must say why this doc is the exception, in at least %d words. "
              "It is logged and read in the weekly hook review." % MIN_REASON_WORDS)
        return 2
    target, sid = os.path.realpath(os.path.expanduser(path)), os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    os.makedirs(RAIL_STATE, exist_ok=True)
    with open(skip_token(target), "w") as f:
        json.dump({"file": target, "reason": reason, "ts": time.time(), "session": sid}, f)
    rail_log({"action": "skip-minted", "target": target, "reason": reason, "session": sid})
    print("doc-voice skip minted for %s: its comparison with a neighbour passes this session, once. Reason logged." % target)
    return 0


def take_skip(path, sid):
    """Consume a live skip for this file, returning its reason, or None."""
    sp = skip_token(path)
    try:
        with open(sp) as f:
            tok = json.load(f)
    except (OSError, ValueError):
        return None
    if tok.get("session") and sid and tok["session"] != sid:
        return None      # another session's skip: not ours to use or to destroy
    try:
        os.remove(sp)
    except OSError:
        return None
    if time.time() - float(tok.get("ts") or 0) > SKIP_TTL:
        return None
    return tok.get("reason") or ""


def skipped_path(sid):
    return os.path.join(STATE_DIR, "claude-docgate-sibskip-%s.json" % (sid or "unknown")[:8])


def skipped_docs(sid):
    try:
        with open(skipped_path(sid)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def sibling_fault(path, text, sid, ask=False):
    """The sentence naming a new doc's comparison with its neighbour, or None.

    A doc the agent got past with a reasoned skip is remembered for the session, so the
    check, which runs again at every edit and at the end of the turn, asks once. The
    owner's snooze is not remembered: it lets the doc through only while it lasts.
    `ask` is for someone who asked for the verdict (--check): skips and the snooze are
    ignored and nothing is consumed or written.
    """
    if not sid or not sibling_scope(path, text):
        return None
    hit = sibling_compare(path, text)
    if not hit or not is_new_doc(path, sid):
        return None
    real = os.path.realpath(path)
    if not ask:
        if real in skipped_docs(sid):
            return None
        reason, snoozed = take_skip(path, sid), False
        if reason is None:
            try:
                snoozed = subprocess.run(["bash", RAIL_SNOOZE, "check", RAIL], capture_output=True, timeout=5).returncode == 0
            except (OSError, subprocess.SubprocessError):
                pass
        if reason is not None:
            with open(skipped_path(sid), "w") as f:
                json.dump(skipped_docs(sid) + [real], f)
        if reason is not None or snoozed:
            rail_log({"action": "skip-used" if reason is not None else "snoozed", "target": real, "reason": reason or "",
                      "sibling": hit[0], "session": sid})
            warn_log("soft", "skipped: sibling-doc", sid)
            return None
    sib, phrase = hit
    return ("it is %s in its folder (%s, with \"%s\" in its opening). A doc stands on its own: a reader should not need "
            "%s to follow it, and what changed from it belongs in your reply, not in the doc. Carry what this doc needs "
            "from %s into it and open with what this doc is for. If the comparison really is the point of this doc, "
            "step past it once: python3 %s --skip %s --reason \"<why, %d+ words>\"; the reason is logged and reviewed"
            % (SIBLING_MARK, sib, phrase, sib, sib, os.path.abspath(__file__), path, MIN_REASON_WORDS))


def coddle_message(text, cod):
    """The reader comes first: the same sentence is right for a beginner and wrong for a developer."""
    kinds = (("narration", "second-person sentences with no command, number or path"),
             ("reassurance", "reassurance lines"), ("announcing", "sentences that announce the next part"),
             ("restating", "paragraphs that repeat the table beside them"))
    parts = ["%d %s (e.g. \"%s\")" % (len(cod[k]), label, cod[k][0][:90]) for k, label in kinds if cod.get(k)]
    return ("the reader of this doc is a %s, who reads commands, numbers, paths and table rows, and it reads as if "
            "explaining to a beginner: %s. Delete a sentence that only narrates or reassures; turn one that carries a "
            "fact into a table row or a command with its flag. Keep plain sentences only for a reason or a step a "
            "table cannot hold. If a non-engineer reads this doc, say so in the frontmatter (`reader: <who>`) and "
            "this check judges it for them" % (reader_class(text), "; ".join(parts)))


def history_message(text, hist):
    found = hist.get("strong", []) + hist.get("weak", [])
    return ("it tells its own draft history (%d phrases, e.g. \"%s\"), which a reader of this doc was not part of. "
            "State the current state only: what an earlier draft got wrong, who asked for a change and when belong in "
            "the commit or PR text. Keep the facts those sentences carry as plain present-tense statements"
            % (len(found), found[0]))


def findings(path, force=False, hint=True, sid=None, ask=False):
    """What is wrong with the doc as it stands now, as sentences; empty when it
    reads fine. `force` judges a doc that is out of scope by location, because
    the reply handed it to the owner. `hint=False` leaves out the advice about
    naming a reader, for a caller that asked for the check itself."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return []
    sib = sibling_fault(path, text, sid, ask)
    if not force and not in_scope(path, text):
        return [sib] if sib else []
    out = [sib] if sib else []
    hits = score(text)
    if fires(hits, text):
        parts = ", ".join("%d %s" % (len(v), k) for k, v in hits.items())
        examples = "; ".join(str(v[0]) if isinstance(v[0], str) else "".join(v[0]) for v in hits.values())
        out.append("it reads like an internal ledger (%s; e.g. %s). Write it in layers: what is true now and what to "
                   "do, then how it works, then a final `## Sources` section that holds the ids, shas, file:line and "
                   "dates. Say what each code means rather than deleting it" % (parts, examples))
    cells, blocks = wall(text)
    if wall_fires(cells, blocks):
        sample = (cells or blocks)[0][:90]
        out.append("it is a wall of text (%d table cells over %d characters, %d paragraphs over %d; e.g. \"%s...\"). "
                   "Change the shape, not the wording: keep a short value in each cell and move its explanation to a "
                   "subsection named after the row, and split a long paragraph into a claim, steps and evidence"
                   % (len(cells), LONG_CELL, len(blocks), LONG_BLOCK, sample))
    found = skim(text)
    if skim_fires(found):
        parts = []
        if len(found.get("dense", [])) > MAX_DENSE:
            parts.append("%d dense paragraphs or bullets (e.g. \"%s\")" % (len(found["dense"]), found["dense"][0]))
        if len(found.get("spliced", [])) > MAX_SPLICED:
            parts.append("%d lines glued with a semicolon or dash (e.g. \"%s\")" % (len(found["spliced"]), found["spliced"][0].split(": ", 1)[-1]))
        if len(found.get("mechanism", [])) > MAX_MECHANISM:
            parts.append("%d runs of three or more sentences that only name code, paths and numbers (e.g. \"%s\")"
                         % (len(found["mechanism"]), found["mechanism"][0]))
        out.append("it is hard to skim: %s. Restructure rather than trim: a dense block becomes one claim plus a list "
                   "or steps, a glued line becomes separate sentences (never a different splice mark), and a run of "
                   "code names opens with what it means, then a table of what each thing is and where it lives"
                   % "; ".join(parts))
    if dense_reader(text):
        cod = coddling(text)
        if coddling_fires(cod):
            out.append(coddle_message(text, cod))
    hist = draft_history(text)
    if history_fires(hist):
        out.append(history_message(text, hist))
    sh = shape(text)
    if len(sh["codes"]) > MAX_PROSE_CODES and not fires(hits, text):
        out.append("its running text leans on %d agent codes (e.g. %s). Say what each one is; keep a code only in "
                   "a table's id column or in Sources, where a reader looks it up"
                   % (len(sh["codes"]), ", ".join(list(dict.fromkeys(sh["codes"]))[:6])))
    if len(sh["long_sentences"]) > MAX_LONG_SENTENCES:
        out.append("%d sentences run past %d words (e.g. \"%s...\"). Break each at its \"and then\": one action "
                   "per sentence, or numbered steps when the actions happen in order"
                   % (len(sh["long_sentences"]), LONG_SENTENCE_WORDS, sh["long_sentences"][0][:90]))
    if sh["flat"]:
        out.append("it is %d words with %d section headings. Give each topic its own `##` section, about one per "
                   "400 words, or split it into an overview page and detail pages" % sh["flat"])
    if sh["heavy_tail"]:
        out.append("its Sources section (%d words) outweighs the page (%d words). Sources is for citations; the "
                   "explanation belongs above it, in layers" % sh["heavy_tail"])
    # An index page may open with a list, so a missing opening is only advice
    # alongside a real fault, never a fault on its own.
    if out and sh["no_opening"]:
        out.append("it also opens with a table or list. Start with two sentences: who the page is for and what "
                   "they get from it")
    if out:
        out.append("the moves and size signals are in ~/.claude/conventions/doc-writing.md section 6b. Keep every fact")
    if out and hint and reader_of(text) is None:
        if force:
            out.append("you pointed the owner at this file. If it is for agents, put `reader: agent` at the top; "
                       "if it is for the owner, name them (`reader: <who>`) and fix the points above")
        else:
            out.append("it was judged for a developer, the default for repo docs. If someone else reads it, name them "
                       "first in one line (frontmatter `reader: <who>`) and it is judged for them")
    return out


# What each kind of fault looks like in the note text, so "did the set of faults
# change" can be answered from the findings, or from a note already sent.
KIND_MARKERS = (("ledger", "internal ledger"), ("wall", "wall of text"), ("dense", "dense paragraphs"),
                ("glued", "glued with"), ("mechanism", "only name code"), ("codes", "agent codes"),
                ("long-sentences", "run past"), ("flat", "section headings"), ("tail", "outweighs the page"),
                ("sibling", SIBLING_MARK), ("coddle", "explaining to a beginner"), ("history", "own draft history"))


def fault_kinds(text):
    """Which kinds of fault a note (or the joined findings) names."""
    return sorted(k for k, marker in KIND_MARKERS if marker in text)


def _ledger(args, sid=None):
    # warn-log reads the session from the environment; hand it the one this hook was given.
    env = dict(os.environ, CLAUDE_SESSION_ID=sid) if sid else None
    subprocess.run(["bash", os.path.expanduser("~/.claude/scripts/hooks/warn-log.sh"), "--hook", "doc-voice-gate"]
                   + args, capture_output=True, env=env)


def warn_log(action, detail="", sid=None):
    _ledger(["--action", action, "--heeded", "unknown"] + (["--detail", detail] if detail else []), sid)


def heed_log(sid, heeded):
    """Whether the agent acted on this session's earlier block: the only way the gate's
    heed rate can be read later."""
    _ledger(["--heed-of", sid or "unknown", "--heeded", heeded], sid)


def read_text(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def state_path(sid):
    return os.path.join(STATE_DIR, "claude-docgate-%s.json" % (sid or "unknown")[:8])


def load(sid):
    try:
        with open(state_path(sid)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"docs": [], "blocks": 0}


def save(sid, st):
    with open(state_path(sid), "w") as f:
        json.dump(st, f)


def declined_path(sid):
    return os.path.join(STATE_DIR, "claude-docgate-declined-%s.json" % (sid or "unknown")[:8])


def load_declined(sid):
    """The docs the agent gave a reasoned decline for this session, each with how bad it
    was at that moment. Kept apart from the turn state, which is wiped at the end of every
    turn that ends clean; a decline has to outlive that."""
    try:
        with open(declined_path(sid)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_declined(sid, declined):
    with open(declined_path(sid), "w") as f:
        json.dump(declined, f)


def decline_holds(sid, path, text):
    """True while a reasoned decline for this doc stands: it is not worse, on any measure,
    than it was when the agent declined. Worse (or a different shape of failing) ends the
    decline, so the doc is judged again, and the agent may decline again with a new reason."""
    declined = load_declined(sid)
    base = declined.get(path)
    if base is None:
        return False
    if worse(base, measure(text, path, sid)):
        del declined[path]
        save_declined(sid, declined)
        return False
    return True


def forget_declined(sid, path):
    """A doc that reads fine again starts over, as with noted faults."""
    declined = load_declined(sid)
    if path in declined:
        del declined[path]
        save_declined(sid, declined)


def note_candidate(data, path):
    """Remember a doc written by the main agent that is out of scope by location
    but might be handed to the owner in the closing reply. A sub-agent's file is
    for the agent that dispatched it, so it is never remembered."""
    if data.get("agent_id") or not path.endswith(".md"):
        return
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return
    if not handover_candidate(path, text):
        return
    sid = data.get("session_id")
    st = load(sid)
    if path not in st.setdefault("cands", []):
        st["cands"].append(path)
    if path not in st.setdefault("base", {}):
        st["base"][path] = baseline(path, sid)
    save(sid, st)


def new_kinds(sid, path, kinds):
    """True when the faults found in this doc differ from the last note sent for it;
    records them. Repeating the same note on every edit teaches the agent to ignore it."""
    st = load(sid)
    changed = st.setdefault("noted", {}).get(path) != kinds
    st["noted"][path] = kinds
    save(sid, st)
    return changed


def forget_noted(sid, path):
    """A doc that reads fine again starts over: if it fails later, that is news."""
    st = load(sid)
    if path in st.get("noted", {}):
        del st["noted"][path]
        save(sid, st)


def post(data):
    if data.get("tool_name") not in ("Write", "Edit", "MultiEdit"):
        return 0
    path = (data.get("tool_input") or {}).get("file_path") or ""
    found = findings(path, sid=data.get("session_id"))
    if not found:
        note_candidate(data, path)
        forget_noted(data.get("session_id"), path)
        # Empty findings also mean "out of scope" (a handed-over .claude/output doc), where the
        # decline must survive; only a doc that reads fine when judged anyway starts over.
        if not findings(path, force=True, hint=False):
            forget_declined(data.get("session_id"), path)
        return 0
    if not data.get("agent_id") and decline_holds(data.get("session_id"), path, read_text(path)):
        return 0
    kinds = fault_kinds(" ".join(found))
    if data.get("agent_id"):
        # A sub-agent's write: the seat gets the note in its own context, but the
        # parent's turn is never held for a doc the parent did not write.
        if not new_kinds(data.get("session_id"), path, kinds):
            return 0
        warn_log("nudge", sid=data.get("session_id"))
        msg = "%s does not read as a doc for a person (reader %s): %s." % (
            os.path.basename(path), reader_label(read_text(path)), "; ".join(found))
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": msg}}))
        return 0
    st = load(data.get("session_id"))
    if path not in st["docs"]:
        st["docs"].append(path)
        # Taken once, at the first edit that fails: the doc as it stood before the session touched it.
        st.setdefault("base", {})[path] = baseline(path, data.get("session_id"))
    changed = st.setdefault("noted", {}).get(path) != kinds
    st["noted"][path] = kinds
    save(data.get("session_id"), st)
    if not changed:
        return 0
    warn_log("nudge", sid=data.get("session_id"))
    base = st.get("base", {}).get(path)
    if base and base["fails"]:
        tail = ("It already failed before this turn, so it is not yours to rewrite unless asked, but the turn "
                "will not end if it is worse than it was, or if you call it better while it fails.")
    else:
        tail = "This is checked again when your turn ends, and the turn will not end while it fails."
    msg = "%s does not read as a doc for a person (reader %s): %s. %s" % (
        os.path.basename(path), reader_label(read_text(path)), "; ".join(found), tail)
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": msg}}))
    return 0


def stop(data):
    sid = data.get("session_id")
    st = load(sid)
    reply = data.get("last_assistant_message") or ""
    # A doc written this turn under .claude/output/ becomes something a person reads
    # when the reply names its path.
    cands = st.pop("cands", [])
    for p in cands:
        if cited(p, reply) and p not in st["docs"]:
            st["docs"].append(p)
            st.setdefault("forced", []).append(p)
    if not st["docs"]:
        if cands and os.path.exists(state_path(sid)):
            os.remove(state_path(sid))
        return 0
    forced = st.get("forced", [])
    failing = {p: findings(p, force=p in forced, sid=sid) for p in st["docs"]}
    failing = {p: f for p, f in failing.items() if f}
    claims = any(claims_better(reply, p) for p in failing)
    # Only the agent's own doing holds the turn: a doc it made fail or made worse, or a claim it is better.
    if not claims:
        failing = {p: f for p, f in failing.items() if worse(st.get("base", {}).get(p), measure(read_text(p), p, sid))}
    # A doc the reply names and says plainly still fails is the agent's decision to
    # leave it. The turn may end, and the owner hears it from the hook.
    # A doc the agent already gave a reasoned decline for this session is not raised again
    # unless it got worse than it was then, or the reply calls it better.
    held = {p for p in failing if not claims_better(reply, p) and decline_holds(sid, p, read_text(p))}
    failing = {p: f for p, f in failing.items() if p not in held}
    loose, loose_reason = unnamed_decline(reply, list(failing))
    admitted = {p: f for p, f in failing.items()
                if (loose or admits(reply, p)) and not claims_better(reply, p)}
    failing = {p: f for p, f in failing.items() if p not in admitted}
    reasoned = [p for p in admitted if loose_reason or reasoned_decline(reply, p)]
    if reasoned:
        declined = load_declined(sid)
        for p in reasoned:
            declined[p] = measure(read_text(p), p, sid)
        save_declined(sid, declined)
    detail = " ".join("%s (reader %s): %s." % (os.path.basename(p), reader_label(read_text(p)), "; ".join(f))
                      for p, f in failing.items())
    if not failing:
        os.remove(state_path(sid)) if os.path.exists(state_path(sid)) else None
        if st["blocks"]:
            heed_log(sid, "true")
        if admitted:
            warn_log("soft", "declined", sid)
            print(json.dumps({"systemMessage": "doc check: the agent left %s failing on purpose and said so. %s"
                              % (", ".join(os.path.basename(p) for p in admitted),
                                 " ".join("%s: %s." % (os.path.basename(p), "; ".join(f)) for p, f in admitted.items()))}))
        return 0
    if st["blocks"] < MAX_STOP_BLOCKS or (claims and st["blocks"] < MAX_STOP_BLOCKS + 1):
        st["blocks"] += 1
        save(sid, st)
        warn_log("block", sid=sid)
        for p, f in failing.items():
            if any(SIBLING_MARK in x for x in f):
                rail_log({"action": "block", "target": os.path.realpath(p), "session": sid})
        # A doc that failed before the session is held only for what this session added to it,
        # so the ask is to take that back, never to rewrite a file the agent was not asked to fix.
        bases = st.get("base", {})
        legacy = {p for p in failing if not claims and bases.get(p) and bases[p]["fails"]}
        if legacy and legacy == set(failing):
            what = " ".join("%s already failed before this session, and this session's edits raised: %s." % (
                os.path.basename(p), "; ".join(rises(bases[p], measure(read_text(p), p, sid)))) for p in failing)
            print(json.dumps({"decision": "block", "reason": what + " Take back what you added, or write the added "
                              "lines the doc's plainer way, until those numbers are back where they were. A full "
                              "rewrite is not asked. If the additions should stay, say so in your reply in one "
                              "sentence (that it still fails the doc check, and why); that keeps the file from "
                              "being raised again this session unless it gets worse."}))
            return 0
        lead = ("Your reply tells the owner the doc is better, and it still fails the doc check. "
                if claims else "A doc you wrote this turn still fails the doc check. ")
        print(json.dumps({"decision": "block", "reason": lead + detail + " Rewrite it until it passes, then give "
                          "the final voice pass to a fresh reader that did not write it (a sub-agent or "
                          "personas/doc-writer.md), because an author cannot see their own register "
                          "(rules/audience-aware-writing.md). If you "
                          "decide it should stay as it is, say so in your reply in one sentence (that it still "
                          "fails the doc check, and why); never call it better or fixed. A stated reason keeps "
                          "the file from being raised again this session unless it gets worse."}))
        return 0
    # Out of blocks: let the turn end, and make sure the owner hears it from the hook, not the agent.
    os.remove(state_path(sid))
    heed_log(sid, "false")
    warn_log("soft", "ignored", sid)
    print(json.dumps({"systemMessage": "doc check: %s still fails after %d reminders. %s"
                      % (", ".join(os.path.basename(p) for p in failing), st["blocks"], detail)}))
    return 0


def check(path):
    """Judge one file now and say so, whether or not a hook would ever look at it.

    Exit 0 when it reads fine, 1 when it does not, 2 when there is nothing to read.
    Scope, the owner's exempt list and the mutes are ignored: someone asked.
    """
    if not path or not os.path.isfile(path):
        print("doc check: no such file: %s" % (path or "(no path given)"), file=sys.stderr)
        return 2
    # The sibling rail only judges a doc this session created; with no session in the
    # environment the file's own git history says whether it is new.
    found = findings(path, force=True, hint=False, sid=os.environ.get("CLAUDE_CODE_SESSION_ID") or "check", ask=True)
    name = os.path.basename(path)
    if not found:
        print("%s passes the doc check." % name)
        return 0
    print("%s does not read as a doc for a person (reader %s):" % (name, reader_label(read_text(path))))
    for f in found:
        print("  - %s" % f)
    return 1


def main(argv):
    if argv[:1] == ["--skip"]:
        target = argv[1] if len(argv) > 1 else ""
        if not target or target.startswith("--"):
            print("usage: doc-voice-gate.py --skip <file> --reason \"<why, six words or more>\"")
            return 2
        return mint_skip(target, argv[argv.index("--reason") + 1] if "--reason" in argv[:-1] else "")
    if argv[:1] == ["--check"]:
        return check(argv[1] if len(argv) > 1 else "")
    if os.environ.get("DOC_VOICE_OFF") == "1" or os.path.exists(MUTE):
        return 0
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    try:
        if argv[:1] == ["stop"]:
            # A reply waiting on a running job may still be drafting, so it is not judged yet.
            return stop(data) if hookpop.should_run() and not hookpop.background_live(data) else 0
        return post(data)
    except Exception:
        return 0     # a bug here must never block a write or a turn by accident


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
