// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import java.net.IDN;
import java.net.InetAddress;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** The text side of the thermostat (as desktop/fling_climate.py): the address the user types, a
 *  Home Assistant state as the widget's source object, and what a change may be. No Android and no
 *  network in it — android/test/ClimateCheck.java runs it on a plain JVM. */
final class ClimateProto {
    private ClimateProto() {}

    /** Why something didn't work; `code` also is a source's "error". The same words as on the PC:
     *  address, insecure, unreachable, tls, redirect, not_ha, auth, blocked, busy, missing,
     *  unavailable, refused, invalid, locked, unsaved (only the form sees that one). Never an address or a token. */
    static final class Failure extends Exception {
        final String code;
        Failure(String code) { super(code); this.code = code; }
    }

    // ------------------------------------------------------------ address and token

    private static final Pattern URL = Pattern.compile("(?:([A-Za-z][A-Za-z0-9+.-]*)://)?([^/?#]*)(?:[/?#].*)?");
    private static final Pattern V6 = Pattern.compile("\\[([0-9a-fA-F:.]+)\\](?::(\\d{1,5}))?");
    private static final Pattern HOST = Pattern.compile("([^:\\[\\]]+)(?::(\\d{1,5}))?");
    private static final Pattern V4 = Pattern.compile("\\d{1,3}\\.\\d{1,3}\\.\\d{1,3}\\.\\d{1,3}");
    private static final Pattern BAD = Pattern.compile("[\\s\\\\\\x00-\\x1f]");
    private static final Pattern TOKEN = Pattern.compile("[A-Za-z0-9._~+/=-]{8,4096}");
    private static final Pattern ENTITY = Pattern.compile("(climate|sensor)\\.[a-z0-9_]{1,200}");

    static boolean isEntity(String s) { return s != null && ENTITY.matcher(s).matches(); }

    /** A loopback, private, link-local or Tailscale address. */
    static boolean isHome(InetAddress a) {
        if (a.isLoopbackAddress() || a.isLinkLocalAddress()) return true;
        byte[] b = a.getAddress();
        int x = b[0] & 255, y = b[1] & 255;
        if (b.length == 16) return (x & 0xFE) == 0xFC;
        return x == 10 || x == 172 && y >= 16 && y < 32 || x == 192 && y == 168 || x == 100 && y >= 64 && y < 128;
    }

    /** A host that can only be meant for the home network (what a name resolves to is checked again
     *  when connecting). */
    static boolean isHomeName(String host) {
        if (host.indexOf(':') >= 0 || V4.matcher(host).matches()) {
            try { return isHome(InetAddress.getByName(host)); } catch (Exception e) { return false; }   // a literal: no DNS
        }
        if (host.indexOf('.') < 0) return true;
        for (String end : new String[]{".local", ".lan", ".home", ".home.arpa", ".internal"}) if (host.endsWith(end)) return true;
        return false;
    }

    /** What the user typed → "scheme://host[:port]". A page's path is dropped (people copy the address
     *  of a dashboard). Without a scheme: http at home, https elsewhere. */
    static String cleanUrl(String text) throws Failure {
        String t = text == null ? "" : text.trim();
        Matcher m = URL.matcher(t);
        if (t.isEmpty() || BAD.matcher(t).find() || !m.matches()) throw new Failure("address");
        String scheme = m.group(1) == null ? null : m.group(1).toLowerCase(Locale.ROOT), where = m.group(2);
        if (scheme != null && !scheme.equals("http") && !scheme.equals("https") || where.indexOf('@') >= 0) throw new Failure("address");
        Matcher six = V6.matcher(where), h = HOST.matcher(where);
        String host, port;
        if (six.matches() && six.group(1).indexOf(':') >= 0) {
            host = six.group(1).toLowerCase(Locale.ROOT);
            port = six.group(2);
        } else if (h.matches()) {
            port = h.group(2);
            try { host = IDN.toASCII(h.group(1)).toLowerCase(Locale.ROOT); } catch (RuntimeException e) { throw new Failure("address"); }
            if (host.endsWith(".")) host = host.substring(0, host.length() - 1);
            if (!host.matches("[a-z0-9._-]+")) throw new Failure("address");
        } else throw new Failure("address");
        int p = port == null ? -1 : Integer.parseInt(port);
        if (p == 0 || p > 65535) throw new Failure("address");
        boolean home = isHomeName(host);
        if (scheme == null) scheme = home ? "http" : "https";
        if (scheme.equals("http") && !home) throw new Failure("insecure");
        return scheme + "://" + (host.indexOf(':') >= 0 ? "[" + host + "]" : host) + (p > 0 ? ":" + p : "");
    }

