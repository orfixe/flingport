#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# For a release with files built on this Mac (windows/release.ps1 -MacDir): shows the commit and a code
# made of the version, the commit and both files. The maintainer reads them here and types them on the PC
# that signs, so files swapped on the way (a share, a stick, a cloud folder) are not signed.
# Run it right after macos/build.sh and macos/build-installer.sh, on the Mac that built them.
set -euo pipefail
ROOT="${FLING_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}"
OUT="$ROOT/macos/dist"
sum() { if command -v shasum >/dev/null; then shasum -a 256; else sha256sum; fi | cut -c1-64; }

[ -z "$(git -C "$ROOT" status --porcelain)" ] || { echo "uncommitted or stray files here: commit or remove them, build again" >&2; exit 1; }
SHA="$(git -C "$ROOT" rev-parse HEAD)"
# build.sh wrote down what it started from: a commit made after the build is not the one inside the files
[ "$(cat "$OUT/commit.txt" 2>/dev/null)" = "$SHA" ] || { echo "the files in macos/dist are not a clean build of this commit: run build.sh and build-installer.sh again" >&2; exit 1; }
VER="$(sed -n 's/.*<key>CFBundleShortVersionString<\/key> *<string>\([^<]*\)<.*/\1/p' "$ROOT/macos/Info.plist")"
APP="$OUT/Fling.app.zip"
INST="$OUT/Flingport-$VER-mac.zip"
for f in "$APP" "$INST"; do [ -f "$f" ] || { echo "no $f" >&2; exit 1; }; done
CODE="$(printf 'flingport-mac %s %s %s %s\n' "$VER" "$SHA" "$(sum <"$APP")" "$(sum <"$INST")" | sum | cut -c1-24)"
echo "-MacCommit $SHA -MacCode $(echo "$CODE" | sed 's/..../&-/g; s/-$//')"
