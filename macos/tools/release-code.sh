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

# What a build leaves inside: the folder it was made in, and with it the login name. Every file is looked at, and
# every archive in it (the app is in the installer, the widget and the TV's helper are in the app).
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
IN=0
unpack() {      # an archive that doesn't open can't be vouched for
  local f d
  while IFS= read -r -d '' f; do
    [ "$(LC_ALL=C head -c 4 "$f" | od -An -tx1 | tr -d ' \n')" = 504b0304 ] || continue
    IN=$((IN + 1)); d="$T/$IN"; mkdir "$d"
    # ditto keeps the links, but can't read an APK
    { command -v ditto && ditto -xk "$f" "$d"; } >/dev/null 2>&1 || unzip -q -o "$f" -d "$d" </dev/null >/dev/null 2>&1 || [ $? -eq 1 ] ||
      "${PYTHON:-python3}" -c 'import sys, zipfile; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])' "$f" "$d" </dev/null >/dev/null 2>&1 || { echo "can't look into ${f##*/}" >&2; exit 1; }
    unpack "$d"
  done < <(find "$1" -type f -print0)
}
mkdir "$T/0"; cp "$APP" "$INST" "$T/0/"
unpack "$T/0"
FOUND="$(find "$T" \( -type f -o -type l \) -print0 | LC_ALL=C perl -0ne '
  chomp; my $f = $_; my $d;
  if (-l $f) { $d = readlink $f } else { open(my $h, "<:raw", $f) or die "no $f\n"; local $/; $d = <$h> // "" }
  my $say = sub { my $n = shift; return if $n =~ /^(Shared|runner)$/; (my $s = $f) =~ s{.*/}{}; print "$s: /Users/$n\n" };
  $say->($1) while $d =~ m{/Users/([\w.\-\x80-\xff]+)}g;
  while ($d =~ m{/\0U\0s\0e\0r\0s\0/\0((?:[\w.\-]\0)+)}g) { (my $n = $1) =~ tr/\0//d; $say->($n) }')"
[ -z "$FOUND" ] || { echo "a home folder's name is inside: build in /Users/Shared (HOME and TMPDIR there too)" >&2; sort <<<"$FOUND" | uniq -c | head -5 >&2; exit 1; }

CODE="$(printf 'flingport-mac %s %s %s %s\n' "$VER" "$SHA" "$(sum <"$APP")" "$(sum <"$INST")" | sum | cut -c1-24)"
echo "-MacCommit $SHA -MacCode $(echo "$CODE" | sed 's/..../&-/g; s/-$//')"
