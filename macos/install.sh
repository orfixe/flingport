#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
# Install for the macOS FlingPort build.
#
# Do NOT download Fling.app.zip in Safari/Chrome — macOS quarantines browser
# downloads and often removes ad-hoc-signed apps as “malware”.
# This script pulls the Mach-O with curl (no quarantine) and assembles the
# .app locally, same approach as upstream get-fling.sh.
#
# Every downloaded file is checked against the release's SHA256SUMS.txt, whose signature
# (SHA256SUMS.txt.minisig) must verify with the Fling release key below — see SECURITY.md.
# The check uses `minisign` (installed with Homebrew when missing), or an already
# installed, verified FlingPort (`Fling --verify-release`). Nothing is installed if the
# files don't match.
#
# Needs: macOS 14+. While the repository is private, `gh` logged into an account
# that can read it (the public download is tried first).
#
# Environment:
#   FLING_PORT_TAG=v0.5.9         a given release instead of the latest
#   FLING_PORT_APP=…              install somewhere else than ~/Applications/Flingport.app
#   FLING_PORT_FROM_DIR=…         take the release files from a folder instead of downloading
#   FLING_PORT_BUNDLED=…/Flingport.app.zip   the app that came inside FlingPort-<v>-mac.zip:
#                                 only the signed list of its release (FLING_PORT_TAG) is
#                                 downloaded, and the zip must be on it
#   FLING_PORT_UNVERIFIED=1       skip the signature check (your own / unofficial build).
#                                 FlingPort then runs its guard in report-only mode.
#   FLING_PORT_ALLOW_DOWNGRADE=1  allow installing a release older than the installed one
#   FLING_PORT_NO_LAUNCH=1        don't start FlingPort at the end
#   FLING_PORT_NO_BREW=1          don't install minisign with Homebrew: use its own pinned build
#                                 (FlingPort Installer.app sets it, no change to the Mac's Homebrew)
set -euo pipefail

REPO="${FLING_PORT_REPO:-orfixe/flingport}"     # was orfixe/flingport (GitHub redirects it)
TAG="${FLING_PORT_TAG:-latest}"
APP="${FLING_PORT_APP:-$HOME/Applications/Flingport.app}"
# until 0.8.9 the app was "Fling Port.app": it is renamed in place (settings stay where they are)
OLD_APP="$HOME/Applications/Fling Port.app"
if [ -z "${FLING_PORT_APP:-}" ] && [ ! -e "$APP" ] && [ -d "$OLD_APP" ]; then
  echo "==> Renaming $OLD_APP to $APP"
  pkill -f "$OLD_APP/Contents/MacOS/Fling" 2>/dev/null || true
  sleep 1
  mv "$OLD_APP" "$APP"
fi
# The release public key (minisign, Ed25519) — the same as SECURITY.md and security/fling-release.pub.
RELEASE_KEY="RWRm6sdJduEyJc2SZt5ee5tDKKaWvAoJcDttUeHJh1wve7upw8c0p5AJ"
MINISIGN_URL="https://github.com/jedisct1/minisign/releases/download/2.0.1/minisign-2.0.1-macos.zip"
MINISIGN_SHA256="ee31659a00637be255009ebfe056a3cd99d7fce08bc4e48dfdabf7e89c95aea6"
RECORD="$HOME/Library/Application Support/Fling Port/install.plist"

uname | grep -q Darwin || { echo "Run this on a Mac."; exit 1; }

