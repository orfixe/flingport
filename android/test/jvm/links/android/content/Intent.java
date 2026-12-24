// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package android.content;

public class Intent {
    public static final int FLAG_ACTIVITY_NEW_TASK = 1;
    public Intent() {}
    public Intent(String action) {}
    public Intent setComponent(ComponentName c) { return this; }
    public Intent addFlags(int f) { return this; }
    public ComponentName resolveActivity(android.content.pm.PackageManager p) { return null; }
}
