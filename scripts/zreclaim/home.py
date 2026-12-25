#!/usr/bin/python3
"""zreclaim home and zreclaim clear: what fills the home folder, what happens if each thing goes, and clearing it.

zreclaim.sh runs this file. The JSON it prints is a contract, written down in contract.md beside it.
ZRECLAIM_HOME reads another home folder, for tests: then only that folder's tool variables count.
"""
import concurrent.futures
import ctypes
import fcntl
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

SCHEMA = 1
HERE = Path(__file__).resolve().parent
ZR = str(HERE / "zreclaim.sh")
IN_USE = os.environ.get("ZRECLAIM_IN_USE") or str(HERE / "in_use.py")
TUI = Path.home() / ".claude/scripts/tui"
TEST = bool(os.environ.get("ZRECLAIM_HOME"))
HOME = Path(os.environ.get("ZRECLAIM_HOME") or Path.home()).resolve()
STATE = Path(os.environ.get("ZRECLAIM_STATE") or HOME / ".local/state/zcmd/zreclaim")
KEPT = STATE / "home.json"
FRESH_FOR = 24 * 3600
MOST_ITEMS = 500
BIG = 10**9         # the smallest folder with no rule that gets its own row
GROUPS = [("dead", "Dead"), ("comes_back", "Comes back"), ("download_again", "Download again"),
          ("only_copy", "Only copy"), ("not_known", "Not known")]
PACKAGES = ("node_modules", ".venv", "venv")
PROJECT_KINDS = ("build-output", "project-packages")
# An app started from the Dock has a short PATH, and must find the same tools a terminal does.
if not TEST:
    os.environ["PATH"] = os.pathsep.join([os.environ.get("PATH", "/usr/bin:/bin"), "/opt/homebrew/bin",
                                          "/usr/local/bin", str(HOME / ".local/bin"), str(HOME / ".cargo/bin")])


class Refused(Exception):
    """A refusal. code is the exit status; why is the short name a caller switches on."""
    def __init__(self, message, code=1, why=None):
        super().__init__(message)
        self.code = code
        self.why = why or ("usage" if code == 2 else "failed")


# Small helpers.
def var(name, default=""):
    """A tool's own folder variable. A test home never follows the owner's."""
    return default if TEST else os.environ.get(name) or default


def run(args, timeout=60, env=None):
    """(status, stdout, stderr). A tool that is missing, stuck or broken is a status, never a crash."""
    full = dict(os.environ, **(env or {}))
    if TEST:
        full.update(HOME=str(HOME), IN_USE_HOME=str(HOME))
    try:
        done = subprocess.run(args, capture_output=True, text=True, errors="replace", timeout=timeout,
                              env=full, stdin=subprocess.DEVNULL, cwd="/")
    except subprocess.TimeoutExpired:
        return 124, "", "timed out"
    except OSError as e:
        return 127, "", str(e)
    return done.returncode, done.stdout, done.stderr


def told(args, default):
    """The folder a tool says it keeps things in, or the usual place when it will not say."""
    status, out, _ = run(args, timeout=15)
    line = out.strip().split("\n")[-1] if out.strip() else ""
    return Path(line) if status == 0 and line.startswith("/") else default


def du(paths, unseen=None):
    """{path: bytes on disk}. What macOS will not let us read goes into unseen."""
    paths = [str(p) for p in paths if os.path.lexists(p)]
    sizes = {}
    for at in range(0, len(paths), 200):
        _, out, err = run(["du", "-skx", *paths[at:at + 200]], timeout=900)
        for line in out.splitlines():
            kb, _, path = line.partition("\t")
            if kb.strip().isdigit():
                sizes[path] = int(kb) * 1024
        if unseen is not None:
            unseen.update(re.findall(r"^du: (.+?): (?:Operation not permitted|Permission denied)$", err, re.M))
    return sizes


def folders(root):
    """The real folders directly inside root, by name. A link is never followed."""
    try:
        return sorted((e for e in os.scandir(root) if e.is_dir(follow_symlinks=False)), key=lambda e: e.name)
    except OSError:
        return []


def newest(path, depth=2):
    """The latest change to path or anything a little way inside it."""
    try:
        latest = os.lstat(path).st_mtime
        if depth and os.path.isdir(path) and not os.path.islink(path):
            for entry in os.scandir(path):
                latest = max(latest, newest(entry.path, depth - 1))
    except OSError:
        return 0
    return int(latest)


def show(path):
    text = str(path)
    return "~" + text[len(str(HOME)):] if text.startswith(str(HOME) + "/") else text


def human(n):
    if n is None:
        return "?"
    for unit, size in (("G", 10**9), ("M", 10**6), ("K", 10**3)):    # 1000 to the unit, as Finder counts
        if n >= size:
            return f"{n / size:.1f}{unit}"
    return f"{n}B"


def item(ident, size, path=None, name=None, used=None, **more):
    return dict({"id": ident, "name": name or ident, "path": None if path is None else str(path),
                 "bytes": size, "last_used": used, "changed": None, "in_use": None}, **more)


def kind(ident, name, owner, group, lost, items, size=None, clear=None, open_path=None, claims=None, note=None):
    """One row of the answer. clear is None for a kind that is only ever opened."""
    items = sorted(items, key=lambda i: -(i["bytes"] or 0))
    total = sum(i["bytes"] or 0 for i in items) if size is None else size
    return {"id": ident, "name": name, "owner": owner, "group": group, "bytes": total, "lost": lost,
            "clear": clear, "open": None if open_path is None else str(open_path), "note": note,
            "items": items, "claims": claims if claims is not None else
            [(i["path"], i["bytes"] or 0) for i in items if i["path"]]}


def how(ident, to="gone", pick=False, bulk=None, tool=None, frees="all"):
    """How a kind is cleared. bulk says whether it may go along with the rest of its group."""
    return {"command": f"zreclaim clear {ident}", "tool": tool, "pick": pick,
            "bulk": (not pick) if bulk is None else bulk, "to": to, "frees": frees}


