#!/usr/bin/env python3
"""Find banned language tells in the user-facing string copy of a code file.
Reads quoted string literals AND same-line JSX text children (>copy<).

Extracts single-line string literals from code (js/ts/jsx/tsx/vue/svelte/py),
keeps the ones that read as prose copy, and judges them with prose-lint's own
regexes: connective em/en-dashes, unverified-claim futures, jargon/marketing
words. Placeholder glyphs, classNames, paths, URLs, and comment text are out
of scope by construction. CLI: FILE... | stdin '-'; --json for records; exit 0
always (callers gate).
"""
import importlib.util, json, os, re, sys

_spec = importlib.util.spec_from_file_location(
    "prose_lint", os.path.join(os.path.dirname(os.path.abspath(__file__)), "prose-lint.py"))
_pl = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(_pl)

STRING_RE = re.compile(r'"((?:[^"\\\n]|\\.){8,2000})"'
                       r"|'((?:[^'\\\n]|\\.){8,2000})'"
                       r"|`((?:[^`\\\n]|\\.){8,2000})`"
                       r"|>([^<>{}\n]{8,2000})<")   # JSX text children: >copy<
# The 2000 cap exists because an over-cap literal evades silently; real
# decision-page copy exceeds 300 chars.
COMMENT_LINE = re.compile(r"^\s*(//|#|\*|/\*|\{\s*/\*)")
NOT_COPY = re.compile(r"^https?://|^[./~]|\{.*\}.*\{.*\}")   # urls, paths, dense templating

def _token_soup(s):
    """True for className-style strings: every token is css-ish, none reads as a word."""
    toks = s.split()
    return bool(toks) and all(re.search(r"[-/0-9_:.]", t) or len(re.sub(r"[^A-Za-z]", "", t)) < 3 for t in toks)
WORDISH = re.compile(r"[A-Za-z]{3,}\s+[A-Za-z]{2,}|[A-Za-z]{2,}\s+[A-Za-z]{3,}")

def copy_strings(source):
    """Yield (line_no, text) for string literals that read as prose copy."""
    for i, line in enumerate(source.split("\n"), 1):
        if COMMENT_LINE.match(line) or '"""' in line or "'''" in line:  # docstrings are not copy
            continue
        for m in STRING_RE.finditer(line):
            s = next(g for g in m.groups() if g is not None)
            if NOT_COPY.match(s) or _token_soup(s) or not WORDISH.search(s):
                continue
            yield i, s

