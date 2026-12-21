#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
# Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
#
# Builds FlingPort for Android with Gradle (AndroidX + Material, R8):
#   android/Fling.apk       the GitHub APK (flavor github): self-update, signed here with
#                           the release key only. Until 0.10.12 the APK also carried the old
#                           key ("CN=Android Debug") for Android 8 and a rotation lineage; a
#                           phone on Android 9+ that has any of those releases takes this one
#                           as an update, a phone on Android 8 has to reinstall
#   android/Fling-play.aab  the Google Play bundle (flavor play): no self-update, signed by
#                           Gradle with the release key as the upload key
# The release key comes only from the environment, set by windows/android-key.ps1 -Build:
#   FLING_ANDROID_KS, FLING_ANDROID_KS_PASS
# Without it, the APK is signed with this computer's debug key (~/.android/debug.keystore): a
# build for yourself, not a release, and no Play bundle is made. Works on Linux and on Windows
# (Git Bash).
set -euo pipefail
cd "$(dirname "$0")"
SDK="${ANDROID_HOME:-$HOME/Android/Sdk}"
if [ ! -d "$SDK" ] && [ -n "${LOCALAPPDATA:-}" ]; then SDK="$LOCALAPPDATA/Android/Sdk"; fi
export ANDROID_HOME="$SDK"
if [ -z "${JAVA_HOME:-}" ] && [ -n "${LOCALAPPDATA:-}" ] && [ -d "$LOCALAPPDATA/Android/jdk-17.0.21.1+2" ]; then
    export JAVA_HOME="$LOCALAPPDATA/Android/jdk-17.0.21.1+2"
fi
BT="$SDK/build-tools/$(ls "$SDK/build-tools" | sort -V | tail -1)"
tool() {   # build-tools binary: name, name.exe or name.bat
    for f in "$BT/$1" "$BT/$1.exe" "$BT/$1.bat"; do [ -f "$f" ] && { echo "$f"; return; }; done
    echo "missing build tool: $1" >&2; exit 1
}
ZIPALIGN=$(tool zipalign); APKSIGNER=$(tool apksigner)
DEBUG_KS="$HOME/.android/debug.keystore"
RELEASE=0
if [ -n "${FLING_ANDROID_KS:-}" ] && [ -n "${FLING_ANDROID_KS_PASS:-}" ]; then
    RELEASE=1
fi
[ "$RELEASE" = 1 ] || [ -f "$DEBUG_KS" ] || { echo "no release key in the environment and no debug key: $DEBUG_KS" >&2; exit 1; }

echo "==> gradle"
TASKS=(assembleGithubRelease)
[ "$RELEASE" = 1 ] && TASKS+=(bundlePlayRelease)
./gradlew --no-daemon -q "${TASKS[@]}"

echo "==> sign"
UNSIGNED=build/outputs/apk/github/release/fling-android-github-release-unsigned.apk
"$ZIPALIGN" -f -p 4 "$UNSIGNED" build/aligned.apk
if [ "$RELEASE" = 1 ]; then
    "$APKSIGNER" sign \
        --ks "$FLING_ANDROID_KS" --ks-key-alias fling --ks-pass env:FLING_ANDROID_KS_PASS --key-pass env:FLING_ANDROID_KS_PASS \
        --out Fling.apk build/aligned.apk
    if "$APKSIGNER" verify --print-certs --min-sdk-version 26 --max-sdk-version 27 Fling.apk | grep -q "Android Debug" \
       || "$APKSIGNER" lineage --in Fling.apk --print-certs >/dev/null 2>&1; then
        echo "Fling.apk still carries the old key or a lineage" >&2; exit 1
    fi
    # the certificate phones already trust (githubSigners in build.gradle.kts): with any other one,
    # nobody's FlingPort could update and Guard would refuse the TV
    WANT="${FLING_SIGNERS:-$(sed -n 's/^ *?: "\([0-9a-f]\{64\}\)".*/\1/p' build.gradle.kts | head -1)}"
    GOT="$("$APKSIGNER" verify --print-certs Fling.apk | sed -n 's/^.*certificate SHA-256 digest: *//p' | tr -d '\r' | head -1)"
    if [ -z "$GOT" ] || [ "$GOT" != "$WANT" ]; then
        rm -f Fling.apk
        echo "Fling.apk is signed with $GOT, not with the release key $WANT" >&2; exit 1
    fi
    cp build/outputs/bundle/playRelease/*.aab Fling-play.aab
else
    echo "    (no release key in the environment: this computer's debug key — use windows/android-key.ps1 -Build)"
    "$APKSIGNER" sign --ks "$DEBUG_KS" --ks-key-alias androiddebugkey --ks-pass pass:android --key-pass pass:android \
        --out Fling.apk build/aligned.apk
fi
"$APKSIGNER" verify Fling.apk
ls -la Fling.apk
[ "$RELEASE" = 1 ] && ls -la Fling-play.aab || true
