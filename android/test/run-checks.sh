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

run() {   # run <class> <sources…>
    local cls=$1; shift
    if ! javac -nowarn -encoding UTF-8 -d "$out/$cls" "$@" 2>&1; then
        echo "CHECKS $cls 0 compile-error"; return 1
    fi
    java -ea -Dfile.encoding=UTF-8 -cp "$out/$cls" "app.fling.$cls" | grep -E "^(CHECKS|FAIL)"
}

S=src/app/fling
{
    run AdbWhoCheck    $S/AdbWho.java test/AdbWhoCheck.java
    run AppClocksCheck $S/AppClocks.java test/AppClocksCheck.java
    run AudioChainCheck $S/AudioChain.java test/AudioChainCheck.java
    run CastAuthCheck  $S/CastAuth.java $S/Proto.java test/jvm/L.java test/CastAuthCheck.java
    run ClimateCheck   $S/WebOsProto.java $S/ClimateProto.java $S/HomeAssistant.java $S/ClimateHub.java \
                       $S/KeyFile.java $S/KeyBox.java $S/ClimateSecrets.java \
                       $S/JsLiteral.java $S/WidgetPackage.java $S/WidgetRules.java $S/WidgetCatalog.java $S/WidgetStore.java $S/WidgetProvider.java $S/WidgetApi.java $S/WidgetClimate.java test/ClimateCheck.java
    run CustomKeysCheck $S/CustomKeys.java $S/SamsungProto.java $S/WebOsProto.java test/CustomKeysCheck.java
    run DiscoveryCheck $S/CastBook.java test/DiscoveryCheck.java
    run DpadQuarterCheck $S/DpadQuarter.java test/DpadQuarterCheck.java
    run HostInputCheck $S/HostInput.java test/HostInputCheck.java
    run IrCheck        $S/IrProto.java test/IrCheck.java
    run KeysCheck      $S/WebOsProto.java $S/KeyFile.java $S/KeyBook.java $S/KeyBox.java test/KeysCheck.java
    run LayoutCheck    $S/RemoteLayout.java test/LayoutCheck.java
    run MissesCheck    $S/Misses.java test/MissesCheck.java
    run MotionCheck    $S/MotionRule.java test/MotionCheck.java
    run NetTvCheck     $S/WebOsProto.java $S/NetTvProto.java test/NetTvCheck.java
    run PowerCheck     $S/Power.java $S/ScrcpyProto.java test/PowerCheck.java
    run SpeakerCheck   $S/SpeakerProto.java tvtool/SpeakerWire.java test/SpeakerCheck.java
    run SamsungCheck   $S/WebOsProto.java $S/SamsungProto.java test/SamsungCheck.java
    run ScrcpyCheck    $S/ScrcpyProto.java test/ScrcpyCheck.java
    run SwitchCheck    $S/Atv.java $S/Cast.java $S/Dial.java $S/Adb.java $S/AppClocks.java $S/LevelWalk.java $S/TypedText.java $S/TvField.java $S/OldTvKeyboard.java \
                       $S/Saved.java $S/YtLounge.java $S/Proto.java $S/WebOsProto.java $S/KeyBook.java $S/KeyFile.java \
                       $(find test/jvm/switch -name '*.java') test/SwitchCheck.java
    run TalkBackCheck  $S/TalkBack.java test/TalkBackCheck.java
    run TilesCheck     $S/WebOsProto.java $S/SamsungProto.java $S/Tiles.java test/TilesCheck.java
    run TvMovesCheck   $S/TvMoves.java test/TvMovesCheck.java
    run TvAudioCheck   $S/WebOsProto.java $S/NetTvProto.java $S/TvAudioProto.java test/TvAudioCheck.java
    run WebOsCheck     $S/WebOsProto.java test/WebOsCheck.java
    run WidgetCheck    $S/WebOsProto.java $S/JsLiteral.java $S/WidgetPackage.java $S/WidgetRules.java $S/WidgetNet.java $S/WidgetStore.java $S/WidgetCatalog.java $S/WidgetProvider.java $S/WidgetApi.java \
                       $S/ClimateProto.java $S/HomeAssistant.java $S/ClimateHub.java $S/WidgetClimate.java test/WidgetCheck.java
} | tee "$out/result.txt"

awk '/^CHECKS/ { n++; total += $3; if ($4 != "0") bad++ }
     END { printf "android checks: %d programs, %d checks, %d with failures\n", n, total, bad; exit (n == 26 && bad == 0) ? 0 : 1 }' "$out/result.txt"