# Agent-voice slop in UI copy (owner, 7 Dec: "tired of playing whack-a-mole with the ai
# slop language"). Only the shapes that measured near-zero false positives on the
# winhere-pim #124 and frontdesk corpus block here; the rest need a reader. Evidence and
# the full shape list: conventions/language-quality.md "UI copy".
SLOP = [
    ("narrating-subject", re.compile(r"\b(whoever|someone|somebody|nobody|no one)\b|\banyone\b(?! with the link)", re.I)),
    # Only a tail that narrates a state ("so it waits"); "so it cannot be read" is an
    # honest reason and an error message needs one.
    ("causal-tail", re.compile(r",\s*so\s+(it|they|this)\s+(waits?|stays?|sits?|goes|lingers?|hangs?)\b", re.I)),
    ("count-sentence", re.compile(r"\b(working|waiting|sitting)\s+here\b", re.I)),
    ("casual-idiom", re.compile(r"\b(on its way|used up|turned off|goes nowhere|ran out of|went away|hit by an?|"
                                r"nothing after|repeat it|enter it again|just added|by itself|keeps trying|"
                                r"hear back|for now, |hang tight|sit tight|heads up)\b", re.I)),
]
# Machine words on a screen: env var names, migration numbers, leaked JS values. CLI help
# and scripts name these on purpose, so this applies to screen files only.
ENV_VAR = re.compile(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b|\bmigration\s+\d+\b|\b(undefined|NaN|\[object Object\])\b")
SCREEN_EXT = (".tsx", ".jsx", ".vue", ".svelte", ".swift", ".html")
PERSON = re.compile(r"\b(you|your|yours|we|we'll|we're|our|let's)\b", re.I)
# A switch arm that turns a state into a sentence, where a state word belongs.
STATE_SENTENCE = re.compile(r"""case\s+['"]\w+['"]\s*:\s*return\s+['"`][A-Z][^'"`]{25,}\.['"`]""")


def product_config(path):
    """The nearest .ui-copy.json above `path`: a product's own register (e.g. no second person)."""
    d = os.path.dirname(os.path.abspath(path)) if path else ""
    while d and d != os.path.dirname(d):
        f = os.path.join(d, ".ui-copy.json")
        if os.path.exists(f):
            try:
                return json.load(open(f))
            except (OSError, ValueError):
                return {}
        d = os.path.dirname(d)
    return {}


# Status labels, chips, toasts and tooltips are short; a long string is help or an
# explanation, where "anyone" and "by itself" are ordinary English.
LABEL_MAX = 80


def slop_tells(s, path=""):
    s = re.sub(r"\$\{[^}]*\}|\{[^{}]*\}", " ", s)  # template expressions are code, not copy
    tells = [name for name, rx in SLOP if rx.search(s)
             if len(s) <= LABEL_MAX or name in ("causal-tail", "machine-token")]
    if path.endswith(SCREEN_EXT) and ENV_VAR.search(s):
        tells.append("machine-token")
    if product_config(path).get("ban_person_words") and PERSON.search(s):
        tells.append("person-word")
    return sorted(set(tells))


def judge(source, path=""):
    findings = []
    for ln, line in enumerate(source.split("\n"), 1):
        if STATE_SENTENCE.search(line):
            findings.append({"line": ln, "tells": ["state-sentence"], "text": line.strip()[:140]})
    for ln, s in copy_strings(source):
        tells = slop_tells(s, path)
        if _pl.DASH.search(s):
            tells.append("connective-dash")
        if any(re.search(r"(?<![a-z])" + re.escape(p) + r"(?![a-z])", s.lower())
               for p in _pl.UNVERIFIED):
            tells.append("unverified-claim")
        jargon = sorted({s[a:b].lower() for a, b in _pl._phrase_hits(s, _pl.JARGON)})
        if jargon:
            tells.append("jargon:" + ",".join(jargon[:2]))
        if tells:
            findings.append({"line": ln, "tells": tells, "text": s[:140]})
    return findings

COPY_EXT = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".vue", ".svelte", ".py", ".swift",
            ".sh", ".bash", ".zsh", ".go", ".rs", ".kt", ".rb", ".html")
SKIP_DIRS = {"node_modules", ".git", "dist", "build", ".next", "vendor", "__pycache__", ".venv", "coverage"}


def sweep(root):
    """Every source file under `root` that can carry user-facing copy, tests and mocks excluded."""
    for d, dirs, names in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.startswith(".")]
        for n in names:
            p = os.path.join(d, n)
            if n.endswith(COPY_EXT) and not re.search(r"test|spec|fixture|mock|__tests__", p):
                yield p


def main(argv):
    as_json = "--json" in argv
    path = ""
    if "--path" in argv:  # the real file a stdin payload belongs to (for the product config)
        i = argv.index("--path")
        path = argv[i + 1] if i + 1 < len(argv) else ""
        argv = argv[:i] + argv[i + 2:]
    while "--sweep" in argv:  # repeatable: one folder per flag
        i = argv.index("--sweep")
        argv = argv[:i] + list(sweep(argv[i + 1])) + argv[i + 2:]
    files = [a for a in argv if a not in ("--json", "-")]
    sources = [(path or "stdin", sys.stdin.read())] if not files else \
              [(f, open(f, errors="replace").read()) for f in files if os.path.exists(f)]
    total = 0
    for name, src in sources:
        f = judge(src, name)
        total += len(f)
        if as_json:
            print(json.dumps({"file": name, "findings": f}))
        else:
            for r in f:
                print(f"{name}:{r['line']}  [{'|'.join(r['tells'])}]  {r['text'][:90]}")
    if not as_json and total == 0:
        print("no copy findings")
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
