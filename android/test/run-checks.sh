#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 orfixe and the Fling port contributors
#
# Runs the Android code's plain-JVM checks (no device, no Android SDK): each one is compiled
# with only the sources it needs, as its header says. Prints one "CHECKS <name> <run> <failed>"
# line per check and the total; exits non-zero when any check fails or doesn't run.
# Needs JDK 17+. CI: .github/workflows/tests.yml.
set -uo pipefail
cd "$(dirname "$0")/.."
out=build/check
rm -rf "$out"; mkdir -p "$out"

one() {   # one <class> <sources…>
    local cls=$1 said; shift
    if ! said=$(javac -nowarn -encoding UTF-8 -d "$out/$cls" "$@" 2>&1); then
        printf '%s\nCHECKS %s 0 compile-error\n' "$said" "$cls"; return 1
    fi
    said=$(java -ea -Dfile.encoding=UTF-8 -cp "$out/$cls" "app.fling.$cls" | grep -E "^(CHECKS|FAIL)")
    printf '%s\n' "$said"
}

# Four at a time: they share nothing, and some measure time, so not more.
run() {
    while (( $(jobs -rp | wc -l) >= 4 )); do sleep 0.1; done
    one "$@" &
}

S=src/app/fling
{
    run AdbWhoCheck    $S/AdbWho.java test/AdbWhoCheck.java
    run LangPacksCheck $S/LangPacks.java test/LangPacksCheck.java
    run LauncherCheck  test/LauncherCheck.java
    run WidgetStateCheck $S/WidgetState.java test/WidgetStateCheck.java
    run WidgetPrefsCheck $S/WidgetPrefs.java test/WidgetPrefsCheck.java
    run LiveSelectionCheck $S/LiveSelection.java test/LiveSelectionCheck.java
    run LiveChipCheck  $S/LiveChip.java test/LiveChipCheck.java
    run AppClocksCheck $S/AppClocks.java test/AppClocksCheck.java

    run AudioChainCheck $S/AudioChain.java test/AudioChainCheck.java
    run CardLookCheck  $S/CardLook.java $S/CustomKeys.java $S/SamsungProto.java $S/WebOsProto.java test/CardLookCheck.java
    run CastAuthCheck  $S/CastAuth.java $S/Proto.java test/jvm/L.java test/CastAuthCheck.java
    run CustomKeysCheck $S/CustomKeys.java $S/SamsungProto.java $S/WebOsProto.java test/CustomKeysCheck.java
    run DiscoveryCheck $S/CastBook.java test/DiscoveryCheck.java
    run DpadQuarterCheck $S/DpadQuarter.java test/DpadQuarterCheck.java
    run HostInputCheck $S/HostInput.java test/HostInputCheck.java
    run IrCheck        $S/IrProto.java test/IrCheck.java
    run KeysCheck      $S/WebOsProto.java $S/KeyFile.java $S/KeyBook.java $S/KeyBox.java test/KeysCheck.java
    run LanCheck       $S/LanRule.java test/LanCheck.java
    run LayoutCheck    $S/RemoteLayout.java test/LayoutCheck.java
    run MissesCheck    $S/Misses.java test/MissesCheck.java
    run ContrastCheck  test/ContrastCheck.java
    run MotionCheck    $S/MotionRule.java test/MotionCheck.java
    run NetTvCheck     $S/WebOsProto.java $S/NetTvProto.java test/NetTvCheck.java
    run PowerCheck     $S/Power.java $S/ScrcpyProto.java test/PowerCheck.java
    run SpeakerCheck   $S/SpeakerProto.java tvtool/SpeakerWire.java test/SpeakerCheck.java
    run SamsungCheck   $S/WebOsProto.java $S/SamsungProto.java test/SamsungCheck.java
    run ScrcpyCheck    $S/ScrcpyProto.java test/ScrcpyCheck.java
    run SwitchCheck    $S/Atv.java $S/Cast.java $S/Dial.java $S/Adb.java $S/AdbLink.java $S/AppClocks.java $S/LevelWalk.java $S/TypedText.java $S/TvField.java $S/OldTvKeyboard.java \
                       $S/Saved.java $S/YtLounge.java $S/Proto.java $S/WebOsProto.java $S/KeyBook.java $S/KeyFile.java \
                       $(find test/jvm/switch -name '*.java') test/SwitchCheck.java
    run TalkBackCheck  $S/TalkBack.java test/TalkBackCheck.java
    run TilesCheck     $S/WebOsProto.java $S/SamsungProto.java $S/Tiles.java test/TilesCheck.java
    run TvFinderCheck  $S/LanRule.java $S/Ssdp.java $S/TvFinder.java $S/WebOsProto.java test/TvFinderCheck.java
    run TvBookCheck    $S/TvBook.java $S/Saved.java $S/WebOsProto.java test/jvm/switch/app/fling/JsonText.java $(find test/jvm/switch/org -name "*.java") test/TvBookCheck.java
    run TvMovesCheck   $S/TvMoves.java test/TvMovesCheck.java
    run TvAudioCheck   $S/WebOsProto.java $S/NetTvProto.java $S/TvAudioProto.java test/TvAudioCheck.java
    run WebOsCheck     $S/WebOsProto.java test/WebOsCheck.java
    run WsCheck        $S/Ws.java test/jvm/switch/android/util/Base64.java test/WsCheck.java
    wait
} | tee "$out/result.txt"

awk '/^CHECKS/ { n++; total += $3; if ($4 != "0") bad++ }
     END { printf "android checks: %d programs, %d checks, %d with failures\n", n, total, bad; exit (n == 36 && bad == 0) ? 0 : 1 }' "$out/result.txt"
