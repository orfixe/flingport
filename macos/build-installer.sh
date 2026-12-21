#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Builds "FlingPort Installer.app" (macos/installer/Installer.applescript + install.sh +
# uninstall.sh + the app, macos/dist/Fling.app.zip from build.sh, as Flingport.app.zip) and zips
# it: macos/dist/FlingPort-<version>-mac.zip, the one Mac file people download.
# The app inside is installed only if it is on its release's signed SHA256SUMS.txt (install.sh,
# FLING_PORT_BUNDLED): the release must also carry that same zip as Flingport.app.zip.
# An installer older than FlingPort already there updates from the latest release instead.
# Without a Developer ID it is signed ad-hoc: macOS asks once (Privacy & Security →
# Open Anyway), see macos/README.md.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/macos/dist"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
APP="$WORK/FlingPort Installer.app"
uname | grep -q Darwin || { echo "this build only runs on macOS"; exit 1; }
[ -f "$OUT/Fling.app.zip" ] || { echo "no $OUT/Fling.app.zip: run macos/build.sh first"; exit 1; }

osacompile -o "$APP" "$ROOT/macos/installer/Installer.applescript"
cp "$ROOT/macos/install.sh" "$ROOT/macos/uninstall.sh" "$APP/Contents/Resources/"
chmod 755 "$APP/Contents/Resources/install.sh" "$APP/Contents/Resources/uninstall.sh"
# byte for byte the release's Flingport.app.zip, so its signed SHA-256 fits
cp "$OUT/Fling.app.zip" "$APP/Contents/Resources/Flingport.app.zip"
P="$APP/Contents/Info.plist"
VER="$(plutil -extract CFBundleShortVersionString raw -o - "$ROOT/macos/Info.plist")"
plutil -replace CFBundleIdentifier -string app.orfixe.flingport.installer "$P"
plutil -replace CFBundleName -string "FlingPort Installer" "$P"
plutil -replace CFBundleShortVersionString -string "$VER" "$P"
plutil -replace LSMinimumSystemVersion -string 14.0 "$P"
# a native-arch applet: no Rosetta prompt on Apple silicon
plutil -remove LSRequiresCarbon "$P" 2>/dev/null || true
xattr -cr "$APP"
codesign --force --deep --sign - "$APP"
codesign --verify --strict --verbose "$APP"

mkdir -p "$OUT"
rm -f "$OUT"/FlingPort-*-mac.zip "$OUT/Flingport-Installer-mac.zip"
ditto -c -k --sequesterRsrc --keepParent "$APP" "$OUT/FlingPort-$VER-mac.zip"
ls -l "$OUT/FlingPort-$VER-mac.zip"
