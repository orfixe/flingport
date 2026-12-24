// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.content.Context;

import org.json.JSONObject;

import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.function.Consumer;

/** Philips TVs without Android TV, over Philips' JointSpace: JSON over plain HTTP on port 1925
 *  (NetTvProto has the requests). Keys, the volume as a level, standby; on over Wake-on-LAN.
 *  The TV has no typing, links or files over this remote. A Philips with Android TV keeps
 *  FlingPort's normal remote (NetTv never takes an address that answers on 6466). */
final class PhilipsTv extends NetTv {
    private volatile int min = 0, max = 60;                 // the TV's own volume scale

    PhilipsTv(Context ctx, Listener l, Consumer<String> claim) { super(ctx, l, claim); }

    @Override public String id() { return "philips"; }
    @Override public String tag() { return "Philips JointSpace"; }
    @Override public String label() { return "Philips · JointSpace"; }
    @Override public int[] ports() { return new int[]{NetTvProto.PHILIPS_PORT}; }
    /** No search target of its own: it answers as a media renderer, then port 1925 says the rest. */
    @Override public String[] targets() { return new String[]{WebOsProto.ST_RENDERER, "urn:schemas-upnp-org:device:Basic:1"}; }

    private static String root(String h) { return "http://" + h + ":" + NetTvProto.PHILIPS_PORT + "/"; }

    private String api(String h) {
        JSONObject e = entry(h);
        String v = e == null ? "" : e.optString("api");
        return root(h) + (v.matches("[1-9]") ? v : "1") + "/";
    }

    @Override JSONObject identify(String h) throws Exception {
        String[] i = null;
        for (String path : new String[]{"system", "1/system"}) {
            try {
                i = NetTvProto.philipsSystem(http("GET", root(h) + path, null, null, null, 2500));
            } catch (Refused e) {
                continue;                                    // older sets know only /1/system
            }
            if (i != null) break;
        }
        if (i == null) return null;
        JSONObject o = new JSONObject().put("name", i[0]).put("model", ("Philips " + i[1]).trim()).put("api", i[2]);
        try {
            List<String> macs = NetTvProto.philipsMacs(http("GET", root(h) + i[2] + "/network/devices", null, null, null, 2500));
            if (!macs.isEmpty()) o.put("mac", macs.get(0));
            if (macs.size() > 1) o.put("mac2", macs.get(1));
        } catch (IOException ignored) {}                     // not every set tells them
        return o;
    }

    private void press(String h, String key) throws IOException {
        http("POST", api(h) + "input/key", NetTvProto.philipsKeyBody(key), "application/json", null, 4000);
    }

    private void readVolume(String h) {
        try {
            int[] v = NetTvProto.philipsVolume(http("GET", api(h) + "audio/volume", null, null, null, 2500));
            if (v[0] < 0) return;
            if (!linked(h)) return;
            min = v[2];
            max = v[3];
            level(h, v[0]);
        } catch (Exception ignored) {}
    }

    @Override void opened(String h) { readVolume(h); }

    @Override public boolean hasKey(int code) { return NetTvProto.philipsKey(code) != null; }
    @Override public void key(String h, int code) {
        if (code == Atv.POWER) {                            // on: standby; no answer: wake it
            send(h, () -> {
                try { press(h, "Standby"); }
                catch (Refused e) { throw e; }
                catch (IOException e) { if (neverSent(e)) wol(h); throw e; }   // no answer after it went: it may be going off just now
            });
            return;
        }
        String k = NetTvProto.philipsKey(code);
        if (k == null) { say(L.t("На этом ТВ нет такой кнопки")); return; }
        boolean volume = code == Atv.VOL_UP || code == Atv.VOL_DOWN || code == Atv.MUTE;
        send(h, () -> { press(h, k); if (volume) readVolume(h); });
    }

    /** Standby is one key for on and off: sent only to a TV that says it is on. Older sets don't tell. */
    @Override public void powerOff(String h, java.util.function.IntConsumer done) {
        offIfOn(h, done, () -> {
            try { return NetTvProto.philipsPower(http("GET", api(h) + "powerstate", null, null, null, 2500)); }
            catch (Refused e) { return null; }
        }, () -> press(h, "Standby"));
    }

    @Override public void setVolume(String h, int level) {
        final int v = Math.max(0, Math.min(100, level));
        if (linked(h)) vol = v;
        send(h, () -> http("POST", api(h) + "audio/volume", NetTvProto.philipsVolumeBody(v, min, max), "application/json", null, 4000));
    }

    /** No app list on these sets: an empty one, so the app doesn't ask for ADB. */
    @Override public List<String[]> apps(String h) { return new ArrayList<>(); }
    @Override public boolean noApps() { return true; }
}
