// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

/** Flingport up to 0.13.0 put a keyboard of its own on the TV (app.fling.keyboard) to type other
 *  alphabets than Latin over ADB, and switched the TV to it while typing. Text now goes into the
 *  keyboard the TV has, through the paired remote, so that one is taken off a TV that still has it. */
final class OldTvKeyboard {
    static final String PKG = "app.fling.keyboard";
    /** The remote service's own input method: never chosen by hand (it crashes). */
    private static final String BRIDGE = "com.google.android.tv.remote.service";

    interface Shell { String run(String command) throws Exception; }

    /** False: this TV has none. If it was left as the TV's keyboard, the TV's first ordinary one
     *  is chosen before it goes. */
    static boolean remove(Shell sh) throws Exception {
        boolean there = false;
        for (String l : sh.run("pm list packages " + PKG).split("\n")) if (l.trim().equals("package:" + PKG)) there = true;
        if (!there) return false;
        if (sh.run("settings get secure default_input_method").trim().startsWith(PKG + "/")) {
            for (String l : sh.run("ime list -s").split("\n")) {
                String id = l.trim();
                if (id.isEmpty() || id.startsWith(PKG + "/") || id.startsWith(BRIDGE)) continue;
                sh.run("ime set " + id);
                break;
            }
        }
        sh.run("pm uninstall " + PKG);
        return true;
    }
}
