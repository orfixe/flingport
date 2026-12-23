#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
# Installs FlingPort for Linux into ~/.local. Works from a git checkout and from the unpacked
# Fling-Setup-<version>-linux.run (same layout: linux/ next to desktop/).
#   ./install.sh                 install / update
#   ./install.sh --no-system     never ask for a password (skip the optional system packages)
#   ./install.sh --uninstall     remove FlingPort (later also:  fling uninstall)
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
ICONS="$HOME/.local/share/icons/hicolor"
CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}"      # where FlingPort writes its login entry and uv its receipt
SYSTEM=1
for a in "$@"; do
    case "$a" in
        --no-system) SYSTEM=0 ;;
        --uninstall) ;;
        -h|--help) sed -n 5,15p "$0"; exit 0 ;;
        *) echo "unknown option: $a" >&2; exit 2 ;;
    esac
done

say()  { printf '\033[1;36m==>\033[0m %s\n' "$*"; }
note() { printf '    %s\n' "$*"; }
warn() { printf '\033[1;33m    ! %s\033[0m\n' "$*"; }
trap 'echo; echo "The installation stopped at line $LINENO: $BASH_COMMAND"; echo "Please report it with the text above: https://github.com/orfixe/flingport/issues"' ERR

# Asks the running FlingPort to quit and waits until it is gone (also the short-lived `fling quit` itself,
# which works in the background). 1: it is still there after about 8 seconds.
APP_RE="$(sed 's/[][\.*^$+?(){}|]/\\&/g' <<< "$DATA/fling_app.py")"     # a home folder may have any of these in its name
panel_runs() { pgrep -u "$(id -u)" -f "$APP_RE" >/dev/null 2>&1; }
stop_panel() {
    [[ -x $BIN/fling ]] && { "$BIN/fling" quit 2>/dev/null || true; }
    command -v pgrep >/dev/null || { sleep 3; return 0; }
    for _ in {1..16}; do panel_runs || return 0; sleep 0.5; done
    return 1
}
# One that doesn't listen (its first-run window up to 0.13.6, or it hangs) is ended: beside it the new
# one opened as a second FlingPort.
end_panel() {
    stop_panel && return 0
    local sig
    for sig in TERM KILL; do
        pkill "-$sig" -u "$(id -u)" -f "$APP_RE" 2>/dev/null || true
        for _ in {1..6}; do panel_runs || return 0; sleep 0.5; done
    done
    return 0
}

