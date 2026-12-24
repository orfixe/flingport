// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.content.Context;

import org.json.JSONObject;

import java.io.BufferedInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Fling Agent (app.fling.tv, assets/tv-agent.apk) put on the TV over ADB; the same steps as
 *  desktop/fling_tvagent.py ensure(). Background thread. Talk: the open link to it. */
final class TvAgent {
    private TvAgent() {}

    static final String PKG = "app.fling.tv";
    /** The versionCode of the APK in assets, as in android/tvagent/AndroidManifest.xml. What an agent on
     *  the TV can do is asked of the agent itself (AgentProto.Hello), never concluded from this. */
    static final int VERSION_CODE = 10;
    private static final Pattern CODE = Pattern.compile("versionCode=(\\d+)");

    /** The agent's versionCode on the TV, 0 when it isn't there. */
    static int installed(AdbLink link) throws IOException {
        Matcher m = CODE.matcher(link.shell("dumpsys package " + PKG + " | grep -m1 versionCode", 8000));
        return m.find() ? Integer.parseInt(m.group(1)) : 0;
    }

    static int installed(Adb adb, String host) throws Exception {
        try (AdbLink link = AdbLink.open(adb, host, 5555)) { return installed(link); }
    }

    /** `asked`: by the button. By itself (adbUp) an agent signed with another key is left as it is. */
    static void install(Context c, Adb adb, String host, boolean asked) throws Exception {
        byte[] apk = Guard.asset(c, "tv-agent.apk");
        final String at = "/data/local/tmp/fling-agent-" + Long.toHexString(System.nanoTime()) + ".apk";   // two phones at once: each its own file
        try (AdbLink link = AdbLink.open(adb, host, 5555)) {
            int there = installed(link);
            if (!AgentProto.mayPut(there, asked)) throw new IOException("taken off the TV meanwhile, not put on again");
            if (there < VERSION_CODE) {
                String out;
                try {
                    link.push(apk, at, 0100644);
                    out = link.shell("pm install -r " + at, 120000);
                    if (AgentProto.takeOff(out, asked)) {
                        link.shell("pm uninstall " + PKG, 30000);
                        out = link.shell("pm install " + at, 120000);
                        Diag.log("agent", host + ": another key, taken off and " + (out.contains("Success") ? "put on anew" : "NOT put on again: " + AgentProto.refusal(out)));
                    }
                } finally {
                    try { link.shell("rm -f " + at, 5000); } catch (IOException ignored) {}   // the link is gone, the file is small
                }
                if (!out.contains("Success")) throw new IOException(AgentProto.refusal(out));
            }
            int sdk = sdk(link);
            link.shell("pm grant " + PKG + " android.permission.WRITE_SECURE_SETTINGS", 12000);
            link.shell("appops set " + PKG + " SYSTEM_ALERT_WINDOW allow", 12000);
            link.shell("appops set " + PKG + " GET_USAGE_STATS allow", 12000);
            link.shell("cmd appops write-settings", 12000);        // on disk now: Android writes them up to 30 min later, and a power cut comes sooner
            if (sdk >= 27) link.shell("cmd notification allow_listener " + PKG + "/" + PKG + ".MediaListener", 12000);
            if (sdk >= 33) link.shell("pm grant " + PKG + " android.permission.POST_NOTIFICATIONS", 12000);
            start(link, sdk);
        }
    }

    /** What `installed` finds, by its name ("0.14.0"); "" when it isn't there. */
    static String version(Adb adb, String host) throws Exception {
        try (AdbLink link = AdbLink.open(adb, host, 5555)) {
            Matcher m = Pattern.compile("versionName=(\\S+)").matcher(link.shell("dumpsys package " + PKG + " | grep -m1 versionName", 8000));
            return m.find() ? m.group(1) : "";
        }
    }

    /** Takes the agent off the TV, and nothing else. */
    static void remove(Adb adb, String host) throws Exception {
        try (AdbLink link = AdbLink.open(adb, host, 5555)) {
            String out = link.shell("pm uninstall " + PKG, 60000);
            if (!out.contains("Success") && installed(link) > 0) throw new IOException(AgentProto.refusal(out));
        }
    }

