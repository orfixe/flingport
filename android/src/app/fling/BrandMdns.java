// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import android.content.Context;
import android.net.nsd.NsdManager;
import android.net.nsd.NsdServiceInfo;
import android.net.wifi.WifiManager;

import java.net.Inet4Address;
import java.net.InetAddress;
import java.util.ArrayDeque;
import java.util.HashSet;
import java.util.Set;
import java.util.function.Consumer;

/** mDNS browse for brand remotes that skip SSDP — today Vizio SmartCast (`_viziocast._tcp`).
 *  Each resolved IPv4 is handed to `onHost` (may be off the main thread). */
final class BrandMdns {
    private static final String TYPE = "_viziocast._tcp.";
    private static final int WAIT_MS = 2500;

    private BrandMdns() {}

    /** Blocking browse for WAIT_MS; calls onHost once per IPv4. */
    static void browse(Context ctx, Consumer<String> onHost) {
        NsdManager nsd = (NsdManager) ctx.getSystemService(Context.NSD_SERVICE);
        if (nsd == null || onHost == null) return;
        WifiManager.MulticastLock lock = null;
        final ArrayDeque<NsdServiceInfo> queue = new ArrayDeque<>();
        final Set<String> seen = new HashSet<>();
        final boolean[] resolving = {false};

        NsdManager.DiscoveryListener discovery = new NsdManager.DiscoveryListener() {
            @Override public void onStartDiscoveryFailed(String t, int code) {
                Diag.log("brand-mdns", "start failed: " + code);
            }
            @Override public void onStopDiscoveryFailed(String t, int code) {}
            @Override public void onDiscoveryStarted(String t) {}
            @Override public void onDiscoveryStopped(String t) {}
            @Override public void onServiceFound(NsdServiceInfo info) {
                synchronized (queue) {
                    for (NsdServiceInfo q : queue)
                        if (q.getServiceName().equals(info.getServiceName())) return;
                    queue.add(info);
                    if (!resolving[0]) pump();
                }
            }
            @Override public void onServiceLost(NsdServiceInfo info) {}

            private void pump() {
                NsdServiceInfo info;
                synchronized (queue) {
                    info = queue.poll();
                    resolving[0] = info != null;
                }
                if (info == null) return;
                try {
                    nsd.resolveService(info, new NsdManager.ResolveListener() {
                        @Override public void onResolveFailed(NsdServiceInfo i, int code) {
                            if (code == NsdManager.FAILURE_ALREADY_ACTIVE) {
                                synchronized (queue) { queue.addFirst(i); }
                            }
                            pump();
                        }
                        @Override public void onServiceResolved(NsdServiceInfo i) {
                            Inet4Address a = ipv4(i);
                            if (a != null) {
                                String host = a.getHostAddress();
                                if (host != null && seen.add(host)) {
                                    try { onHost.accept(host); } catch (Exception e) {
                                        Diag.log("brand-mdns", "onHost: " + e);
                                    }
                                }
                            }
                            pump();
                        }
                    });
                } catch (Exception e) {
                    Diag.log("brand-mdns", "resolve: " + e);
                    pump();
                }
            }
        };

        try {
            WifiManager wifi = (WifiManager) ctx.getApplicationContext().getSystemService(Context.WIFI_SERVICE);
            if (wifi != null) {
                lock = wifi.createMulticastLock("fling-brand-mdns");
                lock.setReferenceCounted(false);
                lock.acquire();
            }
            nsd.discoverServices(TYPE, NsdManager.PROTOCOL_DNS_SD, discovery);
            Thread.sleep(WAIT_MS);
        } catch (Exception e) {
            Diag.log("brand-mdns", "browse: " + e);
        } finally {
            try { nsd.stopServiceDiscovery(discovery); } catch (Exception ignored) {}
            if (lock != null) try { lock.release(); } catch (Exception ignored) {}
        }
    }

    private static Inet4Address ipv4(NsdServiceInfo i) {
        try {
            InetAddress a = i.getHost();
            if (a instanceof Inet4Address) return (Inet4Address) a;
        } catch (Exception ignored) {}
        return null;
    }
}
