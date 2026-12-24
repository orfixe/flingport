// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import android.content.Context;

import java.io.IOException;
import java.util.Map;
import java.util.WeakHashMap;

/** JVM-only: the real KeyBook, one per Context, in memory instead of the encrypted file. */
final class KeyVault {
    private static final Map<Context, KeyBook> BOOKS = new WeakHashMap<>();
    static final KeyBook.Atv OWN = new KeyBook.Atv(new byte[]{1}, new byte[]{2}, false);
    static volatile int epoch;

    interface Read<T> { T of(KeyBook b); }
    interface Edit { void on(KeyBook b) throws IOException; }

    private static KeyBook open(Context c) {
        return BOOKS.computeIfAbsent(c, k -> { KeyBook b = new KeyBook(); b.own = OWN; return b; });
    }
    static synchronized <T> T read(Context c, T fallback, Read<T> r) { return r.of(open(c)); }
    static synchronized <T> T need(Context c, Read<T> r) throws IOException { return r.of(open(c)); }
    static synchronized void edit(Context c, Edit e) throws IOException { e.on(open(c)); epoch++; }
    static void keep(Context c, Edit e) { try { edit(c, e); } catch (IOException x) { throw new AssertionError(x); } }
    static final class Unavailable extends IOException {
        static String message() { return "Ключи телевизоров не открываются."; }
    }
    static boolean broken(Context c) { return false; }
    static void observe(Context c, String host, String name, String... kv) {}
    static void dropOldFiles(Context c, String... names) {}
    static void dropOld(Context c, String prefs, String prefix, java.util.function.Predicate<String> which) {}
}
