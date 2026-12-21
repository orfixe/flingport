#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
# Builds dist/Flingport-<version>-<arch>.AppImage: one file that runs on most Linux desktops
# without installing anything. Inside: a relocatable CPython (python-build-standalone, fetched by
# uv), PyQt6, lz4, catt, androidtvremote2, pyytlounge from PyPI, and FlingPort's own files.
#
#   linux/make-appimage.sh [OUT_DIR]          needs: bash, uv, network; appimagetool is fetched
#   APPIMAGETOOL=/path/to/appimagetool  ...   use this appimagetool
#   NO_APPIMAGETOOL=1 linux/make-appimage.sh  stop at the AppDir (dist/Flingport.AppDir), e.g. to test it
#   PYVER=3.13 (default)
#
# Build on the oldest system it should run on (glibc), in a container: python-build-standalone and
# the PyQt6 wheels need glibc 2.28+ / 2.35+ (PyQt6-Qt6 6.8+). Not bundled, taken from the system:
# the graphics libraries Qt needs (libEGL, libGL, libxkbcommon, libxcb-cursor0, fontconfig), and the
# optional dbus / gi modules (KDE notifications, the Bluetooth remote run by /usr/bin/python3).
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
VER="$(sed -n 's/^VERSION = "\(.*\)"/\1/p' "$REPO/desktop/fling_app.py")"
OUT="${1:-$REPO/dist}"
ARCH="${ARCH:-$(uname -m)}"
PYVER="${PYVER:-3.13}"
case $ARCH in x86_64|aarch64) ;; *) echo "make-appimage.sh: unsupported architecture $ARCH" >&2; exit 1 ;; esac
UV="$(command -v uv || true)"
[[ -n $UV ]] || { echo "make-appimage.sh: needs uv (https://docs.astral.sh/uv/)" >&2; exit 1; }

WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
mkdir -p "$OUT"
APPDIR="$OUT/Flingport.AppDir"
rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/share/flingport" "$APPDIR/usr/share/applications" "$APPDIR/usr/share/metainfo" \
         "$APPDIR/usr/share/icons/hicolor/64x64/apps" "$APPDIR/usr/share/icons/hicolor/128x128/apps" \
         "$APPDIR/usr/share/doc/flingport"

# ---------------------------------------------------------------- Python
echo "==> CPython $PYVER (python-build-standalone)"
UV_PYTHON_INSTALL_DIR="$WORK/pythons" UV_PYTHON_BIN_DIR="$WORK/pybin" \
    "$UV" python install -q --no-cache "cpython-$PYVER-linux-$ARCH-gnu"
src="$(ls -d "$WORK"/pythons/cpython-"$PYVER".*-linux-"$ARCH"-gnu 2>/dev/null | head -n 1)"
[[ -d $src ]] || { echo "make-appimage.sh: CPython $PYVER was not installed" >&2; exit 1; }
cp -a "$src" "$APPDIR/usr/python"
PY="$APPDIR/usr/python/bin/python3"
stdlib="$APPDIR/usr/python/lib/python$PYVER"
rm -f "$stdlib/EXTERNALLY-MANAGED"                      # this Python is the image's own
# not needed by FlingPort: tests, IDLE, Tk, the C headers
rm -rf "$stdlib/test" "$stdlib/idlelib" "$stdlib/tkinter" "$stdlib/turtledemo" "$stdlib"/lib-dynload/_tkinter* \
       "$APPDIR/usr/python/lib"/{tcl,tk,itcl,thread}* "$APPDIR/usr/python/include" "$APPDIR/usr/python/share"

echo "==> Python packages"
"$UV" pip install -q --no-cache --python "$PY" --break-system-packages \
    -r "$REPO/linux/requirements.txt" catt "PyQt6>=6.6" "lz4>=4"
