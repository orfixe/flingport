#!/bin/bash
# SPDX-License-Identifier: MIT
# The README's Mac pictures, from the real views, on demo data (macos/Sources/Fling/ShotHarness.swift).
#
#   docs/screenshots/shoot_mac.sh            # builds with macos/build.sh, then shoots
#   SKIP_BUILD=1 docs/screenshots/shoot_mac.sh
#
# Drawn off screen, so nothing from the desktop gets in. The copy that shoots has its own bundle
# id: the installed Flingport's settings and keychain are never read, and its settings are
# deleted afterwards. Out: mac-panel / mac-shortcuts / mac-key-styles -{en,ru}[-light].png, mac-keyboard-{en,ru}.gif
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
ID="app.orfixe.flingport.shots"
[ "${SKIP_BUILD:-}" = 1 ] || "$ROOT/macos/build.sh" >/dev/null
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"; defaults delete "$ID" >/dev/null 2>&1 || true' EXIT
cp -R "$ROOT/macos/dist/Fling.app" "$TMP/Shots.app"
/usr/libexec/PlistBuddy -c "Set :CFBundleIdentifier $ID" "$TMP/Shots.app/Contents/Info.plist"
codesign --force --deep -s - "$TMP/Shots.app" >/dev/null 2>&1
BIN="$TMP/Shots.app/Contents/MacOS/$(/usr/libexec/PlistBuddy -c 'Print :CFBundleExecutable' "$TMP/Shots.app/Contents/Info.plist")"
for lang in en ru; do
  for theme in dark light; do
    defaults delete "$ID" >/dev/null 2>&1 || true
    FLING_SHOT_THEME=$theme "$BIN" --shots "$HERE" -lang "$lang"
  done
done
# the film behind "?" beside the Keyboard switch: mac-keyboard-{en,ru}.gif (needs ffmpeg)
for lang in en ru; do
  mkdir "$TMP/$lang"
  FLING_SHOT_KEYS=1 "$BIN" --shots "$TMP/$lang" -lang "$lang"
  ffmpeg -v error -y -framerate 20 -i "$TMP/$lang/keys-%03d.png" -vf "split[a][b];[a]palettegen=max_colors=160:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle" "$HERE/mac-keyboard-$lang.gif"
done
# the style samples are eight remotes: half size keeps them near the other PNGs
for f in "$HERE"/mac-key-styles-*.png; do sips --resampleWidth 1600 "$f" >/dev/null; done