    static String cleanToken(String text) throws Failure {
        String t = text == null ? "" : text.trim();
        if (!TOKEN.matcher(t).matches()) throw new Failure("auth");
        return t;
    }

    // ------------------------------------------------------------ numbers and states

    /** A finite number (Home Assistant sends sensor values as text), else null. */
    static Double num(Object v) {
        double d;
        if (v instanceof Number) d = ((Number) v).doubleValue();
        else if (v instanceof String) {
            try { d = Double.parseDouble(((String) v).trim()); } catch (NumberFormatException e) { return null; }
        } else return null;
        return Double.isNaN(d) || Double.isInfinite(d) ? null : round(d, 100);
    }

    static double round(double d, int grid) { return Math.round(d * grid) / (double) grid; }

    static String unitOf(Object s) {
        return "°C".equals(s) || "C".equals(s) ? "C" : "°F".equals(s) || "F".equals(s) ? "F" : null;
    }

    static Double convert(Double v, String from, String to) {
        if (v == null || from.equals(to)) return v;
        return to.equals("F") ? round(v * 9 / 5 + 32, 10) : round((v - 32) * 5 / 9, 10);
    }

    /** The step of − / +. Home Assistant gives it in the thermostat's own unit, unconverted, and rounds
     *  °F to whole degrees by default: a smaller step would not move the target at all. */
    static double stepOf(Object raw, String unit) {
        Double s = num(raw);
        double least = unit.equals("F") ? 1 : 0.5;
        return s != null && s > least ? s : least;
    }

    /** `v` on the step's grid and inside lo…hi (halves go up, the same on every platform). */
    static double clamp(double v, double lo, double hi, double step) {
        v = Math.floor(v / step + 0.5) * step;
        return round(Math.min(Math.max(v, lo), hi), 100);
    }

    static String sourceId(String entity) {
        try {
            byte[] h = MessageDigest.getInstance("SHA-256").digest(("ha|" + entity).getBytes(StandardCharsets.UTF_8));
            StringBuilder b = new StringBuilder("c");
            for (int i = 0; i < 6; i++) b.append(String.format(Locale.ROOT, "%02x", h[i] & 255));
            return b.toString();
        } catch (java.security.NoSuchAlgorithmException e) { throw new IllegalStateException(e); }
    }

    static Map<String, Object> emptySource(String id, String name, String error) {
        Map<String, Object> s = new LinkedHashMap<>();
        s.put("id", id);
        s.put("name", name);
        for (String k : new String[]{"current", "target", "low", "high", "min", "max", "step"}) s.put(k, null);
        s.put("unit", "C");
        s.put("humidity", null);
        s.put("mode", null);
        s.put("modes", new ArrayList<>());
        s.put("canSet", false);
        s.put("readAt", null);
        s.put("error", error);
        return s;
    }

    static Map<String, Object> attributes(Map<String, Object> state) { return WebOsProto.Json.obj(state.get("attributes")); }

