#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
# Build the Safari version of the FlingPort extension (run on a Mac with Xcode 15+).
#
#   ./extension/safari/build-safari.sh
#
# 1. builds extension/dist/safari with build.py
# 2. wraps it into an Xcode project (Safari extensions ship inside a small macOS app)
# 3. builds that app unsigned into extension/dist/safari-app/
#
# Then: open the app once, Safari → Settings → Advanced → "Show features for web
# developers", Develop → "Allow Unsigned Extensions", Settings → Extensions → enable FlingPort.
# The extension needs the FlingPort desktop app (python desktop/fling_app.py) running on the Mac.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
EXT="$HERE/.."
python3 "$EXT/build.py" safari
OUT="$EXT/dist/safari-xcode"
APP_NAME="FlingPort"
rm -rf "$OUT"
xcrun safari-web-extension-converter "$EXT/dist/safari" \
  --project-location "$OUT" --app-name "$APP_NAME" \
  --bundle-identifier "io.github.orfixe.fling" \
  --macos-only --swift --no-open --no-prompt --force
cd "$OUT/$APP_NAME"
# The converter names the app's bundle id after the app (io.github.orfixe.FlingPort) and the
# extension's after --bundle-identifier (io.github.orfixe.fling.Extension): Xcode then refuses the
# build, "Embedded binary's bundle identifier is not prefixed with the parent app's". The app keeps
# the id asked for above, whatever it is called. Xcode 15/16 write project.pbxproj, Xcode 27 project.xcproj.
BUNDLE_ID="io.github.orfixe.fling"
for f in "$APP_NAME.xcodeproj/project.pbxproj" "$APP_NAME.xcodeproj/project.xcproj"; do
  [ -f "$f" ] || continue
  sed -i '' -E "s/io\.github\.orfixe\.$APP_NAME([\";])/$BUNDLE_ID\1/g" "$f"
  grep -q "$BUNDLE_ID[\";]" "$f" || { echo "the app's bundle id was not set in $f"; exit 1; }
done
# the extension's own version (manifest.json), not the converter's 1.0
VERSION="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["version"])' "$EXT/dist/safari/manifest.json")"
LOG="$EXT/dist/safari-build.log"
xcodebuild -scheme "$APP_NAME" -configuration Release \
  CODE_SIGN_IDENTITY="-" CODE_SIGNING_REQUIRED=NO \
  MARKETING_VERSION="$VERSION" CURRENT_PROJECT_VERSION="$VERSION" \
  -derivedDataPath "$EXT/dist/safari-build" build > "$LOG" 2>&1 \
  || { grep -E -A4 "error:" "$LOG" || tail -30 "$LOG"; echo "the Safari build failed, the whole log: $LOG"; exit 1; }
tail -3 "$LOG"
mkdir -p "$EXT/dist/safari-app"
rm -rf "$EXT/dist/safari-app/$APP_NAME.app"
cp -R "$EXT/dist/safari-build/Build/Products/Release/$APP_NAME.app" "$EXT/dist/safari-app/"
echo "==> $EXT/dist/safari-app/$APP_NAME.app"
