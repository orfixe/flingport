#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
# Private macOS build: official Fling sources with this port's changes (macos/Sources/) laid over them.
# Must run on macOS 14+ with Swift 6.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${ROOT}/macos/dist"
WORK="${ROOT}/macos/.work"
UPSTREAM_URL="${FLING_UPSTREAM:-https://github.com/tatianathevisionary/fling.git}"

command -v swift >/dev/null || { echo "swift not found — need macOS with Xcode/Swift"; exit 1; }
uname | grep -q Darwin || { echo "this build only runs on macOS"; exit 1; }

# Sign with the Mac's own "Fling Local" identity when it exists: the
# keychain then remembers "Always Allow" across updates (an ad-hoc signature
# changes with every build, so macOS asks for the TV key again each time).
SIGN_ID="$(security find-identity -p codesigning 2>/dev/null | awk '/"Fling Local"/ {print $2; exit}')"
SIGN_ID="${SIGN_ID:--}"

# for a release: the commit these files are made of (macos/tools/release-code.sh); nothing when there is
# more here than the commit has
FROM=""
[ -n "$(git -C "$ROOT" status --porcelain 2>/dev/null || echo unknown)" ] || FROM="$(git -C "$ROOT" rev-parse HEAD)"
rm -rf "$WORK" "$OUT"
# Command Line Tools on macOS 27 ship SwiftUI's @State as a macro without its plugin
# (only full Xcode has it). Fall back to the newest SDK < 27 when Xcode is absent.
if [ -z "${SDKROOT:-}" ] && [[ "$(xcode-select -p)" == *CommandLineTools* ]]; then
  OLD_SDK="$(ls -d /Library/Developer/CommandLineTools/SDKs/MacOSX2[0-6].*.sdk 2>/dev/null | sort -V | tail -1 || true)"
  [ -n "$OLD_SDK" ] && export SDKROOT="$OLD_SDK" && echo "using SDK: $SDKROOT"
fi

mkdir -p "$WORK" "$OUT"
# Upstream Fling pinned to macos/UPSTREAM_REF (FLING_REF overrides it). Our changes live in
# macos/Sources/ as whole files laid over the upstream tree; macos/upstream-base/ keeps the
# upstream version each changed file was taken from, so ./macos/update-upstream.sh can
# three-way merge a newer upstream into them.
REF="${FLING_REF:-$(cat "$ROOT/macos/UPSTREAM_REF")}"
git clone --quiet "$UPSTREAM_URL" "$WORK/fling"
git -C "$WORK/fling" checkout --quiet "$REF"
# a key written twice in a translation table crashes the app at its first lookup
python3 "$ROOT/macos/tools/check_dict_keys.py" "$ROOT/macos/Sources"
cp -R "$ROOT/macos/Sources/." "$WORK/fling/Sources/"
# port tests for the files above (new test files only)
[ -d "$ROOT/macos/Tests" ] && cp -R "$ROOT/macos/Tests/." "$WORK/fling/Tests/"
# The browser extension (Chrome-family + Firefox builds), shipped unpacked inside the app:
# Settings → Casting → "Show extension folder". Same extension as Windows / Linux.
EXT_OUT="$WORK/extension"
mkdir -p "$EXT_OUT"
cp -R "$ROOT/extension/." "$EXT_OUT/"
rm -rf "$EXT_OUT/dist"
# build.py imports ../tools/strip_comments.py: keep that layout next to the copy
mkdir -p "$WORK/tools"
cp "$ROOT/tools/strip_comments.py" "$WORK/tools/"
python3 "$EXT_OUT/build.py" chrome firefox >/dev/null