if [[ " $* " == *" --uninstall "* ]]; then
    [[ $EUID -eq 0 ]] && { echo "Run this as the user who installed FlingPort, not as root." >&2; exit 1; }
    cd "$HOME"          # a terminal open in the folder that goes: uv refuses to work from there
    # first the program, then its files: "quit" needs them, and a panel left without them stayed open
    end_panel
    # what it started from its own folder (the adb server) would go on running without its file
    for p in /proc/[0-9]*/exe; do
        [[ "$(readlink "$p" 2>/dev/null)" == "$DATA"/* ]] && { p="${p%/exe}"; kill "${p#/proc/}" 2>/dev/null || true; }
    done
    keep_catt=0; [[ -f $DATA/.catt-was-here ]] && keep_catt=1
    if command -v kwriteconfig6 >/dev/null; then
        kwriteconfig6 --file kglobalshortcutsrc --group services --group fling-cast-tab.desktop --key _launch --delete 2>/dev/null || true
    fi
    rm -rf "$DATA" "$HOME/.cache/fling" "$BIN/fling" "$BIN/fling-tui" "$APPS/fling.desktop" "$APPS/fling-tui.desktop" \
           "$APPS/fling-cast-tab.desktop" "$HOME/.config/autostart/fling.desktop" "$CONFIG/autostart/fling.desktop" "$ICONS"/*/apps/fling.png
    rmdir "$ICONS"/*/apps "$ICONS"/* 2>/dev/null || true          # the folders nobody else has an icon in
    # ~/.local/bin is often not on the PATH: the installer's own uv lies there
    UV="$(command -v uv || echo "$BIN/uv")"
    if [[ -x $UV && $keep_catt -eq 0 ]]; then "$UV" tool uninstall catt >/dev/null 2>&1 || true; fi
    # uv itself, when this installer brought it (its receipt says so: the PATH was left alone) and nothing else uses it
    uvrc="$CONFIG/uv/uv-receipt.json" uvdata="$HOME/.local/share/uv" left=""
    if [[ -x $BIN/uv ]] && grep -Eq '"modify_path": *false' "$uvrc" 2>/dev/null; then
        others="$(ls "$uvdata/tools" "$uvdata/python" 2>/dev/null | grep -Ev '^$|^/|:$|^cpython-3\.1[35]' || true)"
        if [[ -z $others ]]; then
            "$BIN/uv" cache clean -q 2>/dev/null || true
            rm -rf "$uvdata" "$HOME/.cache/uv" "$BIN/uv" "$BIN/uvx" "$uvrc"
            rmdir "$CONFIG/uv" 2>/dev/null || true
        else left="uv stays in ~/.local/bin: other programs were installed with it."
        fi
    fi
    command -v update-desktop-database >/dev/null && update-desktop-database -q "$APPS" 2>/dev/null || true
    echo "FlingPort is removed, with its pairings with TVs and the widgets you added."
    [[ -z $left ]] || echo "$left"
    echo "Your settings stay for the next time. To delete them too:"
    echo "    rm -f ~/.config/fling.json ~/.config/fling.json.bak ~/.config/tools.json"
    exit 0
fi

[[ $EUID -eq 0 ]] && { echo "Run this as your normal user, not as root: FlingPort installs into ~/.local." >&2; exit 1; }
[[ -f "$SRC/desktop/fling_app.py" ]] || { echo "desktop/fling_app.py not found next to linux/" >&2; exit 1; }
VERSION="$(sed -n 's/^VERSION = "\([^"]*\)".*/\1/p' "$SRC/desktop/fling_app.py")"
say "FlingPort $VERSION"

# ---------------------------------------------------------------- room
# A disk that fills up halfway leaves a FlingPort that doesn't start: said before anything is touched
need=600; [[ -x $DATA/venv/bin/python ]] && need=150
free="$(df -Pk "$HOME" 2>/dev/null | { read -r _; read -r _ _ _ kb _; echo $((kb / 1024)); } 2>/dev/null || true)"
if [[ $free =~ ^[0-9]+$ ]] && (( free < need )); then
    echo "Not enough room: FlingPort needs about $need MB free in your home folder, there are $free MB." >&2
    echo "Free some space and run this again. Nothing was changed." >&2
    exit 1
fi

# ---------------------------------------------------------------- what the system already has
# What the current yt-dlp and catt ask for. On an older Python pip doesn't complain: it quietly takes
# the last versions that still ran there, and casting from sites then breaks for good.
PY_MIN=11     # 3.11
PY="" OLDPY=""
find_py() {
    local p
    for p in /usr/bin/python3 python3 python3.13 python3.14 python3.12 python3.11; do     # openSUSE has only the long name
        command -v "$p" >/dev/null || continue
        if "$p" -c "import sys; sys.exit(sys.version_info < (3, $PY_MIN))" 2>/dev/null; then
            PY="$(command -v "$p")"; OLDPY=""; return 0
        fi
        OLDPY="$(command -v "$p")"
    done
    return 0
}
find_py
has_py() { [[ -n $PY$OLDPY ]] && "${PY:-$OLDPY}" -c "import $1" 2>/dev/null; }
has_webp() { [[ -n $PY ]] && "$PY" -c 'import sys
from PyQt6.QtCore import QCoreApplication
from PyQt6.QtGui import QImageReader
app = QCoreApplication([])
sys.exit("webp" not in [bytes(f).decode() for f in QImageReader.supportedImageFormats()])' 2>/dev/null; }

# package names: PyQt6, dbus-python, PyGObject, lz4, adb, scrcpy, parecord, xprop, Qt's WebP plugin
# (the picture of the TV's menus when no TV is found), notify-send, PyQt6's WebSockets where they are a
# package of their own (the Samsung and LG remotes: without them FlingPort doesn't start)
pm="" pkgs=()
if   command -v apt-get >/dev/null; then pm=apt;    n=(python3-pyqt6 python3-dbus python3-gi python3-lz4 adb scrcpy pulseaudio-utils x11-utils qt6-image-formats-plugins libnotify-bin python3-pyqt6.qtwebsockets)
elif command -v pacman  >/dev/null; then pm=pacman; n=(python-pyqt6 python-dbus python-gobject python-lz4 android-tools scrcpy libpulse xorg-xprop qt6-imageformats libnotify qt6-websockets)
elif command -v dnf     >/dev/null; then pm=dnf;    n=(python3-pyqt6 python3-dbus python3-gobject python3-lz4 android-tools scrcpy pulseaudio-utils xprop qt6-qtimageformats libnotify python3-pyqt6)
elif command -v zypper  >/dev/null; then pm=zypper; n=(python3-PyQt6 python3-dbus-python python3-gobject python3-lz4 android-tools scrcpy pulseaudio-utils xprop qt6-imageformats libnotify-tools python3-PyQt6)
elif command -v apk     >/dev/null; then pm=apk;    n=(py3-qt6 py3-dbus py3-gobject3 py3-lz4 android-tools scrcpy pulseaudio-utils xprop qt6-qtimageformats libnotify py3-qt6)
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
    has_py PyQt6.QtWebSockets || [[ " ${pkgs[*]:-} " == *" ${n[10]} "* ]] || pkgs+=("${n[10]}")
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
    note "not installed (--no-system): ${pkgs[*]}"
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
    one=("${cmd[@]:0:${#cmd[@]}-${#pkgs[@]}}")
    # adb and scrcpy are not in every distribution, and FlingPort downloads them itself
    later() {
        local p rest=()
        for p in "${pkgs[@]}"; do case $p in adb|android-tools|scrcpy) ;; *) rest+=("$p") ;; esac; done
        [[ ${#rest[@]} -gt 0 ]] || return 0
        note "FlingPort works without most of them. To add them later, $1"; note "    $2${one[*]} ${rest[*]}"
    }
    # One password for all of it. One package at a time on failure: a name missing on this release must not
    # block the rest. A fresh Debian has no package lists yet
    as_root='n=$1; shift; one=("${@:1:n}"); shift "$n"; rc=0
        [[ ${one[0]} != apt-get ]] || apt-get update -q || true
        "${one[@]}" "$@" || for p in "$@"; do "${one[@]}" "$p" || { echo "    ! not installed: $p"; rc=1; }; done; exit $rc'
    root_args=(bash -c "$as_root" x "${#one[@]}" "${one[@]}" "${pkgs[@]}")
    if [[ -t 0 ]] && command -v sudo >/dev/null; then
        read -r -p "    Install them with sudo (asks your password)? [Y/n] " ans || ans=n
        if [[ $ans =~ ^[Nn] ]]; then later "run:" "sudo "
        elif ! sudo -v; then           # not in sudoers (Debian with a root password), or the password was wrong
            warn "sudo did not let you in: the system packages were not installed"
            later "as root (su -):" ""
        else
            sudo "${root_args[@]}" && ok=1 || note "FlingPort goes on without what is missing"
        fi
    elif command -v pkexec >/dev/null && [[ -n ${DISPLAY:-}${WAYLAND_DISPLAY:-} ]]; then
        note "asking for the password in a system dialog..."
        pkexec "${root_args[@]}" && ok=1 || { warn "not all system packages were installed"; later "as root:" ""; }
    elif [[ -t 0 ]]; then
        warn "there is no sudo here: the system packages were not installed"
        later "as root (su -):" ""
    else
        warn "no terminal to ask for the password: the system packages were not installed"
        later "run:" "sudo "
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
    else
        echo "FlingPort needs curl or wget to download its parts, and neither is here. Install curl and run this again:" >&2
        case $pm in
            apt)    echo "    sudo apt-get install curl ca-certificates" >&2 ;;
            pacman) echo "    sudo pacman -S curl" >&2 ;;
            dnf)    echo "    sudo dnf install curl" >&2 ;;
            zypper) echo "    sudo zypper install curl" >&2 ;;
            apk)    echo "    apk add curl    (as root)" >&2 ;;
        esac
        exit 1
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
mkdir -p "$DATA"
# a catt the user had before FlingPort is not removed with it
if [[ ! -d $DATA/venv && ! -x $BIN/fling ]] && "$UV" tool list 2>/dev/null | grep -q '^catt '; then : > "$DATA/.catt-was-here"; fi
# FlingPort's own venv gets catt too (below), so this one may fail
# (with FlingPort's own Python: left to itself uv downloads one more, the newest)
"$UV" tool install -q --upgrade --python "${PY:-3.13}" catt || warn "catt was not installed as a command; FlingPort uses its own copy"

