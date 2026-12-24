#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
#
# Builds tvagent/ (+ tvtool/Health.java) into assets/tv-agent.apk: Fling Agent (app.fling.tv), the
# small companion FlingPort installs on the TV over ADB. Java only, no native code, so one APK runs on
# every processor (ARM 32 / 64, x86) — there is no "universal" vs per-ABI split to get wrong —
# and on Android 5.0 (API 21) and later.
#
# Signed with FlingPort's release key when windows\android-key.ps1 -Agent passes it in
# (FLING_ANDROID_KS / FLING_ANDROID_KS_PASS, alias "fling"). The APK is committed: rebuild it after
# changing the agent, with a new versionCode in tvagent/AndroidManifest.xml, desktop/fling_tvagent.py,
# src/app/fling/TvAgent.java, macos/Sources/FlingKit/TVAgent.swift and desktop/tests/test_tv_helpers.py
# (TVs with the old code are not updated otherwise; FLING_AGENT_SAME_CODE=1 signs the same code again).
# Without the key: a trial APK with the local debug key in build/, the committed one stays as it is.
# FLING_AGENT_TRIAL=1: build/tv-agent-trial.apk, a package of its own (app.fling.tv.trial, with its own sockets and
# state) to try beside the real one; always with the debug key, never in a release.
# FLING_AGENT_AS="10 0.15.0": the two of them get this versionCode and name, to try an update before the release is signed.
# (Taken out first, as F-Droid does, the debug-key one goes in its place.)
set -euo pipefail
cd "$(dirname "$0")/.."
SDK="${ANDROID_HOME:-$HOME/Android/Sdk}"
if [ ! -d "$SDK" ] && [ -n "${LOCALAPPDATA:-}" ]; then SDK="$LOCALAPPDATA/Android/Sdk"; fi
if [ -z "${JAVA_HOME:-}" ] && [ -n "${LOCALAPPDATA:-}" ] && [ -d "$LOCALAPPDATA/Android/jdk-17.0.21.1+2" ]; then
    export JAVA_HOME="$LOCALAPPDATA/Android/jdk-17.0.21.1+2"
fi
export PATH="${JAVA_HOME:+$JAVA_HOME/bin:}$PATH"
PLATFORM=$(ls -d "$SDK"/platforms/android-* | sort -V | tail -1)
BT="$SDK/build-tools/$(ls "$SDK/build-tools" | sort -V | tail -1)"
ext=""; [ -f "$BT/d8.bat" ] && ext=".bat"
exe=""; [ -f "$BT/aapt2.exe" ] && exe=".exe"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

out=assets/tv-agent.apk
manifest=tvagent/AndroidManifest.xml
trial=()
if [ -n "${FLING_AGENT_TRIAL:-}" ]; then
    out=build/tv-agent-trial.apk; mkdir -p build
    unset FLING_ANDROID_KS FLING_ANDROID_KS_PASS
    sed -e 's/app\.fling\.tv\.state/app.fling.tv.trial.state/; s/android:label="@string\/app_name"/android:label="Fling Agent (trial)"/' "$manifest" > "$tmp/AndroidManifest.xml"
    manifest="$tmp/AndroidManifest.xml"
    trial=(--rename-manifest-package app.fling.tv.trial --rename-resources-package app.fling.tv.trial)
elif [ -z "${FLING_ANDROID_KS:-}" ] || [ -z "${FLING_ANDROID_KS_PASS:-}" ]; then
    if [ -f "$out" ]; then out=build/tv-agent-debug.apk; mkdir -p build; fi
elif [ -f "$out" ] && [ -z "${FLING_AGENT_SAME_CODE:-}" ]; then
    was=$("$BT/aapt2$exe" dump badging "$out" | grep -m1 -oE "versionCode='[0-9]+'" | tr -dc 0-9)
    now=$(grep -m1 -oE 'versionCode="[0-9]+"' tvagent/AndroidManifest.xml | tr -dc 0-9)
    if [ "$now" -le "${was:-0}" ]; then
        echo "versionCode $now is already in $out: raise it first (see the top of this file)" >&2; exit 1
    fi
fi

cp -r tvagent/res "$tmp/res"
python tvagent/words.py "$tmp/res"
"$BT/aapt2$exe" compile -o "$tmp/res.zip" --dir "$tmp/res"
[[ "$out" == build/* && -n "${FLING_AGENT_AS:-}" ]] && trial+=(--replace-version --version-code "${FLING_AGENT_AS% *}" --version-name "${FLING_AGENT_AS#* }")
"$BT/aapt2$exe" link -o "$tmp/base.apk" -I "$PLATFORM/android.jar" --manifest "$manifest" ${trial[@]+"${trial[@]}"} \
    --java "$tmp/gen" "$tmp/res.zip"
javac --release 8 -nowarn -cp "$PLATFORM/android.jar" -d "$tmp/classes" \
    tvagent/*.java tvtool/Health.java "$tmp"/gen/app/fling/tv/R.java
"$BT/d8$ext" --release --min-api 21 --lib "$PLATFORM/android.jar" --output "$tmp" $(find "$tmp/classes" -name '*.class')
python - "$tmp/base.apk" "$tmp/classes.dex" <<'PY'
import sys, zipfile
with zipfile.ZipFile(sys.argv[1], "a", zipfile.ZIP_DEFLATED) as z:
    z.write(sys.argv[2], "classes.dex")
PY
"$BT/zipalign$exe" -f 4 "$tmp/base.apk" "$tmp/aligned.apk"
if [ -n "${FLING_ANDROID_KS:-}" ] && [ -n "${FLING_ANDROID_KS_PASS:-}" ]; then
    "$BT/apksigner$ext" sign --ks "$FLING_ANDROID_KS" --ks-key-alias fling \
        --ks-pass env:FLING_ANDROID_KS_PASS --key-pass env:FLING_ANDROID_KS_PASS \
        --v1-signing-enabled true --v2-signing-enabled true --v3-signing-enabled true \
        --out "$out" "$tmp/aligned.apk"
    echo "signed with the FlingPort release key"
else
    echo "WARNING: no release key given - signed with the local debug key (development only)" >&2
    "$BT/apksigner$ext" sign --ks "$HOME/.android/debug.keystore" --ks-pass pass:android --key-pass pass:android \
        --ks-key-alias androiddebugkey --out "$out" "$tmp/aligned.apk"
fi
rm -f "$out.idsig"
"$BT/apksigner$ext" verify --print-certs "$out" | grep -E "Signer #1 certificate (DN|SHA-256)" || true
echo "$out: $(wc -c < "$out") bytes"
