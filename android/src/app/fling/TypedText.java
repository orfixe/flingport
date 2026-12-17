// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

/** What the TV's field holds from the phone's type field, for letter-by-letter typing. It is one
 *  TV's: on another TV there is nothing of it to delete or to go on from. */
final class TypedText {
    private String tv, sent = "";
    /** The last change(): how many characters to delete, then what to type. */
    int del;
    String add = "";

    private long last = Long.MIN_VALUE / 2;

    void clear() { sent = ""; }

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
        if (!host.equals(tv)) { tv = host; sent = ""; }
        if (now.equals(sent)) return false;
        int p = 0, max = Math.min(now.length(), sent.length());
        while (p < max && now.charAt(p) == sent.charAt(p)) p++;
        if (p > 0 && Character.isHighSurrogate(now.charAt(p - 1))) p--;
        del = sent.codePointCount(p, sent.length());
        add = now.substring(p);
        sent = now;
        return true;
    }
}
