#!/usr/bin/env python3
"""Installs the owner's Finder right-click Quick Actions into ~/Library/Services.

Each action is a shell command run with the selected files as arguments. The
bundle format is cloned from template.wflow, a working Automator Quick Action,
so no Automator UI is needed. Re-running rewrites every action in place.

Usage: python3 make.py            install or refresh all actions
       python3 make.py --remove   move them to the Trash
"""
import copy
import plistlib
import subprocess
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
SERVICES = Path.home() / "Library" / "Services"
PREFIX = "Finder "

# Picks the folder an action works on: a selected folder itself, or the
# folder that holds the selected file.
TARGET_DIR = 'if [ -d "$1" ]; then d="$1"; else d=$(dirname "$1"); fi'
NOTIFY = "osascript -e 'display notification \"%s\" with title \"Finder\"'"
GRID = f'{TARGET_DIR}; osascript "{HERE}/grid.applescript" "$d" %s'
# actions.sh says in a notification what went wrong; a failing exit would put Automator's empty error on top.
ACT = f'/bin/bash "{HERE}/actions.sh" %s "$@" || true'
PICTURE = Path.home() / "Library" / "Application Support" / "finder-actions" / "picture"

# macOS's own quick actions that the Image group replaces. They take no group name, so they sat
# at the top as four loose words. Markup and Trim stay: nothing here does their job.
APPLE = [
    "APPEXTENSION-com.apple.finder.CreatePDFQuickAction",
    "APPEXTENSION-com.apple.finder.RotateQuickAction",
    "is.workflow.actions.image.convert.finder",
    "is.workflow.actions.image.removebackground",
]

# Finder sorts its menu by name and offers no groups, so the group is the first
# word of the name and every action in it has the same icon: the menu then reads
# as blocks. Icons are AppKit's built-in template images, which Finder can always draw.
ICONS = {
    "Copy": "NSTouchBarDocumentsTemplate",
    "File": "NSTouchBarComposeTemplate",
    "Folder": "NSTouchBarFolderTemplate",
    "Image": "NSTouchBarSlideshowTemplate",
    "Open": "NSTouchBarOpenInBrowserTemplate",
    "PDF": "NSTouchBarTextBoxTemplate",
    "Send": "NSTouchBarShareTemplate",
    "Video": "NSTouchBarPlayTemplate",
}

# What has to be selected for an action to show. "public.data" is any file and
# never a folder. The Folder group stays on files too: there it works on the
# folder that holds the file, the only way to reach the folder you are looking at.
ANY, FILE, IMAGE, PDF = "public.item", "public.data", "public.image", "com.adobe.pdf"
VIDEO = "public.movie"
# The files Convert can change that no other group covers: tables, documents and sound.
CONVERTS = (
    "public.comma-separated-values-text",
    "public.tab-separated-values-text",
    "org.openxmlformats.spreadsheetml.sheet",
    "public.json",
    "public.ndjson",
    "net.daringfireball.markdown",
    "public.html",
    "public.xhtml",
    "org.openxmlformats.wordprocessingml.document",
    "org.idpf.epub-container",
    PDF,
    "public.audio",
)

# (group, name, what it shows for, shell command)
ACTIONS = [
    ("Copy", "Contents", FILE, ACT % "contents"),
    ("Copy", "Folder path", ANY, f'{TARGET_DIR}; printf "%s" "$d" | pbcopy; ' + NOTIFY % "Folder path copied"),
    ("Copy", "Path", ANY, 'printf "%s" "$(printf "%s\\n" "$@")" | pbcopy; ' + NOTIFY % "Path copied"),
    ("Copy", "Repo path", ANY, ACT % "repo-path"),
    ("Copy", "SHA-256", FILE, ACT % "sha"),
    ("File", "Convert", CONVERTS, ACT % "convert"),
    ("File", "Make executable", FILE, ACT % "exec"),
    ("Folder", "Grid by date", ANY, GRID % "modified"),
    ("Folder", "Grid by kind", ANY, GRID % "kind"),
    ("Folder", "Grid by name", ANY, GRID % "name"),
    (
        "Folder",
        "New text file",
        ANY,
        f'{TARGET_DIR}; f="$d/untitled.txt"; n=2; '
        'while [ -e "$f" ]; do f="$d/untitled $n.txt"; n=$((n+1)); done; '
        ': > "$f"; open -R "$f"',
    ),
    ("Folder", "Reset view", ANY, ACT % "reset-view"),
    ("Folder", "Snap to grid", ANY, GRID % "grid"),
    ("Image", "Convert", IMAGE, ACT % "convert"),
    ("Image", "Copy", IMAGE, ACT % "copy-image"),
    ("Image", "Copy text", IMAGE, ACT % "picture text"),
    ("Image", "Remove background", IMAGE, ACT % "picture cutout"),
    ("Image", "Remove location", IMAGE, ACT % "picture no-location"),
    ("Image", "Resize", IMAGE, ACT % "resize"),
    ("Image", "Shrink", IMAGE, ACT % "shrink"),
    ("Image", "To PDF", IMAGE, ACT % "picture pdf"),
    ("Image", "Turn left", IMAGE, ACT % "picture left"),
    ("Image", "Turn right", IMAGE, ACT % "picture right"),
    ("Open", "GitHub", ANY, ACT % "github"),
    ("Open", "VS Code", ANY, 'open -a "Visual Studio Code" "$@"'),
    ("Open", "Zed", ANY, 'open -a Zed "$@"'),
    ("PDF", "Merge", PDF, ACT % "pdf merge"),
    ("PDF", "Shrink", PDF, ACT % "pdf shrink"),
    ("PDF", "To images", PDF, ACT % "pdf images"),
    ("Send", "csync", ANY, ACT % "csync"),
    ("Send", "Taildrop", ANY, ACT % "taildrop"),
    ("Video", "Convert", VIDEO, ACT % "convert"),
    ("Video", "Save sound", VIDEO, ACT % "sound"),
    ("Video", "Shrink", VIDEO, ACT % "shrink"),
    ("Video", "To GIF", VIDEO, ACT % "to-gif"),
]


