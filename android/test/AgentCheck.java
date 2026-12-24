// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import app.fling.tv.AgentRules;

import java.util.Collections;
import java.util.Map;

/** JVM self-check of the phone's half of Fling Agent's control link, and (through AgentRules) of the
 *  agent's own rules: who may talk, how long a line and how many requests, what is told on the TV.
 *  Sources: src/app/fling/AgentProto.java, tvagent/Wire.java, tvagent/Tell.java, test/AgentRules.java
 *  and the org.json stand-in; run-checks.sh has the list. The sockets themselves are not checked here. */
public final class AgentCheck {
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS AgentCheck " + AgentCheck.checks + " " + AgentCheck.failures)));
    }

    private static int failures, checks;

    public static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAILED: " + what); }
    }

    public static void eq(String what, Object got, Object want) {
        check(what + " — got " + got + ", want " + want, want == null ? got == null : want.equals(got));
    }

    /** A miss is remembered, but not longer than debugging is away. */
    private static void rest() {
        AgentRest r = new AgentRest();
        int t = r.begin("tv", 1000, 60000);
        check("the first try goes", t >= 0);
        r.missed("tv", t, 2000, 60000);
        check("a minute's rest after a miss", r.begin("tv", 30000, 60000) < 0);
        check("debugging that never went away changes nothing", !r.back("tv") && r.begin("tv", 30000, 60000) < 0);
        r.down("tv");
        check("away: still no knocking", r.begin("tv", 30000, 60000) < 0);
        check("back: told once", r.back("tv") && !r.back("tv"));
        int n = r.begin("tv", 30000, 60000);
        check("and tried at once", n >= 0);
        check("once, not at every press", r.begin("tv", 30001, 60000) < 0);
        // the try from before comes to its end only now
        r.down("tv");
        r.back("tv");
        r.missed("tv", n, 31000, 600000);
        check("a late miss from before isn't held against it", r.begin("tv", 31001, 60000) >= 0);
        check("another TV has its own", r.begin("tv2", 31001, 60000) >= 0);
        t = r.begin("none", 0, 60000);
        r.missed("none", t, 10, 600000);
        check("no agent there: ten minutes", r.begin("none", 500000, 60000) < 0);
        r.down("none");
        r.back("none");
        check("no agent before the restart: looked at anew after it", r.begin("none", 500001, 60000) >= 0);
    }

    public static void main(String[] a) throws Exception {
        hello();
        now();
        rows();
        lines();
        sameCode();
        rest();
        twoAnswers();
        eq("request", AgentProto.request(7, "launch", Collections.singletonMap("pkg", "a.b")), "{\"id\":7,\"op\":\"launch\",\"pkg\":\"a.b\"}\n");
        for (String no : new String[]{"Failure [INSTALL_FAILED_INSUFFICIENT_STORAGE]", "Failure [INSTALL_FAILED_VERIFICATION_FAILURE]", "Failure [INSTALL_FAILED_ABORTED: User rejected permissions]",
                "Failure [INSTALL_PARSE_FAILED_NO_CERTIFICATES: signatures do not match]", "Success", ""}) check("taken off the TV for: " + no, !AgentProto.otherKey(no));
        check("another key", AgentProto.otherKey("Failure [INSTALL_FAILED_UPDATE_INCOMPATIBLE: Existing package app.fling.tv signatures do not match newer version; ignoring!]"));
        String own = "Failure [INSTALL_FAILED_UPDATE_INCOMPATIBLE: Existing package app.fling.tv signatures do not match newer version; ignoring!]";
        check("the button puts ours on over another key", AgentProto.takeOff(own, true));
        check("taken off the TV by itself", !AgentProto.takeOff(own, false));
        check("taken off for no room", !AgentProto.takeOff("Failure [INSTALL_FAILED_INSUFFICIENT_STORAGE]", true));
        String agent = new String(java.nio.file.Files.readAllBytes(java.nio.file.Paths.get("src/app/fling/TvAgent.java")), java.nio.charset.StandardCharsets.UTF_8);
        String self = agent.substring(agent.indexOf("static void adbUp("), agent.indexOf("private static int sdk("));
        check("the update by itself says it was not asked", self.contains("install(c, adb, host, false)"));
        eq("refused with a code", AgentProto.refusal("\tpkg: /data/x\nFailure [INSTALL_FAILED_VERIFICATION_FAILURE: x]\n"), "INSTALL_FAILED_VERIFICATION_FAILURE");
        eq("refused with a stack trace (Android 16, no room)", AgentProto.refusal("\nException occurred while executing 'install':\nandroid.os.ParcelableException: java.io.IOException: Requested internal only, but not enough space\n\tat android.util.X.wrap(X.java:34)\n"), "Requested internal only, but not enough space");
        eq("refused without a word", AgentProto.refusal(""), "");
        check("8 -> 9", AgentProto.outdated(8, 9, null, "9/67"));
        check("a very old one", AgentProto.outdated(1, 9, null, "9/67"));
        check("put by itself on a TV without one", !AgentProto.outdated(0, 9, null, "9/67"));
        check("taken off the TV a moment ago, put on again by itself", !AgentProto.mayPut(0, false) && !AgentProto.mayPut(-1, false));
        check("the button puts it on", AgentProto.mayPut(0, true) && AgentProto.mayPut(-1, true));
        check("an older one there is updated", AgentProto.mayPut(8, false));
        check("the same", !AgentProto.outdated(9, 9, null, "9/67"));
        check("a newer one taken back", !AgentProto.outdated(10, 9, null, "9/67"));
        check("a second try with the same FlingPort", !AgentProto.outdated(8, 9, "9/67", "9/67"));
        check("the next FlingPort may try", AgentProto.outdated(8, 9, "9/67", "9/68"));
        eq("subscribe", AgentProto.subscribe(2), "{\"id\":2,\"op\":\"sub\",\"events\":[\"fg\",\"media\",\"volume\",\"screen\"]}\n");
        AgentRules.run();
        System.out.println(failures == 0 ? "AgentCheck: all " + checks + " checks passed" : "AgentCheck: " + failures + " of " + checks + " FAILED");
        if (failures != 0) System.exit(1);
    }

    private static final String V8 = "{\"ev\":\"hello\",\"proto\":1,\"code\":8,\"version\":\"0.11.0\",\"sdk\":36,"
            + "\"features\":[\"ping\",\"now\",\"launch\",\"volume\",\"health\",\"sub\",\"dim\",\"capture\",\"ev.fg\"],"
            + "\"perm\":{\"usage\":true,\"media\":true,\"overlay\":false}}";

    private static void hello() {
        AgentProto.Hello h = AgentProto.hello(V8);
        eq("code", h.code, 8);
        check("agent 8 tells what plays", h.tellsNow());
        check("agent 8 has no info", !h.features.contains("info"));
        check("no overlay permission: it opens nothing", !h.opens());
        check("a newer protocol only grows", AgentProto.hello("{\"ev\":\"hello\",\"proto\":3,\"new\":{\"x\":[1]}}") != null);
        check("nothing granted", !AgentProto.hello("{\"ev\":\"hello\",\"proto\":1,\"features\":[\"now\"]}").tellsNow());
        eq("not an agent", AgentProto.hello("SSH-2.0"), null);
        eq("an event is no hello", AgentProto.hello("{\"ev\":\"fg\",\"pkg\":\"a.b\"}"), null);
        eq("no protocol", AgentProto.hello("{\"ev\":\"hello\"}"), null);
        eq("empty", AgentProto.hello(""), null);
        eq("nested without end", AgentProto.hello("{\"ev\":" + "[".repeat(300_000)), null);
    }

    private static AgentProto.Now now(String s) { return AgentProto.now(AgentProto.object(s)); }

    private static void now() {
        AgentProto.Now n = now("{\"id\":1,\"ok\":true,\"fg\":\"com.example.tv\",\"uptime\":90000,\"volume\":{\"level\":5,\"max\":15,\"muted\":false},"
                + "\"sessions\":[{\"pkg\":\"com.example.tv\",\"state\":3,\"pos\":61000,\"speed\":1.5,\"upd\":80000,\"title\":\"Film, part 2\",\"artist\":null,\"dur\":5400000},"
                + "{\"pkg\":\"com.example.idle\"}]}");
        eq("app in front", n.top, "com.example.tv");
        eq("volume", n.level + "/" + n.max, "5/15");
        eq("clock", n.uptime, 90000.0);
        eq("sessions", n.sessions.size(), 2);
        Map<String, Object> s = n.sessions.get(0);
        eq("state", s.get("st"), 3);
        eq("position", s.get("pos"), 61000L);
        eq("speed", s.get("speed"), 1.5);
        eq("title with a comma", s.get("title"), "Film, part 2");
        eq("null artist", s.get("artist"), null);
        eq("length", s.get("dur"), 5400000L);
        eq("no state", n.sessions.get(1).get("st"), null);
        eq("no media access: the shell", now("{\"fg\":\"a.b\",\"sessions\":null}"), null);
        eq("no usage access: the shell", now("{\"fg\":null,\"sessions\":[]}"), null);
        eq("no usage events: the shell", now("{\"fg\":\"\",\"sessions\":[]}"), null);
        eq("no volume", now("{\"fg\":\"a.b\",\"sessions\":[]}").max, -1);
        eq("no answer", AgentProto.now(null), null);
    }

    /** The phone offers "Update" while the agent on the TV has a lower code than VERSION_CODE, and installs the APK
     *  in assets: a higher code there than in the APK, and the offer never ends. */
    /** Fling Agent and the names and icons of the TV's apps: neither answer speaks for the other. */
    private static void twoAnswers() throws Exception {
        check("names: 1.0.0 that never asked, and a yes, stay", AgentProto.namesOn(null) && AgentProto.namesOn("yes"));
        check("names: a no stays, a question isn't a yes", !AgentProto.namesOn("no") && !AgentProto.namesOn("ask"));
        check("names: their tool on the TV is a yes", AgentProto.namesThere("/data/local/tmp/fling-icons.dex\n"));
        check("names: an agent on the TV is not", !AgentProto.namesThere("package:/data/app/app.fling.tv-1/base.apk\n") && !AgentProto.NAMES_THERE.contains("app.fling.tv"));
        String all = new String(java.nio.file.Files.readAllBytes(java.nio.file.Paths.get("src/app/fling/MainActivity.java")), java.nio.charset.StandardCharsets.UTF_8).replace("\r", "");
        for (String f : new String[]{"private boolean pollAgent(", "private void agentUpdate(", "private void installAgent(", "private void removeAgent("}) {
            int at = all.indexOf(f), end = all.indexOf("\n    }\n", at);
            check("the agent asks nothing about names: " + f, at > 0 && end > at && !all.substring(at, end).matches("(?s).*(helperAllowed|tv_helper|namesOn).*"));
        }
        Map<String, String> m = AgentProto.plain("manufacturer=ACME\nmodel=TV Box=2\nandroid=14\nsecurity=\nscreen=1920x1080\nuptime=7200\napps=81\n"
                + "MemTotal:        2000000 kB\nMemAvailable:     500000 kB\n/dev/block/dm-5   6000000 2000000 4000000  34% /data\n");
        eq("a TV without the tool: its model", m.get("manufacturer") + " " + m.get("model"), "ACME TV Box=2");
        eq("memory", m.get("ram_total") + " " + m.get("ram_free"), "2048000000 512000000");
        eq("storage", m.get("disk_total") + " " + m.get("disk_free"), "6144000000 4096000000");
        eq("nothing said", m.get("security"), null);
        eq("an old shell", AgentProto.plain("sh: tail: not found\n").size(), 0);
    }

    private static void sameCode() throws Exception {
        java.io.File apk = new java.io.File("assets/tv-agent.apk");
        if (!apk.isFile()) return;                                 // F-Droid builds its own
        String said = new String(java.nio.file.Files.readAllBytes(java.nio.file.Paths.get("src/app/fling/TvAgent.java")), java.nio.charset.StandardCharsets.UTF_8);
        java.util.regex.Matcher m = java.util.regex.Pattern.compile("VERSION_CODE = (\\d+);").matcher(said);
        check("VERSION_CODE in TvAgent.java", m.find());
        java.nio.ByteBuffer b;
        try (java.util.zip.ZipFile z = new java.util.zip.ZipFile(apk)) {
            b = java.nio.ByteBuffer.wrap(z.getInputStream(z.getEntry("AndroidManifest.xml")).readAllBytes()).order(java.nio.ByteOrder.LITTLE_ENDIAN);
        }
        int name = -1, code = -1;                                  // Android's binary XML: chunks of {type, header, size}
        for (int at = 8; at < b.limit() && code < 0; at += b.getInt(at + 4)) {
            int type = b.getShort(at);
            if (type == 0x180) { for (int i = 0; 8 + 4 * i < b.getInt(at + 4); i++) if (b.getInt(at + 8 + 4 * i) == 0x0101021b) name = i; }   // versionCode
            else if (type == 0x102) { for (int i = 0; i < b.getShort(at + 28); i++) if (b.getInt(at + 36 + 20 * i + 4) == name) code = b.getInt(at + 36 + 20 * i + 16); }
        }
        eq("the agent's code in assets/tv-agent.apk (not signed anew yet? windows/android-key.ps1 -Agent)", code, Integer.parseInt(m.group(1)));
    }

    private static void lines() throws Exception {
        java.io.InputStream in = new java.io.ByteArrayInputStream("{\"a\":\"привет\"}\n\nhalf".getBytes(java.nio.charset.StandardCharsets.UTF_8));
        eq("a line", AgentProto.line(in), "{\"a\":\"привет\"}");
        eq("an empty one", AgentProto.line(in), "");
        eq("half a line is none", AgentProto.line(in), null);
        long[] read = {0};
        boolean cut = false;
        try { AgentProto.line(new java.io.InputStream() { @Override public int read() { read[0]++; return 'x'; } }); } catch (java.io.IOException e) { cut = true; }
        check("a line without end fills the phone's memory: " + read[0], cut && read[0] <= AgentProto.MAX_LINE + 1);
    }

    private static void rows() {
        String s = "{\"rows\":[[\"ram_free\",\"1000\"],[\"problem\",\"disk_low\\t348 MB\"],[\"broken\"]]}";
        eq("rows", AgentProto.rows(AgentProto.object(s)).size(), 2);
        eq("map", AgentProto.map(AgentProto.rows(AgentProto.object(s))).get("ram_free"), "1000");
        String q = AgentProto.asQuery(AgentProto.rows(AgentProto.object(s)));
        check("as content query", q.contains("Row: ") && q.contains("key=problem, value=disk_low\t348 MB\n"));
        eq("none", AgentProto.rows(null).size(), 0);
        eq("not rows", AgentProto.rows(AgentProto.object("{\"rows\":5}")).size(), 0);
    }
}
