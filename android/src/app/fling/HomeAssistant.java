// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.InetAddress;
import java.net.Proxy;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** One Home Assistant and the entities chosen in it, over its REST API with a long-lived access
 *  token (developers.home-assistant.io/docs/api/rest). Blocking; used by one thread at a time
 *  (ClimateHub sees to it). Goes past any proxy and follows no redirect: the token reaches only the
 *  address it was entered for. No Android in it: ClimateCheck runs it against a fake server. */
final class HomeAssistant {
    static final int ONE_STATE = 1 << 20, ALL_STATES = 16 << 20;    // bytes: the largest answers taken

    /** An entity the user can choose or has chosen. */
    static final class Choice {
        final String entity, name;
        Choice(String entity, String name) { this.entity = entity; this.name = name == null ? "" : name; }
        String title() { return name.isEmpty() ? entity : name; }
    }

    /** What the settings form offers. */
    static final class Choices {
        final List<Choice> thermostats = new ArrayList<>(), temperature = new ArrayList<>(), humidity = new ArrayList<>();
        boolean isEmpty() { return thermostats.isEmpty() && temperature.isEmpty() && humidity.isEmpty(); }
    }

    final String url;
    private final String token, temperature, humidity;
    private final List<Choice> thermostats = new ArrayList<>();
    int timeoutMs = 6000;
    private String unit;

    HomeAssistant(String url, String token, List<Choice> thermostats, String temperature, String humidity) throws ClimateProto.Failure {
        this.url = ClimateProto.cleanUrl(url);
        this.token = ClimateProto.cleanToken(token);
        for (Choice c : thermostats) if (ClimateProto.isEntity(c.entity)) this.thermostats.add(c);
        this.temperature = ClimateProto.isEntity(temperature) ? temperature : "";
        this.humidity = ClimateProto.isEntity(humidity) ? humidity : "";
    }

    // ------------------------------------------------------------ requests

    private Object call(String path, Map<String, Object> post, int limit) throws ClimateProto.Failure {
        long end = System.nanoTime() + timeoutMs * 1_000_000L;
        HttpURLConnection c = null;
        byte[] raw;
        try {
            URL u = new URL(url + path);
            if (u.getProtocol().equals("http")) {                   // a home name may still lead outside
                for (InetAddress a : InetAddress.getAllByName(u.getHost())) if (!ClimateProto.isHome(a)) throw new ClimateProto.Failure("insecure");
            }
            c = (HttpURLConnection) u.openConnection(Proxy.NO_PROXY);
            c.setInstanceFollowRedirects(false);
            c.setUseCaches(false);
            c.setConnectTimeout(timeoutMs);
            c.setReadTimeout(timeoutMs);
            c.setRequestMethod(post == null ? "GET" : "POST");
            c.setRequestProperty("Authorization", "Bearer " + token);
            c.setRequestProperty("Accept", "application/json");
            c.setRequestProperty("User-Agent", "Flingport");
            c.setRequestProperty("Connection", "close");
            if (post != null) {
                c.setDoOutput(true);
                c.setRequestProperty("Content-Type", "application/json");
                try (OutputStream o = c.getOutputStream()) { o.write(WebOsProto.Json.str(post).getBytes(StandardCharsets.UTF_8)); }
            }
            int status = c.getResponseCode();
            check(status, post != null);
            ByteArrayOutputStream o = new ByteArrayOutputStream();
            try (InputStream in = c.getInputStream()) {
                byte[] buf = new byte[65536];
                for (int n; (n = in.read(buf)) >= 0; ) {
                    o.write(buf, 0, n);
                    if (o.size() > limit) throw new ClimateProto.Failure("not_ha");
                    if (System.nanoTime() > end) throw new ClimateProto.Failure("unreachable");     // the timeout is for the whole answer
                }
            }
            raw = o.toByteArray();
        } catch (javax.net.ssl.SSLException e) {
            throw new ClimateProto.Failure("tls");
        } catch (java.net.ProtocolException e) {
            throw new ClimateProto.Failure("not_ha");
        } catch (IOException | IllegalArgumentException e) {
            throw new ClimateProto.Failure("unreachable");
        } finally {
            if (c != null) c.disconnect();
        }
        Object v = WebOsProto.Json.parse(new String(raw, StandardCharsets.UTF_8));
        if (v == null) throw new ClimateProto.Failure("not_ha");
        return v;
    }

    private static void check(int status, boolean post) throws ClimateProto.Failure {
        if (status >= 200 && status < 300) return;
        String code;
        if (status < 200) code = "not_ha";                          // -1: the answer is not HTTP
        else if (status < 400) code = "redirect";
        else if (status == 401) code = "auth";
        else if (status == 403) code = "blocked";
        else if (status == 429) code = "busy";
        else if (post) code = "refused";                            // 400 a rule of the thermostat, 500 the device failed
        else code = status == 404 ? "missing" : status >= 500 ? "unreachable" : "not_ha";
        throw new ClimateProto.Failure(code);
    }

    private Map<String, Object> state(String entity) throws ClimateProto.Failure {
        Map<String, Object> s = WebOsProto.Json.obj(call("/api/states/" + entity, null, ONE_STATE));
        if (!entity.equals(s.get("entity_id"))) throw new ClimateProto.Failure("not_ha");
        return s;
    }

