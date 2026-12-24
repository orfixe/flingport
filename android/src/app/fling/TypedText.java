// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

/** What the TV's field holds from the phone's type field, for letter-by-letter typing. It is one
 *  TV's: on another TV there is nothing of it to delete or to go on from. */
final class TypedText {
    private String tv, sent = "", before = "";
    /** The last change(): how many times to press Del, then what to type. */
    int del;
    String cut = "", add = "";

    /** One change of a line on its way to the TV; `enter`: and the TV's Enter after it, in the same
     *  piece, so that neither goes without the other. */
    static final class Edit {
        /** The end taken off the line, what goes there instead, and the line as it reads then. */
        final String cut, add, whole;
        /** Del presses for `cut` on an Android TV (see chars). */
        final int del;
        final boolean enter;
        Edit(String cut, String add, String whole, boolean enter) {
            this.cut = cut; this.add = add; this.whole = whole; this.enter = enter;
            del = chars(cut);
        }
        static Edit all(String text) { return new Edit("", text, text, false); }
        boolean empty() { return cut.isEmpty() && add.isEmpty() && !enter; }
        /** The same for a TV that deletes by code points. */
        int points() { return cut.codePointCount(0, cut.length()); }
    }

    /** Lines typed while a link to the TV is still opening. A later state of a line takes the place
     *  of the earlier one, so the TV gets each line once and whole. */
    static final class Wait {
        private final java.util.ArrayList<Edit> lines = new java.util.ArrayList<>();
        private String tv;
        private long since;

        synchronized void put(String host, Edit e, long at) {
            if (!host.equals(tv)) lines.clear();
            if (lines.isEmpty()) since = at;
            tv = host;
            if (!lines.isEmpty() && !lines.get(lines.size() - 1).enter) lines.remove(lines.size() - 1);
            lines.add(new Edit("", e.whole, e.whole, e.enter));
        }
        synchronized void drop() { lines.clear(); }
        synchronized boolean isEmpty() { return lines.isEmpty(); }
        /** What waits for this TV, once; null: it waited too long (or for another TV) and is dropped. */
        synchronized java.util.List<Edit> take(String host, long at, long maxMs) {
            java.util.List<Edit> l = new java.util.ArrayList<>(lines);
            boolean good = l.isEmpty() || host.equals(tv) && at - since <= maxMs;
            lines.clear();
            return good ? l : null;
        }
    }

    // ------------------------------------------------------------ the way of a line

    static final int NONE = 0, FAST = 1, REMOTE = 2, SHELL = 3;
    /** The way this line went last. */
    int way = NONE;

    /** How a change goes: `fast`, the open channel (keys, plain ASCII only); `remote`, the paired remote
     *  or the TV's own (any text); the ADB shell (plain ASCII only); NONE: the TV can't be given these
     *  letters. A line that went over the remote stays there, and one the shell still types too: two
     *  ways at once swap letters. */
    static int way(int last, String add, boolean fast, boolean remote, boolean shell) {
        boolean plain = plain(add);
        if (last == REMOTE && remote || last == SHELL && shell && plain) return last;
        if (plain && fast) return FAST;
        if (remote) return REMOTE;
        return plain && shell ? SHELL : NONE;
    }

    static boolean plain(String s) {
        for (int i = 0; i < s.length(); i++) { char c = s.charAt(i); if (c < 0x20 || c > 0x7E) return false; }
        return true;
    }

    /** One line: a pasted line break or tab is a space (on a TV it would be a key). */
    static String line(CharSequence s) {
        String t = s.toString();
        for (int i = 0; ; i++) {
            if (i == t.length()) return t;
            if (breaks(t.charAt(i))) break;
        }
        StringBuilder b = new StringBuilder();
        for (int i = 0; i < t.length(); i++) {
            char c = t.charAt(i);
            if (c == '\n' && i > 0 && t.charAt(i - 1) == '\r') continue;
            b.append(breaks(c) ? ' ' : c);
        }
        return b.toString();
    }

    private static boolean breaks(char c) { return c < 0x20 || c == 0x7F || c == 0x85 || c == 0x2028 || c == 0x2029; }

    // ------------------------------------------------------------ characters

    /** Presses of Del that take this text off an Android field: it takes an emoji whole (a family, a
     *  flag, a skin tone), and a letter's accent on its own. */
    static int chars(String s) {
        int n = 0;
        for (int at = s.length(); at > 0; at = back(s, at)) n++;
        return n;
    }