TMP="$(mktemp -d)"
NEW="" OLD_COPY="" DONE=false
# Whatever goes wrong, the FlingPort that was installed stays (or comes back), and it is said.
finish() {
  local rc=$?
  trap - EXIT
  if [ "$DONE" != true ]; then
    if [ -n "$OLD_COPY" ] && [ -d "$OLD_COPY" ]; then
      rm -rf "$APP"; mv "$OLD_COPY" "$APP"
      [ ! -f "$TMP/install.plist.old" ] || cp -p "$TMP/install.plist.old" "$RECORD"
    fi
    if [ "$rc" -ne 0 ] && [ -d "$APP" ]; then echo "The FlingPort you had is still there: $APP"; fi
  fi
  [ -z "$NEW" ] || rm -rf "$NEW"
  rm -rf "$TMP"
  exit "$rc"
}
trap finish EXIT
trap 'exit 130' INT TERM HUP
trap 'echo ""; echo "The installation stopped at line $LINENO: $BASH_COMMAND"; echo "Please report it with the text above: https://github.com/orfixe/flingport/issues"' ERR

# connections break: a few tries each
fetch() { curl -fsSL --retry 3 --connect-timeout 20 "$1" -o "$2"; }

refuse() {
  echo ""
  echo "STOP: $1"
  echo "Nothing was installed. The files you got are not the ones signed for this release:"
  echo "they may have been damaged on the way or replaced. Try again later; if it keeps"
  echo "happening, please report it (SECURITY.md → Report a vulnerability)."
  exit 1
}

# ---------------------------------------------------------------- download
if [ -n "${FLING_PORT_FROM_DIR:-}" ]; then
  echo "==> Taking release files from $FLING_PORT_FROM_DIR"
  for f in Fling Info.plist Flingport.app.zip Fling.app.zip SHA256SUMS.txt SHA256SUMS.txt.minisig; do
    [ -f "$FLING_PORT_FROM_DIR/$f" ] && cp "$FLING_PORT_FROM_DIR/$f" "$TMP/$f"
  done
  [ -f "$TMP/Flingport.app.zip" ] && rm -f "$TMP/Fling.app.zip"
  [ -f "$TMP/Fling" ] && [ -f "$TMP/Info.plist" ] || [ -f "$TMP/Flingport.app.zip" ] || [ -f "$TMP/Fling.app.zip" ] \
    || { echo "$FLING_PORT_FROM_DIR has neither Fling + Info.plist nor Flingport.app.zip"; exit 1; }
elif [ -n "${FLING_PORT_BUNDLED:-}" ]; then
  # FlingPort-<v>-mac.zip: the app is in the installer, only its release's signed list comes
  # from the net (a few hundred bytes), so the zip is checked against the same list as a download
  [ "$TAG" != latest ] || { echo "FLING_PORT_BUNDLED needs FLING_PORT_TAG (the release it came from)"; exit 1; }
  [ -f "$FLING_PORT_BUNDLED" ] || { echo "No app in the installer: $FLING_PORT_BUNDLED"; exit 1; }
  echo "==> Taking FlingPort ${TAG#v} from the installer"
  cp "$FLING_PORT_BUNDLED" "$TMP/Flingport.app.zip"
  if [ "${FLING_PORT_UNVERIFIED:-}" != 1 ]; then
    echo "==> Downloading the signed file list of $TAG"
    BASE="https://github.com/$REPO/releases/download/$TAG"
    { fetch "$BASE/SHA256SUMS.txt" "$TMP/SHA256SUMS.txt" && fetch "$BASE/SHA256SUMS.txt.minisig" "$TMP/SHA256SUMS.txt.minisig"; } \
      || { command -v gh >/dev/null && gh release download "$TAG" -R "$REPO" -p 'SHA256SUMS.txt' \
             -p 'SHA256SUMS.txt.minisig' -D "$TMP" --clobber 2>/dev/null; } \
      || { echo ""
           echo "Could not download the signed file list of $TAG from github.com/$REPO."
           echo "It is needed once to check the app in this installer. Check the Internet connection and try again."
           echo "Nothing was changed."; exit 1; }
  fi
