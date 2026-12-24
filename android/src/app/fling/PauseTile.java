// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.app.PendingIntent;
import android.content.Intent;
import android.os.Build;
import android.service.quicksettings.Tile;
import android.service.quicksettings.TileService;

/** Quick Settings tile: play/pause on the saved TV over the Android TV Remote protocol. */
public class PauseTile extends TileService {
    private Atv atv;

    private String host() { return getSharedPreferences("fling", MODE_PRIVATE).getString("host", null); }

    private Atv atv() {
        if (atv == null) atv = new Atv(this, new Atv.Listener() {
            public void onPower(Boolean on) {}
            public void onApp(String pkg) {}
            public void onPairing(String state, String message) {}
            public void onError(String message) {}
        });
        if (atv.links == null) atv.links = new TvLinks(this, (link, state, message) -> {});   // Samsung, LG…: paired() knows them too
        return atv;
    }

    private String shown;

    /** Something of this TV takes the key: a remote, infrared, or debugging it allowed before. */
    private boolean usable(String h) {
        return h != null && (atv().paired(h) || new IrRemote(this).handles(h) || h.equals(getSharedPreferences("fling", MODE_PRIVATE).getString("adb_ok", null)));
    }

    private static PauseTile open;                                 // main thread: the shade is open with this tile in it
    private static final android.os.Handler MAIN = new android.os.Handler(android.os.Looper.getMainLooper());

    /** The key didn't get to the TV: said in the tile itself, a message would be behind the shade. Any thread. */
    static void refused(String host, String why) {
        MAIN.post(() -> {
            PauseTile p = open;
            Tile t = p == null || !host.equals(p.shown) ? null : p.getQsTile();
            if (t == null || Build.VERSION.SDK_INT < 29) return;
            t.setSubtitle(why);
            t.updateTile();
            MAIN.postDelayed(() -> { if (open == p) p.onStartListening(); }, 4000);
        });
    }

    @Override public void onStopListening() { if (open == this) open = null; }

    @Override public void onStartListening() {
        open = this;
        L.init(this);
        Tile t = getQsTile();
        if (t == null) return;
        shown = host();
        boolean ready = usable(shown);
        t.setLabel(L.t("Пауза"));
        if (Build.VERSION.SDK_INT >= 29) t.setSubtitle(ready ? getSharedPreferences("fling", MODE_PRIVATE).getString("name", L.t("ТВ")) : L.t("Откройте FlingPort"));
        t.setState(ready ? Tile.STATE_ACTIVE : Tile.STATE_INACTIVE);
        t.updateTile();
    }

    @android.annotation.SuppressLint("StartActivityAndCollapseDeprecated")   // the Intent form runs below 34 only
    @Override public void onClick() {
        L.init(this);
        String h = shown != null ? shown : host();                    // the TV the tile names
        if (Guard.genuine(this) && usable(h)) {
            sendBroadcast(RemoteWidget.key(this, h, Atv.PLAY_PAUSE));  // the widgets' way: says so when the TV doesn't answer
            return;
        }
        Intent i = new Intent(this, Flingport.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        if (Build.VERSION.SDK_INT >= 34) {
            startActivityAndCollapse(PendingIntent.getActivity(this, 0, i, PendingIntent.FLAG_IMMUTABLE));
        } else {
            startActivityAndCollapse(i);
        }
    }

    @Override public void onDestroy() {
        super.onDestroy();
        if (open == this) open = null;
        if (atv != null) atv.disconnect();
    }
}
