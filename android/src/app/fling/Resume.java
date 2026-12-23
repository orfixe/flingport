// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.util.LinkedHashMap;
import java.util.Map;

/** Where films sent from the phone were left: the next time they go on from there, by the PC version's
 *  rules (desktop/fling_media.py): only things of 10 minutes and more; barely started or watched to the
 *  end is forgotten. One line in prefs "fling" / "resume": key,position,length;… in seconds, oldest first.
 *  The key is a hash of the file's name and size (CastService): no names are kept.
 *  No Android here: checked on the JVM (test/ResumeCheck.java). */
final class Resume {
    static final int LEAST = 600, EDGE = 30, KEEP = 150;

    private final LinkedHashMap<String, int[]> book = new LinkedHashMap<>();

    Resume(String kept) {
        if (kept == null) return;
        for (String one : kept.split(";")) {
            String[] f = one.split(",");
            try { if (f.length == 3 && !f[0].isEmpty()) book.put(f[0], new int[]{Integer.parseInt(f[1]), Integer.parseInt(f[2])}); }
            catch (NumberFormatException ignored) {}               // one damaged entry: the others stay
        }
    }

    /** Where to go on, in seconds; 0: from the start. */
    int at(String key) {
        int[] v = key == null ? null : book.get(key);
        return v != null && v[0] > EDGE && v[0] < v[1] - EDGE ? v[0] : 0;
    }

    /** What plays is at `pos` of `length`. True when the book changed. */
    boolean seen(String key, double pos, double length) {
        if (key == null || !(length >= LEAST) || Double.isInfinite(length) || !(pos >= 0)) return false;
        if (pos < EDGE || pos > length - EDGE) return book.remove(key) != null;
        int[] was = book.remove(key), now = {(int) pos, (int) length};       // to the end of the line: the newest
        book.put(key, now);
        while (book.size() > KEEP) book.remove(book.keySet().iterator().next());
        return was == null || was[0] != now[0] || was[1] != now[1];
    }

    @Override public String toString() {
        StringBuilder b = new StringBuilder();
        for (Map.Entry<String, int[]> e : book.entrySet()) {
            if (b.length() > 0) b.append(';');
            b.append(e.getKey()).append(',').append(e.getValue()[0]).append(',').append(e.getValue()[1]);
        }
        return b.toString();
    }

    /** 1:02:03 or 12:34 */
    static String clock(int s) {
        return s >= 3600 ? String.format(java.util.Locale.ROOT, "%d:%02d:%02d", s / 3600, s / 60 % 60, s % 60)
                : String.format(java.util.Locale.ROOT, "%d:%02d", s / 60, s % 60);
    }
}
