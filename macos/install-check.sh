#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Checks macos/install.sh in a temporary home folder: a first install, an update, and updates that break in the
# middle - the FlingPort that was there must stay. Nothing is downloaded, started or installed outside that folder.
# On a Mac the system's own tools do the work; elsewhere (Git Bash, Linux) the Mac-only ones are stand-ins.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT
mkdir -p "$T/home/.local/bin" "$T/bin" "$T/bad" "$T/rel"
tr -d '\r' < "$HERE/install.sh" > "$T/install.sh"

stub() { printf '#!/bin/sh\n%s\n' "$3" > "$1/$2"; chmod +x "$1/$2"; }
stub "$T/bin" pkill 'echo "$2" >> "$HOME/pkill.txt"'                              # never the FlingPort that runs on this computer
stub "$T/bin" security 'exit 0'
stub "$T/bin" curl 'exit 22'                              # no network: catt can't be installed
stub "$T/bin" uv 'exit 1'
real=true
if [ "$(uname)" != Darwin ]; then
  real=false
  stub "$T/bin" uname 'echo Darwin'
  for c in codesign xattr; do stub "$T/bin" $c 'exit 0'; done
  stub "$T/bin" shasum 'shift 2; exec sha256sum "$@"'
  stub "$T/bin" plutil 'exit 1'
fi
stub "$T/bad" codesign 'echo "codesign: broken" >&2; exit 1'
if $real; then cp /usr/bin/true "$T/rel/Fling"; else printf '#!/bin/sh\nexit 0\n' > "$T/rel/Fling"; fi

plist() {
  cat > "$T/rel/Info.plist" <<P
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict><key>CFBundleExecutable</key><string>Fling</string>
<key>CFBundleIdentifier</key><string>app.fling.installcheck</string>
<key>CFBundlePackageType</key><string>APPL</string><key>CFBundleShortVersionString</key><string>$1</string></dict></plist>
P
}
run() {   # run <folders before PATH> [VAR=value…]
  local path="$1:$T/bin:/usr/bin:/bin:/usr/sbin:/sbin"; shift
  env -i HOME="$T/home" TMPDIR="${TMPDIR:-/tmp}" PATH="$path" FLING_PORT_FROM_DIR="$T/rel" FLING_PORT_NO_LAUNCH=1 "$@" \
    bash "$T/install.sh" > "$T/out.txt" 2>&1
}
APP="$T/home/Applications/Flingport.app"
n=0
ok() { n=$((n + 1)); if ! eval "$2"; then echo "FAIL: $1"; cat "$T/out.txt"; exit 1; fi; echo "ok: $1"; }
clean() { [ -z "$(find "$T/home/Applications" -name '.flingport-new*' 2>/dev/null)" ]; }

