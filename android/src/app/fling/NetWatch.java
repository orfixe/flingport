// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import android.content.Context;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Build;

import java.util.function.Consumer;

/** Tells a screen, while it is shown, that the phone's main network changed (NetNews says what counts).
 *  start and stop, and `changed` too, on the main thread; nothing is said after stop. */
final class NetWatch {
    private final Consumer<Runnable> post;
    private final Consumer<Boolean> changed;                       // true: another network, or none
    private ConnectivityManager cm;
    private ConnectivityManager.NetworkCallback cb;

    /** post: runs it on the main thread. */
    NetWatch(Consumer<Runnable> post, Consumer<Boolean> changed) { this.post = post; this.changed = changed; }

    void start(Context c) {
        if (cb != null) return;
        // the application's manager: Android keeps the first one that registers a callback for good, and its screen with it
        cm = c.getApplicationContext().getSystemService(ConnectivityManager.class);
        if (cm == null) return;
        cb = new ConnectivityManager.NetworkCallback() {
            private final NetNews news = new NetNews();            // Android calls all three on one thread of its own
            @Override public void onAvailable(Network n) { tell(news.available(n)); }
            @Override public void onLost(Network n) { tell(news.lost()); }
            @Override public void onCapabilitiesChanged(Network n, NetworkCapabilities nc) { tell(news.kind(kind(nc))); }
            private void tell(int what) {
                if (what == NetNews.NOTHING) return;
                post.accept(() -> { if (cb == this) changed.accept(what == NetNews.ROUTE); });
            }
        };
        try { cm.registerDefaultNetworkCallback(cb); } catch (RuntimeException e) { cb = null; }     // too many callbacks: the ordinary checks go on
    }

    void stop() {
        if (cb == null) return;
        ConnectivityManager.NetworkCallback was = cb;
        cb = null;                                                 // first: what is posted already is dropped
        try { cm.unregisterNetworkCallback(was); } catch (RuntimeException ignored) {}
    }

    /** The parts of the capabilities that say another way to the TV: not the signal, not the speed. */
    private static int kind(NetworkCapabilities nc) {
        int bits = 0;
        for (int t : new int[]{NetworkCapabilities.TRANSPORT_WIFI, NetworkCapabilities.TRANSPORT_ETHERNET,
                NetworkCapabilities.TRANSPORT_CELLULAR, NetworkCapabilities.TRANSPORT_VPN})
            bits = bits << 1 | (nc.hasTransport(t) ? 1 : 0);
        bits = bits << 1 | (nc.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED) ? 1 : 0);
        return bits << 1 | (Build.VERSION.SDK_INT < 28 || nc.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_SUSPENDED) ? 1 : 0);
    }
}