# The kinds.
def pycache_roots():
    given = os.environ.get("ZRECLAIM_PYCACHE")
    if given is None:
        given = str(HOME / ".cache/Python")
        if not TEST:
            tmp = os.environ.get("TMPDIR", "/tmp/")
            given += os.pathsep + os.environ.get("PYTHONPYCACHEPREFIX", "") + os.pathsep + os.path.join(tmp, "python-cache")
    roots = [Path(p).resolve() for p in given.split(os.pathsep) if p and os.path.isdir(p)]
    return [r for r in dict.fromkeys(roots) if r not in (Path("/"), HOME)]


def compiled_only(folder):
    """The bytes under folder when everything in it is compiled Python, else None."""
    total, stack = 0, [folder]
    try:
        while stack:
            for entry in os.scandir(stack.pop()):
                if entry.is_dir(follow_symlinks=False):
                    stack.append(entry.path)
                elif entry.is_file(follow_symlinks=False) and re.search(r"\.pyc(\.\d+)?$", entry.name):
                    total += entry.stat(follow_symlinks=False).st_blocks * 512
                else:
                    return None
    except OSError:
        return None
    return total


def source_gone(source):
    """True only when the folder certainly does not exist. A drive that is away, or a refusal, is not gone."""
    parts = source.split("/")
    if len(parts) > 2 and parts[1] == "Volumes" and not os.path.isdir("/".join(parts[:3])):
        return False
    try:
        os.stat(source)
        return False
    except (FileNotFoundError, NotADirectoryError):
        return True
    except OSError:
        return False


def python_cache(ctx):
    roots = pycache_roots()
    if not roots:
        return None
    items = []
    for root in roots:
        stack = [str(root)]
        while stack:
            for entry in folders(stack.pop()):
                source = "/" + os.path.relpath(entry.path, root)
                if os.path.isdir(source):
                    stack.append(entry.path)
                elif source_gone(source):
                    size = compiled_only(entry.path)
                    if size:
                        items.append(item(show(entry.path), size, entry.path, name=source, source=source))
    return kind("python-cache", "Compiled Python, source gone", "Python", "dead", "Nothing lost",
                items, clear=how("python-cache"), open_path=roots[0])


# id, name, tool, ask, usual place, clear words, group, lost, frees
CACHES = [
    ("npm", "npm cache", "npm", ["npm", "config", "get", "cache"], ".npm/_cacache",
     ["npm", "cache", "clean", "--force"], "comes_back", "Slower next install", "all"),
    ("uv", "uv cache", "uv", ["uv", "cache", "dir"], ".cache/uv",
     ["uv", "cache", "prune"], "comes_back", "Slower next install", "part"),
    ("pip", "pip cache", "pip3", ["pip3", "cache", "dir"], "Library/Caches/pip",
     ["pip3", "cache", "purge"], "comes_back", "Slower next install", "all"),
    ("pnpm", "pnpm store", "pnpm", ["pnpm", "store", "path"], "Library/pnpm/store",
     ["pnpm", "store", "prune"], "comes_back", "Slower next install", "part"),
    ("homebrew", "Homebrew downloads", "brew", ["brew", "--cache"], "Library/Caches/Homebrew",
     ["brew", "cleanup", "--prune=all"], "comes_back", "Old installed versions go too", "all"),
    ("go-build", "Go build cache", "go", ["go", "env", "GOCACHE"], "Library/Caches/go-build",
     ["go", "clean", "-cache"], "comes_back", "Slower next build", "all"),
    ("go-modules", "Go modules", "go", ["go", "env", "GOMODCACHE"], "go/pkg/mod",
     ["go", "clean", "-modcache"], "download_again", "Download again", "all"),
    ("gradle", "Gradle cache", None, None, ".gradle/caches", None, "comes_back", "Slower next build", "all"),
    ("node-gyp", "node-gyp headers", None, None, "Library/Caches/node-gyp", None, "comes_back", "Slower next build", "all"),
]


def cache_kind(row):
    ident, name, tool, ask, usual, words, group, lost, frees = row

    def measure(ctx):
        if tool and not shutil.which(tool):
            return None
        folder = told(ask, HOME / usual) if ask else HOME / usual
        if ident == "npm" and folder.name != "_cacache":
            folder = folder / "_cacache"
        if ident == "pnpm" and re.fullmatch(r"v\d+", folder.name):
            folder = folder.parent
        if not folder.is_dir() or folder.resolve() in (Path("/"), HOME):
            return None
        size = du([folder], ctx["unseen"]).get(str(folder), 0)
        return kind(ident, name, tool or name.split()[0], group, lost, [item("cache", size, folder, name=show(folder))],
                    clear=how(ident, tool=" ".join(words) if words else None, frees=frees,
                              bulk=group == "comes_back"), open_path=folder)
    return ident, measure


def sized_items(paths, ctx, ident=lambda p: os.path.basename(p), depth=2):
    sizes = du(paths, ctx["unseen"])
    return [item(ident(p), sizes.get(str(p), 0), p, used=newest(p, depth)) for p in paths if str(p) in sizes]


def browser_profiles(ctx):
    found = [e.path for e in folders(HOME / "Library/Caches/ms-playwright-mcp")]
    if not found or not shutil.which("trash"):
        return None
    return kind("browser-profiles", "Browser test profiles", "Playwright", "comes_back", "Saved sign-ins",
                sized_items(found, ctx), clear=how("browser-profiles", "trash", pick=True),
                open_path=HOME / "Library/Caches/ms-playwright-mcp")


def old_browsers(ctx):
    """Every downloaded test browser but the newest of each sort."""
    sorts, ids = {}, {}
    places = [("playwright", HOME / "Library/Caches/ms-playwright")]
    places += [(f"puppeteer-{e.name}", Path(e.path)) for e in folders(HOME / ".cache/puppeteer")]
    for tool, root in places:
        for entry in folders(root):
            found = re.fullmatch(r"(.+?)-(\d+(?:\.\d+)*)", entry.name)
            if found:
                version = tuple(int(n) for n in found[2].split("."))
                sorts.setdefault((tool, found[1]), []).append((version, entry.path))
                ids[entry.path] = f"{tool}/{entry.name}"
    old = [path for versions in sorts.values() for _, path in sorted(versions)[:-1]]
    if not sorts:
        return None
    return kind("old-browsers", "Old test browsers", "Playwright, Puppeteer", "download_again", "Download again",
                [one for one in sized_items(old, ctx, ident=ids.get) if one["bytes"] >= 10**6], clear=how("old-browsers", "trash", pick=True),
                open_path=HOME / "Library/Caches/ms-playwright")


