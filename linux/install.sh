#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
# Installs FlingPort for Linux into ~/.local. Works from a git checkout and from the unpacked
# Fling-Setup-<version>-linux.run (same layout: linux/ next to desktop/).
#   ./install.sh                 install / update
#   ./install.sh --no-system     never ask for a password (skip the optional system packages)
#   ./install.sh --uninstall
#
# No root is needed. PyQt6 and lz4 come from the system if it has them, otherwise from PyPI
# into FlingPort's own venv; adb and scrcpy from the system, otherwise FlingPort downloads the official
# builds and checks their checksums. Only D-Bus / PyGObject (KDE notifications, the Bluetooth
# remote) are system-only: they are offered with sudo / pkexec and skipped if declined.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
SRC="$(cd "$HERE/.." && pwd)"
DATA="$HOME/.local/share/fling"
BIN="$HOME/.local/bin"
APPS="$HOME/.local/share/applications"
ICONS="$HOME/.local/share/icons/hicolor/64x64/apps"
SYSTEM=1
for a in "$@"; do
    case "$a" in
        --no-system) SYSTEM=0 ;;
        --uninstall) ;;
        -h|--help) sed -n 5,14p "$0"; exit 0 ;;
        *) echo "unknown option: $a" >&2; exit 2 ;;
    esac
done

say()  { printf '\033[1;36m==>\033[0m %s\n' "$*"; }
note() { printf '    %s\n' "$*"; }
warn() { printf '\033[1;33m    ! %s\033[0m\n' "$*"; }
trap 'echo; echo "The installation stopped at line $LINENO: $BASH_COMMAND"; echo "Please report it with the text above: https://github.com/orfixe/flingport/issues"' ERR

if [[ " $* " == *" --uninstall "* ]]; then
    "$BIN/fling" quit 2>/dev/null || true
    rm -rf "$DATA" "$BIN/fling" "$BIN/fling-tui" "$APPS/fling.desktop" "$APPS/fling-tui.desktop" \
           "$APPS/fling-cast-tab.desktop" "$HOME/.config/autostart/fling.desktop" "$ICONS/fling.png"
    command -v uv >/dev/null && uv tool uninstall catt 2>/dev/null || true
    echo "FlingPort removed (settings kept in ~/.config/fling.json)."
    exit 0
fi

[[ $EUID -eq 0 ]] && { echo "Run this as your normal user, not as root: FlingPort installs into ~/.local." >&2; exit 1; }
[[ -f "$SRC/desktop/fling_app.py" ]] || { echo "desktop/fling_app.py not found next to linux/" >&2; exit 1; }
VERSION="$(sed -n 's/^VERSION = "\(.*\)"/\1/p' "$SRC/desktop/fling_app.py")"
say "FlingPort $VERSION"