(
  cd "$WORK/fling"
  # Universal binary (arm64 + x86_64), same as upstream publish-bin.sh / installers
  swift build -c release --arch arm64 --arch x86_64 --package-path .
  APP="$WORK/fling/build/Fling.app"
  rm -rf "$APP"
  mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
  # output dir differs between toolchains (.build/apple or .build/out)
  BIN="$(ls .build/apple/Products/Release/Fling .build/out/Products/Release/Fling 2>/dev/null | head -1 || true)"
  [ -n "$BIN" ] || { echo "built binary not found"; exit 1; }
  cp "$BIN" "$APP/Contents/MacOS/Fling"
  # Port-specific plist (own bundle id) — not upstream com.damionrashford.fling
  cp "$ROOT/macos/Info.plist" "$APP/Contents/Info.plist"
  cp "$ROOT/macos/Flingport.icns" "$APP/Contents/Resources/"
  mkdir -p "$APP/Contents/Resources/extension"
  cp -R "$EXT_OUT/dist/chrome" "$EXT_OUT/dist/firefox" "$APP/Contents/Resources/extension/"
  # The TV helper (TVHelper.swift): Fling Agent and the app-icon reader, put on the TV only
  # after the person allows it
  cp "$ROOT/android/assets/tv-agent.apk" "$ROOT/android/assets/tv-icons.dex" "$APP/Contents/Resources/"
  # Optimise TV's lists (TVTweaksWindow.swift), the same file as the PC and Android apps
  cp "$ROOT/android/assets/tv-cleanup.json" "$APP/Contents/Resources/"
  # The TV's menus on the way to debugging (TVPicker.swift, no TVs found), the Android app's file
  cp "$ROOT/android/res/raw/tv_adb_howto.webp" "$ROOT/android/res/raw/tv_adb_howto_en.webp" "$APP/Contents/Resources/"
  # Widgets (WidgetsUI.swift): the page that shows a MagicMirror² module, the same files as the PC
  # and Android apps, and the modules that come with FlingPort. mock/ is for development only.
  mkdir -p "$APP/Contents/Resources/widgets/modules"
  for part in index.html runtime vendor licenses; do
    cp -R "$ROOT/widgets/mm-runtime/$part" "$APP/Contents/Resources/widgets/"
  done
  cp -R "$ROOT/desktop/mm/modules/." "$APP/Contents/Resources/widgets/modules/"
  # the Mac's own (WiFiGuest.swift: Wi-Fi for guests reads this Mac's saved networks), in place of
  # the third-party MMM-WiFiPassword, which takes the password typed into its settings
  cp -R "$ROOT/macos/widgets/modules/." "$APP/Contents/Resources/widgets/modules/"
  rm -rf "$APP/Contents/Resources/widgets/modules/MMM-WiFiPassword"
  # its bridge has no flingport.tools yet (Windows and Linux)
  rm -rf "$APP/Contents/Resources/widgets/modules/MMM-FlingPortTools"
  # authorship and licences travel with the program, as in the Windows and Linux builds:
  # the port's MIT licence, the original Fling's Boost licence and the third-party notices
  mkdir -p "$APP/Contents/Resources/licenses"
  cp "$ROOT/LICENSE" "$ROOT/NOTICE" "$ROOT/CREDITS.md" "$ROOT/THIRD-PARTY-NOTICES.md" \
     "$ROOT/macos/LICENSE-fling.txt" "$APP/Contents/Resources/licenses/"
  # Hardened runtime (macOS guard): no code injection through DYLD_* variables, no
  # unsigned libraries, no debugger attach. The entitlements re-allow the microphone
  # (voice search) and Apple Events (browser tab) under it.
  # The remotes for the Mac's desktop. Signed first and on its own: a widget runs only in a sandbox,
  # and --deep would give it the app's entitlements instead.
  "$ROOT/macos/build-widget.sh" "$APP" || { echo "WARNING: the desktop widgets didn't build: the app is WITHOUT them"; rm -rf "$APP/Contents/PlugIns"; }
  if [ -d "$APP/Contents/PlugIns" ]; then
    codesign --force --options runtime --entitlements "$ROOT/macos/DesktopWidget/Widget.entitlements" --sign "$SIGN_ID" \
      "$APP/Contents/PlugIns/FlingportWidget.appex"
  fi
  codesign --force --options runtime --entitlements "$ROOT/macos/Fling.entitlements" --sign "$SIGN_ID" "$APP"
  codesign --verify --strict --verbose "$APP"
  echo "built: $APP"
)

# In the zip the widget is packed (Resources/desktop-widget.zip); install.sh unpacks it into PlugIns.
# Installers up to 0.13.3 take the first Info.plist they find in the zip: a second one, the widget's,
# could be it, and the update would stop.
ZIPPED="$WORK/zip/Fling.app"
mkdir -p "$WORK/zip"
cp -R "$WORK/fling/build/Fling.app" "$ZIPPED"
if [ -d "$ZIPPED/Contents/PlugIns" ]; then
  ditto -c -k --keepParent "$ZIPPED/Contents/PlugIns/FlingportWidget.appex" "$ZIPPED/Contents/Resources/desktop-widget.zip"
  rm -rf "$ZIPPED/Contents/PlugIns"
  codesign --force --options runtime --entitlements "$ROOT/macos/Fling.entitlements" --sign "$SIGN_ID" "$ZIPPED"
fi
ditto -c -k --sequesterRsrc --keepParent "$ZIPPED" "$OUT/Fling.app.zip"
cp -R "$WORK/fling/build/Fling.app" "$OUT/Fling.app"
cp "$WORK/fling/build/Fling.app/Contents/MacOS/Fling" "$OUT/Fling"
cp "$ROOT/macos/Info.plist" "$OUT/Info.plist"
[ "$FROM" != "$(git -C "$ROOT" rev-parse HEAD 2>/dev/null)" ] || echo "$FROM" > "$OUT/commit.txt"
file "$OUT/Fling" || true
ls -lh "$OUT"
echo "OK: $OUT/Fling.app.zip (+ Fling Mach-O + Info.plist for curl-style install)"