def project_folders(ctx):
    """zreclaim's own scan of the project folders, so the two can never disagree about what may go."""
    given = os.environ.get("ZRECLAIM_PROJECTS")
    roots = [p for p in (given or str(HOME / "Code")).split(os.pathsep) if p and os.path.isdir(p)]
    if not roots:
        return []
    status, out, err = run(["bash", ZR, "scan", "--fresh", "--json", *roots], timeout=1800, env={"TUI_QUIET": "1"})
    if status != 0:
        raise Refused(f"project scan: {(err.strip() or out.strip() or status)}")
    seen = json.loads(out)
    made = []
    for ident, name, group, lost, packages in (
            ("build-output", "Build folders", "comes_back", "Slower next build", False),
            ("project-packages", "Installed packages", "download_again", "Install again", True)):
        items = [item(show(r["path"]), r["size_kb"] * 1024, r["path"], used=newest(r["path"], 0))
                 for r in seen["reclaimable"] + seen["in_use"] if (r["category"] in PACKAGES) == packages]
        made.append(kind(ident, name, "your projects", group, lost, items, clear=how(ident, pick=packages),
                         open_path=roots[0]))
    return made


def ollama_models(ctx):
    if not shutil.which("ollama"):
        return None
    root = Path(var("OLLAMA_MODELS", str(HOME / ".ollama/models")))
    if not root.is_dir():
        return None
    size = du([root], ctx["unseen"]).get(str(root), 0)
    status, out, _ = run(["ollama", "list"], timeout=20)
    items, units = [], {"B": 1, "KB": 1e3, "MB": 1e6, "GB": 1e9, "TB": 1e12}
    for line in out.splitlines()[1:] if status == 0 else []:
        cells = re.split(r"\s{2,}", line.strip())
        found = len(cells) >= 4 and re.fullmatch(r"([\d.]+) ?([KMGT]?B)", cells[2])
        if found:
            items.append(item(cells[0], int(float(found[1]) * units[found[2]])))
            items[-1]["changed"] = cells[3]
    return kind("ollama", "Ollama models", "Ollama", "download_again", "Download again", items, size=size,
                clear=how("ollama", pick=True, tool="ollama rm"), open_path=root, claims=[(str(root), size)],
                note=None if status == 0 else "Ollama not running")


def hf_models(ctx):
    """Hugging Face keeps some files in a store that repos share; one goes only when every repo linking it goes."""
    hub = Path(var("HF_HUB_CACHE", str(Path(var("HF_HOME", str(HOME / ".cache/huggingface"))) / "hub")))
    repos = [e for e in folders(hub) if e.name.startswith(("models--", "datasets--", "spaces--"))]
    if not repos:
        return None
    store, links = str((hub / "blobs").resolve()) + os.sep, {}
    for repo in repos:
        for top, dirs, files in os.walk(repo.path):
            for name in dirs + files:
                path = os.path.join(top, name)
                if os.path.islink(path) and os.path.realpath(path).startswith(store):
                    links.setdefault(os.path.realpath(path), set()).add(repo.path)
    sizes = du([r.path for r in repos], ctx["unseen"])
    items = []
    for repo in repos:
        shared = [blob for blob, users in links.items() if repo.path in users and os.path.isfile(blob)]
        own = sum(os.stat(b).st_blocks * 512 for b in shared if len(links[b]) == 1)
        parts = repo.name.split("--")
        ident = ("dataset:" if parts[0] == "datasets" else "") + "/".join(parts[1:])
        items.append(item(ident, sizes.get(repo.path, 0) + own, repo.path, used=None,
                          shared={b: sorted(links[b]) for b in shared}))
        items[-1]["changed"] = time.strftime("%Y-%m-%d", time.localtime(newest(repo.path)))
    total = du([hub], ctx["unseen"]).get(str(hub), 0)
    return kind("huggingface", "Hugging Face models", "Hugging Face", "download_again", "Download again", items,
                size=total, clear=how("huggingface", "trash", pick=True), open_path=hub, claims=[(str(hub), total)])


def android_emulators(ctx):
    if not shutil.which("trash"):
        return None
    root = Path(var("ANDROID_AVD_HOME", str(HOME / ".android/avd")))
    found = [e.path for e in folders(root) if e.name.endswith(".avd")]
    if not found:
        return None
    return kind("android-emulators", "Android emulators", "Android", "download_again", "Apps and data on them",
                sized_items(found, ctx, ident=lambda p: os.path.basename(p)[:-4], depth=1),
                clear=how("android-emulators", "trash", pick=True), open_path=root)


def android_images(ctx):
    if not shutil.which("sdkmanager"):
        return None
    places = [var("ANDROID_HOME"), var("ANDROID_SDK_ROOT"), str(HOME / "Library/Android/sdk")]
    if not TEST:
        places.append("/opt/homebrew/share/android-commandlinetools")
    sdk = next((Path(p) for p in places if p and os.path.isdir(os.path.join(p, "system-images"))), None)
    if not sdk:
        return None
    found = {abi.path: ";".join(["system-images", api.name, tag.name, abi.name])
             for api in folders(sdk / "system-images") for tag in folders(api.path) for abi in folders(tag.path)}
    if not found:
        return None
    return kind("android-images", "Android system images", "Android", "download_again", "Emulators using it stop",
                sized_items(list(found), ctx, ident=found.get, depth=0),
                clear=how("android-images", pick=True, tool="sdkmanager --uninstall"), open_path=sdk)


