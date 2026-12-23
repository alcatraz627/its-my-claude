#!/bin/bash
# Build the s4s menu bar light when its sources are newer, then open it.
#
#   build.sh           build if needed and open it in the background (s4s does this)
#   build.sh --only    build if needed
#
# Needs only the Xcode command line tools. The app goes into the state folder,
# like the listener: it is made on this Mac and is not worth keeping in git.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="${HOME}/.claude/state/s4s/Agent Light.app"
BIN="${OUT}/Contents/MacOS/gcc-s4s-light"
source "${HERE}/sdk.sh"

if [[ ! -x "${BIN}" || -n "$(find "${HERE}" \( -name '*.swift' -o -name '*.sh' \) -newer "${BIN}" -print -quit)" ]]; then
    source "${HERE}/Vendor/ClaudeMacWidget/sign.sh"
    mkdir -p "${OUT}/Contents/MacOS"
    # Built beside it first, so a copy that is running is never written over.
    swiftc -O -target arm64-apple-macos14.0 "${HERE}"/*.swift "${HERE}"/Vendor/ClaudeMacKit/*.swift -o "${BIN}.new"
    cat > "${OUT}/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>io.github.alcatraz627.agent-light</string>
<key>CFBundleName</key><string>Agent Light</string>
<key>CFBundleExecutable</key><string>gcc-s4s-light</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>1.0</string>
<key>LSMinimumSystemVersion</key><string>14.0</string>
<key>LSUIElement</key><true/>
</dict></plist>
EOF
    mv -f "${BIN}.new" "${BIN}"
    app_sign "${OUT}"
fi
[[ "${1:-}" == "--only" ]] || open -g "${OUT}"
