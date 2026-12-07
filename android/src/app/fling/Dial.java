// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.util.concurrent.Callable;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ExecutionException;

import javax.net.ssl.SSLSocket;

/** Opening a connection that can be given up from another thread. A connect to a silent TV can't be
 *  interrupted and takes up to 16 s: it runs on a thread of its own, so that choosing another TV
 *  doesn't wait for it. A connection that comes too late is closed. */
final class Dial {
    private volatile CompletableFuture<SSLSocket> now;

    /** Waits for the connection; `wanted` is asked once more after stop() could be missed. */
    SSLSocket open(Callable<SSLSocket> connect, Callable<Boolean> wanted) throws Exception {
        final CompletableFuture<SSLSocket> f = new CompletableFuture<>();
        now = f;
        if (!wanted.call()) throw new java.io.IOException("given up");
        Thread t = new Thread(() -> {
            try {
                SSLSocket s = connect.call();
                if (!f.complete(s)) Tls.closeQuietly(s);
            } catch (Throwable e) { f.completeExceptionally(e); }
        }, "dial");
        t.setDaemon(true);
        t.start();
        try {
            return f.get();
        } catch (ExecutionException e) {
            if (e.getCause() instanceof Exception) throw (Exception) e.getCause();
            throw e;
        } finally {
            now = null;
        }
    }

    /** Gives up the connection being opened, if any. */
    void stop() {
        CompletableFuture<SSLSocket> f = now;
        if (f != null) f.completeExceptionally(new java.io.IOException("given up"));
    }

    /** Closes the sockets now, off the screen's thread: closing TLS writes to the network. */
    static void close(SSLSocket... socks) {
        Thread t = new Thread(() -> { for (SSLSocket s : socks) Tls.closeQuietly(s); }, "dial-close");
        t.setDaemon(true);
        t.start();
    }
}