else
  echo "==> Downloading release assets ($REPO @ $TAG)"
  if [ "$TAG" = latest ]; then BASE="https://github.com/$REPO/releases/latest/download"
  else BASE="https://github.com/$REPO/releases/download/$TAG"; fi
  # Public repository: plain HTTPS. Private: gh. Raw Mach-O + plist (older releases), else the zip.
  if fetch "$BASE/Fling" "$TMP/Fling" && fetch "$BASE/Info.plist" "$TMP/Info.plist"; then
    fetch "$BASE/SHA256SUMS.txt" "$TMP/SHA256SUMS.txt" || true
    fetch "$BASE/SHA256SUMS.txt.minisig" "$TMP/SHA256SUMS.txt.minisig" || true
  elif rm -f "$TMP/Fling" "$TMP/Info.plist" && { fetch "$BASE/Flingport.app.zip" "$TMP/Flingport.app.zip" \
         || { rm -f "$TMP/Flingport.app.zip"; fetch "$BASE/Fling.app.zip" "$TMP/Fling.app.zip"; }; }; then
    # newer releases ship the app only as a zip: Flingport.app.zip (until 0.8.9 Fling.app.zip)
    fetch "$BASE/SHA256SUMS.txt" "$TMP/SHA256SUMS.txt" || true
    fetch "$BASE/SHA256SUMS.txt.minisig" "$TMP/SHA256SUMS.txt.minisig" || true
  elif ! command -v gh >/dev/null; then
    echo "Could not download $BASE/Fling. If the repository is private, install GitHub CLI"
    echo "(https://cli.github.com/), run: gh auth login, and try again."
    exit 1
  elif gh release download "$TAG" -R "$REPO" -p 'Fling' -p 'Info.plist' \
         -p 'SHA256SUMS.txt' -p 'SHA256SUMS.txt.minisig' -D "$TMP" --clobber 2>/dev/null \
       && [ -f "$TMP/Fling" ]; then
    :
  elif gh release download "$TAG" -R "$REPO" -p 'Flingport.app.zip' \
         -p 'SHA256SUMS.txt' -p 'SHA256SUMS.txt.minisig' -D "$TMP" --clobber 2>/dev/null \
       && [ -f "$TMP/Flingport.app.zip" ]; then
    :
  elif gh release download "$TAG" -R "$REPO" -p 'Fling.app.zip' \
         -p 'SHA256SUMS.txt' -p 'SHA256SUMS.txt.minisig' -D "$TMP" --clobber; then
    :
  else
    echo "Could not download release assets. Check: gh auth status && gh release list -R $REPO"
    exit 1
  fi
fi

# ---------------------------------------------------------------- verify
# A verified FlingPort already installed may check the list itself: its code signature,
# its install receipt and the recorded hash of its program must all still be right.
installed_verifier() {
  local exe="$APP/Contents/MacOS/Fling" receipt="$APP/Contents/Resources/install-receipt.plist"
  [ -x "$exe" ] && [ -f "$receipt" ] && [ -f "$RECORD" ] || return 1
  grep -q -- '--verify-release' "$exe" || return 1   # a FlingPort that has the check at all
  [ "$(plutil -extract verified raw -o - "$receipt" 2>/dev/null)" = true ] || return 1
  codesign --verify --strict "$APP" 2>/dev/null || return 1
  local want got
  want="$(plutil -extract binarySHA256 raw -o - "$RECORD" 2>/dev/null)" || return 1
  got="$(shasum -a 256 "$exe" | awk '{print $1}')"
  [ -n "$want" ] && [ "$want" = "$got" ] || return 1
  "$exe" --guard-selfcheck >/dev/null 2>&1 || return 1
  echo "$exe"
}

VERSION=""
VERIFIED=false
if [ "${FLING_PORT_UNVERIFIED:-}" = 1 ]; then
  echo "==> FLING_PORT_UNVERIFIED=1: NOT checking the release signature."
  echo "    Only do this for a build you made yourself. FlingPort's guard will only report."