    /** The TVs looked at since their ADB came up. */
    private static final Set<String> seen = ConcurrentHashMap.newKeySet();
    /** A computer that updates the agent, too, does so as soon as ADB is up: it goes first. */
    private static final long LET_OTHERS_MS = 8000;

    static void adbDown(String host) { seen.remove(host); }

    /** This TV's ADB answers: an older agent there is updated (AgentProto.outdated), without a word when that fails:
     *  the old one goes on working and the TV's window has its button. `plays`: the TV or this phone is in the middle
     *  of something: not now, but when ADB comes up the next time; `away`: the app isn't on screen any more: looked at
     *  again when it is. `known`: the code its open link told, 0: none. Any thread, returns at once. */
    static void adbUp(Context c, Adb adb, String host, int known, java.util.function.BooleanSupplier plays, java.util.function.BooleanSupplier away,
                      Runnable notice, Runnable done) {
        if (!seen.add(host) || known >= VERSION_CODE || plays.getAsBoolean()) return;
        final android.content.SharedPreferences p = c.getSharedPreferences("agent", Context.MODE_PRIVATE);
        final String now = VERSION_CODE + "/" + BuildConfig.VERSION_CODE;
        Thread t = new Thread(() -> {
            try {
                if (!AgentProto.outdated(installed(adb, host), VERSION_CODE, null, now)) return;
                final String tried = "tried_" + TvMoves.who(adb.shell(host, TvMoves.IDENT), host);      // the TV itself: another one may get this address
                if (now.equals(p.getString(tried, null))) return;
                Thread.sleep(LET_OTHERS_MS);
                if (plays.getAsBoolean()) return;
                if (away.getAsBoolean()) { seen.remove(host); return; }
                int code = installed(adb, host);
                if (!AgentProto.outdated(code, VERSION_CODE, p.getString(tried, null), now)) return;
                p.edit().putString(tried, now).commit();              // before the try: whatever becomes of it, it was the one
                notice.run();
                install(c, adb, host, false);
                Diag.log("agent", host + ": updated by itself from " + code + " to " + installed(adb, host));
                done.run();
            } catch (Exception e) {
                Diag.log("agent", host + ": not updated: " + e.getMessage());
            }
        }, "agent-update");
        t.setDaemon(true);
        t.start();
    }

    private static int sdk(AdbLink link) throws IOException {
        try { return Integer.parseInt(link.shell("getprop ro.build.version.sdk", 5000).trim()); }
        catch (NumberFormatException e) { return 0; }
    }

    private static void start(AdbLink link, int sdk) throws IOException {
        link.shell("am " + (sdk >= 26 || sdk == 0 ? "start-foreground-service" : "startservice") + " -n " + PKG + "/.AgentService", 12000);
    }

    /** The control link to the agent of the TV on screen (AgentProto), held while the app is on screen:
     *  the app in front, what plays and the volume come when they change, and one small question
     *  replaces the shell commands that start several programs on the TV every few seconds. Any agent
     *  from 6 on; without one everything goes over the shell as before. Blocking, background threads,
     *  except up(), code() and close(). */
    static final class Talk {
        /** An agent that didn't answer (Android may freeze it) is asked again after this. */
        private static final long AGAIN_MS = 60000;
        /** A TV without the agent. */
        private static final long NONE_MS = 10 * 60000;
        private static final int ANSWER_MS = 1500;
        /** Its state read anew, and what it can put right by itself put right: longer on a slow TV. */
        private static final int HEALTH_MS = 8000;

        private static final class Line {
            final String host;
            final AdbLink link;
            final AdbLink.Stream st;
            final int ticket;
            volatile AgentProto.Hello hello;
            Line(String host, AdbLink link, AdbLink.Stream st, int ticket) { this.host = host; this.link = link; this.st = st; this.ticket = ticket; }
        }

