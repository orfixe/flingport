#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Runs the PC app's tests on Linux: every test file in a process of its own with a time limit, its own
# empty home folder and NO network but 127.0.0.1 (a new network namespace), so that no test can reach a
# TV at home or find the FlingPort that runs on this computer.
#   desktop/tests/run-linux.sh              all of them, offscreen, without a session bus
#   desktop/tests/run-linux.sh test_keys …  only these files
#   PYTHON=…/bin/python    the Python with the app's parts (default: python3)
#   JOBS=4 LIMIT=600       processes at once, seconds for one file
#   XVFB=1                 real X11 windows instead of offscreen: each file gets an Xvfb, a window manager
#                          (openbox) and a session bus of its own, so nobody takes another's focus
#   FLING_FIT="Noto Sans"  test_text_fits too, with this font (see fit_font.py)
#   OUT=…                  where the outputs go (default: a temporary folder; its path is printed)
# Exit code 0: every file passed. The last lines name what failed.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE/.." || exit 2

if [[ ${1:-} == --desktop ]]; then      # (the script itself, inside the namespaces) XVFB=1: a screen around "$@"
    shift
    wm=""
    Xvfb -displayfd 3 -screen 0 1920x1080x24 -ac -nolisten tcp 3> "$HOME/display" 2> "$HOME/xvfb.log" & x=$!
    for _ in {1..100}; do [[ -s $HOME/display ]] && break; sleep 0.1; done
    DISPLAY=":$(cat "$HOME/display")"; export DISPLAY
    command -v openbox >/dev/null && { openbox >/dev/null 2>&1 & wm=$!; sleep 0.3; }
    if command -v dbus-run-session >/dev/null; then dbus-run-session -- "$@"; else "$@"; fi
    rc=$?
    # shellcheck disable=SC2086
    kill $wm "$x" 2>/dev/null
    wait
    exit $rc
fi

export JOBS="${JOBS:-4}" LIMIT="${LIMIT:-600}" OUT="${OUT:-$(mktemp -d)}" XVFB="${XVFB:-}"
export HERE
[[ -z $XVFB ]] || command -v Xvfb >/dev/null || { echo "XVFB=1 needs Xvfb" >&2; exit 2; }
PYTHON="$(command -v "${PYTHON:-python3}")" || { echo "no Python: set PYTHON" >&2; exit 2; }
export PYTHON
mkdir -p "$OUT"; rm -f "$OUT"/*.txt

# Inside the new namespaces: loopback up, then back to the ordinary user. As "root" (which the first
# namespace makes of us) a file without rights would still open and "don't run as root" would speak up.
ME="$(id -u)"; MYGROUP="$(id -g)"
export ME MYGROUP
alone() {
    unshare -rnm bash -c 'ip link set lo up 2>/dev/null || ifconfig lo up || exit 97
        # a place of its own for the X sockets: WSL has a read-only one there
        [[ -z $XVFB ]] || { mkdir -p /tmp/.X11-unix && mount -t tmpfs -o mode=1777 none /tmp/.X11-unix; } || exit 97
        exec unshare -U --map-user="$ME" --map-group="$MYGROUP" -- "$@"' alone "$@"
}
export -f alone
if ! alone true; then
    echo "This system doesn't allow a network namespace without root, so the tests are not run: they would" >&2
    echo "reach the network. Ubuntu 24.04: sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0" >&2
    exit 2
fi

one() {
    local name=$1 start=$SECONDS home rc on=()
    home="$(mktemp -d)"; mkdir -p "$home"/{.config,.cache,.local/share,.local/state,run,tmp}; chmod 700 "$home/run"
    local env=(PATH="$PATH" LANG=C.UTF-8 HOME="$home" TMPDIR="$home/tmp" XDG_RUNTIME_DIR="$home/run"
               XDG_CONFIG_HOME="$home/.config" XDG_CACHE_HOME="$home/.cache"
               XDG_DATA_HOME="$home/.local/share" XDG_STATE_HOME="$home/.local/state"
               PYTHONFAULTHANDLER=1 PYTHONDONTWRITEBYTECODE=1 PYTHONIOENCODING=utf-8 QT_FORCE_STDERR_LOGGING=1
               ${FLING_FIT:+FLING_FIT="$FLING_FIT"})
    if [[ -n $XVFB ]]; then
        env+=(QT_QPA_PLATFORM=xcb XDG_SESSION_TYPE=x11)
        on=(bash "$HERE/run-linux.sh" --desktop)
    else
        env+=(QT_QPA_PLATFORM=offscreen)
    fi
    alone env -i "${env[@]}" ${on[@]+"${on[@]}"} timeout -k 10 "$LIMIT" "$PYTHON" \
        -m unittest "tests.$name" > "$OUT/$name.txt" 2>&1 < /dev/null
    rc=$?
    [[ $rc -ne 124 ]] || echo "TIMEOUT: $name took longer than $LIMIT s" >> "$OUT/$name.txt"
    # a test must work in a profile of its own: here it wrote the user's settings
    [[ -e $home/.config/fling.json ]] && echo "WROTE-SETTINGS $name" >> "$OUT/$name.txt"
    echo "exit $rc $((SECONDS - start))s" >> "$OUT/$name.txt"
    rm -rf "$home"
}
export -f one

if [[ $# -gt 0 ]]; then names=("$@")
else
    # the two long ones test by test, first; then the biggest files first
    mapfile -t names < <(
        for f in test_text_fits test_small_sizes; do
            class="$(sed -nE 's/^class (\w+)\(.*/\1/p' "tests/$f.py" | tail -1)"
            grep -oE '^    def test_\w+' "tests/$f.py" | sed -E "s/^    def /$f.$class./"
        done
        ls -S tests/test_*.py | sed 's#.*/##; s/\.py$//' | grep -vxE 'test_text_fits|test_small_sizes')
fi
printf '%s\0' "${names[@]}" | xargs -0 -P "$JOBS" -I{} bash -c 'one "$1"' one {}

echo
grep -hE '^(FAIL|ERROR|UNEXPECTED SUCCESS|TIMEOUT):' "$OUT"/*.txt
grep -h '^WROTE-SETTINGS' "$OUT"/*.txt
bad=()
for n in "${names[@]}"; do tail -n 1 "$OUT/$n.txt" | grep -q '^exit 0 ' || bad+=("$n"); done
sum() { grep -hoE "$1" "$OUT"/*.txt | grep -oE '[0-9]+' | awk '{ s += $1 } END { print s + 0 }'; }
echo "files ${#names[@]}, failed ${#bad[@]}; tests $(sum '^Ran [0-9]+'), skipped $(sum 'skipped=[0-9]+')"
echo "outputs: $OUT"
[[ ${#bad[@]} -eq 0 ]] || { printf 'failed: %s\n' "${bad[*]}"; exit 1; }
