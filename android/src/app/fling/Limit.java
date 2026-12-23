// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.io.Closeable;
import java.io.IOException;
import java.net.SocketTimeoutException;
import java.util.concurrent.ScheduledFuture;
import java.util.concurrent.ScheduledThreadPoolExecutor;
import java.util.concurrent.TimeUnit;

/** The most time a whole exchange with a TV may take. A socket's own timeout starts again with every
 *  byte: a TV that sends one now and then would hold the thread, and every key after it, for ever.
 *  When the time is up the connection is closed, which ends the read. Plain Java: test/LimitCheck.java. */
final class Limit implements AutoCloseable {
    private static final ScheduledThreadPoolExecutor CLOCK = new ScheduledThreadPoolExecutor(1, r -> {
        Thread t = new Thread(r, "limit");
        t.setDaemon(true);
        return t;
    });
    static {
        CLOCK.setKeepAliveTime(10, TimeUnit.SECONDS);
        CLOCK.allowCoreThreadTimeOut(true);
        CLOCK.setRemoveOnCancelPolicy(true);
    }

    private final Closeable what;
    private ScheduledFuture<?> at;
    private boolean ended;
    private volatile boolean over;

    /** Closes `what` in `ms` unless this is closed before. Closing must not wait for the network: a TLS
     *  connection is given by the plain socket under it. */
    Limit(Closeable what, long ms) { this.what = what; more(ms); }

    /** The time starts again, with this much. */
    synchronized void more(long ms) {
        if (ended || over) return;
        if (at != null) at.cancel(false);
        at = CLOCK.schedule(this::end, ms, TimeUnit.MILLISECONDS);
    }

    private void end() {
        synchronized (this) {
            if (ended) return;
            over = true;
        }
        // not on the clock's own thread: a TLS connection says goodbye first, and a TV that stopped reading
        // would hold it there, and every other limit with it
        Thread t = new Thread(() -> { try { what.close(); } catch (IOException | RuntimeException ignored) {} }, "limit-close");
        t.setDaemon(true);
        t.start();
    }

    boolean over() { return over; }

    /** What to throw: the TV was too slow, when that is why the connection closed. */
    IOException why(IOException e) {
        if (!over || e instanceof SocketTimeoutException) return e;
        SocketTimeoutException t = new SocketTimeoutException("too slow");
        t.initCause(e);
        return t;
    }

    @Override public synchronized void close() {
        ended = true;
        at.cancel(false);
    }
}