def label(group, name):
    return f"{group} \u00b7 {name}"


def info_plist(label, icon, shows_for):
    return {
        "NSServices": [
            {
                "NSBackgroundColorName": "background",
                "NSIconName": icon,
                "NSMenuItem": {"default": label},
                "NSMessage": "runWorkflowAsService",
                "NSRequiredContext": {"NSApplicationIdentifier": "com.apple.finder"},
                "NSSendFileTypes": [shows_for] if isinstance(shows_for, str) else list(shows_for),
            }
        ]
    }


def document(template, cmd, icon):
    doc = copy.deepcopy(template)
    doc["workflowMetaData"]["systemImageName"] = icon
    action = doc["actions"][0]["action"]
    action["ActionParameters"]["COMMAND_STRING"] = cmd
    action["ActionParameters"]["shell"] = "/bin/zsh"
    action["ActionParameters"]["inputMethod"] = 1  # selected files arrive as "$@"
    for key in ("InputUUID", "OutputUUID", "UUID"):
        action[key] = str(uuid.uuid4()).upper()
    meta = doc["workflowMetaData"]
    meta["inputTypeIdentifier"] = "com.apple.Automator.fileSystemObject"
    meta["serviceInputTypeIdentifier"] = "com.apple.Automator.fileSystemObject"
    return doc


def bundle(text):
    return SERVICES / f"{PREFIX}{text}.workflow"


def is_ours(path):
    """Whether this installer made a bundle: its file is named after its own menu item, with our prefix."""
    try:
        info = plistlib.loads((path / "Contents" / "Info.plist").read_bytes())
        service = info["NSServices"][0]
    except (OSError, KeyError, IndexError, plistlib.InvalidFileException):
        return False
    return path.name == f"{PREFIX}{service['NSMenuItem']['default']}.workflow"


def trash(paths):
    if paths:
        subprocess.run(["trash", *map(str, paths)], check=True)


def switch_on(labels):
    """Shows new actions in Finder's menu. One that was already switched on or off by hand is left as it is."""
    out = subprocess.run(["defaults", "export", "pbs", "-"], capture_output=True, check=True).stdout
    known = plistlib.loads(out).get("NSServicesStatus", {})
    shown = plistlib.dumps(
        {"presentation_modes": {"ContextMenu": True, "FinderPreview": True, "ServicesMenu": True, "TouchBar": False}}
    ).decode()
    shown = shown[shown.index("<dict>") : shown.rindex("</plist>")]
    for text in labels:
        key = f"(null) - {text} - runWorkflowAsService"
        if key not in known:
            subprocess.run(["defaults", "write", "pbs", "NSServicesStatus", "-dict-add", f'"{key}"', shown], check=True)


def show_apples(on):
    """Shows or hides macOS's own actions that the Image group replaces; the same switches as Customise in the menu."""
    for key in APPLE:
        subprocess.run(["defaults", "write", "pbs", "FinderActive", "-dict-add", f'"{key}"', "-int", str(int(on))], check=True)


def build_picture():
    PICTURE.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["swiftc", "-O", str(HERE / "picture.swift"), "-o", str(PICTURE)], check=True)


def refresh_services():
    subprocess.run(["/System/Library/CoreServices/pbs", "-flush"], check=False)
    subprocess.run(["/System/Library/CoreServices/pbs", "-update"], check=False)


def main():
    mine = [p for p in SERVICES.glob(f"{PREFIX}*.workflow") if is_ours(p)]
    if "--remove" in sys.argv:
        trash([*mine, *([PICTURE.parent] if PICTURE.exists() else [])])
        show_apples(True)
        refresh_services()
        print(f"removed {len(mine)} actions")
        return
    build_picture()
    template = plistlib.loads((HERE / "template.wflow").read_bytes())
    labels = [label(group, name) for group, name, _, _ in ACTIONS]
    for text, (group, _, shows_for, cmd) in zip(labels, ACTIONS):
        icon = ICONS[group]
        contents = bundle(text) / "Contents"
        contents.mkdir(parents=True, exist_ok=True)
        (contents / "Info.plist").write_bytes(plistlib.dumps(info_plist(text, icon, shows_for)))
        (contents / "document.wflow").write_bytes(plistlib.dumps(document(template, cmd, icon)))
        print(f"installed {text}")
    old = [p for p in mine if p not in map(bundle, labels)]
    trash(old)
    switch_on(labels)
    show_apples(False)
    refresh_services()
    if old:
        print(f"moved {len(old)} older names to the Trash")


if __name__ == "__main__":
    main()
