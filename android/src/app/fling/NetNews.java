// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

/** Which of Android's words about the network are news for the connection to the TV. Android repeats
 *  the present network right after a callback is registered, and speaks up every few seconds about the
 *  signal: neither is a reason to ask the TV again. Plain Java: test/NetNewsCheck.java checks it. */
final class NetNews {
    static final int NOTHING = 0, NEWS = 1, ROUTE = 2;           // ROUTE: another network, what was asked over the old one is void
    private Object last;
    private int kind = -1;

    /** This network is the main one now. */
    int available(Object network) {
        boolean other = last != null && !last.equals(network);
        last = network;
        return other ? ROUTE : NEWS;
    }

    /** There is no main network any more. */
    int lost() { kind = -1; return ROUTE; }

    /** What the network is and can do, as bits (NetWatch.kind): the same again is no news. */
    int kind(int now) {
        if (now == kind) return NOTHING;
        kind = now;
        return NEWS;
    }
}