# ---------------------------------------------------------------- what the system already has
PY=""
find_py() {
    local p
    for p in /usr/bin/python3 python3; do
        if command -v "$p" >/dev/null && "$p" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
            PY="$(command -v "$p")"; return 0
        fi
    done
    return 0
}
find_py
has_py() { [[ -n $PY ]] && "$PY" -c "import $1" 2>/dev/null; }
has_webp() { [[ -n $PY ]] && "$PY" -c 'import sys
from PyQt6.QtCore import QCoreApplication
from PyQt6.QtGui import QImageReader
app = QCoreApplication([])
sys.exit("webp" not in [bytes(f).decode() for f in QImageReader.supportedImageFormats()])' 2>/dev/null; }

# package names: PyQt6, dbus-python, PyGObject, lz4, adb, scrcpy, parecord, xprop, Qt's WebP plugin
# (the picture of the TV's menus when no TV is found), notify-send
pm="" pkgs=()
if   command -v apt-get >/dev/null; then pm=apt;    n=(python3-pyqt6 python3-dbus python3-gi python3-lz4 adb scrcpy pulseaudio-utils x11-utils qt6-image-formats-plugins libnotify-bin)
elif command -v pacman  >/dev/null; then pm=pacman; n=(python-pyqt6 python-dbus python-gobject python-lz4 android-tools scrcpy libpulse xorg-xprop qt6-imageformats libnotify)
elif command -v dnf     >/dev/null; then pm=dnf;    n=(python3-pyqt6 python3-dbus python3-gobject python3-lz4 android-tools scrcpy pulseaudio-utils xprop qt6-qtimageformats libnotify)
elif command -v zypper  >/dev/null; then pm=zypper; n=(python3-PyQt6 python3-dbus-python python3-gobject python3-lz4 android-tools scrcpy pulseaudio-utils xprop qt6-imageformats libnotify-tools)
elif command -v apk     >/dev/null; then pm=apk;    n=(py3-qt6 py3-dbus py3-gobject3 py3-lz4 android-tools scrcpy pulseaudio-utils xprop qt6-qtimageformats libnotify)
fi
if [[ -n $pm ]]; then
    has_py PyQt6           || pkgs+=("${n[0]}")
    has_py dbus            || pkgs+=("${n[1]}")
    has_py gi              || pkgs+=("${n[2]}")
    has_py lz4.block       || pkgs+=("${n[3]}")
    command -v adb      >/dev/null || pkgs+=("${n[4]}")
    command -v scrcpy   >/dev/null || pkgs+=("${n[5]}")
    command -v parecord >/dev/null || pkgs+=("${n[6]}")
    command -v xprop    >/dev/null || pkgs+=("${n[7]}")
    has_webp                       || pkgs+=("${n[8]}")
    command -v notify-send >/dev/null || pkgs+=("${n[9]}")
fi

# musl: PyPI has no PyQt6 for it, and the adb / scrcpy builds FlingPort downloads are for glibc
alpine_note() { [[ $pm != apk ]] || note "Alpine needs them from its own packages. As root: apk add ${pkgs[*]}"; }

say "System packages"
if [[ -z $pm ]]; then
    note "none of apt, pacman, dnf, zypper or apk is here: FlingPort brings its own Python parts (uv, PyQt6)"
    note "what only the system can give, under whatever names its packages have:"
    note "  Qt's graphics libraries: libxcb with xcb-cursor, libxkbcommon, libEGL and libGL (Mesa), fontconfig"
    note "  optional: dbus-python and PyGObject (KDE notifications, the Bluetooth remote), notify-send, xprop, parecord"
elif [[ ${#pkgs[@]} -eq 0 ]]; then
    note "everything needed is already installed"
elif [[ $SYSTEM -eq 0 ]]; then
    note "skipped: ${pkgs[*]}"
    alpine_note
else
    note "missing: ${pkgs[*]}"
    case $pm in
        apt)    cmd=(apt-get install -y "${pkgs[@]}") ;;
        pacman) cmd=(pacman -S --needed --noconfirm "${pkgs[@]}") ;;
        dnf)    cmd=(dnf install -y "${pkgs[@]}") ;;
        zypper) cmd=(zypper --non-interactive install "${pkgs[@]}") ;;
        apk)    cmd=(apk add --no-cache "${pkgs[@]}") ;;
    esac
    ok=0
    if [[ -t 0 ]] && command -v sudo >/dev/null; then
        read -r -p "    Install them with sudo (asks your password)? [Y/n] " ans || ans=n
        if [[ ! $ans =~ ^[Nn] ]]; then
            # one package at a time on failure: a name missing on this release must not block the rest
            sudo "${cmd[@]}" && ok=1 || for p in "${pkgs[@]}"; do sudo "${cmd[@]:0:${#cmd[@]}-${#pkgs[@]}}" "$p" || warn "not installed: $p"; done
        fi
    elif command -v pkexec >/dev/null && [[ -n ${DISPLAY:-}${WAYLAND_DISPLAY:-} ]]; then
        note "asking for the password in a system dialog..."
        pkexec "${cmd[@]}" && ok=1 || warn "the system packages were not installed"
    else
        warn "no terminal for sudo: skipped (run again in a terminal to add them)"
    fi
    [[ $ok -eq 1 ]] || alpine_note
    [[ $ok -eq 1 ]] && note "done"
    [[ -z $PY ]] && find_py          # Python itself came with them (Alpine: py3-qt6 brings python3)
fi

# ---------------------------------------------------------------- uv, catt, the venv
say "uv + catt (the Cast engine)"
if ! command -v uv >/dev/null && [[ ! -x $BIN/uv ]]; then
    # uv's script needs curl or wget itself; a fresh Ubuntu has only wget, a small system neither
    if command -v curl >/dev/null; then get=(curl -LsSf --retry 3 --connect-timeout 20)
    elif command -v wget >/dev/null; then get=(wget -qO- --tries=3 --timeout=20)
    else echo "FlingPort needs curl or wget to download its parts. Install one of them and run this again." >&2; exit 1
    fi
    uvsh="$(mktemp)"
    if ! "${get[@]}" https://astral.sh/uv/install.sh > "$uvsh" || ! env UV_INSTALL_DIR="$BIN" UV_NO_MODIFY_PATH=1 sh "$uvsh"; then
        rm -f "$uvsh"
        echo "uv (it installs FlingPort's Python parts) could not be downloaded. Check the connection and run this again." >&2
        exit 1
    fi
    rm -f "$uvsh"
