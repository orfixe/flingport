#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
# Builds dist/flingport_<version>-1_<arch>.deb: FlingPort in /opt/flingport with its own Python
# environment, /usr/bin/flingport, the menu entries and the icon.
#
#   linux/deb/build-deb.sh [OUT_DIR]
#
# Build it on the release it is for (Debian 12/13, Ubuntu 24.04, ...), in a clean container or VM:
#   docker run --rm -v "$PWD":/src -w /src debian:13 sh -c \
#     'apt-get update && apt-get install -y python3 python3-venv dpkg-dev && linux/deb/build-deb.sh'
# The environment holds compiled modules for that release's python3, so the package depends on that
# exact python3 version. Build needs: python3 (3.10+), python3-venv or uv, dpkg-deb, network (PyPI).
#
# What comes from where:
#   Debian:  python3, PyQt6 (python3-pyqt6), lz4, and recommended dbus / gi (KDE notifications, the
#            Bluetooth remote), adb, scrcpy, parecord, xprop, Qt's WebP plugin, notify-send
#   bundled: catt (+ pychromecast, zeroconf, ...), androidtvremote2, pyytlounge and what they
#            need (not packaged by Debian), from PyPI into /opt/flingport/venv
set -euo pipefail
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
VER="$(sed -n 's/^VERSION = "\(.*\)"/\1/p' "$REPO/desktop/fling_app.py")"
OUT="${1:-$REPO/dist}"
REV="${DEB_REVISION:-1}"
SYSPY="${SYSPY:-/usr/bin/python3}"
OPT=/opt/flingport

command -v dpkg-deb >/dev/null || { echo "build-deb.sh: dpkg-deb is needed (a Debian / Ubuntu system)" >&2; exit 1; }
"$SYSPY" -c 'import sys; sys.exit(sys.version_info < (3, 10))' || { echo "build-deb.sh: $SYSPY must be Python 3.10+" >&2; exit 1; }
ARCH="$(dpkg --print-architecture)"
PYV="$("$SYSPY" -c 'import sys; print("%d.%d" % sys.version_info[:2])')"
PYNEXT="$("$SYSPY" -c 'import sys; print("%d.%d" % (sys.version_info[0], sys.version_info[1] + 1))')"

WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
ROOT="$WORK/flingport_${VER}-${REV}_$ARCH"
STAGE="$WORK/stage"
"$REPO/linux/stage-app.sh" "$STAGE" >/dev/null

# ---------------------------------------------------------------- files
mkdir -p "$ROOT$OPT" "$ROOT/usr/bin" "$ROOT/usr/share/applications" "$ROOT/usr/share/metainfo" \
         "$ROOT/usr/share/icons/hicolor/64x64/apps" "$ROOT/usr/share/icons/hicolor/128x128/apps" \
         "$ROOT/usr/share/doc/flingport" "$ROOT/DEBIAN"
