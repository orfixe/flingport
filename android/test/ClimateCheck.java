// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;

import java.io.IOException;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicInteger;

/** JVM self-check of the thermostat code (ClimateProto, HomeAssistant, ClimateHub) against a fake
 *  Home Assistant: the same cases as desktop/tests/test_climate.py. Run by android/test/run-checks.sh.
 *  No real Home Assistant and no real thermostat was used. */
public final class ClimateCheck {
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS ClimateCheck " + ClimateCheck.checks + " " + ClimateCheck.failures)));
    }

    private static int failures, checks;
    private static final String TOKEN = "demo.token-for-tests_0123456789", HALL = "climate.demo_hallway", HALL_ID = ClimateProto.sourceId(HALL);

    public static void main(String[] a) throws Exception {
        address();
        states();
        changes();
        client();
        settings();
        tokenFile();
        hub();
        sensors();
        sets();
        widgets();
        System.exit(failures == 0 ? 0 : 1);
    }

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAILED: " + what); }
    }

    private static void eq(String what, Object got, Object want) {
        check(what + " — got " + got + ", want " + want, want == null ? got == null : want.equals(got));
    }

    private interface Call { void run() throws Exception; }

    private static void fails(String what, String code, Call c) throws Exception {
        try { c.run(); } catch (ClimateProto.Failure e) { eq(what, e.code, code); return; }
        check(what + " — no failure, want " + code, false);
    }

    // ------------------------------------------------------------ the fake server

    private static final class Fake {
        final HttpServer server;
        final Map<String, Map<String, Object>> states = new ConcurrentHashMap<>();
        final List<String> log = Collections.synchronizedList(new ArrayList<>()), sent = Collections.synchronizedList(new ArrayList<>());
        final List<Long> sentAt = Collections.synchronizedList(new ArrayList<>());
        volatile int status, service;
        volatile long delay;
        volatile String raw, location, unit = "°C";
        volatile boolean lag;
        final String url;

        Fake() throws IOException {
            server = HttpServer.create(new InetSocketAddress(InetAddress.getByName("127.0.0.1"), 0), 0);
            server.setExecutor(Executors.newCachedThreadPool(r -> { Thread t = new Thread(r); t.setDaemon(true); return t; }));
            server.createContext("/", this::handle);
            server.start();
            url = "http://127.0.0.1:" + server.getAddress().getPort();
            put(ecobee(HALL, "heat"));
        }

        void put(Map<String, Object> s) { states.put((String) s.get("entity_id"), s); }

        private void handle(HttpExchange x) throws IOException {
            String path = x.getRequestURI().getPath(), body = new String(x.getRequestBody().readAllBytes(), StandardCharsets.UTF_8);
            log.add(x.getRequestMethod() + " " + path);
            if (x.getRequestMethod().equals("POST")) { sent.add(path.substring(path.lastIndexOf('/') + 1) + " " + body); sentAt.add(System.nanoTime() / 1_000_000); }
            if (delay > 0) try { Thread.sleep(delay); } catch (InterruptedException ignored) {}
            if (location != null) x.getResponseHeaders().add("Location", location);
            if (status != 0) { answer(x, status, "{}"); return; }
            if (raw != null) { answer(x, 200, raw); return; }
            if (!("Bearer " + TOKEN).equals(x.getRequestHeaders().getFirst("Authorization"))) { answer(x, 401, "401: Unauthorized"); return; }
            if (path.equals("/api/config")) { answer(x, 200, "{\"unit_system\":{\"temperature\":\"" + unit + "\"}}"); return; }
            if (path.equals("/api/states")) { answer(x, 200, WebOsProto.Json.str(new ArrayList<>(states.values()))); return; }
            if (path.startsWith("/api/states/")) {
                Map<String, Object> s = states.get(path.substring(12));
                answer(x, s == null ? 404 : 200, s == null ? "{\"message\":\"Entity not found.\"}" : WebOsProto.Json.str(s));
                return;
            }
            if (service != 0) { answer(x, service, "{\"message\":\"demo\"}"); return; }
            Map<String, Object> b = WebOsProto.Json.obj(WebOsProto.Json.parse(body)), old = states.get(b.get("entity_id"));
            if (!lag) {
                Map<String, Object> s = new LinkedHashMap<>(old), at = new LinkedHashMap<>(ClimateProto.attributes(old));
                for (String k : new String[]{"temperature", "target_temp_low", "target_temp_high"}) if (b.containsKey(k)) at.put(k, b.get(k));
                if (b.containsKey("hvac_mode")) s.put("state", b.get("hvac_mode"));
                s.put("attributes", at);
                put(s);
            }
            answer(x, 200, "[]");
        }

        private static void answer(HttpExchange x, int status, String text) throws IOException {
            byte[] b = text.getBytes(StandardCharsets.UTF_8);
            x.sendResponseHeaders(status, b.length == 0 ? -1 : b.length);
            x.getResponseBody().write(b);
            x.close();
        }
    }

    /** An ecobee as the HomeKit Device integration shows it (Home Assistant's own ecobee3 snapshot). */
    private static Map<String, Object> ecobee(String entity, Object mode, Object... more) {
        Map<String, Object> a = WebOsProto.map("hvac_modes", new ArrayList<>(Arrays.asList("off", "heat", "cool", "heat_cool")),
                "temperature_unit", "°C", "min_temp", 7.2, "max_temp", 33.3, "current_temperature", 21.8, "temperature", 22.2,
                "target_temp_high", null, "target_temp_low", null, "current_humidity", 34L, "supported_features", 391L, "friendly_name", "Demo hallway");
        a.putAll(WebOsProto.map(more));
        return WebOsProto.map("entity_id", entity, "state", mode, "attributes", a);
    }

    private static Map<String, Object> sensor(String entity, String kind, String value, String unit) {
        return WebOsProto.map("entity_id", entity, "state", value,
                "attributes", WebOsProto.map("device_class", kind, "unit_of_measurement", unit, "friendly_name", "Demo shelf"));
    }

    private static final class Memory implements ClimateHub.Secrets, ClimateHub.Store {
        String conf = "";
        final Map<String, String> secrets = new LinkedHashMap<>();
        boolean locked;
        public String get(String n) throws IOException { if (locked) throw new IOException("demo"); return secrets.get(n); }
        public void set(String n, String v) { secrets.put(n, v); }
        public void delete(String n) { secrets.remove(n); }
        public String load() { return conf; }
        public void save(String j) { conf = j; }
    }

    private static HomeAssistant ha(Fake f, String token) throws Exception {
        HomeAssistant h = new HomeAssistant(f.url, token, Arrays.asList(new HomeAssistant.Choice(HALL, "")), "", "");
        h.timeoutMs = 1500;
        return h;
    }

    private static ClimateHub hub(Fake f, String token, String temperature, String humidity, String... entities) throws Exception {
        Memory m = new Memory();
        ClimateHub.Settings s = new ClimateHub.Settings(m, m);
        List<HomeAssistant.Choice> l = new ArrayList<>();
        for (String e : entities) l.add(new HomeAssistant.Choice(e, "Saved name"));
        s.save(f.url, token, l, temperature, humidity);
        return new ClimateHub(s, null);
    }

    @SuppressWarnings("unchecked")
    private static Map<String, Object> src(Map<String, Object> got, int i) { return (Map<String, Object>) ((List<Object>) got.get("sources")).get(i); }

    // ------------------------------------------------------------ text

    private static void address() throws Exception {
        String[][] good = {{"homeassistant.local:8123", "http://homeassistant.local:8123"},
                {" http://homeassistant.local:8123/lovelace/0?x=1 ", "http://homeassistant.local:8123"}, {"HTTP://HA:8123", "http://ha:8123"},
                {"10.0.0.5:8123", "http://10.0.0.5:8123"}, {"ha.example.com", "https://ha.example.com"},
                {"https://192.0.2.10:8123", "https://192.0.2.10:8123"}, {"http://[fd00::5]:8123/", "http://[fd00::5]:8123"},
                {"http://100.64.0.9", "http://100.64.0.9"}};
        for (String[] g : good) eq("url " + g[0], ClimateProto.cleanUrl(g[0]), g[1]);
        for (String bad : new String[]{null, "", "  ", "ftp://ha.local", "http://", "http://user:pw@ha.local", "http://ha.local:99999", "http://ha.local:0",
                "http://ha .local", "http://ha.local\\@example.com", "file:///etc/passwd", "http://[zz]"}) fails("url " + bad, "address", () -> ClimateProto.cleanUrl(bad));
        for (String bad : new String[]{"http://ha.example.com", "http://192.0.2.10:8123", "http://203.0.113.9", "http://[2001:db8::1]", "http://10.0.0.5.example.com"})
            fails("url " + bad, "insecure", () -> ClimateProto.cleanUrl(bad));
        eq("token", ClimateProto.cleanToken("  " + TOKEN + "\n"), TOKEN);
        for (String bad : new String[]{null, "", "short", "two words here", "line\r\nX-Evil: 1"}) fails("token", "auth", () -> ClimateProto.cleanToken(bad));
        eq("the PC's id", ClimateProto.sourceId("climate.demo_hallway").length(), 13);
    }

    private static void states() {
        Map<String, Object> s = ClimateProto.thermostat(ecobee(HALL, "heat"), "C", 1000, "");
        eq("ecobee", WebOsProto.Json.str(s), "{\"id\":\"" + HALL_ID + "\",\"name\":\"Demo hallway\",\"current\":21.8,\"target\":22.2,\"low\":null,\"high\":null,"
                + "\"min\":7.2,\"max\":33.3,\"step\":0.5,\"unit\":\"C\",\"humidity\":34.0,\"mode\":\"heat\",\"modes\":[\"off\",\"heat\",\"cool\",\"heat_cool\"],"
                + "\"canSet\":true,\"readAt\":1000,\"error\":null}");
        s = ClimateProto.thermostat(ecobee(HALL, "heat_cool", "temperature", null, "target_temp_low", 20L, "target_temp_high", 24.5), "C", 1, "");
        eq("range", Arrays.asList(s.get("target"), s.get("low"), s.get("high")), Arrays.asList(null, 20.0, 24.5));
        s = ClimateProto.thermostat(ecobee(HALL, "auto", "supported_features", 1L), "C", 1, "");
        eq("auto with one target", Arrays.asList(s.get("target"), s.get("low")), Arrays.asList(22.2, null));
        for (Object st : new Object[]{"unavailable", "unknown", null, 5L}) {
            s = ClimateProto.thermostat(ecobee(HALL, st), "C", 1, "");
            eq("unavailable", Arrays.asList(s.get("error"), s.get("current"), s.get("canSet"), s.get("readAt")), Arrays.asList("unavailable", null, false, null));
        }
        s = ClimateProto.thermostat(WebOsProto.map("entity_id", HALL, "state", "heat"), "F", 1, "Saved");
        eq("bare state", Arrays.asList(s.get("name"), s.get("min"), s.get("max"), s.get("step"), s.get("canSet")), Arrays.asList("Saved", 45.0, 95.0, 1.0, false));
        s = ClimateProto.thermostat(ecobee(HALL, "heat", "current_temperature", "nan", "current_humidity", true, "min_temp", 40L, "max_temp", 10L), "C", 1, "");
        eq("odd values", Arrays.asList(s.get("current"), s.get("humidity"), s.get("min")), Arrays.asList(null, null, 7.0));
        eq("steps", Arrays.asList(ClimateProto.stepOf(null, "C"), ClimateProto.stepOf(null, "F"), ClimateProto.stepOf(0.1, "C"), ClimateProto.stepOf(0.5, "F"),
                ClimateProto.stepOf(1L, "C"), ClimateProto.stepOf(2L, "F"), ClimateProto.stepOf("x", "C")), Arrays.asList(0.5, 1.0, 0.5, 1.0, 1.0, 2.0, 0.5));
        eq("clamp", Arrays.asList(ClimateProto.clamp(21.3, 7, 35, .5), ClimateProto.clamp(21.25, 7, 35, .5), ClimateProto.clamp(99, 7.2, 33.3, .5),
                ClimateProto.clamp(-5, 7.2, 33.3, .5), ClimateProto.clamp(70.4, 45, 92, 1)), Arrays.asList(21.5, 21.5, 33.3, 7.2, 70.0));
        eq("sensor F", ClimateProto.sensorValue(sensor("sensor.a", "temperature", "68.0", "°F"), "C", false), 20.0);
        eq("sensor K", ClimateProto.sensorValue(sensor("sensor.a", "temperature", "293.15", "K"), "F", false), 68.0);
        eq("sensor gone", ClimateProto.sensorValue(sensor("sensor.a", "humidity", "unavailable", "%"), "C", true), null);
    }

    private static void changes() throws Exception {
        Map<String, Object> heat = ClimateProto.thermostat(ecobee(HALL, "heat"), "C", 1, ""),
                both = ClimateProto.thermostat(ecobee(HALL, "heat_cool", "temperature", null, "target_temp_low", 20L, "target_temp_high", 24L), "C", 1, "");
        eq("too hot", ClimateProto.checkChange(heat, WebOsProto.map("target", 100L)), WebOsProto.map("target", 33.3));
        eq("range", ClimateProto.checkChange(both, WebOsProto.map("low", 19.9, "high", 25L)), WebOsProto.map("low", 20.0, "high", 25.0));
        eq("mode", ClimateProto.checkChange(heat, WebOsProto.map("mode", "off")), WebOsProto.map("mode", "off"));
        for (Map<String, Object> bad : Arrays.asList(WebOsProto.map("low", 20L, "high", 22L), WebOsProto.map("target", "21"), WebOsProto.map("target", true),
                WebOsProto.map("target", Double.NaN), WebOsProto.map("target", 21L, "mode", "off"), WebOsProto.map("mode", "dry"), WebOsProto.map("mode", null), WebOsProto.map()))
            fails("heat " + bad, "invalid", () -> ClimateProto.checkChange(heat, bad));
        for (Map<String, Object> bad : Arrays.asList(WebOsProto.map("target", 21L), WebOsProto.map("low", 25L, "high", 21L), WebOsProto.map("low", 20L)))
            fails("range " + bad, "invalid", () -> ClimateProto.checkChange(both, bad));
        fails("nothing", "invalid", () -> ClimateProto.checkChange(heat, null));
    }

    // ------------------------------------------------------------ the client

    private static void client() throws Exception {
        Fake f = new Fake(), other = new Fake();
        Map<String, Object> change = WebOsProto.map("target", 21.0);
        Object[][] codes = {{401, "auth", "auth"}, {403, "blocked", "blocked"}, {429, "busy", "busy"}, {404, "missing", "refused"},
                {400, "not_ha", "refused"}, {500, "unreachable", "refused"}, {502, "unreachable", "refused"}};
        for (Object[] c : codes) {
            f.status = (Integer) c[0];
            fails("GET " + c[0], (String) c[1], () -> ha(f, TOKEN).unit());
            fails("POST " + c[0], (String) c[2], () -> ha(f, TOKEN).send(HALL_ID, change));
        }
        f.location = other.url + "/api/config";
        for (int st : new int[]{301, 302, 307, 308}) {
            f.status = st;
            fails("redirect " + st, "redirect", () -> ha(f, TOKEN).unit());
        }
        eq("the token went nowhere else", other.log.size(), 0);
        f.location = null;
        f.status = 0;
        fails("wrong token", "auth", () -> ha(f, "another-token-1234").choices());
        for (String raw : new String[]{"<html>router</html>", "", "[]", "{}"}) {
            f.raw = raw;
            fails("not Home Assistant: " + raw, "not_ha", () -> ha(f, TOKEN).choices());
        }
        f.raw = String.join("", Collections.nCopies(HomeAssistant.ONE_STATE + 10, " "));
        fails("too long", "not_ha", () -> ha(f, TOKEN).unit());
        f.raw = null;
        f.delay = 1200;
        HomeAssistant slow = ha(f, TOKEN);
        slow.timeoutMs = 300;
        long t = System.nanoTime();
        fails("timeout", "unreachable", slow::unit);
        check("the timeout is kept", System.nanoTime() - t < 1_000_000_000L);
        f.delay = 0;
        int n = f.log.size();
        fails("https of a plain server", "tls", () -> new HomeAssistant(f.url.replace("http:", "https:"), TOKEN, new ArrayList<>(), "", "").unit());
        eq("nothing arrived", f.log.size(), n);
        f.put(sensor("sensor.demo_t", "temperature", "20", "°C"));
        f.put(sensor("sensor.demo_h", "humidity", "40", "%"));
        f.put(sensor("sensor.demo_w", "power", "5", "W"));
        f.put(ecobee("climate.demo_attic", "heat", "friendly_name", "Attic"));
        HomeAssistant.Choices c = ha(f, TOKEN).choices();
        eq("choices", Arrays.asList(c.thermostats.size(), c.thermostats.get(0).name, c.temperature.size(), c.humidity.get(0).entity),
                Arrays.asList(2, "Attic", 1, "sensor.demo_h"));
        other.server.stop(0);
        fails("nobody there", "unreachable", () -> ha(other, TOKEN).unit());
    }

    private static void settings() throws Exception {
        Memory m = new Memory();
        ClimateHub.Settings s = new ClimateHub.Settings(m, m);
        eq("not set up", s.login(), null);
        eq("no client", s.client(), null);
        s.save("ha.local:8123", TOKEN, Arrays.asList(new HomeAssistant.Choice(HALL, "Зал")), "", "sensor.demo_h");
        eq("login", Arrays.asList(s.login()), Arrays.asList("http://ha.local:8123", TOKEN));
        eq("chosen", Arrays.asList(s.thermostats().get(0).name, s.sensor("temperature"), s.sensor("humidity")), Arrays.asList("Зал", "", "sensor.demo_h"));
        check("the address and the token are not with the choice", !m.conf.contains("ha.local") && !m.conf.contains(TOKEN));
        m.locked = true;
        ClimateHub h = new ClimateHub(s, null);
        Map<String, Object> got = h.snapshot(true);
        eq("unreadable", Arrays.asList(got.get("configured"), src(got, 0).get("name"), src(got, 0).get("error")), Arrays.asList(true, "Зал", "locked"));
        fails("unreadable set", "locked", () -> h.set(HALL_ID, WebOsProto.map("target", 20L)));
        m.locked = false;
        s.forget();
        check("forgotten", m.secrets.isEmpty() && s.thermostats().isEmpty());
        m.conf = "{\"thermostats\":[1,{\"entity\":\"climate.x/../y\"}],\"temperature\":5}";
        check("bad settings", s.thermostats().isEmpty() && s.sensor("temperature").isEmpty());
        eq("hub not set up", new ClimateHub(s, null).get(true).toString(), "{configured=false, sources=[]}");
    }

    /** The Keystore's part, with keys in memory. */
    private static final class FakeLock implements KeyBox.Lock {
        final Map<String, byte[]> keys = new LinkedHashMap<>();
        int made;
        boolean busy;
        private javax.crypto.Cipher cipher(int mode, String key, byte[] iv) throws Exception {
            if (busy || !keys.containsKey(key)) throw new IOException("no such key");
            javax.crypto.Cipher c = javax.crypto.Cipher.getInstance("AES/GCM/NoPadding");
            c.init(mode, new javax.crypto.spec.SecretKeySpec(keys.get(key), "AES"), new javax.crypto.spec.GCMParameterSpec(128, iv));
            return c;
        }
        private static byte[] random(int n) { byte[] b = new byte[n]; new java.security.SecureRandom().nextBytes(b); return b; }
        public String create() { keys.put("k" + ++made, random(32)); return "k" + made; }
        public byte[][] seal(String key, byte[] plain) throws Exception {
            byte[] iv = random(12);
            return new byte[][]{iv, cipher(javax.crypto.Cipher.ENCRYPT_MODE, key, iv).doFinal(plain)};
        }
        public byte[] open(String key, byte[] iv, byte[] data) throws Exception { return cipher(javax.crypto.Cipher.DECRYPT_MODE, key, iv).doFinal(data); }
    }

    private static void tokenFile() throws Exception {
        java.io.File dir = java.nio.file.Files.createTempDirectory("climate-check").toFile(), file = new java.io.File(dir, "climate.vault");
        FakeLock lock = new FakeLock();
        Memory m = new Memory();
        List<HomeAssistant.Choice> hall = Arrays.asList(new HomeAssistant.Choice(HALL, "Зал"));
        ClimateHub.Settings s = new ClimateHub.Settings(m, new ClimateSecrets(file, lock));
        eq("no token file", s.login(), null);
        s.forget();
        check("forgetting nothing makes no file", !file.exists());
        s.save("ha.local:8123", TOKEN, hall, "", "");
        String raw = new String(java.nio.file.Files.readAllBytes(file.toPath()), StandardCharsets.UTF_8);
        check("encrypted", !raw.contains(TOKEN) && !raw.contains(KeyFile.b64(TOKEN.getBytes(StandardCharsets.UTF_8)).substring(4, 20)));
        ClimateHub.Settings again = new ClimateHub.Settings(m, new ClimateSecrets(file, lock));
        eq("after a restart", Arrays.asList(again.login()), Arrays.asList("http://ha.local:8123", TOKEN));
        again.forget();
        eq("token forgotten", again.login(), null);
        again.save("ha.local:8123", TOKEN, hall, "", "");
        eq("the same Keystore key is used again", lock.made, 1);
        lock.keys.clear();                                         // the file came to another phone
        fails("lost key", "locked", again::login);
        again.save("ha.local:8123", "demo.another-token", hall, "", "");
        eq("a new token takes its place", again.login()[1], "demo.another-token");
        java.nio.file.Files.write(file.toPath(), "{\"v\":1".getBytes(StandardCharsets.UTF_8));
        fails("damaged file", "locked", again::login);
        again.forget();
        eq("damaged file forgotten", again.login(), null);
        again.save("ha.local:8123", TOKEN, hall, "", "");
        lock.keys.clear();
        again.forget();
        check("forgotten without its key", !file.exists());
        ClimateHub.Settings full = new ClimateHub.Settings(m, new ClimateSecrets(new java.io.File(new java.io.File(dir, "none"), "x"), lock));
        fails("no place to write", "unsaved", () -> full.save("ha.local:8123", TOKEN, hall, "", ""));
        for (java.io.File f : dir.listFiles()) f.delete();
        dir.delete();
    }

    // ------------------------------------------------------------ the hub

    private static void hub() throws Exception {
        Fake f = new Fake();
        ClimateHub h = hub(f, TOKEN, "", "", HALL, "climate.demo_gone");
        eq("closed: nothing is read", Arrays.asList(src(h.get(true), 0).get("name"), f.log.size()), Arrays.asList("Saved name", 0));
        h.opened();
        h.opened();
        Map<String, Object> got = h.get(true), s = src(got, 0);
        eq("read", Arrays.asList(s.get("name"), s.get("current"), s.get("canSet"), s.get("error")), Arrays.asList("Demo hallway", 21.8, true, null));
        eq("missing", Arrays.asList(src(got, 1).get("name"), src(got, 1).get("error")), Arrays.asList("Saved name", "missing"));
        check("no entity id", !WebOsProto.Json.str(got).contains("demo_hallway"));
        eq("without climate.set", src(h.get(false), 0).get("canSet"), false);
        int n = f.log.size();
        for (int i = 0; i < 50; i++) h.get(true);
        eq("get() doesn't flood", f.log.size(), n);
        h.closed();

        ClimateHub one = hub(f, TOKEN, "", "", HALL);
        one.refreshMs = one.retryMs = 1;
        one.opened();
        Object readAt = src(one.get(true), 0).get("readAt");
        Thread.sleep(200);
        one.closed();
        Thread.sleep(50);
        check("polled while open", f.log.size() > n + 3);
        n = f.log.size();
        Thread.sleep(150);
        eq("no polling while closed", f.log.size(), n);
        check("read before", readAt != null);

        ClimateHub st = hub(f, TOKEN, "", "", HALL);
        st.opened();
        readAt = src(st.get(true), 0).get("readAt");
        st.refreshMs = st.retryMs = 1;
        f.status = 502;
        Thread.sleep(5);
        s = src(st.get(true), 0);
        eq("stale", Arrays.asList(s.get("error"), s.get("current"), s.get("readAt"), s.get("canSet")), Arrays.asList("unreachable", 21.8, readAt, false));
        f.status = 0;
        f.put(ecobee(HALL, "unavailable"));
        Thread.sleep(5);
        s = src(st.get(true), 0);
        eq("unavailable", Arrays.asList(s.get("error"), s.get("current")), Arrays.asList("unavailable", 21.8));
        fails("unavailable set", "unavailable", () -> st.set(HALL_ID, WebOsProto.map("target", 20L)));
        f.put(ecobee(HALL, "heat", "current_temperature", 19L));
        Thread.sleep(5);
        s = src(st.get(true), 0);
        eq("back", Arrays.asList(s.get("error"), s.get("current")), Arrays.asList(null, 19.0));
        st.closed();

        AtomicInteger events = new AtomicInteger();
        ClimateHub bad = new ClimateHub(hub(f, "another-token-1234", "", "", HALL).settings, events::incrementAndGet);
        bad.opened();
        eq("wrong token", src(bad.get(true), 0).get("error"), "auth");
        Thread.sleep(50);
        n = f.log.size();
        bad.refreshMs = bad.retryMs = 1;
        Thread.sleep(5);
        bad.get(true);
        fails("wrong token set", "auth", () -> bad.set(HALL_ID, WebOsProto.map("target", 20L)));
        eq("a refused token is not tried again", f.log.size(), n);
        bad.settings.save(f.url, TOKEN, Arrays.asList(new HomeAssistant.Choice(HALL, "")), "", "");
        bad.reload();
        eq("a new token", src(bad.get(true), 0).get("error"), null);
        check("events", events.get() >= 2);
        bad.closed();
    }

    private static void sensors() throws Exception {
        Fake f = new Fake();
        f.put(sensor("sensor.demo_t", "temperature", "68", "°F"));
        f.put(sensor("sensor.demo_h", "humidity", "41", "%"));
        ClimateHub h = hub(f, TOKEN, "sensor.demo_t", "", HALL);
        h.opened();
        Map<String, Object> got = h.get(true);
        eq("on the only thermostat", Arrays.asList(((List<?>) got.get("sources")).size(), src(got, 0).get("current"), src(got, 0).get("humidity")), Arrays.asList(1, 20.0, 34.0));
        h.closed();
        ClimateHub alone = hub(f, TOKEN, "sensor.demo_t", "sensor.demo_h");
        alone.opened();
        Map<String, Object> s = src(alone.get(true), 0);
        eq("alone", Arrays.asList(s.get("name"), s.get("current"), s.get("humidity"), s.get("target"), s.get("canSet")), Arrays.asList("Demo shelf", 20.0, 41.0, null, false));
        fails("a sensor can't be set", "invalid", () -> alone.set((String) s.get("id"), WebOsProto.map("target", 20L)));
        alone.closed();
    }

    private static void sets() throws Exception {
        Fake f = new Fake();
        ClimateHub h = hub(f, TOKEN, "", "", HALL);
        eq("before the first reading, clamped", h.set(HALL_ID, WebOsProto.map("target", 500L)).get("target"), 33.3);
        h.setGapMs = 50;
        Map<String, Object> s = h.set(HALL_ID, WebOsProto.map("mode", "off"));
        eq("mode", s.get("mode"), "off");
        eq("requests", new ArrayList<>(f.sent), Arrays.asList("set_temperature {\"entity_id\":\"" + HALL + "\",\"temperature\":33.3}",
                "set_hvac_mode {\"entity_id\":\"" + HALL + "\",\"hvac_mode\":\"off\"}"));
        fails("unknown id", "missing", () -> h.set("c123", WebOsProto.map("target", 20L)));
        for (int st : new int[]{400, 500}) {
            f.service = st;
            fails("refused " + st, "refused", () -> h.set(HALL_ID, WebOsProto.map("target", 20L)));
        }
        f.service = 0;

        Fake r = new Fake();
        r.put(ecobee(HALL, "heat_cool", "temperature", null, "target_temp_low", 20L, "target_temp_high", 24L));
        s = hub(r, TOKEN, "", "", HALL).set(HALL_ID, WebOsProto.map("low", 1L, "high", 25.1));
        eq("range", Arrays.asList(s.get("low"), s.get("high"), s.get("target")), Arrays.asList(7.2, 25.0, null));
        eq("range request", r.sent.get(0), "set_temperature {\"entity_id\":\"" + HALL + "\",\"target_temp_low\":7.2,\"target_temp_high\":25.0}");

        Fake old = new Fake();                                     // a version without temperature_unit, in °F
        Map<String, Object> e = ecobee(HALL, "heat", "temperature", 72L, "current_temperature", 71L, "min_temp", 45L, "max_temp", 92L, "target_temp_step", 0.5);
        ClimateProto.attributes(e).remove("temperature_unit");
        old.unit = "°F";
        old.put(e);
        s = hub(old, TOKEN, "", "", HALL).set(HALL_ID, WebOsProto.map("target", 73.4));
        eq("fahrenheit", Arrays.asList(s.get("unit"), s.get("step"), s.get("target")), Arrays.asList("F", 1.0, 73.0));

        Fake lag = new Fake();
        lag.lag = true;
        ClimateHub l = hub(lag, TOKEN, "", "", HALL);
        l.expectMs = 400;
        eq("a slow thermostat keeps the new target", l.set(HALL_ID, WebOsProto.map("target", 20L)).get("target"), 20.0);
        eq("in snapshots too", src(l.snapshot(false), 0).get("target"), 20.0);
        Thread.sleep(500);
        eq("but not for ever", src(l.snapshot(false), 0).get("target"), 22.2);

        Fake q = new Fake();
        ClimateHub quick = hub(q, TOKEN, "", "", HALL);
        quick.setGapMs = 500;
        List<Thread> threads = new ArrayList<>();
        AtomicInteger done = new AtomicInteger();
        quick.opened();
        quick.get(true);
        for (double v : new double[]{20, 20.5, 21, 21.5, 22, 23}) {
            Thread t = new Thread(() -> { try { quick.set(HALL_ID, WebOsProto.map("target", v)); done.incrementAndGet(); } catch (ClimateProto.Failure x) { x.printStackTrace(); } });
            t.start();
            threads.add(t);
            Thread.sleep(40);
        }
        for (Thread t : threads) t.join(5000);
        quick.closed();
        eq("all answered", done.get(), 6);
        eq("the last wins", Arrays.asList(q.sent.size(), q.sent.get(q.sent.size() - 1).contains("23.0")), Arrays.asList(2, true));
        check("one change per gap", q.sentAt.get(1) - q.sentAt.get(0) >= 490);
    }

    // ------------------------------------------------------------ for the widgets (WidgetClimate)

    /** One widget: what its page is sent comes out of `next`. */
    private static final class Page {
        final java.util.concurrent.LinkedBlockingQueue<String> got = new java.util.concurrent.LinkedBlockingQueue<>();
        final WidgetApi api;
        private long now;
        Page(String... may) { api = new WidgetApi(Arrays.asList(may), null, "{}", null, got::add); }
        void ask(String method, String args) { now += 5000; api.message("{\"i\":1,\"m\":\"climate." + method + "\",\"a\":" + args + "}", now); }
        Map<String, Object> next() throws Exception {
            String t = got.poll(10, java.util.concurrent.TimeUnit.SECONDS);
            return WebOsProto.Json.obj(WebOsProto.Json.parse(t));
        }
        Map<String, Object> call(String method, String args) throws Exception { ask(method, args); return next(); }
    }

    private static Map<String, Object> source(Map<String, Object> m) { return src(WebOsProto.Json.obj(m.get("v")), 0); }

    private static void widgets() throws Exception {
        Fake f = new Fake();
        ClimateHub[] h = {null};
        List<Runnable> heard = Collections.synchronizedList(new ArrayList<>());
        Memory m = new Memory();
        ClimateHub.Settings set = new ClimateHub.Settings(m, m);
        h[0] = new ClimateHub(set, () -> { for (Runnable r : new ArrayList<>(heard)) r.run(); });
        h[0].setGapMs = 50;
        AtomicInteger forms = new AtomicInteger(), told = new AtomicInteger();
        WidgetClimate p = new WidgetClimate(new WidgetClimate.App() {
            public ClimateHub hub() { return h[0]; }
            public void listen(Runnable r) { heard.add(r); }
            public void unlisten(Runnable r) { heard.remove(r); }
            public void setup(WidgetApi.Reply r) { forms.incrementAndGet(); r.ok(null); }
        });
        WidgetApi.register(p);
        Page sets = new Page("climate", "climate.set"), reads = new Page("climate"), none = new Page("state");
        eq("widget: not set up", WebOsProto.Json.obj(sets.call("get", "{}").get("v")).get("configured"), false);
        check("widget: setup opens the form", sets.call("setup", "{}").containsKey("v") && forms.get() == 1);
        eq("widget: no form without the permission", none.call("setup", "{}").get("e"), "permission");

        p.open(told::incrementAndGet);
        eq("widget: told at once what it missed", told.get() >= 1, true);
        set.save(f.url, TOKEN, Arrays.asList(new HomeAssistant.Choice(HALL, "")), "", "");
        h[0].reload();
        Map<String, Object> s = source(sets.call("get", "{}"));
        eq("widget: the temperature", Arrays.asList(s.get("current"), s.get("target"), s.get("canSet")), Arrays.asList(21.8, 22.2, true));
        eq("widget: canSet needs climate.set", source(reads.call("get", "{}")).get("canSet"), false);
        sets.api.event(p);
        reads.api.event(p);
        none.api.event(p);
        eq("widget: the event with climate.set", source(sets.next()).get("canSet"), true);
        eq("widget: the event without", source(reads.next()).get("canSet"), false);
        check("widget: no event without climate", none.got.isEmpty());

        String id = "\"id\":\"" + HALL_ID + "\"";
        int sent = f.sent.size();
        eq("widget: no change without climate.set", reads.call("set", "{" + id + ",\"target\":23}").get("e"), "permission");
        for (String bad : new String[]{"{\"target\":23}", "{" + id + "}", "{" + id + ",\"target\":\"23\"}", "{" + id + ",\"low\":20}", "{" + id + ",\"target\":23,\"mode\":\"off\"}",
                "{" + id + ",\"mode\":1}", "{\"id\":7,\"target\":23}", "{" + id + ",\"target\":1e999}"}) eq("widget: bad " + bad, sets.call("set", bad).get("e"), "bad");
        eq("widget: none of these was sent", f.sent.size(), sent);
        eq("widget: a change", WebOsProto.Json.obj(sets.call("set", "{" + id + ",\"target\":23,\"mode\":null}").get("v")).get("target"), 23.0);
        check("widget: it arrived", f.sent.size() == sent + 1 && f.sent.get(sent).contains("23"));
        eq("widget: the hub's codes: missing", sets.call("set", "{\"id\":\"other\",\"target\":23}").get("e"), "missing");
        eq("widget: the hub's codes: invalid", sets.call("set", "{" + id + ",\"mode\":\"dry\"}").get("e"), "invalid");

        f.delay = 700;                                             // a slow Home Assistant holds up nobody else
        long t = System.nanoTime();
        for (int i = 0; i < 20; i++) sets.ask("set", "{" + id + ",\"target\":" + (15 + i % 5) + "}");
        for (int i = 0; i < 20; i++) reads.ask("get", "{}");
        check("widget: the widgets' thread never waits", (System.nanoTime() - t) / 1_000_000 < 400);
        int answers = 0;
        for (int i = 0; i < 20; i++) { if (!sets.next().isEmpty()) answers++; if (!reads.next().isEmpty()) answers++; }
        eq("widget: each call is answered", answers, 40);
        f.delay = 0;

        p.close();
        eq("widget: closed, nobody listens", heard.size(), 0);
        WidgetApi.unregister(p);
        f.server.stop(0);
    }
}