    String unit() throws ClimateProto.Failure {
        if (unit == null) {
            Object system = WebOsProto.Json.obj(call("/api/config", null, ONE_STATE)).get("unit_system");
            if (!(system instanceof Map)) throw new ClimateProto.Failure("not_ha");
            String u = ClimateProto.unitOf(((Map<?, ?>) system).get("temperature"));
            unit = u == null ? "C" : u;
        }
        return unit;
    }

    // ------------------------------------------------------------ for the settings form

    Choices choices() throws ClimateProto.Failure {
        unit();                                                     // also: is this Home Assistant at all
        Object all = call("/api/states", null, ALL_STATES);
        if (!(all instanceof List)) throw new ClimateProto.Failure("not_ha");
        Choices out = new Choices();
        for (Object o : (List<?>) all) {
            Map<String, Object> s = WebOsProto.Json.obj(o);
            String entity = WebOsProto.Json.str(s, "entity_id");
            if (!ClimateProto.isEntity(entity)) continue;
            Map<String, Object> a = ClimateProto.attributes(s);
            Choice c = new Choice(entity, WebOsProto.Json.str(a, "friendly_name"));
            if (entity.startsWith("climate.")) out.thermostats.add(c);
            else if ("temperature".equals(a.get("device_class"))) out.temperature.add(c);
            else if ("humidity".equals(a.get("device_class"))) out.humidity.add(c);
        }
        for (List<Choice> l : Arrays.asList(out.thermostats, out.temperature, out.humidity))
            l.sort((x, y) -> x.title().compareToIgnoreCase(y.title()));
        return out;
    }

    // ------------------------------------------------------------ for ClimateHub

    private boolean alone() { return thermostats.size() != 1; }
    private boolean sensors() { return !temperature.isEmpty() || !humidity.isEmpty(); }
    private String sensorId() { return ClimateProto.sourceId(temperature.isEmpty() ? humidity : temperature); }

    /** The chosen sources before anything was read. */
    List<Map<String, Object>> blank() {
        List<Map<String, Object>> out = new ArrayList<>();
        for (Choice t : thermostats) out.add(ClimateProto.emptySource(ClimateProto.sourceId(t.entity), t.title(), null));
        if (sensors() && alone()) out.add(ClimateProto.emptySource(sensorId(), "", null));
        return out;
    }

    /** All chosen sources. A problem with one of them is its "error"; a problem with Home Assistant
     *  itself is thrown. */
    List<Map<String, Object>> read(long now) throws ClimateProto.Failure {
        List<Map<String, Object>> out = new ArrayList<>();
        for (Choice t : thermostats) {
            Map<String, Object> st;
            try { st = state(t.entity); } catch (ClimateProto.Failure e) {
                if (!e.code.equals("missing")) throw e;
                out.add(ClimateProto.emptySource(ClimateProto.sourceId(t.entity), t.title(), "missing"));
                continue;
            }
            String own = ClimateProto.unitOf(ClimateProto.attributes(st).get("temperature_unit"));
            out.add(ClimateProto.thermostat(st, own == null ? unit() : own, now, t.name));
        }
        if (!sensors()) return out;
        // one thermostat: the sensor's values show on it; otherwise the sensor is a card of its own
        boolean alone = alone();
        Map<String, Object> s = alone ? ClimateProto.emptySource(sensorId(), "", null) : out.get(0);
        if (!alone && s.get("error") != null) return out;
        for (String entity : new String[]{temperature, humidity}) {
            if (entity.isEmpty()) continue;
            boolean hum = entity.equals(humidity);
            try {
                Map<String, Object> st = state(entity);
                if (alone && "".equals(s.get("name"))) {
                    String n = WebOsProto.Json.str(ClimateProto.attributes(st), "friendly_name");
                    s.put("name", n.isEmpty() ? entity : n);
                }
                if (alone && !hum) s.put("unit", unit());
                Double v = ClimateProto.sensorValue(st, (String) s.get("unit"), hum);
                if (v == null) throw new ClimateProto.Failure("unavailable");
                s.put(hum ? "humidity" : "current", v);
                s.put("readAt", now);
            } catch (ClimateProto.Failure e) {
                if (!e.code.equals("missing") && !e.code.equals("unavailable")) throw e;
                if (alone) s.put("error", e.code);                  // a thermostat keeps its own value instead
            }
        }
        if (alone) out.add(s);
        return out;
    }

    /** One checked change (ClimateProto.checkChange). Home Assistant answers when the action has run. */
    void send(String id, Map<String, Object> change) throws ClimateProto.Failure {
        String entity = null;
        for (Choice t : thermostats) if (ClimateProto.sourceId(t.entity).equals(id)) entity = t.entity;
        if (entity == null) throw new ClimateProto.Failure("missing");
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("entity_id", entity);
        String service = "set_temperature";
        if (change.containsKey("mode")) {
            service = "set_hvac_mode";
            body.put("hvac_mode", change.get("mode"));
        } else if (change.containsKey("target")) body.put("temperature", change.get("target"));
        else {
            body.put("target_temp_low", change.get("low"));
            body.put("target_temp_high", change.get("high"));
        }
        call("/api/services/climate/" + service, body, ALL_STATES);
    }
}