say "Python environment"
mkdir -p "$DATA" "$BIN" "$APPS" "$HOME/.cache/fling"
# this very Python had no ready parts last time (see below): an update stays with FlingPort's own
[[ -z $PY || "$(cat "$DATA/.python-too-new" 2>/dev/null)" != "$("$PY" -V 2>&1)" ]] || PY=""
if [[ -n $PY ]]; then
    "$UV" venv -q --allow-existing --system-site-packages --python "$PY" "$DATA/venv"
else
    if [[ -n $OLDPY ]]; then
        note "this system's $("$OLDPY" -V 2>&1) is too old for today's yt-dlp and catt (they need 3.$PY_MIN)."
        note "FlingPort gets a newer Python of its own (about 30 MB); the system's stays as it is."
    else
        note "FlingPort uses a Python of its own"
    fi
    if ! "$UV" venv -q --allow-existing --python 3.13 "$DATA/venv"; then
        echo "A newer Python could not be downloaded (the reason is above). Check the connection and run this again," >&2
        echo "or install Python 3.$PY_MIN or newer with your system's package manager first." >&2
        exit 1
    fi
fi
VPY="$DATA/venv/bin/python"
req=(-r "$HERE/requirements.txt")
# every part of PyQt6 FlingPort can't do without: a system may have only some of them
qt_parts='import PyQt6.QtWidgets, PyQt6.QtNetwork, PyQt6.QtWebSockets'
"$VPY" -c "$qt_parts" 2>/dev/null || { note "PyQt6 from PyPI"; req+=("PyQt6>=6.6"); }
"$VPY" -c 'import lz4.block'       2>/dev/null || { note "lz4 from PyPI";   req+=("lz4>=4"); }
req+=(catt)    # catt in FlingPort's own venv too: found next to its Python even if the uv tool goes away
if ! "$UV" pip install -q --python "$VPY" "${req[@]}" 2> "$DATA/pip.log"; then
    # A system with the newest Python (Fedora) is ahead of PyPI: a part without a ready build for it asks for a
    # compiler. FlingPort then takes a Python of its own, downloaded before the old environment goes
    if [[ -n $PY ]] && grep -Eqi 'failed to build|build failures' "$DATA/pip.log" && "$UV" python install -q 3.13; then
        note "not every part is ready for this system's $("$PY" -V 2>&1) yet: FlingPort gets a Python of its own (about 30 MB)"
        rm -rf "$DATA/venv"
        "$UV" venv -q --python 3.13 "$DATA/venv"
        "$PY" -V > "$DATA/.python-too-new"
        "$UV" pip install -q --python "$VPY" -r "$HERE/requirements.txt" "PyQt6>=6.6" "lz4>=4" catt 2> "$DATA/pip.log" && rm -f "$DATA/pip.log"
    fi