cp -r "$STAGE/app" "$STAGE/bin" "$ROOT$OPT/"
install -m 755 "$REPO/linux/deb/flingport" "$ROOT/usr/bin/flingport"
install -m 644 "$STAGE/share/flingport.desktop" "$STAGE/share/flingport-cast-tab.desktop" "$ROOT/usr/share/applications/"
install -m 644 "$STAGE/share/io.github.orfixe.flingport.metainfo.xml" "$ROOT/usr/share/metainfo/"
install -m 644 "$STAGE/share/flingport-64.png" "$ROOT/usr/share/icons/hicolor/64x64/apps/flingport.png"
install -m 644 "$STAGE/share/flingport-128.png" "$ROOT/usr/share/icons/hicolor/128x128/apps/flingport.png"
install -m 644 "$STAGE"/doc/* "$ROOT/usr/share/doc/flingport/"
sed -i 's/\r$//' "$ROOT/usr/bin/flingport"

# ---------------------------------------------------------------- the Python environment
# Made where it will live inside the package tree, then every path to the build folder in it is
# rewritten to /opt/flingport/venv. --system-site-packages: PyQt6, lz4, dbus and gi from Debian;
# everything in the requirements is installed into the venv even if the build system has it,
# so the package doesn't depend on what happened to be installed here.
V="$ROOT$OPT/venv"
req=(-r "$REPO/linux/requirements.txt" catt)
if command -v uv >/dev/null; then
    uv venv -q --system-site-packages --python "$SYSPY" "$V"
    uv pip install -q --python "$V/bin/python" --reinstall --no-compile "${req[@]}"
else
    "$SYSPY" -m venv --system-site-packages "$V"
    "$V/bin/python" -m pip install -q --disable-pip-version-check --no-compile --ignore-installed "${req[@]}"
    "$V/bin/python" -m pip uninstall -q -y pip           # not needed to run FlingPort
fi
for f in "$V"/bin/*; do
    [[ -f $f && ! -L $f ]] || continue
    grep -Iq . "$f" && sed -i "s|$V|$OPT/venv|g" "$f"         # text: scripts' #! lines, activate*
done
sed -i "s|$V|$OPT/venv|g" "$V/pyvenv.cfg"
find "$V" -depth -type d -name __pycache__ -exec rm -rf {} +
# the python the venv runs must be the system's (the package depends on it), never the build folder
py_link="$(readlink "$V/bin/python")"
case "$py_link" in /*) ;; *) py_link="$(readlink -f "$V/bin/python")" ;; esac
[[ $py_link == "$ROOT"* ]] && { echo "build-deb.sh: the venv's python points into the build folder: $py_link" >&2; exit 1; }
if left="$(grep -rIl --exclude-dir=__pycache__ -- "$ROOT" "$ROOT$OPT")"; then
    echo "build-deb.sh: still pointing at the build folder:" >&2; echo "$left" >&2; exit 1
fi
"$V/bin/python" -B -c 'import catt, androidtvremote2, pyytlounge' \
    || { echo "build-deb.sh: the environment does not import" >&2; exit 1; }
# licences of the bundled Python packages travel inside their *.dist-info folders
find "$ROOT$OPT" -type d -exec chmod 755 {} +
find "$ROOT$OPT/app" "$ROOT$OPT/venv/lib" -type f -exec chmod 644 {} +

# ---------------------------------------------------------------- copyright, control, scripts
cat > "$ROOT/usr/share/doc/flingport/copyright" <<COPY
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: FlingPort
Source: https://github.com/orfixe/flingport

Files: *
Copyright: 2026 orfixe and the Fling port contributors
License: MIT
Comment: Port of Fling by Damion Rashford and Tatiana, with their permission (NOTICE, CREDITS.md).
 Third-party files and their licences: THIRD-PARTY-NOTICES.md in this folder, /opt/flingport/app/mm/licenses,
 and the *.dist-info folders of the Python packages in /opt/flingport/venv/lib.

License: MIT
$(sed 's/^$/./; s/^/ /' "$STAGE/doc/LICENSE")
COPY
gzip -9n -c > "$ROOT/usr/share/doc/flingport/changelog.gz" <<LOG
flingport ($VER-$REV) unstable; urgency=medium

  * FlingPort $VER: https://github.com/orfixe/flingport/releases/tag/v$VER

 -- orfixe <125304125+orfixe@users.noreply.github.com>  $(date -R -d "@${SOURCE_DATE_EPOCH:-$(git -C "$REPO" log -1 --format=%ct 2>/dev/null || date +%s)}")
LOG
install -m 755 "$REPO/linux/deb/postinst" "$REPO/linux/deb/prerm" "$ROOT/DEBIAN/"
sed -i 's/\r$//' "$ROOT/DEBIAN/postinst" "$ROOT/DEBIAN/prerm"
SIZE="$(du -sk --exclude=DEBIAN "$ROOT" | cut -f1)"
cat > "$ROOT/DEBIAN/control" <<CTL
Package: flingport
Version: $VER-$REV
Architecture: $ARCH
Maintainer: orfixe <125304125+orfixe@users.noreply.github.com>
Installed-Size: $SIZE
Depends: python3 (>= $PYV), python3 (<< $PYNEXT), python3-pyqt6, python3-lz4
Recommends: python3-dbus, python3-gi, adb, scrcpy, pulseaudio-utils, x11-utils, qt6-image-formats-plugins, libnotify-bin
Section: video
Priority: optional
Homepage: https://github.com/orfixe/flingport
Description: Cast to Chromecast / Google TV and control the TV
 A tray app that sends links, files and browser tabs to a Chromecast or
 Google TV and works as the TV's remote: keys, text input, volume, the TV's
 apps and a live picture of the TV screen over ADB.
 .
 A port of Fling by Damion Rashford and Tatiana, with their permission.
 The package bundles catt, androidtvremote2 and pyytlounge in
 /opt/flingport/venv.
CTL

mkdir -p "$OUT"
DEB="$OUT/flingport_${VER}-${REV}_$ARCH.deb"
dpkg-deb --root-owner-group -Zxz --build "$ROOT" "$DEB" >/dev/null
echo "$DEB"
sha256sum "$DEB"
