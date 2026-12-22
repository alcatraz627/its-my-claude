#!/usr/bin/env python3
"""Turn a pull request written as "Billing #172" or "PR #40" into a link the owner can click.

Replies pass through here as they are drawn (mods/gcc-mods) and checkpoints as they are saved
(scripts/checkpoint/finalize.py), so no agent has to remember to write the link. A number whose
repo cannot be told is left as it was written: a wrong link is worse than none.

  pr_links.py [--cwd DIR] [--keep-quotes]   text on stdin, linked text on stdout
  pr_links.py repos                         the repos it knows, each with its highest number
  pr_links.py refresh                       read them again now (otherwise once a day)
"""
import argparse, glob, json, os, re, subprocess, sys, time

HOME = os.path.expanduser("~")
CACHE = os.path.join(HOME, ".claude", "state", "pr-links-repos.json")
ROOTS = [os.path.join(HOME, ".claude"), os.path.join(HOME, "Code", "*"), os.path.join(HOME, "Code", "*", "*")]

SKIP = re.compile(r"```.*?(?:```|\Z)|`[^`\n]+`|!?\[[^\]\n]*\]\([^)\n]*\)|https?://[^\s)>\]]+", re.S)
QUOTED = re.compile(r"\"[^\"\n]*\"|“[^”\n]*”|^\s*>.*$", re.M)
REF = re.compile(r"(?<![&#\w])#(\d{1,5})\b(?![-\w])|(?<=[A-Za-z])#(\d{1,5})\b(?![-\w])|(?<=\bPR )(\d{2,5})\b(?![-\w%.:])")
PR_WORD = re.compile(r"(?:\b(?:PRs?|pull requests?|issues?)[\s(*:]*)$", re.I)
NOT_A_PR = re.compile(r"\b(?:tasks?|rows?|cards?|items?|steps?|findings?|points?|questions?|options?|rounds?|lines?|rules?|goals?|proposals?|notes?|ports?|numbers?)[\s(*:]*$", re.I)
UNKNOWN_REPO = re.compile(r"\b[a-z]+(?:-[a-z]+)+\s?$")
JOINED = re.compile(r"^[\s*()]*(?:,|and|&|then|or|/|\+|to|with)?[\s,]*(?:and|then|or)?[\s*(]*(?:PRs?\s*)?$")
WORD = r"[A-Za-z][\w.-]*"


def config_of(folder):
    """The git config file for a checkout, following a worktree back to its main checkout."""
    dot = os.path.join(folder, ".git")
    if os.path.isfile(dot):
        try:
            with open(dot) as f:
                where = f.read().split("gitdir:", 1)[1].strip()
        except (OSError, IndexError):
            return None
        dot = os.path.normpath(os.path.join(folder, where, "..", ".."))
    return os.path.join(dot, "config") if os.path.isdir(dot) else None


def slug_of(folder):
    """owner/repo for the checkout a folder is in, from its origin, or None."""
    folder = os.path.abspath(folder)
    while folder != os.path.dirname(folder):
        cfg = config_of(folder)
        if cfg:
            try:
                with open(cfg) as f:
                    m = re.search(r'\[remote "origin"\][^\[]*?url\s*=\s*\S*github\.com[:/](\S+)', f.read())
            except OSError:
                return None
            return re.sub(r"(?:\.git)?/*$", "", m.group(1)) if m else None
        folder = os.path.dirname(folder)
    return None