    /** Where the text ends after one Del at `at`, as android.text.method.BaseKeyListener has it. */
    static int back(String s, int at) {
        int c = s.codePointBefore(at), i = at - Character.charCount(c);
        if (c == '\n' && i > 0 && s.charAt(i - 1) == '\r') return i - 1;
        if (flag(c)) {
            int k = 0;
            for (int j = i; j > 0 && flag(s.codePointBefore(j)); j -= 2) k++;
            return k % 2 == 1 ? i - 2 : i;
        }
        if (c == 0x20E3) {                                          // a key cap: 1, its selector, the cap
            int j = i > 0 && s.charAt(i - 1) == 0xFE0F ? i - 1 : i;
            return j > 0 && "0123456789#*".indexOf(s.charAt(j - 1)) >= 0 ? j - 1 : i;
        }
        if (c >= 0xE0020 && c <= 0xE007F) {                         // a flag spelled in tags
            int j = i;
            while (j > 0) {
                int p = s.codePointBefore(j);
                j -= Character.charCount(p);
                if (p < 0xE0020 || p > 0xE007F) return emoji(p) ? j : i;
            }
            return i;
        }
        if (c == 0xFE0F || c == 0xFE0E) {
            if (i == 0) return i;
            c = s.codePointBefore(i);
            i -= Character.charCount(c);
        } else if (tone(c) && i > 0) {
            int j = i > 1 && s.charAt(i - 1) == 0xFE0F ? i - 1 : i, p = s.codePointBefore(j);
            if (!emoji(p)) return i;
            c = p;
            i = j - Character.charCount(p);
        }
        while (emoji(c) && i > 1 && s.charAt(i - 1) == 0x200D) {    // a family: each joined to the one before
            int j = i - 1;
            if (s.charAt(j - 1) == 0xFE0F) j--;
            if (j == 0) break;
            int p = s.codePointBefore(j);
            if (tone(p)) {
                j -= 2;
                if (j == 0) break;
                p = s.codePointBefore(j);
            }
            if (!emoji(p)) break;
            c = p;
            i = j - Character.charCount(p);
        }
        return i;
    }

    private static boolean flag(int c) { return c >= 0x1F1E6 && c <= 0x1F1FF; }
    private static boolean tone(int c) { return c >= 0x1F3FB && c <= 0x1F3FF; }
    private static boolean emoji(int c) {
        return c >= 0x1F000 && c <= 0x1FAFF || c >= 0x2190 && c <= 0x2BFF || c == 0xA9 || c == 0xAE || c == 0x203C
                || c == 0x2049 || c == 0x2122 || c == 0x2139 || c == 0x3030 || c == 0x303D || c == 0x3297 || c == 0x3299;
    }

    private long last = Long.MIN_VALUE / 2;

    void clear() { sent = before = ""; way = NONE; }

    /** The last change can't go to this TV: it still holds what it held. */
    void undo() { sent = before; }

    /** The last change(), for the TV. */
    Edit edit(boolean enter) { return new Edit(cut, add, sent, enter); }
    /** Nothing new in the line, only its Enter. */
    Edit enter() { return new Edit("", "", sent, true); }

    /** change() at this moment (any steady clock, ms): see settled(). */
    boolean change(String host, String now, long at) {
        boolean c = change(host, now);
        if (c) last = at;
        return c;
    }

    /** Nothing of the phone's is on its way to the TV: the TV's word about its field is about all
     *  that was typed, not an answer to a letter before the last one. */
    boolean settled(long at) { return at - last >= QUIET; }
    static final long QUIET = 600;

    /** The TV says its field holds this: typing goes on from it, and it can be deleted. */
    void tv(String host, String value) { tv = host; sent = value == null ? "" : value; }

    /** The phone's field now reads `now`; false: this TV has it already. Only the change goes: a TV
     *  adds what it is sent to its field (sending the whole field each time made "c", "ca", "cat"
     *  into "ccacat"), so Del for each removed character, then the new ones. */
    boolean change(String host, String now) {
        if (!host.equals(tv)) { clear(); tv = host; }
        if (now.equals(sent)) return false;
        int p = 0, max = Math.min(now.length(), sent.length());
        while (p < max && now.charAt(p) == sent.charAt(p)) p++;
        if (p > 0 && Character.isHighSurrogate(now.charAt(p - 1))) p--;
        // the TV deletes whole characters: a change inside one (a skin tone taken off) begins before it
        if (p < sent.length()) {
            int at = sent.length();
            while (at > p) at = back(sent, at);
            p = at;
        }
        cut = sent.substring(p);
        del = chars(cut);
        add = now.substring(p);
        before = sent;
        sent = now;
        return true;
    }
}