def plain(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def installers(ctx):
    """Downloaded .dmg and .pkg files named for an app that is installed."""
    if not shutil.which("trash"):
        return None
    places = [HOME / "Applications"] if TEST else [HOME / "Applications", Path("/Applications")]
    apps = {plain(e.name[:-4]): e.name[:-4] for place in places for e in folders(place) if e.name.endswith(".app")}
    extra = r"(?:\d+|v|x64|x86|arm64|aarch64|intel|apple|silicon|universal|macos|mac|osx|darwin|installer|updater)*"
    found = {}
    try:
        files = [e for e in os.scandir(HOME / "Downloads") if e.is_file(follow_symlinks=False)]
    except OSError:
        ctx["unseen"].add(str(HOME / "Downloads"))
        return None
    for entry in files:
        stem, dot, end = entry.name.rpartition(".")
        if dot and end.lower() in ("dmg", "pkg"):
            app = next((apps[a] for a in sorted(apps, key=len, reverse=True)
                        if len(a) >= 4 and re.fullmatch(re.escape(a) + extra, plain(stem))), None)
            if app:
                found[entry.path] = app
    sizes = du(list(found), ctx["unseen"])
    items = [item(os.path.basename(p), sizes.get(p, 0), p, used=newest(p, 0), app=found[p]) for p in found]
    return kind("installers", "Installers already installed", "Downloads", "download_again", "Download again",
                items, clear=how("installers", "trash", pick=True), open_path=HOME / "Downloads")


def trash_kind(ctx):
    if not shutil.which("ztrash"):
        return None
    env = {"ZTRASH_DIR": str(HOME / ".Trash")} if TEST else {}
    status, out, err = run(["ztrash", "--dry-run", *(["--fresh"] if ctx.get("fresh") else [])], timeout=300, env=env)
    found = re.search(r"^(?:Trash|total)\s+(\d+) items, ([\d.]+)([BKMGT])", out, re.M)
    size, note = None, None
    if found:
        size = int(float(found[2]) * 1024 ** "BKMGT".index(found[3]))
        note = f"{found[1]} items"
    elif status == 0 and "empty" in out + err:
        size, note = 0, "Empty"
    else:
        ctx["unseen"].add(str(HOME / ".Trash"))
    made = kind("trash", "Trash", "macOS", "dead", "What you threw away, for good", [], size=size,
                clear=how("trash", bulk=False, tool="ztrash -y"), open_path=HOME / ".Trash",
                claims=[(str(HOME / ".Trash"), size or 0)], note=note)
    made["bytes"] = size
    return made


def transcripts(ctx):
    root = HOME / ".claude/projects"
    found = [e.path for e in folders(root)]
    if not found:
        return None
    return kind("claude-transcripts", "Claude transcripts", "Claude", "only_copy", "Gone for good",
                sized_items(found, ctx, depth=1), open_path=root)


def steam(ctx):
    root = HOME / "Library/Application Support/Steam/steamapps/common"
    found = [e.path for e in folders(root)]
    if not found:
        return None
    return kind("steam", "Steam games", "Steam", "download_again", "Download again",
                sized_items(found, ctx, depth=1), open_path=root)


EXPAND = ("Library", "Library/Caches", "Library/Application Support", ".cache", ".claude", "Code")


def places_without_a_rule(claimed):
    """The folders of the home folder, opened one step further where a single size would say nothing."""
    stack, found = [HOME], []
    while stack:
        for entry in folders(stack.pop()):
            path = entry.path
            if os.path.relpath(path, HOME) in EXPAND:
                stack.append(Path(path))
            elif not any(path == c or path.startswith(c + os.sep) for c in claimed):
                found.append(path)
    return found


def no_rule(ctx, claims):
    """The largest folders nothing above accounts for, less whatever inside them is already counted."""
    claimed = {}
    for path, size in sorted(claims, key=lambda c: len(c[0])):
        if not any(path.startswith(c + os.sep) for c in claimed):
            claimed[path] = max(size, claimed.get(path, 0))
    places = places_without_a_rule(claimed)
    sizes = {}
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for got in pool.map(lambda p: du([p], ctx["unseen"]), places):
            sizes.update(got)
    rest = {p: max(n - sum(s for c, s in claimed.items() if c.startswith(p + os.sep)), 0) for p, n in sizes.items()}
    items = [item(show(p), n, p) for p, n in rest.items() if n >= int(os.environ.get("ZRECLAIM_BIG") or BIG)]
    return kind("other", "Largest folders with no rule", "Not known", "not_known", "Depends on the folder", items,
                size=sum(rest.values()), open_path=HOME, claims=[])


def rules():
    """Every kind, cheapest first, so the first figures come at once. A rule may give one kind, several or none."""
    return [("python-cache", python_cache), ("trash", trash_kind), ("installers", installers),
            ("huggingface", hf_models), ("ollama", ollama_models), ("android-emulators", android_emulators),
            ("android-images", android_images), *[cache_kind(r) for r in CACHES],
            ("browser-profiles", browser_profiles), ("old-browsers", old_browsers), ("steam", steam),
            ("claude-transcripts", transcripts), ("projects", project_folders)]


ALIASES = dict.fromkeys(PROJECT_KINDS, "projects")
NO_CLEAR = ("claude-transcripts", "steam", "other")


def measure(rule, ctx):
    made = rule(ctx)
    made = [made] if isinstance(made, dict) else made or []
    for one in made:
        one["measured_at"] = int(time.time())
    return made


# What is in use.
def in_use(paths):
    """{path: why} for the paths something is using now, or None when that cannot be told."""
    paths = [str(p) for p in paths]
    if not paths:
        return {}
    try:
        done = subprocess.run(["/usr/bin/python3", IN_USE, "--tree", str(os.getpid())], input="\n".join(paths),
                              capture_output=True, text=True, timeout=120,
                              env=dict(os.environ, IN_USE_HOME=str(HOME)) if TEST else None)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if done.returncode != 0:
        return None
    return dict(line.split("\t", 1) for line in done.stdout.splitlines() if "\t" in line)


def loaded_models():
    status, out, _ = run(["ollama", "ps"], timeout=20)
    return None if status != 0 else {line.split()[0] for line in out.splitlines()[1:] if line.split()}


def watched(one):
    """The paths of an item that must be free before it may go."""
    return [p for p in [one["path"], *one.get("shared", {})] if p]


def mark_in_use(made):
    """Say on every clearable item whether something uses it right now. Never kept, always asked again."""
    clearable = [k for k in made if k["clear"]]
    whole = [str(HOME / ".Trash")] if any(k["id"] == "trash" for k in clearable) else []
    why = in_use([p for k in clearable for i in k["items"] for p in watched(i)] + whole)
    loaded = loaded_models() if any(k["id"] == "ollama" and k["items"] for k in clearable) else set()
    for k in made:
        k.pop("in_use", None)
        for one in k["items"]:
            if not k["clear"]:
                one["in_use"] = None
            elif k["id"] == "ollama":
                one["in_use"] = "cannot tell" if loaded is None else "loaded in Ollama" if one["id"] in loaded else None
            elif why is None:
                one["in_use"] = "cannot tell"
            else:
                one["in_use"] = next((why[p] for p in watched(one) if p in why), None)
        if k["id"] == "trash":
            k["in_use"] = "cannot tell" if why is None else why.get(whole[0]) if whole else None
        else:
            k["in_use"] = next((i["in_use"] for i in k["items"] if i["in_use"]), None)
        if not k["clear"]:
            k["bytes_clearable"] = 0
        elif k["id"] == "trash":
            k["bytes_clearable"] = 0 if k["in_use"] else k["bytes"] or 0
        else:
            k["bytes_clearable"] = max((k["bytes"] or 0) - sum(i["bytes"] or 0 for i in k["items"] if i["in_use"]), 0)
    return made


# The scan, and the one kept result.
def public(k):
    """A kind as it is printed: what clear needs for itself left out, long lists cut."""
    out = {key: value for key, value in k.items() if key not in ("claims", "items")}
    items = [{key: value for key, value in i.items() if key in
              ("id", "name", "path", "bytes", "last_used", "changed", "in_use")} for i in k["items"][:MOST_ITEMS]]
    for one in items:
        one["command"] = f"zreclaim clear {k['id']} {quote(one['id'])}" if k["clear"] and k["id"] != "trash" else None
    out.update(items=items, items_total=k.get("items_total", len(k["items"])))
    return out


def quote(text):
    return text if re.fullmatch(r"[\w@%+=:,./-]+", text) else "'" + text.replace("'", "'\\''") + "'"


def places_unseen(paths):
    """What macOS would not show, gathered into the few places a person would recognise."""
    found = {}
    for path in paths:
        parts = os.path.relpath(path, HOME).split(os.sep)
        deep = 3 if parts[:2] == ["Library", "Application Support"] else 2
        place = str(HOME.joinpath(*parts[:deep]))
        found[place] = found.get(place, 0) + 1
    return [{"path": path, "folders": count} for path, count in sorted(found.items(), key=lambda f: (-f[1], f[0]))]


def groups_named():
    return [{"id": g, "name": n} for g, n in GROUPS]


def empty_bytes():
    """Room that is empty this moment. A clear reports its change."""
    disk = os.statvfs(HOME)
    return disk.f_bavail * disk.f_frsize


def finder_free():
    """Room as Finder and the Storage settings count it, with what macOS would clear on demand. None when
    macOS will not say."""
    try:
        cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        pointer = ctypes.c_void_p
        cf.CFURLCreateFromFileSystemRepresentation.restype = pointer
        cf.CFURLCreateFromFileSystemRepresentation.argtypes = [pointer, ctypes.c_char_p, ctypes.c_long, ctypes.c_bool]
        cf.CFURLCopyResourcePropertyForKey.restype = ctypes.c_bool
        cf.CFURLCopyResourcePropertyForKey.argtypes = [pointer, pointer, ctypes.POINTER(pointer), pointer]
        cf.CFNumberGetValue.argtypes = [pointer, ctypes.c_long, ctypes.POINTER(ctypes.c_longlong)]
        cf.CFRelease.argtypes = [pointer]
        key = pointer.in_dll(cf, "kCFURLVolumeAvailableCapacityForImportantUsageKey")
        raw = os.fsencode(str(HOME))
        url = cf.CFURLCreateFromFileSystemRepresentation(None, raw, len(raw), True)
        value, number = pointer(), ctypes.c_longlong()
        if cf.CFURLCopyResourcePropertyForKey(url, key, ctypes.byref(value), None) and value:
            cf.CFNumberGetValue(value, 4, ctypes.byref(number))    # 4: a 64-bit whole number
            cf.CFRelease(value)
        cf.CFRelease(url)
        return number.value or None
    except (OSError, ValueError, AttributeError):
        return None


def free_and_size():
    disk = os.statvfs(HOME)
    return max(empty_bytes(), finder_free() or 0), disk.f_blocks * disk.f_frsize


def asked_by():
    """The program that asked for a scan, so a screen can say whose access the figures come from."""
    return os.environ.get("ZRECLAIM_BY") or "terminal"


def result(made, unseen, errors, scanned_at):
    order = [g for g, _ in GROUPS]
    made = sorted(made, key=lambda k: (order.index(k["group"]), -(k["bytes"] or 0)))
    free, size = free_and_size()
    return {"schema": SCHEMA, "type": "result", "scanned_at": scanned_at, "home": str(HOME), "by": asked_by(),
            "free_bytes": free, "disk_bytes": size,
            "groups": [{"id": g, "name": n, "bytes": sum(k["bytes"] or 0 for k in made if k["group"] == g)}
                       for g, n in GROUPS],
            "kinds": [public(k) for k in made], "unseen": places_unseen(unseen), "errors": errors}


def read_kept():
    try:
        kept = json.loads(KEPT.read_text())
        if kept.get("schema") != SCHEMA or kept.get("home") != str(HOME):
            return None
        kept.setdefault("by", "terminal")    # a result kept before this field was added
        return kept
    except (OSError, ValueError, AttributeError):
        return None


def write_kept(data):
    STATE.mkdir(parents=True, exist_ok=True)
    handle, part = tempfile.mkstemp(dir=str(STATE))
    with os.fdopen(handle, "w") as f:
        json.dump(data, f)
    os.replace(part, KEPT)


def scan(emit, fresh):
    """Run every rule, telling emit about each kind as it is measured."""
    began, ctx = time.time(), {"unseen": set(), "fresh": fresh}
    made, errors, claims = [], [], []
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        # Asking what is in use takes most of a second, so each rule asks in its own worker.
        waiting = {pool.submit(lambda r: mark_in_use(measure(r, ctx)), rule): name for name, rule in rules()}
        for done in concurrent.futures.as_completed(waiting):
            try:
                for one in done.result():
                    made.append(one)
                    claims += one["claims"]
                    emit(one)
            except Exception as e:  # noqa: BLE001 - one rule failing must not lose the others
                errors.append({"kind": waiting[done], "message": str(e)})
    try:
        rest = mark_in_use(measure(lambda c: no_rule(c, claims), ctx))[0]
        made.append(rest)
        emit(rest)
    except Exception as e:  # noqa: BLE001
        errors.append({"kind": "other", "message": str(e)})
    data = result(made, ctx["unseen"], errors, int(began))
    marker = STATE / "cleared"
    if not (marker.exists() and marker.stat().st_mtime >= began):
        write_kept(data)    # a scan a clear ran across is shown but not kept
    return data


# Printing.
def colours():
    on = sys.stdout.isatty() and sys.stderr.isatty() and not os.environ.get("NO_COLOR") \
        and os.environ.get("TERM") != "dumb"
    return ("\033[1;37m", "\033[36m", "\033[2m", "\033[33m", "\033[0m") if on else ("",) * 5


def print_home(data):
    title, cmd, dim, warn, off = colours()
    age = time.time() - data["scanned_at"]
    ago = "just now" if age < 60 else f"{age / 60:.0f} min ago" if age < 3600 else f"{age / 3600:.0f} h ago"
    print(f"{title}zreclaim home{off}  {human(data['free_bytes'])} free of {human(data['disk_bytes'])}"
          f"  {dim}scanned {ago}{off}")
    for group in data["groups"]:
        kinds = [k for k in data["kinds"] if k["group"] == group["id"]]
        if not kinds:
            continue
        print(f"\n{title}{group['name']}{off}  {human(group['bytes'])}")
        for k in kinds:
            act = (k["clear"]["command"] + (" ITEM" if k["clear"]["pick"] else "")) if k["clear"] else \
                f"open {show(k['open'])}"
            busy = sum(1 for i in k["items"] if i["in_use"])
            used = f"  {warn}{f'{busy} in use' if len(k['items']) > 1 else 'in use'}{off}" if k.get("in_use") else ""
            print(f"  {human(k['bytes']):>8}  {k['name']:<28} {dim}{k['lost']}{off}{used}\n"
                  f"            {cmd}{act}{off}")
            if k["group"] == "not_known":
                for one in k["items"][:8]:
                    print(f"  {human(one['bytes']):>8}    {dim}{one['id']}{off}")
    if data["unseen"]:
        print(f"\n{warn}Not looked at{off}  {', '.join(show(p['path']) for p in data['unseen'][:6])}"
              + (f", {len(data['unseen']) - 6} more" if len(data["unseen"]) > 6 else ""))
    for error in data["errors"]:
        print(f"{warn}{error['kind']}: {error['message']}{off}", file=sys.stderr)


def cmd_home(args):
    as_json, fresh, kept_only = False, False, False
    for a in args:
        if a == "--json":
            as_json = True
        elif a == "--fresh":
            fresh = True
        elif a == "--kept":
            kept_only = True
        elif a != "--plain":
            raise Refused(f"home: unknown option {a} (try: zreclaim home --help)", 2)
    data = None if fresh else read_kept()
    if kept_only and not data:
        raise Refused("home: no kept result", why="no-kept")
    if data and (kept_only or time.time() - data["scanned_at"] < FRESH_FOR):
        mark_in_use(data["kinds"])    # the sizes are as kept; what is in use is asked again
        data["free_bytes"] = free_and_size()[0]
    else:
        lock = threading.Lock()
        if as_json:    # the disk and the group names, before anything has been measured
            free, size = free_and_size()
            print(json.dumps({"schema": SCHEMA, "type": "start", "home": str(HOME), "by": asked_by(),
                              "scanned_at": int(time.time()), "free_bytes": free, "disk_bytes": size,
                              "groups": groups_named()}), flush=True)

        def emit(k):
            with lock:
                if as_json:
                    print(json.dumps({"schema": SCHEMA, "type": "kind", "kind": public(k)}), flush=True)
                else:
                    print(f"✓ {k['name']}  {human(k['bytes'])}", file=sys.stderr, flush=True)
        data = scan(emit, fresh)
    print(json.dumps(data), flush=True) if as_json else print_home(data)
    return 0


# Clear.
def inside(path, roots):
    """A path we may remove ourselves: a real file or folder strictly inside one of the roots."""
    real = os.path.realpath(path)
    return not os.path.islink(path) and any(real.startswith(os.path.realpath(r) + os.sep) for r in roots)


def remove(k, one, chosen):
    """Clear one item. Returns why it failed, or None."""
    ident = k["id"]
    words = {"ollama": ["ollama", "rm", one["id"]],
             "android-images": ["sdkmanager", "--uninstall", one["id"]]}
    words.update({row[0]: row[5] for row in CACHES if row[5]})
    if ident == "trash":
        env = {"ZTRASH_DIR": str(HOME / ".Trash")} if TEST else {}
        status, out, err = run(["ztrash", "-y"], timeout=3600, env=env)
    elif ident in words:
        status, out, err = run(words[ident], timeout=1800)
    else:
        roots = pycache_roots() if ident == "python-cache" else [HOME]
        paths = [one["path"]]
        if ident == "android-emulators":
            # NAME.ini beside NAME.avd registers the emulator; the two go together, so both can be put back.
            paths.append(re.sub(r"\.avd$", ".ini", one["path"]))
        # A shared file goes with the model only when every repo linking it is going too.
        for blob, users in one.get("shared", {}).items():
            if set(users) <= chosen:
                paths += [p for p in (blob, blob + ".refs", blob + ".lock") if os.path.exists(p)]
        paths = [p for p in paths if os.path.lexists(p)]
        if not all(inside(p, roots) for p in paths):
            return "outside its own folder"
        if ident == "python-cache":
            if not source_gone(one["source"]) or compiled_only(one["path"]) is None:
                return "no longer dead"
        if k["clear"]["to"] == "trash":
            status, out, err = run(["trash", *paths], timeout=600)
        else:
            try:
                shutil.rmtree(one["path"])
                return None
            except OSError as e:
                return e.strerror or str(e)
    if status == 0:
        return None
    return ((err.strip() or out.strip()).split("\n")[-1] or f"exit {status}")[:200]


def remove_folders(targets):
    """zreclaim's own delete for project folders, so its guards are the only ones. {path: why} for what stayed."""
    status, _, err = run(["bash", ZR, "--__delete", *[t["path"] for t in targets]], timeout=3600)
    lines = err.splitlines()
    return {t["path"]: next((line for line in lines if line.endswith(t["path"])), f"not deleted (exit {status})")
            for t in targets if os.path.lexists(t["path"])}


def confirm(question):
    status = subprocess.run(["bash", "-c", '. "$1/tty.sh"; . "$1/require.sh"; . "$1/pick.sh"; tui_confirm "$2"',
                             "_", str(TUI), question], stdout=sys.stderr).returncode
    return status == 0


def free_now():
    return free_and_size()[0]


def note_waiting(what, as_json):
    """A line for the person at a terminal, before a step that says nothing for seconds."""
    if not as_json:
        print(what, file=sys.stderr, flush=True)


def clear(ident, wanted, everything, dry, yes, as_json):
    ctx = {"unseen": set(), "fresh": True}
    note_waiting(f"measuring {ident} and checking what is in use", as_json)
    made = measure(dict(rules())[ALIASES.get(ident, ident)], ctx)
    k = next((one for one in made if one["id"] == ident), None)
    if k is None:
        raise Refused(f"clear: nothing for {ident} on this Mac (its tool or folder is not here)", why="not-here")
    whole = ident == "trash"
    if whole and wanted:
        raise Refused("clear trash takes no item: it empties the Trash (pick with: ztrash)", 2)
    if k["clear"]["pick"] and not wanted and not everything:
        raise Refused(f"clear {ident}: name an item, or add --all (see: zreclaim home --json)", 2, "needs-item")
    by_id = {one["id"]: one for one in k["items"]}
    unknown = [w for w in wanted if w not in by_id]
    if unknown:
        raise Refused(f"clear {ident}: no item {unknown[0]}", 2, "unknown-item")
    mark_in_use([k])
    if whole:
        targets = [] if k["bytes"] == 0 else [item("trash", k["bytes"], str(HOME / ".Trash"), in_use=None)]
        for one in targets:
            one["in_use"] = k["in_use"]
    else:
        targets = [by_id[w] for w in dict.fromkeys(wanted)] if wanted else k["items"]
    refused = [{"id": t["id"], "why": t["in_use"]} for t in targets if t["in_use"]]
    targets = [t for t in targets if not t["in_use"]]
    report = {"schema": SCHEMA, "type": "cleared", "ok": True, "kind": ident, "dry_run": dry,
              "command": k["clear"]["tool"], "to": k["clear"]["to"],
              "planned": [{"id": t["id"], "bytes": t["bytes"]} for t in targets], "refused": refused,
              "done": [], "failed": [], "freed_bytes": 0, "trashed_bytes": 0}
    now = free_now()
    report.update(free_before=now, free_bytes=now)
    note = sys.stderr if as_json else sys.stdout
    for one in refused:
        print(f"in use, kept: {one['id']}  ({one['why']})", file=sys.stderr)
    if not targets:
        report["ok"] = not refused
        finish(report, as_json, "nothing to clear")
        return 1 if refused else 0
    size = sum(t["bytes"] or 0 for t in targets)
    verb = "move to the Trash" if k["clear"]["to"] == "trash" else "clear"
    print(f"about to {verb} {len(targets)} from {k['name']}, {human(size)}"
          + (f"  [{k['clear']['tool']}]" if k["clear"]["tool"] else ""), file=note)
    for t in targets[:40]:
        print(f"  {human(t['bytes']):>8}  {t['id']}", file=note)
    if len(targets) > 40:
        print(f"  {len(targets) - 40} more", file=note)
    print(f"if cleared: {k['lost']}", file=note, flush=True)
    if dry:
        finish(report, as_json, "--dry-run: nothing cleared")
        return 0
    if not yes and not confirm(f"{verb.capitalize()} {len(targets)} from {k['name']}?"):
        raise Refused("aborted, nothing cleared (with no terminal, add -y)", why="aborted")
    if not whole:   # the answer may have taken minutes
        note_waiting("checking what is in use", as_json)
        mark_in_use([k])
    report["refused"] += [{"id": t["id"], "why": t["in_use"]} for t in targets if t["in_use"]]
    targets = [t for t in targets if not t["in_use"]]
    before, empty_before, chosen = free_now(), empty_bytes(), {t["path"] for t in targets if t["path"]}
    kept = remove_folders(targets) if ident in PROJECT_KINDS and targets else {}
    for t in targets:
        why = kept.get(t["path"]) if ident in PROJECT_KINDS else remove(k, t, chosen)
        if why:
            report["failed"].append({"id": t["id"], "why": why})
        else:
            report["done"].append(t["id"])
            if k["clear"]["to"] == "trash":
                report["trashed_bytes"] += t["bytes"] or 0
    STATE.mkdir(parents=True, exist_ok=True)
    (STATE / "cleared").touch()
    if ident in PROJECT_KINDS:
        run(["/usr/bin/python3", str(TUI / "scan.py"), "drop", "zreclaim"])
    after = free_now()
    # What was really freed is the change in empty room: what macOS could clear on demand moves on its own.
    report.update(free_before=before, free_bytes=after, freed_bytes=empty_bytes() - empty_before,
                  ok=not report["failed"] and not report["refused"])
    moved = f", {human(report['trashed_bytes'])} in the Trash" if report["trashed_bytes"] else ""
    change = report["freed_bytes"]
    finish(report, as_json, f"cleared {len(report['done'])}; free space {'+' if change >= 0 else '-'}"
           f"{human(abs(change))}, now {human(after)}{moved}")
    try:
        update_kept(ident, k["clear"]["to"], set(report["done"]))
    except Exception as e:  # noqa: BLE001 - the report of what was cleared must still be printed
        print(f"kept result dropped, the next home scans again: {e}", file=sys.stderr)
        KEPT.unlink(missing_ok=True)
    return 0 if report["ok"] else 1


def finish(report, as_json, line):
    for one in report["failed"]:
        print(f"failed: {one['id']}  ({one['why']})", file=sys.stderr)
    print(json.dumps(report) if as_json else line, flush=True)


def update_kept(ident, to, done):
    """Make the kept result agree with what was just cleared, so no screen shows it again."""
    data = read_kept()
    if not data:
        return
    again = ["trash"] if to == "trash" else []
    if ident in PROJECT_KINDS:     # a new project scan takes too long; take the cleared rows out instead
        for k in data["kinds"]:
            if k["id"] == ident:
                k["bytes"] -= sum(i["bytes"] or 0 for i in k["items"] if i["id"] in done)
                k["items"] = [i for i in k["items"] if i["id"] not in done]
                k["items_total"] -= len(done)
    else:
        again.append(ident)
    for name in again:
        new = mark_in_use(measure(dict(rules())[name], {"unseen": set(), "fresh": True}))
        data["kinds"] = [k for k in data["kinds"] if k["id"] != name] + [public(k) for k in new]
    order = [g for g, _ in GROUPS]
    data["kinds"].sort(key=lambda k: (order.index(k["group"]), -(k["bytes"] or 0)))
    for g in data["groups"]:
        g["bytes"] = sum(k["bytes"] or 0 for k in data["kinds"] if k["group"] == g["id"])
    write_kept(data)


def cmd_clear(args):
    as_json, dry, yes, everything, words = False, False, False, False, []
    items_only = False
    for a in args:
        if items_only:
            words.append(a)
        elif a == "--":    # an item's name may start with a dash
            items_only = True
        elif a == "--json":
            as_json = True
        elif a in ("--dry-run", "--dry"):
            dry = True
        elif a in ("-y", "--yes"):
            yes = True
        elif a == "--all":
            everything = True
        elif a.startswith("-"):
            raise Refused(f"clear: unknown option {a} (try: zreclaim clear --help)", 2)
        else:
            words.append(a)
    if not words:
        raise Refused("clear needs a kind (see: zreclaim home)", 2)
    ident, wanted = words[0], words[1:]
    known = [n for n, _ in rules() if n != "projects"] + list(ALIASES)
    if ident in NO_CLEAR:
        raise Refused(f"{ident} has no clear here: open it (see: zreclaim home)", why="no-clear")
    if ident not in known:
        raise Refused(f"clear: unknown kind {ident}; the kinds: {', '.join(known)}", 2, "unknown-kind")
    if dry:
        return clear(ident, wanted, everything, True, yes, as_json)
    STATE.mkdir(parents=True, exist_ok=True)
    with open(STATE / "clear.lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Refused("another clear is running, nothing cleared", why="locked")
        return clear(ident, wanted, everything, False, yes, as_json)


def stop_scan(*_):
    """A caller asked a scan to stop: take every process it started with it, so nothing runs on unseen."""
    for _ in range(2):    # a worker can start one more while the first round is stopped
        listed = subprocess.run(["/bin/ps", "-axo", "pid=,ppid="], capture_output=True, text=True).stdout
        below = {}
        for line in listed.splitlines():
            pid, parent = (int(n) for n in line.split())
            below.setdefault(parent, []).append(pid)
        stack, found = [os.getpid()], []
        while stack:
            for pid in below.get(stack.pop(), []):
                found.append(pid)
                stack.append(pid)
        for pid in found:
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
    os._exit(143)


HELP = {
    "home": """zreclaim home: what fills your home folder, by what it costs to lose

USAGE
  zreclaim home [--json] [--fresh] [--kept]

OPTIONS
  --json    one JSON object a line: a start line, each kind as measured, the result last
  --fresh   scan now; a result under 24 hours old is shown otherwise
  --kept    the last result of any age, never a scan

Changes nothing. SIGTERM stops a scan and everything it started. The JSON is described in contract.md beside this tool.""",
    "clear": """zreclaim clear: clear one kind that zreclaim home lists

USAGE
  zreclaim clear KIND [ITEM...] [--all] [--dry-run] [-y] [--json] [-- ITEM...]

OPTIONS
  --all       every item, for a kind that otherwise wants them named
  --dry-run   show what would go, change nothing (or --dry)
  -y, --yes   skip the confirm prompt (needed with no terminal)
  --json      the report as one JSON object

In use: kept, whatever the flags. Only copy and Not known are never cleared.""",
}


def main(argv):
    verb, args = (argv or [""])[0], argv[1:]
    as_json = "--json" in args
    try:
        if verb not in HELP:
            raise Refused(f"unknown command: {verb}", 2)
        if "-h" in args or "--help" in args:
            print(HELP[verb])
            return 0
        try:
            os.nice(10)
        except OSError:
            pass
        if verb == "home":
            signal.signal(signal.SIGTERM, stop_scan)
            return cmd_home(args)
        return cmd_clear(args)
    except Refused as e:
        if as_json:
            print(json.dumps({"schema": SCHEMA, "ok": False, "code": e.why, "error": str(e)}))
        print(f"zreclaim: {e}", file=sys.stderr)
        return e.code
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