def history(folder):
    """(highest pull request number the checkout's history names, when its newest commit was made); 0 for neither."""
    try:
        said = subprocess.run(["git", "-C", folder, "log", "--all", "-n", "1500", "--format=%ct %s"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return 0, 0
    top = max([int(a or b) for a, b in re.findall(r"\(#(\d{1,5})\)$|pull request #(\d{1,5})", said, re.M)], default=0)
    return top, max([int(t) for t in re.findall(r"^(\d+) ", said, re.M)], default=0)


def read_repos():
    """Look at every checkout on this Mac and keep what was found. Takes about a second."""
    names, top, at = {}, {}, {}
    for root in ROOTS:
        for folder in glob.glob(root):
            if not os.path.isdir(os.path.join(folder, ".git")):
                continue
            slug = slug_of(folder)
            if slug:
                names.setdefault(os.path.basename(folder).lower(), slug)
                names[slug.split("/")[1].lower()] = slug
                n, when = history(folder)
                top[slug], at[slug] = max(top.get(slug, 0), n), max(at.get(slug, 0), when)
    known = {"names": names, "top": top, "at": at}
    try:
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        tmp = "%s.%d" % (CACHE, os.getpid())
        with open(tmp, "w") as f:
            json.dump(known, f, indent=0, sort_keys=True)
        os.replace(tmp, CACHE)
    except OSError:
        pass
    return known


def repos():
    """{"names": {name: owner/repo}, "top": {owner/repo: highest number seen}, "at": {owner/repo: last commit}}. A day-old copy is used while a new one is read."""
    try:
        with open(CACHE) as f:
            known = json.load(f)
        if time.time() - os.path.getmtime(CACHE) > 86400:
            os.utime(CACHE)
            subprocess.Popen([sys.executable, os.path.abspath(__file__), "refresh"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return known
    except (OSError, ValueError):
        return read_repos()


class Names:
    """Which repo a name in a sentence means, given the number beside it."""

    # New pull requests outrun a checkout's history by up to this many before it is pulled again.
    AHEAD = 30
    # A repo nobody has touched for this long is not what a bare number means.
    QUIET_DAYS = 60

    def __init__(self, known):
        self.names, self.top, self.at = known["names"], known["top"], known["at"]
        self.slugs = {s.lower(): s for s in self.names.values()}
        # A repo whose history names no pull request takes its changes straight to main.
        self.work = sorted(s for s in set(self.names.values()) if self.top.get(s))

    def could(self, slug, n):
        return int(n) <= self.top.get(slug, 0) + self.AHEAD

    def find(self, word, n):
        """The repo a word names: its full name, else the only repo with that word in its name that has such a number."""
        w = re.sub(r"['’]s$", "", word.strip("*_()[]:,.").lower()).replace(" ", "-")
        exact = self.slugs.get(w) or self.names.get(w)
        some = [s for s in self.work if len(w) > 3 and w in s.split("/")[1].lower().split("-") and self.could(s, n)]
        # "Reader #112" is not the repo called reader when that one has only reached 79 and reader-service 124.
        reached = [s for s in some if int(n) <= self.top.get(s, 0)]
        if exact and self.could(exact, n) and (int(n) <= self.top.get(exact, 0) or not reached):
            return exact
        return (reached or some)[0] if len(reached or some) == 1 else None

    def beside(self, before, n):
        """(repo, where its name starts) for a name directly in front of the number."""
        for shape in (r"([\w.-]+/[\w.-]+)", r"(%s %s)" % (WORD, WORD), r"(%s(?:['’]s)?)" % WORD):
            m = re.search(shape + r"[*]{0,2}\s?(?:[,:(|]\s?)?[*(]{0,3}$", before)
            if m and self.find(m.group(1), n):
                return self.find(m.group(1), n), m.start(1)
        return None, None

    def nearby(self, before, n):
        """The last repo named earlier in the same line, close enough to be what "PR" refers to."""
        # Followed by more words, "Billing page" is a page; "Billing:", "billing (" and "Billing's" are repos.
        for m in reversed(list(re.finditer(r"(?<![\w/.-])((?:%s )?(%s))(?=['’]s|[*:,|)]|\s?\()" % (WORD, WORD), before[-60:]))):
            for w in m.groups():
                slug = self.find(w, n) if len(w) > 3 else None
                if slug in self.work:
                    return slug
        return None

    def only(self, n, here):
        """The one repo a bare number can be in, going by how high each one's numbers go. Low numbers name nothing."""
        if int(n) < 100:
            return None
        if here in self.work and int(n) <= self.top.get(here, 0):
            return here
        some = [s for s in self.work if self.could(s, n) and self.at.get(s, 0) > time.time() - self.QUIET_DAYS * 86400]
        return some[0] if len(some) == 1 else None


def link(text, cwd=None, keep_quotes=False, known=None):
    """The same text with each pull request it can place turned into a Markdown link."""
    names = Names(repos() if known is None else known)
    here = slug_of(cwd) if cwd else None
    held = [m.span() for m in SKIP.finditer(text)]
    if keep_quotes:
        held += [m.span() for m in QUOTED.finditer(text)]
    # What the reply itself says about a number: a link already written, or a repo named beside it anywhere.
    placed = {}
    for m in re.finditer(r"github\.com/([\w.-]+/[\w.-]+)/(?:pull|issues)/(\d+)", text):
        placed.setdefault(m.group(2), set()).add(m.group(1))
    found = []
    for m in REF.finditer(text):
        if any(a <= m.start() < b for a, b in held):
            continue
        n = m.group(1) or m.group(2) or m.group(3)
        line = text.rfind("\n", 0, m.start()) + 1
        before = text[line:m.start()]
        pr = PR_WORD.search(before)
        near = before[:pr.start()] if pr else before
        repo, at = names.beside(near, n)
        if repo:
            placed.setdefault(n, set()).add(repo)
        found.append((m, n, line, before, pr, near, repo, at))
    out, last, prev_end, prev_repo, prev_n = [], 0, None, None, 0
    for m, n, line, before, pr, near, repo, at in found:
        start = m.start()
        if repo:
            start = line + at
        elif m.group(2) or NOT_A_PR.search(before) or (not pr and UNKNOWN_REPO.search(before)):
            continue
        elif len(placed.get(n, ())) == 1:
            repo = next(iter(placed[n]))
        elif pr:
            repo = names.nearby(near, n) or (here if here and names.could(here, n) else None) or names.only(n, here)
        # "#113 and #118" are one repo's; "#689 and #24" are two.
        elif prev_end is not None and prev_end >= line and JOINED.match(text[prev_end:m.start()]) and abs(int(n) - prev_n) < 50 and names.could(prev_repo, n):
            repo = prev_repo
        else:
            repo = names.only(n, here)
        if not repo:
            continue
        if pr and start == m.start():
            start = line + pr.start()
        # A name inside something held back, or a stray bracket or star before the number, is not part of the link.
        if start < last or any(a < m.start() and b > start for a, b in held) or re.search(r"[*(\[:,|]", text[start:m.start()]):
            start = m.start()
        placed.setdefault(n, set()).add(repo)
        out.append(text[last:start])
        out.append("[%s](https://github.com/%s/pull/%s)" % (text[start:m.end()], repo, n))
        last = prev_end = m.end()
        prev_repo, prev_n = repo, int(n)
    return "".join(out) + text[last:]


def main():
    if sys.argv[1:] == ["refresh"]:
        read_repos()
        return
    if sys.argv[1:] == ["repos"]:
        known = repos()
        for name, slug in sorted(known["names"].items()):
            print("%-34s %-44s %d" % (name, slug, known["top"].get(slug, 0)))
        return
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--cwd")
    ap.add_argument("--keep-quotes", action="store_true", help="leave quoted words exactly as they are")
    a = ap.parse_args()
    sys.stdout.write(link(sys.stdin.read(), a.cwd, a.keep_quotes))


if __name__ == "__main__":
    main()
