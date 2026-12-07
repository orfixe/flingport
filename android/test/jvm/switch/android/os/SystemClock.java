// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package android.os;

public final class SystemClock {
    public static long elapsedRealtime() { return System.nanoTime() / 1_000_000; }
}
