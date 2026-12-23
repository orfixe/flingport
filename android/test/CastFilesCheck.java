// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.io.ByteArrayInputStream;
import java.io.DataInputStream;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;

import org.json.JSONArray;
import org.json.JSONObject;

/** JVM self-check of the phone's files going to the TV (Cast.load), no device needed: the real class
 *  against a fake player (test/jvm/switch). Run by test/run-checks.sh. */
public final class CastFilesCheck {
    // one line CI reads (.github/workflows/tests.yml): name, checks run, failures
    static {
        Runtime.getRuntime().addShutdownHook(new Thread(() -> System.out.println("CHECKS CastFilesCheck " + CastFilesCheck.checks + " " + CastFilesCheck.failures)));
    }

    private static int failures, checks;
    private static final String TV = "192.0.2.10";

    private interface Case { void run() throws Exception; }
    private interface Cond { boolean ok() throws Exception; }

    public static void main(String[] a) {
        one("album", CastFilesCheck::album);
        one("two shares", CastFilesCheck::twoShares);
        one("a wrong button", CastFilesCheck::wrongButton);
        System.out.println(failures == 0 ? "CastFilesCheck: all checks passed" : "CastFilesCheck: " + failures + " FAILED");
        System.exit(failures == 0 ? 0 : 1);
    }

    private static void one(String name, Case c) {
        Tls.TVS.clear();
        try { c.run(); } catch (Throwable e) { check(name + ": " + e, false); }
    }

    private static void check(String what, boolean ok) {
        checks++;
        if (!ok) { failures++; System.out.println("FAIL " + what); }
    }

    private static boolean within(int ms, Cond c) throws Exception {
        long end = System.nanoTime() + ms * 1_000_000L;
        while (System.nanoTime() < end) { if (c.ok()) return true; Thread.sleep(10); }
        return c.ok();
    }

    // ------------------------------------------------------------ the fake player

    private static final class Said implements Cast.Listener {
        final List<String> all = new CopyOnWriteArrayList<>();
        @Override public void onStatus(Cast.Status s) {}
        @Override public void onError(String m) { all.add("error"); }
        @Override public void onLoadFailed(String m) { all.add("load failed"); }
    }

    private static byte[] frame(String ns, JSONObject p) {
        byte[] d = new Proto.W().varint(1, 0).str(2, "app-1").str(3, "sender-0").str(4, ns).varint(5, 0).str(6, p.toString()).out();
        return java.nio.ByteBuffer.allocate(4 + d.length).putInt(d.length).put(d).array();
    }

    private static byte[] playerOpen() throws Exception {
        return frame(Cast.NS_RECV, new JSONObject().put("type", "RECEIVER_STATUS").put("status", new JSONObject()
                .put("applications", new JSONArray().put(new JSONObject().put("appId", Cast.DEFAULT_RECEIVER).put("transportId", "app-1").put("sessionId", "s-1")))));
    }

    private static byte[] plays(String url) throws Exception {
        return frame(Cast.NS_MEDIA, new JSONObject().put("type", "MEDIA_STATUS").put("status", new JSONArray().put(new JSONObject()
                .put("mediaSessionId", 7).put("playerState", "PLAYING").put("currentTime", 1)
                .put("media", new JSONObject().put("contentId", url).put("duration", 60)))));
    }

    private static byte[] answer(String type, long to) throws Exception {
        return frame(Cast.NS_MEDIA, new JSONObject().put("type", type).put("requestId", to));
    }

    /** The commands of this type the phone has sent, and nothing larger than a Cast message may be. */
    private static List<JSONObject> sent(FakeSocket s, String type) throws Exception {
        List<JSONObject> out = new ArrayList<>();
        for (byte[] b : new ArrayList<>(s.sent)) {
            if (b.length > 65536) check("a message of " + b.length + " bytes: the TV hangs up at 64 KB", false);
            DataInputStream in = new DataInputStream(new ByteArrayInputStream(b));
            String p = new Proto.R(Proto.readFully(in, in.readInt())).str(6);
            JSONObject o = p == null ? null : new JSONObject(p);
            if (o != null && type.equals(o.optString("type"))) out.add(o);
        }
        return out;
    }

