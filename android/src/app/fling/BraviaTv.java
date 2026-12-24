// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.content.Context;

import org.json.JSONObject;

import java.io.IOException;
import java.util.function.Consumer;

/** Sony Bravia REST JSON-RPC + IRCC on :80 (Pre-Shared Key). Skipped when Android TV :6466 answers. */
final class BraviaTv extends NetTv {
    BraviaTv(Context ctx, Listener l, Consumer<String> claim) { super(ctx, l, claim); }

    @Override public String id() { return "bravia"; }
    @Override public String tag() { return "Sony Bravia"; }
    @Override public String label() { return "Sony · Bravia"; }
    @Override public int[] ports() { return new int[]{NetTvProto.BRAVIA_PORT}; }
    /** Sony IRCC / ScalarWebAPI over SSDP, or a MediaRenderer that then fingerprints as Bravia. */
    @Override public String[] targets() {
        return new String[]{"urn:schemas-sony-com:service:IRCC:1",
                "urn:schemas-sony-com:service:ScalarWebAPI:1", WebOsProto.ST_RENDERER};
    }

    private String psk(String h) {
        String s = prefs.getString("psk_" + h, "");
        if (!s.isEmpty()) return s;
        return prefs.getString("psk", "");
    }

    private String[] headers(String h) {
        String k = psk(h);
        return k.isEmpty() ? new String[]{"Content-Type", "application/json"}
                : new String[]{"Content-Type", "application/json", "X-Auth-PSK", k};
    }

    /** Store the Pre-Shared Key for this TV (Settings → Network → IP control). */
    void setPsk(String h, String key) {
        if (h != null && key != null) prefs.edit().putString("psk_" + h, key.trim()).apply();
    }

    @Override JSONObject identify(String h) throws Exception {
        try {
            String raw = http("POST", "http://" + h + "/sony/system", NetTvProto.braviaRpc("getSystemInformation"),
                    "application/json", headers(h), 2500);
            String[] i = NetTvProto.braviaSystemInfo(raw);
            if (i != null) {
                JSONObject o = new JSONObject().put("name", i[0])
                        .put("model", i[1].isEmpty() ? "Sony Bravia" : ("Sony " + i[1]).trim());
                if (i.length > 2 && i[2] != null && !i[2].isEmpty()) o.put("mac", i[2]);
                return o;
            }
        } catch (Refused e) {
            if (e.code == 401 || e.code == 403)
                return new JSONObject().put("name", "Sony Bravia").put("model", "Sony");
            throw e;
        }
        String raw = http("POST", "http://" + h + "/sony/system", NetTvProto.braviaRpc("getPowerStatus"),
                "application/json", headers(h), 2000);
        if (NetTvProto.braviaPowerStatus(raw) != null)
            return new JSONObject().put("name", "Sony Bravia").put("model", "Sony");
        return null;
    }

    private void ircc(String h, String code) throws IOException {
        String[] call = NetTvProto.braviaIrccBody(code);
        String k = psk(h);
        String[] hdr = k.isEmpty()
                ? new String[]{"SOAPACTION", call[0]}
                : new String[]{"SOAPACTION", call[0], "X-Auth-PSK", k};
        http("POST", "http://" + h + "/sony/IRCC", call[1], "text/xml; charset=\"utf-8\"", hdr, 4000);
    }

    @Override public boolean hasKey(int code) { return NetTvProto.braviaKey(code) != null; }
    @Override public void key(String h, int code) {
        String k = NetTvProto.braviaKey(code);
        if (k == null) { say(L.t("На этом ТВ нет такой кнопки")); return; }
        send(h, () -> ircc(h, k));
    }

    @Override public void powerOff(String h, java.util.function.IntConsumer done) {
        offKey(h, done, () -> ircc(h, NetTvProto.braviaKey(223)));
    }
}
