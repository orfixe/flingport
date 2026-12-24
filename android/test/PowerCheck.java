// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

/** JVM self-check of the power key (Power.java) and of the key server's start, which must not press
 *  POWER itself:
 *    cd android && javac -d build/check src/app/fling/Power.java src/app/fling/ScrcpyProto.java \
 *      test/PowerCheck.java && java -ea -cp build/check app.fling.PowerCheck */
public final class PowerCheck {
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS PowerCheck " + PowerCheck.checks + " " + PowerCheck.failures)));
    }

    private static int failures, checks;

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAIL " + what); }
    }

    public static void main(String[] a) {
        check("the first press goes", Power.take("192.0.2.20", 1000));
        check("a second one right after doesn't", !Power.take("192.0.2.20", 1200));
        check("nor one that comes at the end of the hold", !Power.take("192.0.2.20", 3999));
        check("another TV isn't held", Power.take("192.0.2.21", 4000));
        check("after the hold it goes again", Power.take("192.0.2.21", 7000));
        check("over ADB: sleep when awake", Power.ADB.contains("=Awake*|*mWakefulness=Dreaming*) input keyevent 223"));
        check("over ADB: wake up when asleep", Power.ADB.contains("*mWakefulness=*) input keyevent 224"));
        check("told to sleep and awake still: not off", Power.awake("  mWakefulness=Awake\n") && Power.awake("  mWakefulness=Dreaming\n"));
        check("asleep: off", !Power.awake("  mWakefulness=Asleep\n") && !Power.awake("  mWakefulness=Dozing\n"));
        check("the key server leaves the screen off", ScrcpyProto.controlOnlyCommand(1).contains(" power_on=false"));
        check("LIVE still lights it", !ScrcpyProto.serverCommand(1, "h264", 1280, 8_000_000, 60, 2, false).contains("power_on=false"));
        if (failures != 0) System.exit(1);
    }
}