else
  echo "==> Checking the release signature (FlingPort release key ${RELEASE_KEY:0:12}…)"
  [ -s "$TMP/SHA256SUMS.txt" ] && [ -s "$TMP/SHA256SUMS.txt.minisig" ] \
    || refuse "the release has no signed file list (SHA256SUMS.txt + .minisig)."
  if ! command -v minisign >/dev/null && ! installed_verifier >/dev/null && command -v brew >/dev/null \
     && [ "${FLING_PORT_NO_BREW:-}" != 1 ]; then
    echo "==> Installing minisign (the signature checker) with Homebrew"
    brew install minisign >/dev/null || true
  fi
  MINISIGN="$(command -v minisign || true)"
  if [ -z "$MINISIGN" ] && ! installed_verifier >/dev/null; then
    # no Homebrew either: minisign's own build for macOS, this exact file only, not kept
    echo "==> Getting minisign (the signature checker)"
    if fetch "$MINISIGN_URL" "$TMP/minisign.zip" \
       && [ "$(shasum -a 256 "$TMP/minisign.zip" | awk '{print $1}')" = "$MINISIGN_SHA256" ] \
       && ditto -x -k "$TMP/minisign.zip" "$TMP/minisign"; then
      MINISIGN="$(find "$TMP/minisign" -type f -name minisign -print -quit)"
      [ -z "$MINISIGN" ] || chmod +x "$MINISIGN"
      "$MINISIGN" -v >/dev/null 2>&1 || MINISIGN=""
    fi
  fi
  if [ -n "$MINISIGN" ]; then
    OUT="$("$MINISIGN" -V -m "$TMP/SHA256SUMS.txt" -x "$TMP/SHA256SUMS.txt.minisig" -P "$RELEASE_KEY" 2>&1)" \
      || refuse "SHA256SUMS.txt is not signed with the Fling release key (minisign: ${OUT##*$'\n'})."
    TC="$(printf '%s\n' "$OUT" | sed -n 's/^Trusted comment: //p')"
    case "$TC" in fling-release*) ;; *) refuse "the signed list is not a FlingPort release list ($TC)." ;; esac
    VERSION="$(printf '%s\n' "$TC" | tr ' ' '\n' | sed -n 's/^version=//p')"
  elif VERIFIER="$(installed_verifier)"; then
    OUT="$("$VERIFIER" --verify-release "$TMP/SHA256SUMS.txt" "$TMP/SHA256SUMS.txt.minisig" 2>&1)" \
      || refuse "SHA256SUMS.txt is not signed with the Fling release key ($OUT)."
    VERSION="$(printf '%s\n' "$OUT" | sed -n 's/^OK version=//p')"
  else
    echo ""
    echo "Can't check the release signature: minisign is not installed and couldn't be downloaded."
    echo "Try again later, or install it (brew install minisign — https://jedisct1.github.io/minisign/) and run this again."
    exit 1
  fi
  # each downloaded file must be on the signed list with the same SHA-256
  for f in Fling Info.plist Flingport.app.zip Fling.app.zip; do
    [ -f "$TMP/$f" ] || continue
    want="$(awk -v n="$f" '{ name = $2; sub(/^\*/, "", name) } name == n { print tolower($1); exit }' "$TMP/SHA256SUMS.txt")"
    got="$(shasum -a 256 "$TMP/$f" | awk '{print $1}')"
    [ -n "$want" ] || refuse "$f is not on the signed list."
    [ "$want" = "$got" ] || refuse "$f does not match the signed list (SHA-256 $got, expected $want)."
  done
  if [ "$TAG" != latest ] && [ -n "$VERSION" ] && [ "${TAG#v}" != "$VERSION" ]; then
    refuse "you asked for $TAG, but the signed list is for version $VERSION."
  fi
  # no silent downgrade to an older (signed, but possibly vulnerable) release
  OLD="$(plutil -extract version raw -o - "$APP/Contents/Resources/install-receipt.plist" 2>/dev/null || true)"
  if [ -n "$OLD" ] && [ -n "$VERSION" ] && [ "${FLING_PORT_ALLOW_DOWNGRADE:-}" != 1 ] \
     && [ "$(printf '%s\n%s\n' "$OLD" "$VERSION" | sort -V | head -1)" = "$VERSION" ] && [ "$OLD" != "$VERSION" ]; then
    echo "Installed: $OLD, this release: $VERSION — not downgrading (FLING_PORT_ALLOW_DOWNGRADE=1 to do it anyway)."
    exit 1
  fi
  VERIFIED=true
  echo "==> OK: signed release ${VERSION:-?}, files match"
