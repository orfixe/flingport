// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/** A TV saved by its address that has no Cast id (one that answers only ADB, or the Android TV
 *  remote without Cast) got a new address from the router (DHCP). Cast TVs are followed by
 *  their id (MainActivity.followMoved); these by what the TV says about itself over ADB — its
 *  serial number and network MAC addresses, learned once while it answered — found again either
 *  in the phone's neighbour table (where Android still lets an app read it: up to Android 9) or
 *  by asking the devices with network debugging on this Wi‑Fi.
 *  Plain Java: the parsing and the matching are checked on the JVM (TvMovesCheck). */
final class TvMoves {
    private TvMoves() {}

    /** The shell command whose output ident() reads. */
    static final String IDENT = "getprop ro.serialno; echo __MAC__; cat /sys/class/net/wlan0/address /sys/class/net/eth0/address 2>/dev/null";

    /** Serials that many boxes share (or report when they have none): they tell nothing. */
    private static final Set<String> JUNK_SERIALS = new LinkedHashSet<>(java.util.Arrays.asList(
            "", "unknown", "0123456789abcdef", "0123456789", "0000000000000000", "1234567890abcdef", "null"));

    /** What a TV says about itself: a serial (null: none worth keeping) and its MACs. */
    static final class Ident {
        final String serial;
        final Set<String> macs;
        Ident(String serial, Set<String> macs) { this.serial = serial; this.macs = Collections.unmodifiableSet(macs); }

        boolean empty() { return serial == null && macs.isEmpty(); }

        /** The same TV: the same serial, or a MAC in common. */
        boolean same(Ident o) {
            if (o == null || o.empty() || empty()) return false;
            if (serial != null && serial.equals(o.serial)) return true;
            for (String m : macs) if (o.macs.contains(m)) return true;
            return false;
        }

        /** "serial|mac,mac" for the settings. */
        String pack() { return (serial == null ? "" : serial) + "|" + String.join(",", macs); }

        static Ident unpack(String s) {
            if (s == null) return null;
            int bar = s.indexOf('|');
            if (bar < 0) return null;
            String serial = serial(s.substring(0, bar));
            Set<String> macs = new LinkedHashSet<>();
            for (String m : s.substring(bar + 1).split(",")) { String n = mac(m); if (n != null) macs.add(n); }
            Ident id = new Ident(serial, macs);
            return id.empty() ? null : id;
        }
    }

    /** IDENT's output; null when it says nothing usable. */
    static Ident ident(String out) {
        if (out == null) return null;
        int cut = out.indexOf("__MAC__");
        String head = cut < 0 ? out : out.substring(0, cut), tail = cut < 0 ? "" : out.substring(cut + 7);
        String serial = serial(head);
        Set<String> macs = new LinkedHashSet<>();
        for (String line : tail.split("\\s+")) { String m = mac(line); if (m != null) macs.add(m); }
        Ident id = new Ident(serial, macs);
        return id.empty() ? null : id;
    }

    /** The TV itself by IDENT's output, not where it is: its serial, else the first of its MACs; its address when it says neither. */
    static String who(String out, String host) {
        Ident id = ident(out);
        return id == null ? host : id.serial != null ? id.serial : Collections.min(id.macs);
    }

    static String serial(String s) {
        if (s == null) return null;
        String t = s.trim();
        if (t.contains("\n")) t = t.substring(0, t.indexOf('\n')).trim();
        if (t.length() > 64 || !t.matches("[A-Za-z0-9._:-]*")) return null;
        return JUNK_SERIALS.contains(t.toLowerCase(Locale.ROOT)) ? null : t;
    }

    /** aa:bb:cc:dd:ee:ff in lower case; null for anything else, the all-zero one and Android's
     *  placeholder 02:00:00:00:00:00 (what apps get instead of the real one). */
    static String mac(String s) {
        if (s == null) return null;
        String t = s.trim().toLowerCase(Locale.ROOT).replace('-', ':');
        if (!t.matches("([0-9a-f]{2}:){5}[0-9a-f]{2}")) return null;
        if (t.equals("00:00:00:00:00:00") || t.equals("02:00:00:00:00:00") || t.equals("ff:ff:ff:ff:ff:ff")) return null;
        return t;
    }

    /** /proc/net/arp: "IP address  HW type  Flags  HW address  Mask  Device". Complete entries only. */
    static Map<String, String> arp(String table) {
        Map<String, String> out = new LinkedHashMap<>();
        if (table == null) return out;
        for (String line : table.split("\n")) {
            String[] f = line.trim().split("\\s+");
            if (f.length < 4 || !ipv4(f[0])) continue;
            if ("0x0".equals(f[2])) continue;                       // incomplete
            String m = mac(f[3]);
            if (m != null) out.put(f[0], m);
        }
        return out;
    }

    /** `ip neigh show`: "192.168.1.5 dev wlan0 lladdr aa:bb:cc:dd:ee:ff REACHABLE". */
    static Map<String, String> neigh(String table) {
        Map<String, String> out = new LinkedHashMap<>();
        if (table == null) return out;
        for (String line : table.split("\n")) {
            String[] f = line.trim().split("\\s+");
            if (f.length < 5 || !ipv4(f[0])) continue;
            String state = f[f.length - 1];
            if (state.equals("FAILED") || state.equals("INCOMPLETE")) continue;
            for (int i = 1; i + 1 < f.length; i++)
                if (f[i].equals("lladdr")) { String m = mac(f[i + 1]); if (m != null) out.put(f[0], m); break; }
        }
        return out;
    }

    /** The address the TV's MAC is at now, if it isn't the old one; null: not seen, or still there. */
    static String byMac(Map<String, String> table, Ident want, String oldHost) {
        if (want == null || want.macs.isEmpty() || table == null) return null;
        String atOld = table.get(oldHost);
        if (atOld != null && want.macs.contains(atOld)) return null;   // it is where it was
        for (Map.Entry<String, String> e : table.entrySet())
            if (!e.getKey().equals(oldHost) && want.macs.contains(e.getValue())) return e.getKey();
        return null;
    }

    static boolean ipv4(String s) {
        if (s == null) return false;
        String[] p = s.split("\\.", -1);
        if (p.length != 4) return false;
        for (String x : p) {
            if (x.isEmpty() || x.length() > 3) return false;
            for (int i = 0; i < x.length(); i++) if (!Character.isDigit(x.charAt(i))) return false;
            if (Integer.parseInt(x) > 255) return false;
        }
        return true;
    }
}