fi
UV="$(command -v uv || echo "$BIN/uv")"
# FlingPort's own venv gets catt too (below), so this one may fail
"$UV" tool install --upgrade catt || warn "catt was not installed as a command; FlingPort uses its own copy"

say "Python environment"
mkdir -p "$DATA" "$BIN" "$APPS" "$ICONS" "$HOME/.cache/fling"
if [[ -n $PY ]]; then
    "$UV" venv -q --allow-existing --system-site-packages --python "$PY" "$DATA/venv"
else
    note "no Python 3.10+ on the system: uv brings its own"
    "$UV" venv -q --allow-existing --python 3.13 "$DATA/venv"
fi
VPY="$DATA/venv/bin/python"
req=(-r "$HERE/requirements.txt")
"$VPY" -c 'import PyQt6.QtWidgets' 2>/dev/null || { note "PyQt6 from PyPI"; req+=("PyQt6>=6.6"); }
"$VPY" -c 'import lz4.block'       2>/dev/null || { note "lz4 from PyPI";   req+=("lz4>=4"); }
req+=(catt)    # catt in FlingPort's own venv too: found next to its Python even if the uv tool goes away
if ! "$UV" pip install -q --python "$VPY" "${req[@]}"; then
    echo "FlingPort's Python parts could not be installed (the reason is above). Check the connection and run this again." >&2
    exit 1
fi

# PyQt6 from PyPI uses the system's graphics libraries: without one of them FlingPort can't start
cant_start=""
if ! why="$("$VPY" -c 'import PyQt6.QtWidgets' 2>&1)"; then
    cant_start="$(tail -n 1 <<< "$why")"
    case $pm in
        apt)    fix="sudo apt-get install python3-pyqt6 libegl1 libgl1 libxkbcommon0 libxcb-cursor0" ;;
        pacman) fix="sudo pacman -S python-pyqt6" ;;
        dnf)    fix="sudo dnf install python3-pyqt6" ;;
        zypper) fix="sudo zypper install python3-PyQt6" ;;
        apk)    fix="apk add py3-qt6    (as root)" ;;
        *)      fix="install Qt 6's graphics libraries with your system's package manager: libxcb with xcb-cursor, libxkbcommon, libEGL and libGL (Mesa), fontconfig" ;;
    esac
fi

