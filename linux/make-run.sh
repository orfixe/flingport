#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
# Builds dist/Flingport-Setup-<version>-linux.run: one file a user downloads and opens.
# It is a short shell script followed by a .tar.gz of desktop/ + linux/; run, it unpacks to a
# temporary folder, checks the payload's SHA-256 and runs linux/install.sh from there.
# The archive is reproducible (LF line endings, sorted names, fixed times and owners): the same
# commit gives the same file again. release.ps1 builds it with Git Bash and signs its SHA-256 in
# SHA256SUMS.txt with the other release files.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
VER="$(sed -n 's/^VERSION = "\([^"]*\)".*/\1/p' "$REPO/desktop/fling_app.py")"
OUT="${1:-$REPO/dist}/Flingport-Setup-$VER-linux.run"
STAGE="$(mktemp -d)"; trap 'rm -rf "$STAGE"' EXIT

P="$STAGE/fling-$VER"
mkdir -p "$P/desktop" "$P/linux"
cp "$REPO"/desktop/*.py "$P/desktop/"
if [[ -f "$REPO/desktop/fling_i18n_packs.py" ]]; then
    mkdir -p "$P/desktop/i18n"
    for f in "$REPO"/desktop/i18n/*.json; do
        [[ "$(basename "$f")" == _* ]] && continue
        install -m 644 "$f" "$P/desktop/i18n/"
    done
    sed -i 's/\r$//' "$P"/desktop/i18n/*.json
fi
PY=; for c in python3 python py; do "$c" -c "" >/dev/null 2>&1 && { PY=$c; break; }; done   # Windows: python3 is a Store stub
[ -n "$PY" ] || { echo "make-run.sh: no Python found" >&2; exit 1; }
"$PY" "$REPO/tools/strip_comments.py" "$P"/desktop/*.py     # people get the code without the notes
cp -r "$REPO/desktop/mm"      "$P/desktop/"                 # the widgets' page and the bundled widgets
cp "$REPO/android/assets/tv-icons.dex" "$P/desktop/"        # names and icons of the TV's apps (the tiles)
cp "$REPO/android/assets/tv-agent.apk" "$P/desktop/"        # Fling Agent (app.fling.tv) for the TV
cp "$REPO"/android/res/raw/tv_adb_howto{,_en}.webp "$P/desktop/"  # the TV's menus, shown when no TV was found
# the browser extension, as in the Windows setup and the Mac app: the Chrome-family folder for
# "Load unpacked" and this version's Firefox zip ("Install the extension…" opens the folder)
"$PY" "$REPO/extension/build.py" chrome firefox >/dev/null
mkdir -p "$P/extension"
cp -r "$REPO/extension/dist/chrome" "$P/extension/"
cp "$REPO/extension/dist/fling-firefox-$VER.zip" "$P/extension/"
find "$P/extension" -type d -exec chmod 755 {} +
find "$P/extension" -type f -exec chmod 644 {} +
cp "$REPO"/linux/{install.sh,fling,fling-tui,bt_remote.py,requirements.txt} "$P/linux/"
cp "$REPO/docs/screenshots/logo.png" "$P/linux/fling.png"
cp "$REPO"/{LICENSE,NOTICE,CREDITS.md,THIRD-PARTY-NOTICES.md} "$P/"
# a Windows checkout (core.autocrlf) has CRLF: bash scripts would not run, the hash would differ
sed -i 's/\r$//' "$P"/desktop/*.py "$P"/linux/{install.sh,fling,fling-tui,bt_remote.py,requirements.txt} "$P"/*.md "$P/LICENSE" "$P/NOTICE"
chmod 644 "$P"/desktop/*.* "$P"/linux/* "$P"/*.md "$P/LICENSE" "$P/NOTICE"
chmod 755 "$P"/linux/{install.sh,fling,fling-tui}

MTIME="$(git -C "$REPO" log -1 --format=%cI 2>/dev/null || echo 2026-01-01T00:00:00Z)"
tar -C "$STAGE" --sort=name --mtime="$MTIME" --owner=0 --group=0 --numeric-owner --mode=u+w,go-w \
    --format=gnu -cf - "fling-$VER" | gzip -9n > "$STAGE/payload.tgz"
SUM="$(sha256sum "$STAGE/payload.tgz" | cut -d' ' -f1)"

mkdir -p "$(dirname "$OUT")"
{
sed -e "s/@VER@/$VER/g" -e "s/@SUM@/$SUM/g" <<'HEAD'
#!/usr/bin/env bash
# FlingPort @VER@ for Linux — installer. Open it (double-click, or: bash Flingport-Setup-@VER@-linux.run).
# Installs into ~/.local for this user; nothing goes outside your home folder unless you
# agree to the optional system packages. Options are passed to install.sh:
#   --no-system   never ask for a password     --uninstall   remove FlingPort
#   --extract DIR only unpack the files to DIR (to read them first)
# Port of Fling by Damion Rashford and Tatiana, with their permission - MIT, see CREDITS.md and NOTICE.
set -euo pipefail
VER=@VER@
SUM=@SUM@
SELF="$(readlink -f "$0")"

# opened from a file manager: no terminal, so show the installer in one
if [[ ! -t 0 && -z ${FLING_SETUP_TERM:-} && -n ${DISPLAY:-}${WAYLAND_DISPLAY:-} ]]; then
    export FLING_SETUP_TERM=1
    run=(bash "$SELF" "$@")
    for t in konsole kgx gnome-terminal xfce4-terminal mate-terminal lxterminal alacritty kitty foot xterm x-terminal-emulator; do
        command -v "$t" >/dev/null || continue
        case $t in
            konsole)        exec konsole --hide-menubar -e "${run[@]}" ;;
            gnome-terminal|kgx) exec "$t" -- "${run[@]}" ;;
            xfce4-terminal|mate-terminal|lxterminal) exec "$t" -x "${run[@]}" ;;
            *)              exec "$t" -e "${run[@]}" ;;
        esac
    done
fi
pause() { [[ -n ${FLING_SETUP_TERM:-} ]] && { echo; read -r -p "Press Enter to close this window. " _ || true; }; return 0; }

line=$(( $(grep -an -m1 '^__FLING_PAYLOAD__$' "$SELF" | cut -d: -f1) + 1 ))     # no awk: a small openSUSE has none
if [[ ${1:-} == --extract ]]; then
    mkdir -p "${2:?folder}" && tail -n +"$line" "$SELF" | tar -xz -C "$2" && echo "Unpacked to $2/fling-$VER"
    exit
fi
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
tail -n +"$line" "$SELF" > "$TMP/payload.tgz"
if [[ "$(sha256sum "$TMP/payload.tgz" | cut -d' ' -f1)" != "$SUM" ]]; then
    echo "This file is damaged (checksum mismatch). Download Flingport-Setup-$VER-linux.run again." >&2
    pause; exit 1
fi
tar -xzf "$TMP/payload.tgz" -C "$TMP"
status=0
bash "$TMP/fling-$VER/linux/install.sh" "$@" || status=$?
# 3: install.sh has just said what is missing and how to add it
[[ $status -eq 0 || $status -eq 3 ]] || echo "FlingPort was not installed (code $status)." >&2
pause
exit $status
__FLING_PAYLOAD__
HEAD
cat "$STAGE/payload.tgz"
} > "$OUT"
chmod 755 "$OUT"
echo "$OUT"
sha256sum "$OUT"