else rm -f "$DATA/pip.log"
fi
if [[ -f $DATA/pip.log ]]; then
    cat "$DATA/pip.log" >&2; rm -f "$DATA/pip.log"
    if [[ $pm == apk && ${#pkgs[@]} -gt 0 ]]; then
        echo "On Alpine PyQt6 comes only from Alpine's own packages. As root: apk add ${pkgs[*]}" >&2
        echo "Then run this again." >&2
    else
        echo "FlingPort's Python parts could not be installed (the reason is above). Check the connection and run this again." >&2
    fi
    exit 1
fi

# an update from an older Python: its parts lie unused beside the new ones
now="$("$VPY" -c 'import sys; print("python%d.%d" % sys.version_info[:2])')"
for d in "$DATA"/venv/lib/python3.*; do
    [[ ! -d $d || $(basename "$d") == "$now" ]] || rm -rf "$d"
done
# yt-dlp's version is its date. Half a year old although just installed: this Python was left behind
have="$("$VPY" -c 'import importlib.metadata as m; print(m.version("yt-dlp"))' 2>/dev/null || true)"
if [[ $have =~ ^(20[0-9]+)\.([0-9]+)\.([0-9]+) ]]; then
    made=$(( BASH_REMATCH[1] * 12 + 10#${BASH_REMATCH[2]} )); month=$(( $(date +%Y) * 12 + 10#$(date +%m) ))
    if (( month - made >= 6 )); then
        warn "yt-dlp $have is old: newer ones probably do not run on $("$VPY" -V 2>&1). Links from some sites may not cast."
        note "Update the system's Python and run this installer again."
    fi
fi

# PyQt6 from PyPI uses the system's graphics libraries: without one of them FlingPort can't start
# (its part that talks to the screen is loaded only at the start: Ubuntu has no libxcb-cursor0 of its own)
[[ -n ${WAYLAND_DISPLAY:-} && -z ${DISPLAY:-} ]] || qt_parts+='
import ctypes, os
from PyQt6.QtCore import QLibraryInfo
xcb = os.path.join(QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath), "platforms", "libqxcb.so")
if os.path.exists(xcb): ctypes.CDLL(xcb)'
cant_start=""
if ! why="$("$VPY" -c "$qt_parts" 2>&1)"; then
    cant_start="$(tail -n 1 <<< "$why")"
    # apt: the libraries, not python3-pyqt6: Ubuntu 22.04 doesn't have it, and apt then installs nothing at all
    case $pm in
        apt)    fix="sudo apt-get install libegl1 libgl1 libglib2.0-0 libfontconfig1 libdbus-1-3 libxkbcommon-x11-0 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 libxcb-shape0 libxcb-xinerama0 libxcb-xkb1" ;;
        pacman) fix="sudo pacman -S python-pyqt6 qt6-websockets python-lz4" ;;
        dnf)    fix="sudo dnf install python3-pyqt6 python3-lz4" ;;
        zypper) fix="sudo zypper install python3-PyQt6 python3-lz4 libgthread-2_0-0" ;;
        apk)    fix="apk add py3-qt6    (as root)" ;;
        *)      fix="install Qt 6's graphics libraries with your system's package manager: libxcb with xcb-cursor, libxkbcommon, libEGL and libGL (Mesa), fontconfig" ;;
    esac
