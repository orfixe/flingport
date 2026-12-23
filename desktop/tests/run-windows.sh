#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Runs the PC app's tests on Windows (Git Bash): every test file in a process of its own with an empty
# profile and a time limit, as run-linux.sh does on Linux, so that no test leans on another's leftovers.
#   desktop/tests/run-windows.sh              all of them
#   desktop/tests/run-windows.sh test_keys …  only these files
#   PYTHON=…  JOBS=3  LIMIT=900               the Python, processes at once, seconds for one file
# Exit code 0: every file passed. The outputs of the files that failed are printed whole.
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 2
export PYTHON="${PYTHON:-python}" LIMIT="${LIMIT:-900}" OUT
OUT="$(mktemp -d)"
one() {
    local home rc; home="$(mktemp -d)"; mkdir -p "$home"/{R,L,T}
    APPDATA="$(cygpath -w "$home/R")" LOCALAPPDATA="$(cygpath -w "$home/L")" TEMP="$(cygpath -w "$home/T")" \
        TMP="$(cygpath -w "$home/T")" QT_QPA_PLATFORM=offscreen PYTHONIOENCODING=utf-8 PYTHONDONTWRITEBYTECODE=1 \
        timeout -k 10 "$LIMIT" "$PYTHON" -X faulthandler -m unittest -v "tests.$1" > "$OUT/$1.txt" 2>&1 < /dev/null
    rc=$?
    echo "exit $rc" >> "$OUT/$1.txt"
    rm -rf "$home" 2>/dev/null
    return 0
}
export -f one
if [[ $# -gt 0 ]]; then names=("$@")
else mapfile -t names < <(ls -S tests/test_*.py | sed 's#.*/##; s/\.py$//'); fi
[[ ${#names[@]} -gt 0 ]] || { echo "no tests" >&2; exit 2; }
printf '%s\0' "${names[@]}" | xargs -0 -P "${JOBS:-3}" -I{} bash -c 'one "$1"' one {}

bad=() total=0
for n in "${names[@]}"; do
    ran="$(grep -oE '^Ran [0-9]+' "$OUT/$n.txt" 2>/dev/null | tail -n 1 | grep -oE '[0-9]+')"
    total=$((total + ${ran:-0}))
    [[ -n $ran && "$(tail -n 1 "$OUT/$n.txt")" == "exit 0" ]] && continue
    bad+=("$n"); echo "======== $n"; cat "$OUT/$n.txt" 2>/dev/null
done
echo "files ${#names[@]}, failed ${#bad[@]}"
echo "Ran $total tests"
[[ ${#bad[@]} -eq 0 ]] || { printf 'failed: %s\n' "${bad[*]}"; exit 1; }