# console scripts (catt) carry the build folder in their #! line: make them start the Python
# next to them wherever the image is mounted
for f in "$APPDIR"/usr/python/bin/*; do
    [[ -f $f && ! -L $f ]] || continue
    head -n 1 "$f" | grep -q "^#!$APPDIR" || continue
    { printf '#!/bin/sh\n'
      printf "'''exec' \"\$(dirname -- \"\$(readlink -f -- \"\$0\")\")/python3\" \"\$0\" \"\$@\"\n"
      printf "' '''\n"
      tail -n +2 "$f"; } > "$f.new"
    chmod 755 "$f.new"; mv "$f.new" "$f"
done
"$PY" -B -c 'import catt, androidtvremote2, pyytlounge, lz4.block, PyQt6.QtCore' \
    || { echo "make-appimage.sh: the bundled Python does not import Flingport's packages" >&2; exit 1; }
[[ -x $APPDIR/usr/python/bin/catt ]] || { echo "make-appimage.sh: no catt command" >&2; exit 1; }

# ---------------------------------------------------------------- FlingPort
echo "==> FlingPort $VER"
"$REPO/linux/stage-app.sh" "$WORK/stage" >/dev/null
cp -r "$WORK/stage/app" "$APPDIR/usr/share/flingport/app"
mkdir -p "$APPDIR/usr/bin"
install -m 755 "$WORK/stage/bin/fling" "$WORK/stage/bin/fling-tui" "$APPDIR/usr/bin/"
install -m 755 "$REPO/linux/appimage/AppRun" "$APPDIR/AppRun"
sed -i 's/\r$//' "$APPDIR/AppRun"
install -m 644 "$WORK/stage/share/flingport.desktop" "$WORK/stage/share/flingport-cast-tab.desktop" "$APPDIR/usr/share/applications/"
install -m 644 "$WORK/stage/share/flingport.desktop" "$APPDIR/flingport.desktop"
install -m 644 "$WORK/stage/share/io.github.orfixe.flingport.metainfo.xml" \
               "$APPDIR/usr/share/metainfo/io.github.orfixe.flingport.appdata.xml"
install -m 644 "$WORK/stage/share/flingport-64.png" "$APPDIR/usr/share/icons/hicolor/64x64/apps/flingport.png"
install -m 644 "$WORK/stage/share/flingport-128.png" "$APPDIR/usr/share/icons/hicolor/128x128/apps/flingport.png"
install -m 644 "$WORK/stage/share/flingport-128.png" "$APPDIR/flingport.png"
ln -sf flingport.png "$APPDIR/.DirIcon"
install -m 644 "$WORK/stage"/doc/* "$APPDIR/usr/share/doc/flingport/"

# compiled once here: the image is read-only, Python could not cache them at run time
"$PY" -m compileall -q -j 0 -s "$APPDIR" -p / "$APPDIR/usr/share/flingport/app" "$APPDIR/usr/python/lib" >/dev/null || true

if [[ -n ${NO_APPIMAGETOOL:-} ]]; then
    echo "$APPDIR"
    exit 0
fi

# ---------------------------------------------------------------- the AppImage
TOOL="${APPIMAGETOOL:-$(command -v appimagetool || true)}"
if [[ -z $TOOL ]]; then
    echo "==> appimagetool (github.com/AppImage/appimagetool, continuous)"
    TOOL="$WORK/appimagetool"
    curl -fL --retry 3 -o "$TOOL" \
        "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-$(uname -m).AppImage"
    chmod 755 "$TOOL"
fi
IMG="$OUT/Flingport-$VER-$ARCH.AppImage"
# APPIMAGE_EXTRACT_AND_RUN: works in containers without FUSE. -u: AppImageUpdate / zsync updates
# from the GitHub releases (appimagetool also writes $IMG.zsync: upload it with the image).
APPIMAGE_EXTRACT_AND_RUN=1 ARCH="$ARCH" "$TOOL" --no-appstream \
    -u "gh-releases-zsync|orfixe|flingport|latest|Flingport-*-$ARCH.AppImage.zsync" \
    "$APPDIR" "$IMG"
rm -rf "$APPDIR"
echo "$IMG"
sha256sum "$IMG"
