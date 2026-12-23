#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
# Builds the desktop remotes (macos/DesktopWidget) into <app>/Contents/PlugIns, unsigned.
#   build-widget.sh <Flingport.app>
# Needs full Xcode: the buttons need the App Intents metadata, whose tool the Command Line Tools
# don't have. Without it the app is built without the widgets, and that is said.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP="$1"
if ! TOOL="$(xcrun -f appintentsmetadataprocessor 2>/dev/null)"; then
  echo "WARNING: no full Xcode here: the app is built WITHOUT the desktop widgets"
  exit 0
fi
W="$(mktemp -d)"; trap 'rm -rf "$W"' EXIT
SDK="$(xcrun --sdk macosx --show-sdk-path)"
NAME=FlingportWidget
X="$APP/Contents/PlugIns/$NAME.appex/Contents"
rm -rf "$APP/Contents/PlugIns/$NAME.appex"
mkdir -p "$X/MacOS" "$X/Resources"
SRC=("$ROOT"/macos/DesktopWidget/*.swift "$ROOT/macos/Sources/FlingKit/DeskRemote.swift" "$ROOT/macos/Sources/FlingKit/SafeJSON.swift")
echo '["AppIntent","EntityQuery","AppEntity","TransientEntity","AppEnum","AppShortcutProviding","AppShortcutsProvider","AnyResolverProviding","AppIntentsPackage","DynamicOptionsProvider","_IntentValueRepresentable","_AssistantIntentsProvider","_GenerativeFunctionExtractable","IntentValueQuery","Resolver"]' > "$W/protocols.json"
for arch in arm64 x86_64; do
  xcrun swiftc -parse-as-library -application-extension -swift-version 5 -O -wmo -module-name "$NAME" \
    -target "$arch-apple-macosx14.0" -sdk "$SDK" -emit-const-values-path "$W/$arch.swiftconstvalues" \
    -Xfrontend -const-gather-protocols-file -Xfrontend "$W/protocols.json" -c "${SRC[@]}" -o "$W/$arch.o"
  xcrun swiftc -application-extension -target "$arch-apple-macosx14.0" -sdk "$SDK" "$W/$arch.o" -o "$W/$arch" \
    -Xlinker -e -Xlinker _NSExtensionMain
done
lipo -create "$W/arm64" "$W/x86_64" -output "$X/MacOS/$NAME"
printf '%s\n' "${SRC[@]}" > "$W/sources"
echo "$W/arm64.swiftconstvalues" > "$W/values"
"$TOOL" --output "$X/Resources" --toolchain-dir "$(xcode-select -p)/Toolchains/XcodeDefault.xctoolchain" \
  --module-name "$NAME" --sdk-root "$SDK" --xcode-version "$(xcodebuild -version | awk '/Build/ {print $3}')" \
  --platform-family macOS --deployment-target 14.0 --target-triple arm64-apple-macosx14.0 \
  --source-file-list "$W/sources" --swift-const-vals-list "$W/values" --force > "$W/log" 2>&1 || { cat "$W/log"; exit 1; }
# without it the widgets show, but their buttons do nothing
grep -q RemoteKey "$X/Resources/Metadata.appintents/extract.actionsdata" || { cat "$W/log"; echo "the buttons' metadata is missing"; exit 1; }
cp -R "$ROOT"/macos/DesktopWidget/*.lproj "$X/Resources/"
cp "$ROOT/macos/DesktopWidget/"*.ttf "$X/Resources/"
cp "$ROOT/macos/DesktopWidget/Info.plist" "$X/Info.plist"
for k in CFBundleShortVersionString CFBundleVersion; do
  plutil -replace "$k" -string "$(plutil -extract "$k" raw -o - "$ROOT/macos/Info.plist")" "$X/Info.plist"
done
echo "built: $X"