        private final Runnable changed;
        private final AtomicInteger ids = new AtomicInteger();
        private final Map<Integer, ArrayBlockingQueue<JSONObject>> waiting = new ConcurrentHashMap<>();
        private final Set<String> started = Collections.newSetFromMap(new ConcurrentHashMap<>());
        private final AgentRest rest = new AgentRest();
        private final Object opening = new Object();
        private volatile Line line;
        private volatile int era;                                  // close() ends what is still connecting

        /** changed: something on the TV did (reader thread). */
        Talk(Runnable changed) { this.changed = changed; }

        private Line line(String host) {
            Line l = line;
            return l != null && l.hello != null && l.st.isOpen() && l.host.equals(host) ? l : null;
        }

        boolean up(String host) { return line(host) != null; }

        /** The agent's versionCode, 0 when the link isn't up. */
        int code(String host) { Line l = line(host); return l == null ? 0 : l.hello.code; }

        /** After an install: try at once. */
        void forget(String host) { rest.clear(host); started.remove(host); close(); }

        /** Debugging on this TV doesn't answer. */
        void adbDown(String host) { rest.down(host); }

        /** A command got its answer. True: debugging had been away, the link may be tried at once. Opens nothing itself. */
        boolean adbBack(String host) {
            if (!rest.back(host)) return false;
            started.remove(host);
            return true;
        }

        void close() {
            era++;
            Line l = line;
            line = null;
            if (l != null) end(l);
        }

        private void end(Line l) {                                 // it writes to the TV: not on the main thread
            Thread t = new Thread(() -> { l.st.close(); l.link.close(); }, "agent-close");
            t.setDaemon(true);
            t.start();
        }

        private static long now() { return android.os.SystemClock.elapsedRealtime(); }

        private void fail(Line l) {
            rest.missed(l.host, l.ticket, now(), AGAIN_MS);
            if (line == l) line = null;
            end(l);
        }

        private Line open(Adb adb, String host) {
            Line l = line(host);
            if (l != null) return l;
            synchronized (opening) {
                if ((l = line(host)) != null) return l;
                final int ticket = rest.begin(host, now(), AGAIN_MS);
                if (ticket < 0) return null;
                int mine = era;
                Line old = line;
                line = null;
                if (old != null) end(old);
                AdbLink link = null;
                try {
                    link = AdbLink.open(adb, host, 5555);
                    l = new Line(host, link, stream(link, host, ticket), ticket);
                    ArrayBlockingQueue<JSONObject> first = new ArrayBlockingQueue<>(1);
                    final Line it = l;
                    Thread r = new Thread(() -> read(it, first), "agent-link");
                    r.setDaemon(true);
                    r.start();
                    if (first.poll(3, TimeUnit.SECONDS) == null) throw new IOException("no hello");
                    if (mine != era) throw new IOException("no longer needed");
                    l.st.write(AgentProto.subscribe(ids.incrementAndGet()).getBytes(StandardCharsets.UTF_8));
                    line = l;
                    if (mine != era) { line = null; throw new IOException("no longer needed"); }
                    Diag.log("agent", host + ": link up, agent " + l.hello.code);
                    rest.clear(host);
                    return l;
                } catch (Exception e) {
                    if (link != null) link.close();
                    if (mine != era) rest.clear(host);
                    else Diag.log("agent", host + ": " + e.getMessage());
                    return null;
                }
            }
        }

        /** The agent's socket; an installed agent that isn't running (stopped in the TV's settings) is started once. */
        private AdbLink.Stream stream(AdbLink link, String host, int ticket) throws Exception {
            try { return link.open(AgentProto.SOCKET, 3000); }
            catch (IOException e) {
                if (!link.isOpen()) throw e;
                if (!link.shell("pm path " + PKG, 8000).contains("package:")) {
                    rest.missed(host, ticket, now(), NONE_MS);
                    throw new IOException("no agent on this TV");
                }
                if (!started.add(host)) throw e;
                TvAgent.start(link, sdk(link));
                Thread.sleep(1000);
                return link.open(AgentProto.SOCKET, 3000);
            }
        }