fi

# ---------------------------------------------------------------- files
say "Files"
running=0
if panel_runs; then          # not while its files change under it
    running=1
    note "closing the running FlingPort; it starts again at the end"
    end_panel
fi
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
for pic in tv_adb_howto.webp tv_adb_howto_en.webp; do
    for dir in "$SRC/desktop" "$SRC/android/res/raw"; do
        [[ -f $dir/$pic ]] && { install -m 644 "$dir/$pic" "$DATA/"; break; }
    done
done
install -m 755 "$HERE/fling" "$HERE/fling-tui" "$BIN/"
[[ $HERE/install.sh -ef $DATA/uninstall.sh ]] || install -m 755 "$HERE/install.sh" "$DATA/uninstall.sh"     # `fling uninstall`
# every size a menu, a task bar or a dock asks for; up to 0.13.6 the big one lay in the 64x64 folder
icon=video-display
put_icon() { mkdir -p "$ICONS/$2x$2/apps" && install -m 644 "$1" "$ICONS/$2x$2/apps/fling.png" && icon=fling; }
for f in "$HERE/fling.png" "$SRC/docs/screenshots/logo.png"; do
    [[ -f $f ]] && { put_icon "$f" 512; break; }
done
for dir in "$SRC/extension/chrome/icons" "$SRC/extension/src/icons"; do
    [[ -d $dir ]] || continue
    for n in 16 32 48 64 96 128; do [[ ! -f $dir/fling-$n.png ]] || put_icon "$dir/fling-$n.png" "$n"; done
    break
