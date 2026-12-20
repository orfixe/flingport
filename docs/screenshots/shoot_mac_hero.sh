#!/bin/bash
# SPDX-License-Identifier: MIT
# The Mac panel for hero.gif: one PNG per desktop theme (desktop/fling_themes.py PRESETS), into
# docs/screenshots/.hero-gif/mac/<theme>.png, English, demo data, 2x.
#
#   docs/screenshots/shoot_mac_hero.sh            # builds with macos/build.sh, then shoots
#   SKIP_BUILD=1 docs/screenshots/shoot_mac_hero.sh
#
# macOS has no such presets: like the phone (make_hero_gif.py PHONE), each theme takes the nearest
# Mac look — light or dark, and the nearest system accent colour (-AppleAccentColor for the shooting
# process only; the Mac's own setting is not touched). Same isolation as shoot_mac.sh.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
OUT="$HERE/.hero-gif/mac"
ID="app.orfixe.flingport.shots"
# theme  look  accent (system: 1 orange, 3 green, 4 blue, 5 purple)
MAC_LOOKS="
dark     dark  4
midnight dark  4
oled     dark  4
nord     dark  4
mocha    dark  5
forest   dark  3
light    light 4
frost    light 4
paper    light 1
latte    light 5
sage     light 3
"
[ "${SKIP_BUILD:-}" = 1 ] || "$ROOT/macos/build.sh" >/dev/null
mkdir -p "$OUT"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"; defaults delete "$ID" >/dev/null 2>&1 || true' EXIT
cp -R "$ROOT/macos/dist/Fling.app" "$TMP/Shots.app"
/usr/libexec/PlistBuddy -c "Set :CFBundleIdentifier $ID" "$TMP/Shots.app/Contents/Info.plist"
codesign --force --deep -s - "$TMP/Shots.app" >/dev/null 2>&1
BIN="$TMP/Shots.app/Contents/MacOS/$(/usr/libexec/PlistBuddy -c 'Print :CFBundleExecutable' "$TMP/Shots.app/Contents/Info.plist")"
echo "$MAC_LOOKS" | while read -r theme look accent; do
  [ -n "$theme" ] || continue
  defaults delete "$ID" >/dev/null 2>&1 || true
  FLING_SHOT_THEME=$look FLING_SHOT_PANEL=$theme "$BIN" --shots "$OUT" -lang en -AppleAccentColor "$accent" 2>/dev/null
done