        private void read(Line l, ArrayBlockingQueue<JSONObject> first) {
            try {
                InputStream in = new BufferedInputStream(l.st.in);
                String s = AgentProto.line(in);
                l.hello = s == null ? null : AgentProto.hello(s);
                if (l.hello == null) return;
                first.add(new JSONObject());
                while ((s = AgentProto.line(in)) != null) {
                    JSONObject o = AgentProto.object(s);
                    if (o == null) continue;
                    if (o.has("id")) {
                        ArrayBlockingQueue<JSONObject> q = waiting.remove((int) o.optLong("id", 0));
                        if (q != null) q.offer(o);
                    } else if (o.has("ev") && line == l) changed.run();
                }
            } catch (IOException ignored) {
            } finally {
                if (line == l) { line = null; end(l); }            // the TV sleeps or restarts: opened anew by the next now()
            }
        }

        /** The answer, or null: no link, no answer in time (then the link goes, too), or "ok": false. */
        private JSONObject ask(String host, String op, Map<String, ?> args) { return ask(host, op, args, ANSWER_MS); }

        private JSONObject ask(String host, String op, Map<String, ?> args, int ms) {
            Line l = line(host);
            if (l == null) return null;
            int id = ids.incrementAndGet();
            ArrayBlockingQueue<JSONObject> q = new ArrayBlockingQueue<>(1);
            waiting.put(id, q);
            try {
                l.st.write(AgentProto.request(id, op, args).getBytes(StandardCharsets.UTF_8));
                JSONObject r = q.poll(ms, TimeUnit.MILLISECONDS);
                if (r == null) { Diag.log("agent", host + ": no answer to " + op); fail(l); return null; }
                return r.optBoolean("ok", false) ? r : null;
            } catch (IOException e) { fail(l); return null; }
            catch (InterruptedException e) { Thread.currentThread().interrupt(); return null; }
            finally { waiting.remove(id); }
        }

        /** What the TV does now; opens the link. null: ask the shell. */
        AgentProto.Now now(Adb adb, String host) {
            Line l = open(adb, host);
            return l == null || !l.hello.tellsNow() ? null : AgentProto.now(ask(host, "now", null));
        }

        /** The agent opened the app; false: another way must. */
        boolean launch(String host, String pkg) {
            Line l = line(host);
            return l != null && l.hello.opens() && ask(host, "launch", Collections.singletonMap("pkg", pkg)) != null;
        }

        /** Sets the TV's volume (0..100): {level, max} when it took it, else null. */
        int[] volume(String host, int pct) {
            Line l = line(host);
            if (l == null || !l.hello.features.contains("volume")) return null;
            JSONObject r = ask(host, "volume", null), v = r == null ? null : r.optJSONObject("volume");
            int max = v == null ? 0 : (int) v.optLong("max", 0);
            if (max <= 0) return null;
            int want = Math.round(pct * max / 100f);
            if (v.optLong("level", -1) != want) {
                r = ask(host, "volume", Collections.singletonMap("set", want));
                v = r == null ? null : r.optJSONObject("volume");
            }
            return v == null || v.optLong("level", -1) != want ? null : new int[]{want, max};
        }

        /** The dimming a computer may have switched on, off: before the agent goes. */
        void undim(String host) {
            Line l = line(host);
            if (l != null && l.hello.features.contains("dim")) ask(host, "dim", Collections.singletonMap("level", 0));
        }

        /** Model, screen, memory, storage under TvIcons.info's names; null: an agent without it. */
        Map<String, String> info(String host) {
            Line l = line(host);
            if (l == null || !l.hello.features.contains("info")) return null;
            List<String[]> rows = AgentProto.rows(ask(host, "info", null));
            return rows.isEmpty() ? null : AgentProto.map(rows);
        }

        /** The TV's state and problems as `content query` prints them, or null. */
        String health(String host) {
            Line l = line(host);
            if (l == null || !l.hello.features.contains("health")) return null;
            List<String[]> rows = AgentProto.rows(ask(host, "health", Collections.singletonMap("fresh", true), HEALTH_MS));
            return rows.isEmpty() ? null : AgentProto.asQuery(rows);
        }
    }
}
