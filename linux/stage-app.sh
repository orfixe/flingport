#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
# Puts FlingPort's own files for a Linux package into a folder: used by linux/deb/build-deb.sh,
# linux/make-appimage.sh and the AUR PKGBUILD. The same set as the .run (make-run.sh):
#   DIR/app/       desktop/*.py (comments stripped), bt_remote.py, mm/, tv-icons.dex, tv-agent.apk,
#                  tv_adb_howto.webp, tv_adb_howto_en.webp (from android/res/raw)
#                  extension/ (the browser extension: chrome/ for "Load unpacked", the Firefox zip)
#   DIR/bin/       fling, fling-tui (the launchers; a package points them at its app and Python)
#   DIR/share/     icons (16 to 128 and 512 px), flingport.desktop + flingport-cast-tab.desktop, the AppStream metainfo
#   DIR/doc/       LICENSE, NOTICE, CREDITS.md, THIRD-PARTY-NOTICES.md
#   stage-app.sh DIR
# tv-icons.dex and tv-agent.apk come from android/assets (committed release builds of
# android/tvtool and android/tvagent).
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
DIR="${1:?usage: stage-app.sh DIR}"
mkdir -p "$DIR"/{app,bin,share,doc}
DIR="$(cd "$DIR" && pwd)"

PY=; for c in python3 python py; do "$c" -c "" >/dev/null 2>&1 && { PY=$c; break; }; done
[ -n "$PY" ] || { echo "stage-app.sh: no Python found" >&2; exit 1; }

cp "$REPO"/desktop/*.py "$DIR/app/"
if [[ -f "$REPO/desktop/fling_i18n_packs.py" ]]; then
    mkdir -p "$DIR/app/i18n"
    for f in "$REPO"/desktop/i18n/*.json; do
        [[ "$(basename "$f")" == _* ]] && continue
        install -m 644 "$f" "$DIR/app/i18n/"
    done
fi
"$PY" "$REPO/tools/strip_comments.py" "$DIR"/app/*.py >/dev/null   # as in the .run: code without the notes
cp "$REPO/linux/bt_remote.py" "$DIR/app/"
rm -rf "$DIR/app/mm"
cp -r "$REPO/desktop/mm" "$DIR/app/mm"
cp "$REPO/android/assets/tv-icons.dex" "$REPO/android/assets/tv-agent.apk" \
   "$REPO"/android/res/raw/tv_adb_howto{,_en}.webp "$DIR/app/"
# the browser extension, as in the .run: the folder for "Load unpacked" and the Firefox zip
"$PY" "$REPO/extension/build.py" chrome firefox >/dev/null
rm -rf "$DIR/app/extension"
mkdir -p "$DIR/app/extension"
cp -r "$REPO/extension/dist/chrome" "$DIR/app/extension/"
cp "$REPO"/extension/dist/fling-firefox-*.zip "$DIR/app/extension/"
cp "$REPO/linux/fling" "$REPO/linux/fling-tui" "$DIR/bin/"
# icons/ is a hicolor tree: a package copies it to /usr/share/icons
for n in 16 32 48 64 96 128 512; do
    f="$REPO/extension/src/icons/fling-$n.png"; [[ $n != 512 ]] || f="$REPO/docs/screenshots/logo.png"
    install -D -m 644 "$f" "$DIR/share/icons/hicolor/${n}x$n/apps/flingport.png"
done
cp "$REPO/linux/io.github.orfixe.flingport.metainfo.xml" "$REPO"/linux/flingport{,-cast-tab}.desktop "$DIR/share/"
cp "$REPO"/{LICENSE,NOTICE,CREDITS.md,THIRD-PARTY-NOTICES.md} "$DIR/doc/"

# a Windows checkout (core.autocrlf) has CRLF: the scripts would not run
find "$DIR" -type f \( -name '*.py' -o -name '*.md' -o -name '*.xml' -o -name '*.desktop' -o -name LICENSE -o -name NOTICE \
     -o -name fling -o -name fling-tui \) -exec sed -i 's/\r$//' {} +
find "$DIR" -type d -exec chmod 755 {} +
find "$DIR" -type f -exec chmod 644 {} +
chmod 755 "$DIR"/bin/*
echo "$DIR"
