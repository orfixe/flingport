#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Builds "Flingport Installer.app" (macos/installer/Installer.applescript + install.sh +
# uninstall.sh) and zips it: macos/dist/Flingport-Installer-mac.zip, a release file.
# The installer carries no Flingport itself: it downloads the latest release and installs it
# only if it matches the signed SHA256SUMS.txt (install.sh), so it doesn't age with releases.
# Without a Developer ID it is signed ad-hoc: macOS asks once (Privacy & Security →
# Open Anyway), see macos/README.md.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/macos/dist"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
APP="$WORK/Flingport Installer.app"
uname | grep -q Darwin || { echo "this build only runs on macOS"; exit 1; }

osacompile -o "$APP" "$ROOT/macos/installer/Installer.applescript"
cp "$ROOT/macos/install.sh" "$ROOT/macos/uninstall.sh" "$APP/Contents/Resources/"
chmod 755 "$APP/Contents/Resources/install.sh" "$APP/Contents/Resources/uninstall.sh"
P="$APP/Contents/Info.plist"
VER="$(plutil -extract CFBundleShortVersionString raw -o - "$ROOT/macos/Info.plist")"
plutil -replace CFBundleIdentifier -string app.orfixe.flingport.installer "$P"
plutil -replace CFBundleName -string "Flingport Installer" "$P"
plutil -replace CFBundleShortVersionString -string "$VER" "$P"
plutil -replace LSMinimumSystemVersion -string 14.0 "$P"
# a native-arch applet: no Rosetta prompt on Apple silicon
plutil -remove LSRequiresCarbon "$P" 2>/dev/null || true
xattr -cr "$APP"
codesign --force --deep --sign - "$APP"
codesign --verify --strict --verbose "$APP"

mkdir -p "$OUT"
rm -f "$OUT/Flingport-Installer-mac.zip"
ditto -c -k --sequesterRsrc --keepParent "$APP" "$OUT/Flingport-Installer-mac.zip"
ls -l "$OUT/Flingport-Installer-mac.zip"