plist 1.0.0
ok "a first install, without catt" 'run "$T/bin" FLING_PORT_UNVERIFIED=1'
ok "the app is there" 'grep -q 1.0.0 "$APP/Contents/Info.plist" && [ -x "$APP/Contents/MacOS/Fling" ]'
ok "it says that catt is missing" 'grep -q "couldn.t be installed now" "$T/out.txt"'
plist 1.1.0
ok "signing fails: an error" '! run "$T/bad" FLING_PORT_UNVERIFIED=1'
ok "the old app stays" 'grep -q 1.0.0 "$APP/Contents/Info.plist" && grep -q "still there" "$T/out.txt" && clean'
# the old one is already moved away when the new one can't be put in its place
stub "$T/bad" codesign 'exit 0'
cat > "$T/bad/mv" <<M
#!/bin/sh
case "\$1" in *.flingport-new.*/Flingport.app) echo "mv: no space" >&2; exit 1 ;; esac
exec /bin/mv "\$@"
M
chmod +x "$T/bad/mv"
ok "the last step fails: an error" '! run "$T/bad" FLING_PORT_UNVERIFIED=1'
ok "the old app is back" 'grep -q 1.0.0 "$APP/Contents/Info.plist" && [ -x "$APP/Contents/MacOS/Fling" ] && clean'
ok "an unsigned release is refused" '! run "$T/bin" && grep -q "no signed file list" "$T/out.txt" && grep -q 1.0.0 "$APP/Contents/Info.plist"'
ok "an update" 'run "$T/bin" FLING_PORT_UNVERIFIED=1 && grep -q 1.1.0 "$APP/Contents/Info.plist" && clean'
ok "the replaced copy's desktop widget is stopped too" 'grep -qF "$APP/Contents/PlugIns/FlingportWidget.appex/Contents/MacOS/FlingportWidget" "$T/home/pkill.txt"'
if $real; then ok "its signature holds" 'codesign --verify --strict "$APP"'; fi
# the desktop remotes come in the zip: kept, and signed for the sandbox a widget needs (the app stays without one)
if $real; then
  Z="$T/z/Fling.app/Contents"; X="$Z/PlugIns/FlingportWidget.appex/Contents"
  mkdir -p "$Z/MacOS" "$Z/Resources" "$X/MacOS"
  cp /usr/bin/true "$Z/MacOS/Fling"; echo x > "$Z/Resources/x"; cp /usr/bin/true "$X/MacOS/FlingportWidget"
  plist 1.2.0; mv "$T/rel/Info.plist" "$Z/Info.plist"; rm "$T/rel/Fling"
  sed -e 's/>Fling</>FlingportWidget</' -e 's/installcheck/installcheck.widget/' -e 's/APPL/XPC!/' "$Z/Info.plist" > "$X/Info.plist"
  ditto -c -k --keepParent "$Z/PlugIns/FlingportWidget.appex" "$Z/Resources/desktop-widget.zip"; rm -rf "$Z/PlugIns"
  codesign --force -s - "$T/z/Fling.app" 2>/dev/null            # a signature bound to its Info.plist, as the release's
  ditto -c -k --keepParent "$T/z/Fling.app" "$T/rel/Flingport.app.zip"
  ok "an update from the zip" 'run "$T/bin" FLING_PORT_UNVERIFIED=1 && grep -q 1.2.0 "$APP/Contents/Info.plist"'
  ok "the widgets are there, sandboxed" 'codesign -d --entitlements - "$APP/Contents/PlugIns/FlingportWidget.appex" 2>&1 | grep -q app-sandbox'
  ok "the app itself isn't" '! codesign -d --entitlements - "$APP" 2>&1 | grep -q app-sandbox && codesign --verify --deep --strict "$APP"'
fi
echo "install.sh: $n checks"

# release-code.sh gives no code for files with a home folder's name in them, however deep
if $real; then
  n=0; R="$T/repo"; D="$R/macos/dist"; mkdir -p "$D" "$T/p/A.app"
  printf 'macos/dist/\n' > "$R/.gitignore"
  printf ' <key>CFBundleShortVersionString</key><string>9.8.7</string>\n' > "$R/macos/Info.plist"
  g() { git -C "$R" -c user.name=t -c user.email=t@example.invalid -c commit.gpgsign=false "$@"; }
  g init -q; g add -A; g commit -q -m one; g rev-parse HEAD > "$D/commit.txt"
  code() { FLING_ROOT="$R" bash "$HERE/tools/release-code.sh" > "$T/out.txt" 2>&1; }
  pack() {      # $1: what the widget inside the app inside the installer holds
    rm -rf "$T/p"/*; mkdir -p "$T/p/w" "$T/p/A.app" "$T/p/I.app"
    printf "$1" > "$T/p/w/bin"; [ -z "${2:-}" ] || ln -s "$2" "$T/p/w/link"
    ditto -c -k "$T/p/w" "$T/p/A.app/widget.zip"; ditto -c -k --keepParent "$T/p/A.app" "$D/Fling.app.zip"
    cp "$D/Fling.app.zip" "$T/p/I.app/Flingport.app.zip"; ditto -c -k --keepParent "$T/p/I.app" "$D/Flingport-9.8.7-mac.zip"
  }
  no() { ! code && grep -q "home folder" "$T/out.txt" && ! grep -q MacCode "$T/out.txt"; }
  pack 'x\0/Users/Shared/b/a.swift\0/Users/runner/work\0/Users/\0y'
  ok "the shared folder and GitHub's are fine" 'code && grep -q -- "-MacCode ....-....-....-....-....-....$" "$T/out.txt"'
  pack 'x\0/Users/demo/a.swift\0'
  ok "a home folder's name is not" no
  pack '/\0U\0s\0e\0r\0s\0/\0d\0e\0m\0o\0/\0'
  ok "nor in UTF-16" no
  pack '/Users/Shared2/a'
  ok "nor one that only begins like the shared one" no
  pack x /Users/demo/a
  ok "nor where a link leads" no
  pack x; printf 'PK\003\004junk' > "$D/Fling.app.zip"
  ok "an archive that can't be opened gets no code" '! code && grep -q "look into" "$T/out.txt"'
  echo "release-code.sh: $n checks"
fi
