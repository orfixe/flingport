// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.content.Context;

import org.json.JSONObject;

import java.io.IOException;
import java.util.function.Consumer;

/** Vizio SmartCast: HTTPS REST on :7345 (legacy :9000). PIN pairing stores an AUTH token in prefs.
 *  An address that answers Android TV :6466 is never taken (NetTv). */
final class VizioTv extends NetTv {
    VizioTv(Context ctx, Listener l, Consumer<String> claim) { super(ctx, l, claim); }

    @Override public String id() { return "vizio"; }
    @Override public String tag() { return "Vizio"; }
    @Override public String label() { return "Vizio · SmartCast"; }
    @Override public int[] ports() { return NetTvProto.VIZIO_PORTS.clone(); }
    /** SSDP: often also a MediaRenderer; mDNS `_viziocast._tcp` is browsed in TvLinks.discover. */
    @Override public String[] targets() { return new String[]{WebOsProto.ST_RENDERER, "urn:schemas-upnp-org:device:Basic:1"}; }

    private int portOf(String h) {
        JSONObject e = entry(h);
        int p = e == null ? 0 : e.optInt("port", 0);
        return p > 0 ? p : NetTvProto.VIZIO_PORTS[0];
    }

    private String token(String h) { return prefs.getString("token_" + h, ""); }

    private String[] auth(String h) {
        String t = token(h);
        return t.isEmpty() ? null : new String[]{"AUTH", t};
    }

    @Override JSONObject identify(String h) throws Exception {
        Exception last = null;
        for (int port : NetTvProto.VIZIO_PORTS) {
            try {
                String raw = http("GET", NetTvProto.vizioUrl(h, port, "/state/device/deviceinfo"),
                        null, null, auth(h), 2500);
                String[] i = NetTvProto.vizioInfo(raw);
                if (i != null)
                    return new JSONObject().put("name", i[0]).put("model", ("Vizio " + i[1]).trim()).put("port", port);
            } catch (Refused e) {
                if (e.code == 401 || e.code == 403)
                    return new JSONObject().put("name", "Vizio TV").put("model", "Vizio").put("port", port);
                last = e;
            } catch (Exception e) {
                last = e;
            }
        }
        if (last != null) throw last;
        return null;
    }

    private void putKey(String h, int codeset, int code) throws IOException {
        http("PUT", NetTvProto.vizioUrl(h, portOf(h), "/key_command/"),
                NetTvProto.vizioKeyBody(codeset, code), "application/json", auth(h), 4000);
    }

    @Override public boolean hasKey(int code) { return NetTvProto.vizioKey(code) != null; }
    @Override public void key(String h, int code) {
        int[] pair = NetTvProto.vizioKey(code);
        if (pair == null) { say(L.t("На этом ТВ нет такой кнопки")); return; }
        send(h, () -> putKey(h, pair[0], pair[1]));
    }

    @Override public void powerOff(String h, java.util.function.IntConsumer done) {
        offKey(h, done, () -> putKey(h, 11, 0));
    }

    /** Pair with the PIN shown on the TV; stores AUTH token. Blocking — call off the UI thread. */
    boolean pair(String h, String pin) throws Exception {
        int port = portOf(h);
        String raw = http("PUT", NetTvProto.vizioUrl(h, port, "/pairing/start"),
                NetTvProto.vizioPairStartBody(), "application/json", null, 5000);
        Object[] st = NetTvProto.vizioPairStartParse(raw);
        if (st == null) throw new IOException("no pairing challenge");
        int challenge = st[0] instanceof Number ? ((Number) st[0]).intValue() : Integer.parseInt(String.valueOf(st[0]));
        raw = http("PUT", NetTvProto.vizioUrl(h, port, "/pairing/pair"),
                NetTvProto.vizioPairFinishBody(pin, challenge, st[1]), "application/json", null, 5000);
        String tok = NetTvProto.vizioPairToken(raw);
        if (tok == null || tok.isEmpty()) throw new Refused(403);
        prefs.edit().putString("token_" + h, tok).apply();
        return true;
    }
}