    /** A climate.* state → the widget's source object. */
    static Map<String, Object> thermostat(Map<String, Object> state, String unit, long now, String name) {
        String entity = WebOsProto.Json.str(state, "entity_id");
        Map<String, Object> a = attributes(state);
        Object mode = state.get("state");
        String title = a.get("friendly_name") instanceof String ? (String) a.get("friendly_name") : "";
        if (title.isEmpty()) title = name == null || name.isEmpty() ? entity : name;
        Map<String, Object> s = emptySource(sourceId(entity), title, null);
        if (!(mode instanceof String) || mode.equals("unavailable") || mode.equals("unknown")) {
            s.put("error", "unavailable");
            return s;
        }
        String own = unitOf(a.get("temperature_unit"));
        if (own != null) unit = own;
        long feats = a.get("supported_features") instanceof Long ? (Long) a.get("supported_features") : 0;
        List<Object> modes = new ArrayList<>();
        if (a.get("hvac_modes") instanceof List) for (Object m : (List<?>) a.get("hvac_modes")) if (m instanceof String) modes.add(m);
        Double lo = num(a.get("min_temp")), hi = num(a.get("max_temp"));
        if (lo == null || hi == null || lo >= hi) {                    // Home Assistant's own defaults
            lo = unit.equals("C") ? 7.0 : 45.0;
            hi = unit.equals("C") ? 35.0 : 95.0;
        }
        Double low = num(a.get("target_temp_low")), high = num(a.get("target_temp_high"));
        boolean ranged = (feats & 2) != 0 && (mode.equals("heat_cool") || mode.equals("auto")) && low != null && high != null;
        s.put("current", num(a.get("current_temperature")));
        s.put("target", ranged || (feats & 1) == 0 ? null : num(a.get("temperature")));
        s.put("low", ranged ? low : null);
        s.put("high", ranged ? high : null);
        s.put("min", lo);
        s.put("max", hi);
        s.put("step", stepOf(a.get("target_temp_step"), unit));
        s.put("unit", unit);
        s.put("humidity", num(a.get("current_humidity")));
        s.put("mode", mode);
        s.put("modes", modes);
        s.put("canSet", (feats & 3) != 0 || modes.size() > 1);
        s.put("readAt", now);
        return s;
    }

    /** A sensor.* state → its number (a temperature in `unit`), or null. */
    static Double sensorValue(Map<String, Object> state, String unit, boolean humidity) {
        Double v = num(state.get("state"));
        if (v == null || humidity) return v;
        Object raw = attributes(state).get("unit_of_measurement");
        if ("K".equals(raw)) return convert(round(v - 273.15, 10), "C", unit);
        String own = unitOf(raw);
        return own == null ? v : convert(v, own, unit);
    }

    private static final Set<String> MODE = Collections.singleton("mode"), TARGET = Collections.singleton("target"),
            RANGE = new HashSet<>(Arrays.asList("low", "high"));

    /** {target} | {low, high} | {mode}, checked against the thermostat and clamped. */
    static Map<String, Object> checkChange(Map<String, Object> src, Map<String, Object> change) throws Failure {
        Object error = src.get("error");
        if (change == null) throw new Failure("invalid");
        if (!Boolean.TRUE.equals(src.get("canSet")) || "unavailable".equals(error) || "missing".equals(error))
            throw new Failure(error == null ? "invalid" : (String) error);
        Set<String> keys = change.keySet();
        Map<String, Object> out = new LinkedHashMap<>();
        if (keys.equals(MODE)) {
            if (!((List<?>) src.get("modes")).contains(change.get("mode"))) throw new Failure("invalid");
            out.put("mode", change.get("mode"));
            return out;
        }
        if (!keys.equals(TARGET) && !keys.equals(RANGE)) throw new Failure("invalid");
        for (String k : new String[]{"target", "low", "high"}) {
            if (!keys.contains(k)) continue;
            Double v = change.get(k) instanceof Number ? num(change.get(k)) : null;
            if (v == null || src.get(k) == null) throw new Failure("invalid");      // also: one target while it keeps a range
            out.put(k, clamp(v, (Double) src.get("min"), (Double) src.get("max"), (Double) src.get("step")));
        }
        if (out.size() == 2 && (Double) out.get("low") > (Double) out.get("high")) throw new Failure("invalid");
        return out;
    }
}
