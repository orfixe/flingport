// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling.tv;

import static app.fling.AgentCheck.check;
import static app.fling.AgentCheck.eq;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;

/** AgentCheck's part inside the agent's package. */
public final class AgentRules {
    private AgentRules() {}

    public static void run() throws Exception {
        for (int uid : new int[]{0, 2000, 1000, 10123}) check("may talk: " + uid, Wire.trusted(uid, 10123));
        for (int uid : new int[]{10124, -1, 1001, 12000, 1002000}) check("may not talk: " + uid, !Wire.trusted(uid, 10123));
        lines();
        pace();
        tell();
        AgentHours.run();
        eq("short text", Wire.clip("a"), "a");
        eq("no text", Wire.clip(null), null);
        String x = String.join("", Collections.nCopies(299, "x"));
        eq("long text", Wire.clip(x + "yz").length(), 300);
        eq("no half of a character", Wire.clip(x + "\uD83D\uDE00"), x);
    }

    /** Gives the bytes in pieces of `n`, as a socket may. */
    private static InputStream drip(byte[] b, int n) {
        return new ByteArrayInputStream(b) {
            @Override public synchronized int read(byte[] d, int o, int len) { return super.read(d, o, Math.min(n, len)); }
        };
    }

    private static void lines() throws Exception {
        for (int n : new int[]{1, 3, 5000}) {
            Wire.Lines l = new Wire.Lines(drip("M 1 2\r\n\nпривет\nhalf".getBytes(StandardCharsets.UTF_8), n), 64);
            eq("line by " + n, l.next(), "M 1 2");
            eq("empty line", l.next(), "");
            eq("not ASCII", l.next(), "привет");
            eq("half a line is none", l.next(), null);
            eq("the end stays the end", l.next(), null);
        }
        byte[] big = new byte[5000];
        Arrays.fill(big, (byte) 'x');
        big[4096] = '\n';
        eq("as long as allowed", new Wire.Lines(new ByteArrayInputStream(big), 4096).next().length(), 4096);
        boolean refused = false;
        try { new Wire.Lines(new ByteArrayInputStream(big), 4095).next(); } catch (IOException e) { refused = true; }
        check("one byte more is refused", refused);
        int[] read = {0};
        InputStream endless = new InputStream() {
            @Override public int read() { return 'x'; }
            @Override public int read(byte[] b, int o, int n) { read[0] += n; Arrays.fill(b, o, o + n, (byte) 'x'); return n; }
        };
        try { new Wire.Lines(endless, Wire.MAX_LINE).next(); } catch (IOException ignored) {}
        check("a flood without an end is cut early: " + read[0], read[0] <= Wire.MAX_LINE + 1024);
    }

    private static void pace() {
        Wire.Pace p = new Wire.Pace(3, 10, 1000);
        eq("burst", p.take(1000) + p.take(1000) + p.take(1000), 0L);
        eq("then one each 100 ms", p.take(1000), 100L);
        eq("they queue", p.take(1000), 200L);
        eq("a pause pays back", p.take(1400), 0L);
        eq("never more than the burst", p.take(900000) + p.take(900000) + p.take(900000), 0L);
        check("…no fourth", p.take(900000) > 0);
        check("a clock that goes back gives nothing", p.take(1000) > 0);
    }

    private static void tell() {
        final long wall = 1_800_000_000_000L, min = 60000;
        Tell t = new Tell();
        t.look(List.of("disk_low", "ram_low", "vendor_suspend"), 0);
        check("storage at once", t.due("disk_low", 0, wall, 0, true, false));
        check("not with the screen off", !t.due("disk_low", 0, wall, 0, false, false));
        check("not over a film", !t.due("disk_low", 0, wall, 0, true, true));
        check("once in 12 hours", !t.due("disk_low", 0, wall, wall - 11 * 60 * min, true, false));
        check("again after 12 hours", t.due("disk_low", 0, wall, wall - 12 * 60 * min, true, false));
        check("the clock was ahead before", t.due("disk_low", 0, wall, wall + 60 * min, true, false));
        check("memory only when it stays low", !t.due("ram_low", 8 * min, wall, 0, true, false));
        check("…then yes", t.due("ram_low", 10 * min, wall, 0, true, false));
        check("what the agent fixes itself isn't told", !t.due("vendor_suspend", 10 * min, wall, 0, true, false));
        t.look(List.of("disk_low", "hot"), 10 * min);
        check("gone: not told", !t.due("ram_low", 11 * min, wall, 0, true, false));
        check("heat also over a film", t.due("hot", 10 * min, wall, 0, true, true));
        t.look(List.of("ram_low"), 20 * min);
        check("back again: counted from anew", !t.due("ram_low", 21 * min, wall, 0, true, false));
        eq("every code has its place", Tell.id("adb_off"), 4);
        eq("unknown", Tell.id("new_code"), -1);
    }
}