fi

ZIP="$TMP/Flingport.app.zip"; [ -f "$ZIP" ] || ZIP="$TMP/Fling.app.zip"
if [ -f "$ZIP" ]; then
  echo "==> Unpacking zip (still assembled + re-signed locally)"
  ditto -x -k "$ZIP" "$TMP/unpacked"
  # the app's own files: the widget page, the TV keyboard and helper, the browser extension
  RES="$(find "$TMP/unpacked" -type d -path '*.app/Contents/Resources' -print -quit)"
  # the remotes for the desktop (macos/DesktopWidget)
  if [ -f "${RES:-}/desktop-widget.zip" ]; then
    ditto -x -k "$RES/desktop-widget.zip" "$TMP/widget"
    rm "$RES/desktop-widget.zip"
    WIDGET="$TMP/widget/FlingportWidget.appex"
  fi
fi
if [ ! -f "$TMP/Fling" ]; then
  BIN="$(find "$TMP/unpacked" -type f -path '*/Contents/MacOS/Fling' -print -quit)"
  PLIST="$(find "$TMP/unpacked" -type f -path '*.app/Contents/Info.plist' -print -quit)"
  cp "$BIN" "$TMP/Fling"
  cp "$PLIST" "$TMP/Info.plist"
fi
RELEASE_SHA="$(shasum -a 256 "$TMP/Fling" | awk '{print $1}')"

chmod +x "$TMP/Fling"
# Strip any quarantine that sneaked in
xattr -cr "$TMP/Fling" "$TMP/Info.plist" 2>/dev/null || true

# ---------------------------------------------------------------- install
echo "==> Installing to $APP"
mkdir -p "$(dirname "$APP")"
# The new one is put together and signed beside the old one, which is replaced only when all of that worked.
NEW="$(mktemp -d "$(dirname "$APP")/.flingport-new.XXXXXX")"
B="$NEW/$(basename "$APP")"
mkdir -p "$B/Contents/MacOS" "$B/Contents/Resources"
[ -z "${RES:-}" ] || cp -R "$RES/." "$B/Contents/Resources/"
[ -z "${WIDGET:-}" ] || { mkdir -p "$B/Contents/PlugIns"; cp -R "$WIDGET" "$B/Contents/PlugIns/"; }
rm -f "$B/Contents/Resources/install-receipt.plist"       # only this script writes it, below
mv "$TMP/Fling" "$B/Contents/MacOS/Fling"
mv "$TMP/Info.plist" "$B/Contents/Info.plist"
if [ "$VERIFIED" = true ]; then
  # sealed by the signature below; tells FlingPort's guard to enforce (SECURITY.md)
  cat > "$B/Contents/Resources/install-receipt.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>verified</key><true/>
    <key>version</key><string>${VERSION}</string>
    <key>releaseSHA256</key><string>${RELEASE_SHA}</string>
    <key>installedAt</key><string>$(date -u +%Y-%m-%dT%H:%M:%SZ)</string>
</dict>
</plist>
EOF
fi
# Hardened runtime, same exceptions as macos/Fling.entitlements: microphone (voice search),
# Apple Events (reading the browser's tab).
cat > "$TMP/Fling.entitlements" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>com.apple.security.device.audio-input</key><true/>
    <key>com.apple.security.automation.apple-events</key><true/>
