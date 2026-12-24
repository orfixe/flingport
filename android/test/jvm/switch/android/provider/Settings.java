// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package android.provider;

public final class Settings {
    public static final String ACTION_CAST_SETTINGS = "cast";
    public static final class Global { public static String getString(Object resolver, String k) { return "Phone"; } }
}
