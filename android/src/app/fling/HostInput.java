// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import java.util.Locale;

/** A TV address as typed into "Добавить по адресу": an IPv4 or a host name (a Tailscale
 *  MagicDNS name). Forgives what a phone keyboard does — "192,168,1,50" (the comma of a
 *  numeric keypad), spaces, leading zeros, a pasted "http://…:8009/" — and refuses with a
 *  reason the addresses that can never be a TV (0.x, 127.x, multicast, 240.x and up).
 *  Plain Java: test/HostInputCheck.java checks it. Errors are the Russian keys of L. */
final class HostInput {
    private HostInput() {}

    static final String NOT_ADDRESS = "Это не адрес. Пример: 192.168.1.50";
    static final String BAD_IPV4 = "Адрес — четыре числа от 0 до 255 через точку. Пример: 192.168.1.50";
    static final String ZERO = "Адрес 0.x.x.x не бывает у устройства. Возьмите адрес из настроек сети ТВ.";
    static final String LOOPBACK = "127.x.x.x — это сам телефон. Возьмите адрес из настроек сети ТВ.";
    static final String MULTICAST = "Это групповой (multicast) адрес, а не адрес устройства. Возьмите адрес из настроек сети ТВ.";
    static final String RESERVED = "Это служебный адрес, а не адрес устройства. Возьмите адрес из настроек сети ТВ.";

    /** The cleaned address, or the reason there is none. */
    static final class Result {
        final String host, error;
        private Result(String host, String error) { this.host = host; this.error = error; }
        boolean ok() { return host != null; }
    }

    static Result parse(String raw) {
        if (raw == null) return bad(NOT_ADDRESS);
        String s = raw.replaceAll("\\s+", "").toLowerCase(Locale.ROOT);
        s = s.replaceFirst("^[a-z][a-z0-9+.-]*://", "");          // http://192.168.1.50:8008/…
        int slash = s.indexOf('/');
        if (slash >= 0) s = s.substring(0, slash);
        s = s.replaceFirst(":\\d{1,5}$", "");                       // a port: Flingport tries its own
        s = s.replaceAll("\\.+$", "");                              // "tv.ts.net."
        if (s.isEmpty()) return bad(NOT_ADDRESS);
        if (s.matches("[\\d.,]+")) return ipv4(s.replace(',', '.'));
        if (s.length() <= 253 && s.matches("[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)*"))
            return new Result(s, null);
        return bad(NOT_ADDRESS);
    }

    private static Result ipv4(String s) {
        String[] p = s.split("\\.", -1);
        if (p.length != 4) return bad(BAD_IPV4);
        int[] n = new int[4];
        for (int i = 0; i < 4; i++) {
            String x = p[i].replaceFirst("^0+(?=\\d)", "");          // "001" → "1": decimal, never octal
            if (x.isEmpty() || x.length() > 3) return bad(BAD_IPV4);
            n[i] = Integer.parseInt(x);
            if (n[i] > 255) return bad(BAD_IPV4);
        }
        if (n[0] == 0) return bad(ZERO);
        if (n[0] == 127) return bad(LOOPBACK);
        if (n[0] >= 224 && n[0] <= 239) return bad(MULTICAST);
        if (n[0] >= 240) return bad(RESERVED);                      // 255.255.255.255 too
        return new Result(n[0] + "." + n[1] + "." + n[2] + "." + n[3], null);
    }

    private static Result bad(String why) { return new Result(null, why); }
}
