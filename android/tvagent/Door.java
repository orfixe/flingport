// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling.tv;

import android.net.LocalServerSocket;
import android.net.LocalSocket;
import android.os.Process;
import android.system.Os;
import android.system.OsConstants;

import java.util.ArrayDeque;

/** One of the agent's abstract sockets: takes the name (again, if another process still has it),
 *  lets in only Wire.trusted callers and Wire.MAX_CLIENTS of them, and gives the name back on
 *  stop(). Left open it would keep a restarted service from ever getting its socket. */
final class Door {
    interface Guest { void talk(LocalSocket s) throws Exception; }

    private final String name;
    private final Guest guest;
    private final ArrayDeque<LocalSocket> inside = new ArrayDeque<>();
    private volatile boolean open = true;
    private LocalServerSocket server;

    Door(String name, Guest guest) {
        this.name = name;
        this.guest = guest;
        thread(this::serve, name);
    }

    static void thread(Runnable r, String name) {
        Thread t = new Thread(r, name);
        t.setDaemon(true);
        t.start();
    }

    private void serve() {
        int failed = 0;
        while (open) {
            try {
                LocalServerSocket s = new LocalServerSocket(name);
                synchronized (this) { server = s; }
                if (!open) stop();                              // stopped while it was opening
                while (open) {
                    LocalSocket c = s.accept();
                    failed = 0;
                    if (Wire.trusted(c.getPeerCredentials().getUid(), Process.myUid())) let(c);
                    else shut(c);
                }
            } catch (Throwable e) {                             // the name is taken, or no more files
                failed++;
            }
            synchronized (this) {
                if (server != null) try { server.close(); } catch (Throwable ignored) {}
                server = null;
            }
            if (open) try { Thread.sleep(failed < 10 ? 500 : 60000); } catch (InterruptedException ignored) {}
        }
    }

    private void let(LocalSocket c) {
        LocalSocket oldest = null;
        synchronized (inside) {
            if (inside.size() >= Wire.MAX_CLIENTS) oldest = inside.poll();
            inside.add(c);
        }
        if (oldest != null) shut(oldest);
        thread(() -> {
            try {
                guest.talk(c);
            } catch (Throwable ignored) {
            } finally {
                synchronized (inside) { inside.remove(c); }
                shut(c);
            }
        }, name + "-client");
    }

    /** close() alone leaves a thread that is reading asleep. */
    static void shut(LocalSocket s) {
        try { s.shutdownInput(); } catch (Throwable ignored) {}
        try { s.shutdownOutput(); } catch (Throwable ignored) {}
        try { s.close(); } catch (Throwable ignored) {}
    }

    void stop() {
        open = false;
        synchronized (this) {
            if (server != null) try { Os.shutdown(server.getFileDescriptor(), OsConstants.SHUT_RDWR); } catch (Throwable ignored) {}
        }
        synchronized (inside) { for (LocalSocket s : inside) shut(s); }
    }
}