    private static List<Cast.Media> photos(int n, String of) {
        List<Cast.Media> l = new ArrayList<>();
        for (int i = 0; i < n; i++) {
            Cast.Media m = new Cast.Media("http://192.0.2.5:40000/0123456789abcdef0123456789abcdef/" + of + i + "/photo.jpg", "Фото с отпуска " + i, "image/jpeg");
            m.image = m.url;
            l.add(m);
        }
        return l;
    }

    // ------------------------------------------------------------ the checks

    private static void album() throws Exception {
        FakeSocket tv = new FakeSocket();
        Tls.TVS.put(TV, port -> tv);
        Cast c = new Cast(null, new Said());
        c.connect(TV);
        tv.say(playerOpen());
        within(2000, () -> sent(tv, "CONNECT").size() == 2);
        List<Cast.Media> all = photos(300, "a");
        c.load(all);
        check("the album goes out", within(2000, () -> sent(tv, "QUEUE_LOAD").size() == 1));
        tv.say(plays("http://192.0.2.9/before.mp4"));
        Thread.sleep(200);
        check("the rest is not added to what played before", sent(tv, "QUEUE_INSERT").isEmpty());
        tv.say(plays(all.get(0).url));
        List<String> got = new ArrayList<>();
        within(2000, () -> {
            got.clear();
            List<JSONObject> parts = sent(tv, "QUEUE_LOAD");
            parts.addAll(sent(tv, "QUEUE_INSERT"));
            for (JSONObject p : parts) for (int i = 0; i < p.optJSONArray("items").length(); i++)
                got.add(p.optJSONArray("items").optJSONObject(i).optJSONObject("media").optString("contentId"));
            return got.size() >= 300;
        });
        boolean order = got.size() == 300;
        for (int i = 0; order && i < 300; i++) order = got.get(i).equals(all.get(i).url);
        check("every photo once and in order: " + got.size(), order);
        for (JSONObject p : sent(tv, "QUEUE_INSERT")) check("into the running queue", p.optLong("mediaSessionId", 0) == 7);
        int n = sent(tv, "QUEUE_INSERT").size();
        tv.say(plays(all.get(0).url));
        Thread.sleep(200);
        check("added once only", sent(tv, "QUEUE_INSERT").size() == n && n > 0);
    }

    /** The second file pushes the first one out: the TV says so, and that is no failure of the second. */
    private static void twoShares() throws Exception {
        FakeSocket tv = new FakeSocket();
        Tls.TVS.put(TV, port -> tv);
        Said said = new Said();
        Cast c = new Cast(null, said);
        c.connect(TV);
        tv.say(playerOpen());
        within(2000, () -> sent(tv, "CONNECT").size() == 2);
        c.load(photos(1, "a"));
        c.load(photos(1, "b"));
        check("both are sent", within(2000, () -> sent(tv, "LOAD").size() == 2));
        long first = sent(tv, "LOAD").get(0).optLong("requestId", 0), second = sent(tv, "LOAD").get(1).optLong("requestId", 0);
        tv.say(answer("LOAD_CANCELLED", first));
        Thread.sleep(200);
        check("the first one's end is told as a failure: " + said.all, said.all.isEmpty());
        tv.say(answer("LOAD_FAILED", second));
        check("a file the TV can't open is told", within(2000, () -> said.all.contains("load failed")));
        c.load(photos(2, "c"));
        check("a list is sent", within(2000, () -> sent(tv, "QUEUE_LOAD").size() == 1));
        said.all.clear();
        tv.say(answer("INVALID_REQUEST", sent(tv, "QUEUE_LOAD").get(0).optLong("requestId", 0)));
        check("a list the player refuses is told", within(2000, () -> said.all.contains("load failed")));
    }

    /** Pause pressed before anything plays is an error of the button, not of the file on its way. */
    private static void wrongButton() throws Exception {
        FakeSocket tv = new FakeSocket();
        Tls.TVS.put(TV, port -> tv);
        Said said = new Said();
        Cast c = new Cast(null, said);
        c.connect(TV);
        within(2000, () -> !sent(tv, "GET_STATUS").isEmpty());
        c.load(photos(1, "a"));
        within(2000, () -> !sent(tv, "LAUNCH").isEmpty());
        c.pause();
        check("the button's error: " + said.all, within(2000, () -> said.all.contains("error")) && !said.all.contains("load failed"));
    }
}
