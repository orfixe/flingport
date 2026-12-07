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

    void clear() { sent = ""; }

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