</dict>
</plist>
EOF
# Sign with the Mac's own "Fling Local" identity when it exists: the
# keychain then remembers "Always Allow" across updates (an ad-hoc signature
# changes with every build, so macOS asks for the TV key again each time).
SIGN_ID="$(security find-identity -p codesigning 2>/dev/null | awk '/"Fling Local"/ {print $2; exit}')"
SIGN_ID="${SIGN_ID:--}"
if [ -n "${WIDGET:-}" ]; then
  # first and on its own: a widget runs only in a sandbox (same as macos/DesktopWidget/Widget.entitlements)
  cat > "$TMP/Widget.entitlements" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>com.apple.security.app-sandbox</key><true/>
    <key>com.apple.security.network.client</key><true/>
</dict>
</plist>
EOF
  xattr -cr "$B/Contents/PlugIns" 2>/dev/null || true
  codesign --force --options runtime --entitlements "$TMP/Widget.entitlements" -s "$SIGN_ID" "$B/Contents/PlugIns/FlingportWidget.appex"
fi
codesign --force --options runtime --entitlements "$TMP/Fling.entitlements" -s "$SIGN_ID" "$B"
xattr -cr "$B" 2>/dev/null || true
codesign --verify --strict "$B"

# only the copy being replaced
pkill -f "$APP/Contents/MacOS/Fling" 2>/dev/null || true
[ ! -f "$RECORD" ] || cp -p "$RECORD" "$TMP/install.plist.old"
if [ -e "$APP" ]; then
  mv "$APP" "$NEW/old.app"
  OLD_COPY="$NEW/old.app"
fi
mv "$B" "$APP"
# macOS keeps the replaced copy's desktop widget running; the next look starts the new one
pkill -f "$APP/Contents/PlugIns/FlingportWidget.appex/Contents/MacOS/FlingportWidget" 2>/dev/null || true

# The hash of the signed program, outside the bundle (a sealed file can't hold the hash of
# what seals it). FlingPort compares it at every start.
if [ "$VERIFIED" = true ]; then
  mkdir -p "$(dirname "$RECORD")"
  cat > "$RECORD" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>binarySHA256</key><string>$(shasum -a 256 "$APP/Contents/MacOS/Fling" | awk '{print $1}')</string>
    <key>app</key><string>${APP//&/&amp;}</string>
</dict>
</plist>
EOF
  chmod 600 "$RECORD"
else
  rm -f "$RECORD"   # a record of an earlier verified install would not match this one
fi
DONE=true           # what comes now can be done later from FlingPort itself

install_catt() {
  local uv
  uv="$(command -v uv || echo "$HOME/.local/bin/uv")"
  if [ ! -x "$uv" ]; then
    echo "==> Installing uv"
    fetch https://astral.sh/uv/install.sh "$TMP/uv-install.sh" && sh "$TMP/uv-install.sh" || return 1
  fi
  echo "==> Installing catt (Cast engine)"
  "$uv" tool install catt
}
if [ ! -x "$HOME/.local/bin/catt" ] && ! command -v catt >/dev/null 2>&1; then
  install_catt || echo "catt couldn't be installed now. FlingPort works as a remote; to cast, install it later in FlingPort: Tools."
fi

if [ "${FLING_PORT_NO_LAUNCH:-}" != 1 ]; then
  echo "==> Launching"
  open "$APP"
fi
echo ""
echo "Done — look for the cast icon in the menu bar."
if [ "$VERIFIED" = true ]; then
  echo "Verified: signed release ${VERSION:-?}. FlingPort will ask once before it runs catt,"
  echo "uv or other tools that aren't signed by Apple or a known developer."
fi
echo "This is a port made with the authors' permission (CREDITS.md): original code Damion Rashford,"
echo "original repo Tatiana. Not affiliated with them."
