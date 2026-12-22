#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Removes FlingPort from this Mac: the app and what it keeps for this user (settings, TV keys,
# logs, caches, its Keychain items). Run by "FlingPort Installer.app" → Uninstall, or by hand:
#   bash macos/uninstall.sh            (asks nothing: the installer asked before)
#
# Kept, because they are not only FlingPort's:
#   ~/Pictures/Fling        screenshots taken from the TV (your files)
#   ~/.android/adbkey       adb's own key, shared with every adb on this Mac
#   ~/.local/bin/catt, uv   tools installed with uv, other programs may use them
#   the "Fling Local" code-signing certificate, if you made one
# On the TVs, the pairing with this Mac and the Fling Agent app stay until removed there.
#
# Environment:
#   FLING_PORT_APP=…   the app to remove (default ~/Applications/Flingport.app)
#   FLING_PORT_HOME=…  the home folder to clean (default $HOME; for tests)
set -uo pipefail

H="${FLING_PORT_HOME:-$HOME}"
APP="${FLING_PORT_APP:-$H/Applications/Flingport.app}"
ID="app.orfixe.flingport"
L="$H/Library"
removed=0

gone() {   # gone <path>…: removes what exists and says so
  local p
  for p in "$@"; do
    [ -e "$p" ] || [ -L "$p" ] || continue
    rm -rf "$p" && echo "removed: ${p/#$H/~}" && removed=$((removed + 1))
  done
}

# the running copy first (only this one: a FlingPort somewhere else keeps running)
for a in "$APP" "$H/Applications/Fling Port.app"; do
  pkill -f "$a/Contents/MacOS/Fling" 2>/dev/null || true
  pkill -f "$a/Contents/PlugIns/FlingportWidget.appex/Contents/MacOS/FlingportWidget" 2>/dev/null || true
done

# Older builds put the Android TV remote identity into the login keychain; its certificate is
# kept beside it on disk, so exactly that one is removed (by its SHA-1), nothing else.
DER="$L/Application Support/Fling/atv-client-cert.der"
if [ -f "$DER" ] && [ -z "${FLING_PORT_HOME:-}" ]; then
  SHA1="$(shasum -a 1 "$DER" | awk '{print toupper($1)}')"
  security delete-identity -Z "$SHA1" >/dev/null 2>&1 && echo "removed: Keychain identity \"Fling Android TV Remote\""
fi
if [ -z "${FLING_PORT_HOME:-}" ]; then
  while security delete-internet-password -l "Flingport · Kodi" >/dev/null 2>&1; do echo "removed: Keychain \"Flingport · Kodi\""; done
  while security delete-generic-password -s "Flingport · Climate" >/dev/null 2>&1; do echo "removed: Keychain \"Flingport · Climate\""; done
  while security delete-generic-password -s "Flingport · TV keys" >/dev/null 2>&1; do echo "removed: Keychain \"Flingport · TV keys\""; done
  while security delete-generic-password -s "Flingport · Wi-Fi for guests" >/dev/null 2>&1; do echo "removed: Keychain \"Flingport · Wi-Fi for guests\""; done
  defaults delete "$ID" >/dev/null 2>&1 || true
fi

gone "$APP" "$H/Applications/Fling Port.app" \
  "$L/Application Support/Fling Port" \
  "$L/Application Support/Fling" \
  "$L/Caches/Fling Port" "$L/Caches/$ID" \
  "$L/HTTPStorages/$ID" "$L/HTTPStorages/$ID.binarycookies" \
  "$L/WebKit/$ID" \
  "$L/Saved Application State/$ID.savedState" \
  "$L/Preferences/$ID.plist" \
  "$L/Logs/Fling Port" "$L/Logs/Fling.log" "$L/Logs/Fling.log.1"

# the desktop remotes' own folder: macOS guards it and may keep it (it holds only a port and the language)
rm -rf "$L/Containers/$ID.widget" 2>/dev/null || true

# Open at login (SMAppService) is registered for the app itself: with the app gone macOS has
# nothing to start, and drops the entry from Login Items.
echo ""
if [ "$removed" -eq 0 ]; then echo "FlingPort was not installed here: nothing to remove."
else echo "FlingPort removed."; fi
echo "Kept: ~/Pictures/Fling, ~/.android/adbkey, catt and uv in ~/.local/bin."