# ---------------------------------------------------------------- files
say "Files"
running=0
pgrep -u "$(id -u)" -f "$DATA/fling_app.py" >/dev/null 2>&1 && running=1
install -m 644 "$SRC"/desktop/*.py "$HERE/bt_remote.py" "$DATA/"
# widgets: the page they run in and the ones that come with FlingPort (the web engine is optional:
# FlingPort offers to install PyQt6-WebEngine when a widget is added)
rm -rf "$DATA/mm"
cp -r "$SRC/desktop/mm" "$DATA/mm"
chmod -R u=rwX,go=rX "$DATA/mm"
if [[ -f "$SRC/desktop/fling_i18n_packs.py" ]]; then
    mkdir -p "$DATA/i18n"
    for f in "$SRC"/desktop/i18n/*.json; do
        [[ "$(basename "$f")" == _* ]] && continue
        install -m 644 "$f" "$DATA/i18n/"
    done
fi
rm -f "$DATA/tv-keyboard.apk" "$DATA/fling_tvkeyboard.py"     # FlingPort's own TV keyboard, up to 0.13.0
# the browser extension ("Install the extension…" opens this folder): the Chrome-family build for
# "Load unpacked" and the Firefox zip. In the .run they are built already; a source checkout builds them now
ext="$SRC/extension"
if [[ ! -f $ext/chrome/manifest.json && -f $ext/build.py ]]; then
    "$VPY" "$ext/build.py" chrome firefox >/dev/null 2>&1 || warn "the browser extension was not built"
    ext="$ext/dist"
fi
rm -rf "$DATA/extension"
if [[ -f $ext/chrome/manifest.json ]]; then
    mkdir -p "$DATA/extension"
    cp -r "$ext/chrome" "$DATA/extension/"
    cp "$ext"/fling-firefox-"$VERSION".zip "$DATA/extension/" 2>/dev/null || true
    chmod -R u=rwX,go=rX "$DATA/extension"
fi
# FlingPort's helper for the TV (names and icons of its apps, for the tiles): the same two places
for dex in "$SRC/desktop/tv-icons.dex" "$SRC/android/assets/tv-icons.dex"; do
    [[ -f $dex ]] && { install -m 644 "$dex" "$DATA/"; break; }
done
# Fling Agent (app.fling.tv), installed on the TV over ADB after "Helper on the TV" is allowed
for apk in "$SRC/desktop/tv-agent.apk" "$SRC/android/assets/tv-agent.apk"; do
    [[ -f $apk ]] && { install -m 644 "$apk" "$DATA/"; break; }
done
# the TV's menus on the way to debugging: shown when no TV was found
for pic in "$SRC/desktop/tv_adb_howto.webp" "$SRC/android/res/raw/tv_adb_howto.webp"; do
    [[ -f $pic ]] && { install -m 644 "$pic" "$DATA/"; break; }
done
install -m 755 "$HERE/fling" "$HERE/fling-tui" "$BIN/"
icon=video-display
for f in "$HERE/fling.png" "$SRC/docs/screenshots/logo.png"; do
    [[ -f $f ]] && { install -m 644 "$f" "$ICONS/fling.png"; icon=fling; break; }
done

cat > "$APPS/fling.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=FlingPort
Comment=Cast to Chromecast / Google TV and control the TV
Comment[ru]=Трансляция на Chromecast / Google TV и пульт телевизора
Exec=$BIN/fling
Icon=$icon
Categories=AudioVideo;Video;
StartupNotify=false
EOF
cat > "$APPS/fling-tui.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=FlingPort (terminal)
Exec=$BIN/fling-tui
Terminal=true
Icon=utilities-terminal
Categories=AudioVideo;
EOF
cat > "$APPS/fling-cast-tab.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=FlingPort: cast current tab
Exec=$BIN/fling cast-tab
Icon=$icon
NoDisplay=true
EOF
command -v update-desktop-database >/dev/null && update-desktop-database -q "$APPS" 2>/dev/null || true

if command -v kwriteconfig6 >/dev/null; then
    note "KDE shortcut Meta+Shift+C → cast the current Firefox tab (active after re-login)"
    kwriteconfig6 --file kglobalshortcutsrc --group services --group fling-cast-tab.desktop --key _launch "Meta+Shift+C"
    kbuildsycoca6 >/dev/null 2>&1 || true
fi

# ---------------------------------------------------------------- adb / scrcpy FlingPort's own copies
say "adb + scrcpy"
(cd "$DATA" && QT_QPA_PLATFORM=offscreen "$VPY" -I - <<'PY') || warn "FlingPort → Tools can install them later"
import sys
sys.path.insert(0, ".")
import fling_tools as T
bad = 0
for key in ("adb", "scrcpy"):
    have = T.best(key, T.scan(key))        # a usable copy: the system's or FlingPort's own
    if have:
        print(f"    {key}: {have.path} {have.version or ''}")
        continue
    print(f"    {key}: downloading the official build (checksum verified)...", flush=True)
    try:
        c = T.run_now(key)
        print(f"    {key}: {c.path} {c.version or ''}")
    except Exception as e:
        print(f"    ! {key} was not installed: {e}")
        bad = 1
sys.exit(bad)
PY

# ---------------------------------------------------------------- start
if [[ -n $cant_start ]]; then
    echo
    warn "The files are in place, but FlingPort can't start yet: the system lacks a library."
    note "$cant_start"
    note "Install it and run this installer again:"
    note "    $fix"
    exit 3
fi
if [[ $running -eq 1 ]]; then
    say "Restarting FlingPort"
    "$BIN/fling" quit 2>/dev/null || true
    for _ in 1 2 3 4 5 6 7 8 9 10; do pgrep -u "$(id -u)" -f "$DATA/fling_app.py" >/dev/null || break; sleep 0.5; done
    "$BIN/fling" tray || true
fi

echo
echo "FlingPort $VERSION is installed. Start it from the app menu or with:  fling"
echo "Then open  FlingPort → Connect TV…  and press  Find and connect everything."
case ":$PATH:" in *":$BIN:"*) ;; *) echo "(Add ~/.local/bin to PATH to run  fling  from a terminal.)" ;; esac