done
touch -c "$ICONS"           # the desktop looks for new icons when the folder's time changes

# A desktop entry's Exec= value: quoted as the freedesktop spec asks (a home folder with a space)
dexec() {
    local p="$1"
    if [[ $p =~ [^A-Za-z0-9_/.@:+,=-] ]]; then
        p="$(sed -e 's/[\"`$]/\\&/g' -e 's/\\/\\\\/g' -e 's/%/%%/g' <<< "$p")"; p="\"$p\""
    fi
    printf '%s' "$p"
}
cat > "$APPS/fling.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=FlingPort
Comment=Cast to Chromecast / Google TV and control the TV
Comment[ru]=Трансляция на Chromecast / Google TV и пульт телевизора
Exec=$(dexec "$BIN/fling")
Icon=$icon
Categories=AudioVideo;Video;
Keywords=TV;cast;Chromecast;remote;ТВ;телевизор;пульт;
StartupNotify=false
StartupWMClass=Fling
EOF
cat > "$APPS/fling-tui.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=FlingPort (terminal)
Exec=$(dexec "$BIN/fling-tui")
Terminal=true
Icon=utilities-terminal
Categories=AudioVideo;
EOF
cat > "$APPS/fling-cast-tab.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=FlingPort: cast current tab
Exec=$(dexec "$BIN/fling") cast-tab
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
# Without Qt this part can't run either; it has its turn when the installer runs again
[[ -n $cant_start ]] || say "adb + scrcpy"
[[ -n $cant_start ]] || (cd "$DATA" && QT_QPA_PLATFORM=offscreen "$VPY" -I - <<'PY') || warn "FlingPort → Tools can install them later"
import sys
sys.path.insert(0, ".")
import contextlib, io
import fling_tools as T
bad = 0
for key in ("adb", "scrcpy"):
    have = T.best(key, T.scan(key))        # a usable copy: the system's or FlingPort's own
    if have:
        print(f"    {key}: {have.path} {have.version or ''}")
        continue
    print(f"    {key}: downloading the official build (checksum verified)...", flush=True)
    try:
        with contextlib.redirect_stdout(io.StringIO()):      # its log lines are for the log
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
    "$BIN/fling" tray || true
fi

echo
echo "FlingPort $VERSION is installed. Start it from the app menu or with:  fling"
echo "Then open  FlingPort → Connect TV…  and press  Find and connect everything."
case ":$PATH:" in *":$BIN:"*) ;; *) echo "(Add ~/.local/bin to PATH to run  fling  from a terminal.)" ;; esac
