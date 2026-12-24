// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.content.Context;
import android.net.wifi.WifiManager;

import java.net.InetSocketAddress;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.Callable;

/** Every TV system with its own network remote (TvLink), in one place. An address belongs to
 *  at most one of them: of() asks them in a fixed order, and a system that has just recognised
 *  an address as its own TV makes the others forget it (the router gave it to another TV). */
final class TvLinks {
    final SamsungLink samsung;
    final WebOs webos;
    final Roku roku;
    final PhilipsTv philips;
    final Viera viera;
    static final boolean UNFINISHED = true;
    final VizioTv vizio;
    final BraviaTv bravia;
    final Vidaa vidaa;
    private final TvLink[] all;
    private final Context ctx;

    TvLinks(Context ctx, TvLink.Listener l) {
        this.ctx = ctx.getApplicationContext();
        samsung = new SamsungLink(ctx, l, h -> claimed(0, h));
        webos = new WebOs(ctx, l, h -> claimed(1, h));
        roku = new Roku(ctx, l, h -> claimed(2, h));
        philips = new PhilipsTv(ctx, l, h -> claimed(3, h));
        viera = new Viera(ctx, l, h -> claimed(4, h));
        vizio = new VizioTv(ctx, l, h -> claimed(5, h));
        bravia = new BraviaTv(ctx, l, h -> claimed(6, h));
        vidaa = new Vidaa(ctx, l, h -> claimed(7, h));
        // Vizio, Bravia and VIDAA are not finished (never tried on a real TV, pairing has no screen):
        // not looked for and not offered until UNFINISHED is false. The PC and the Mac have the same switch.
        all = UNFINISHED ? new TvLink[]{samsung, webos, roku, philips, viera}
                : new TvLink[]{samsung, webos, roku, philips, viera, vizio, bravia, vidaa};
    }

    TvLink[] all() { return all; }

    /** The system this address belongs to, or null (Android TV, Cast, anything else). */
    TvLink of(String host) {
        if (host == null) return null;
        for (TvLink k : all) if (k.handles(host)) return k;
        return null;
    }

    private void claimed(int by, String host) {
        TvLink[] a = all;
        if (a == null) return;                             // still being built
        for (int i = 0; i < a.length; i++)
            if (i != by && a[i].handles(host)) a[i].forget(host);
    }

    /** The TVs every system has seen before; no address twice. */
    List<Discovery.Device> known() {
        List<Discovery.Device> out = new ArrayList<>();
        for (TvLink k : all)
            for (Discovery.Device d : k.known()) {
                boolean seen = false;
                for (Discovery.Device o : out) if (o.host.equals(d.host)) seen = true;
                if (!seen) out.add(d);
            }
        return out;
    }

    /** Address → "system:id" of the saved TVs that say who they are. */
    Map<String, String> ids() {
        Map<String, String> out = new HashMap<>();
        for (TvLink k : all) for (Map.Entry<String, String> e : k.ids().entrySet()) out.putIfAbsent(e.getKey(), k.id() + ":" + e.getValue());
        return out;
    }

    /** Taken off the list by the person: whatever system had the address drops it. */
    void forget(String host) { for (TvLink k : all) if (k.handles(host)) k.forget(host); }

    private Ssdp search;

    /** Looks for the TVs of every system on the Wi‑Fi, in place of a search still running; `changed`
     *  runs off the main thread after each one found. SSDP for every system; then mDNS for Vizio
     *  SmartCast (`_viziocast._tcp`) which often skips SSDP. */
    synchronized void discover(Runnable changed) {
        stopSearch();
        final Ssdp mine = search = new Ssdp(Arrays.asList(all), changed);
        new Thread(() -> {
            WifiManager.MulticastLock lock = null;
            try {
                lock = ((WifiManager) ctx.getSystemService(Context.WIFI_SERVICE)).createMulticastLock("fling-ssdp");
                lock.setReferenceCounted(false);
                lock.acquire();
                mine.run(Lan.udp(null), new InetSocketAddress("239.255.255.250", 1900), Ssdp.WAIT_MS);
            } catch (Exception e) {
                Diag.log("scan", "ssdp: " + e);
            } finally {
                if (lock != null) try { lock.release(); } catch (Exception ignored) {}
            }
            if (!UNFINISHED) try {
                BrandMdns.browse(ctx, host -> {
                    if (probe(host, 3500) && changed != null) changed.run();
                });
            } catch (Exception e) {
                Diag.log("scan", "brand-mdns: " + e);
            }
        }, "ssdp").start();
    }

    synchronized void stopSearch() {
        if (search != null) search.stop();
        search = null;
    }

    /** A TV added by address: every system asks it at once, limitMs at most. Its own system comes
     *  first (it renews what it knows), then the first that recognises it. Slow: off the main thread. */
    boolean probe(String host, int limitMs) {
        final TvLink had = of(host);
        final List<TvLink> ask = new ArrayList<>(Arrays.asList(all));
        if (had != null) { ask.remove(had); ask.add(0, had); }
        final Runnable[] keep = new Runnable[ask.size()];
        List<Callable<Boolean>> asks = new ArrayList<>();
        for (int i = 0; i < keep.length; i++) {
            final int k = i;
            asks.add(() -> (keep[k] = ask.get(k).probe(host)) != null);
        }
        int who = TvFinder.first(limitMs, asks);
        if (who >= 0) keep[who].run();
        return who >= 0 || had != null;
    }

    void disconnect() { for (TvLink k : all) k.disconnect(); }
    void typeDrop() { for (TvLink k : all) k.typeDrop(); }
}
