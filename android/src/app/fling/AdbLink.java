// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InterruptedIOException;
import java.io.OutputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.Semaphore;
import java.util.concurrent.TimeUnit;

/** One long-lived ADB connection with several streams at once (LIVE: the server's shell,
 *  `sync:` for the upload, `localabstract:scrcpy_<scid>` for video and control).
 *  A reader thread dispatches packets by stream id; each stream has one write in flight, as
 *  the ADB protocol requires (WRTE → wait for OKAY). Incoming data is acknowledged at once,
 *  so the TV never waits for us: the video is read as fast as it arrives. Only when MAX_UNREAD of
 *  a stream lie here unread (a file going to a slow memory) does the TV wait. */
final class AdbLink implements AutoCloseable {
    private final Adb.Session s;
    private final Map<Integer, Stream> streams = new ConcurrentHashMap<>();
    private int nextId = 1;
    private final java.util.Set<Integer> late = ConcurrentHashMap.newKeySet();   // given up on before the TV answered
    private volatile boolean closed;
    private volatile IOException failure;

    private AdbLink(Adb.Session s) {
        this.s = s;
        Thread t = new Thread(this::readLoop, "adb-link");
        t.setDaemon(true);
        t.start();
    }

    static AdbLink open(Adb adb, String host, int port) throws Exception {
        Adb.Session s = adb.connect(host, port);
        s.sock.setSoTimeout(0);   // streams can be quiet for long (a still TV screen); Live watches liveness
        return new AdbLink(s);
    }

    boolean isOpen() { return !closed; }

    private void readLoop() {
        try {
            while (!closed) {
                Adb.Msg m = Adb.read(s.in);
                Stream st = streams.get(m.a1);
                if (m.cmd == Adb.OKAY) {
                    if (st != null) st.okay(m.a0);
                    else if (late.remove(m.a1)) write(Adb.CLSE, m.a1, m.a0, null);   // opened after all: nobody reads it
                } else if (m.cmd == Adb.WRTE) {
                    if (st != null) {
                        if (st.data(m.data)) write(Adb.OKAY, m.a1, m.a0, null);
                    } else write(Adb.CLSE, m.a1, m.a0, null);   // a stream we no longer know
                } else if (m.cmd == Adb.CLSE) {
                    if (st != null) st.closedByPeer();
                }
            }
        } catch (IOException e) {
            failure = e;
        } finally {
            close();
        }
    }

    private synchronized void write(int cmd, int a0, int a1, byte[] data) throws IOException {
        if (closed) throw failure != null ? failure : new IOException("ADB connection closed");
        if (data == null || data.length < 4096) { Adb.send(s.out, cmd, a0, a1, data); return; }   // fits in the socket's buffer
        try (Limit all = new Limit(s.sock, writeMs)) {
            try { Adb.send(s.out, cmd, a0, a1, data); } catch (IOException e) { throw all.why(e); }
        }
    }

    /** One packet to a TV that stopped reading: it would wait for ever, and every other stream behind it. (Not final: the check's is shorter.) */
    static long writeMs = 60_000;

    /** Opens a service ("shell:…", "sync:", "localabstract:…"). Throws if the TV refuses it
     *  (for a local socket: nothing listens there yet). */
    Stream open(String service, long timeoutMs) throws IOException {
        int id;
        synchronized (this) { id = nextId++; }
        Stream st = new Stream(id);
        streams.put(id, st);
        write(Adb.OPEN, id, 0, (service + "\0").getBytes(StandardCharsets.UTF_8));
        try {
            if (!st.opened.tryAcquire(timeoutMs, TimeUnit.MILLISECONDS)) {
                late.add(id);
                streams.remove(id);
                throw new IOException("no answer for " + service);
            }
        } catch (InterruptedException e) { throw new InterruptedIOException(); }
        if (st.remote == 0) { streams.remove(id); throw new IOException("refused: " + service); }
        return st;
    }

    @Override public void close() {
        if (closed) return;
        closed = true;
        try { s.sock.close(); } catch (IOException ignored) {}
        for (Stream st : streams.values()) st.closedByPeer();
        streams.clear();
    }

    // ------------------------------------------------------------ one stream

    private static final byte[] EOF = new byte[0];
    private static final int MAX_UNREAD = 8 << 20;

    final class Stream implements AutoCloseable {
        final int local;
        volatile int remote;
        final Semaphore opened = new Semaphore(0), canWrite = new Semaphore(0);
        private final LinkedBlockingQueue<byte[]> queue = new LinkedBlockingQueue<>();
        private byte[] cur;
        private int pos;
        private volatile long until;                               // nanoTime; 0: a read waits for ever (LIVE: a still picture)
        private volatile boolean done;

        Stream(int local) { this.local = local; }

        void okay(int remoteId) {
            if (remote == 0) { remote = remoteId; opened.release(); }
            canWrite.release();   // the first OKAY opens the stream, each later one acknowledges a WRTE
        }

        /** What is read from now on must be there within `ms`. */
        void within(long ms) { long t = System.nanoTime() + ms * 1_000_000; until = t == 0 ? 1 : t; }

        private final Object room = new Object();
        private int unread;                                        // bytes in `queue`; with `room`
        private boolean owed;                                      // the TV waits for its OKAY; with `room`

        /** True: tell the TV to go on. */
        boolean data(byte[] d) throws IOException {
            if (d.length > 0) queue.add(d);
            synchronized (room) {
                unread += d.length;
                if (unread > 4 * MAX_UNREAD) throw new IOException("the TV sends without waiting");
                return !(owed = unread > MAX_UNREAD);
            }
        }

        private void taken(int n) {
            synchronized (room) {
                unread -= n;
                if (!owed || unread > MAX_UNREAD / 2) return;
                owed = false;
            }
            try { AdbLink.this.write(Adb.OKAY, local, remote, null); } catch (IOException ignored) {}   // the link is gone: the next read says so
        }

        void closedByPeer() {
            if (done) return;
            done = true;
            streams.remove(local);
            queue.add(EOF);
            opened.release();
            canWrite.release(1000);   // wake any writer; write() then sees done
        }

        final InputStream in = new InputStream() {
            @Override public int read() throws IOException {
                byte[] one = new byte[1];
                return read(one, 0, 1) < 0 ? -1 : one[0] & 0xFF;
            }

            @Override public int read(byte[] b, int off, int len) throws IOException {
                if (len == 0) return 0;
                try {
                    if (cur == null || pos >= cur.length) {
                        long end = until;
                        cur = end == 0 ? queue.take() : queue.poll(Math.max(0, end - System.nanoTime()), TimeUnit.NANOSECONDS);
                        pos = 0;
                        if (cur == null) throw new java.net.SocketTimeoutException("no answer from the TV");
                        if (cur == EOF) { queue.add(EOF); cur = null; return -1; }
                        taken(cur.length);
                    }
                } catch (InterruptedException e) { throw new InterruptedIOException(); }
                int n = Math.min(len, cur.length - pos);
                System.arraycopy(cur, pos, b, off, n);
                pos += n;
                return n;
            }

            @Override public int available() {
                return cur != null && cur != EOF ? cur.length - pos : 0;
            }
        };

        void readFully(byte[] b) throws IOException {
            int o = 0;
            while (o < b.length) {
                int n = in.read(b, o, b.length - o);
                if (n < 0) throw new IOException("stream ended");
                o += n;
            }
        }

        /** Writes everything, in packets the TV accepts, one at a time. */
        synchronized void write(byte[] b, int off, int len) throws IOException {
            while (len > 0) {
                int n = Math.min(len, s.maxData);
                byte[] chunk = new byte[n];
                System.arraycopy(b, off, chunk, 0, n);
                try {
                    if (!canWrite.tryAcquire(15, TimeUnit.SECONDS)) throw new IOException("ADB write timed out");
                } catch (InterruptedException e) { throw new InterruptedIOException(); }
                if (done) throw new IOException("stream closed");
                AdbLink.this.write(Adb.WRTE, local, remote, chunk);
                off += n; len -= n;
            }
        }

        void write(byte[] b) throws IOException { write(b, 0, b.length); }

        boolean isOpen() { return !done && !closed; }

        @Override public void close() {
            if (done) return;
            try { AdbLink.this.write(Adb.CLSE, local, remote, null); } catch (IOException ignored) {}
            closedByPeer();
        }
    }

    // ------------------------------------------------------------ helpers

    /** A command that hangs on the TV ends here: a safety net, far above what a slow TV needs. Installing
     *  a big app takes minutes. (Not final: the check's is shorter.) */
    static long hungMs = 60_000;
    private static final long INSTALL_MS = 15 * 60_000, SYNC_MS = 120_000;
    private static final int MAX_OUTPUT = 32 << 20;

    /** Runs a shell command to its end and returns the output (small outputs only). timeoutMs: for the TV
     *  to start it. */
    String shell(String command, long timeoutMs) throws IOException {
        Stream st = open("shell:" + command, timeoutMs);
        try {
            st.within(command.startsWith("pm install") ? INSTALL_MS : Math.max(hungMs, timeoutMs));
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] b = new byte[8192];
            for (int n; (n = st.in.read(b, 0, b.length)) > 0; ) {
                out.write(b, 0, n);
                if (out.size() > MAX_OUTPUT) throw new IOException("the TV's answer is too long");
            }
            if (closed) throw failure != null ? failure : new IOException("ADB connection closed");   // cut off, not finished
            return out.toString("UTF-8");
        } finally {
            st.close();
        }
    }

    /** `adb push` over the sync protocol: SEND "path,mode", DATA chunks of ≤ 64 KiB, DONE mtime. */
    void push(byte[] file, String remotePath, int mode) throws IOException {
        Stream st = open("sync:", 5000);
        try {
            byte[] pm = (remotePath + "," + mode).getBytes(StandardCharsets.UTF_8);
            st.write(syncHeader("SEND", pm.length));
            st.write(pm);
            for (int o = 0; o < file.length; o += 65536) {
                int n = Math.min(65536, file.length - o);
                st.write(syncHeader("DATA", n));
                st.write(file, o, n);
            }
            st.write(syncHeader("DONE", (int) (System.currentTimeMillis() / 1000)));
            byte[] r = new byte[8];
            st.within(SYNC_MS);
            st.readFully(r);
            String id = new String(r, 0, 4, StandardCharsets.US_ASCII);
            if (!id.equals("OKAY")) {
                int len = ByteBuffer.wrap(r, 4, 4).order(ByteOrder.LITTLE_ENDIAN).getInt();
                byte[] msg = new byte[Math.max(0, Math.min(len, 4096))];
                st.readFully(msg);
                throw new IOException("push failed: " + new String(msg, StandardCharsets.UTF_8));
            }
            st.write(syncHeader("QUIT", 0));
        } finally {
            st.close();
        }
    }

    /** Progress of a pull: bytes so far, of the file's size (0 when unknown). */
    interface Progress { void at(long done, long total); }

    /** `adb pull` over the sync protocol: STAT for the size, then RECV "path" → DATA chunks … DONE
     *  (or FAIL "why"). Writes the file to `out`; returns its length. */
    long pull(String remotePath, OutputStream out, Progress p) throws IOException {
        Stream st = open("sync:", 5000);
        try {
            byte[] path = remotePath.getBytes(StandardCharsets.UTF_8);
            st.write(syncHeader("STAT", path.length));
            st.write(path);
            byte[] stat = new byte[16];
            st.within(SYNC_MS);
            st.readFully(stat);
            ByteBuffer sb = ByteBuffer.wrap(stat).order(ByteOrder.LITTLE_ENDIAN);
            long total = sb.getInt(8) & 0xFFFFFFFFL;
            if (sb.getInt(4) == 0) throw new IOException("no such file: " + remotePath);   // mode 0: nothing there
            st.write(syncHeader("RECV", path.length));
            st.write(path);
            byte[] h = new byte[8], buf = new byte[65536];
            long done = 0;
            while (true) {
                st.within(SYNC_MS);
                st.readFully(h);
                String id = new String(h, 0, 4, StandardCharsets.US_ASCII);
                int len = ByteBuffer.wrap(h, 4, 4).order(ByteOrder.LITTLE_ENDIAN).getInt();
                if (id.equals("DONE")) break;
                if (id.equals("FAIL")) {
                    byte[] msg = new byte[Math.max(0, Math.min(len, 4096))];
                    st.readFully(msg);
                    throw new IOException("pull failed: " + new String(msg, StandardCharsets.UTF_8));
                }
                if (!id.equals("DATA") || len < 0 || len > 1 << 20) throw new IOException("pull: bad reply " + id);
                while (len > 0) {
                    int n = st.in.read(buf, 0, Math.min(len, buf.length));
                    if (n < 0) throw new IOException("stream ended");
                    out.write(buf, 0, n);
                    len -= n;
                    done += n;
                }
                if (p != null) p.at(done, total);
            }
            st.write(syncHeader("QUIT", 0));
            return done;
        } finally {
            st.close();
        }
    }

    /** Byte counter for a long push (the installer's progress bar). */
    interface PushProgress { void sent(long bytes) throws IOException; }

    /** The same push read from a stream, 64 KiB at a time: big files never sit whole in memory.
     *  Each DATA header travels with its chunk, one ADB packet per round trip. */
    void push(InputStream file, String remotePath, int mode, PushProgress progress) throws IOException {
        Stream st = open("sync:", 5000);
        try {
            byte[] pm = (remotePath + "," + mode).getBytes(StandardCharsets.UTF_8);
            st.write(syncHeader("SEND", pm.length));
            st.write(pm);
            byte[] buf = new byte[8 + 65536];
            long total = 0;
            while (true) {
                int n = 0;
                while (n < 65536) {
                    int r = file.read(buf, 8 + n, 65536 - n);
                    if (r < 0) break;
                    n += r;
                }
                if (n == 0) break;
                ByteBuffer.wrap(buf, 0, 8).order(ByteOrder.LITTLE_ENDIAN)
                        .put("DATA".getBytes(StandardCharsets.US_ASCII)).putInt(n);
                st.write(buf, 0, 8 + n);
                total += n;
                if (progress != null) progress.sent(total);
                if (n < 65536) break;
            }
            st.write(syncHeader("DONE", (int) (System.currentTimeMillis() / 1000)));
            byte[] r = new byte[8];
            st.within(SYNC_MS);
            st.readFully(r);
            String id = new String(r, 0, 4, StandardCharsets.US_ASCII);
            if (!id.equals("OKAY")) {
                int len = ByteBuffer.wrap(r, 4, 4).order(ByteOrder.LITTLE_ENDIAN).getInt();
                byte[] msg = new byte[Math.max(0, Math.min(len, 4096))];
                st.readFully(msg);
                throw new IOException("push failed: " + new String(msg, StandardCharsets.UTF_8));
            }
            st.write(syncHeader("QUIT", 0));
        } finally {
            st.close();
        }
    }

    private static byte[] syncHeader(String id, int value) {
        return ByteBuffer.allocate(8).order(ByteOrder.LITTLE_ENDIAN)
                .put(id.getBytes(StandardCharsets.US_ASCII)).putInt(value).array();
    }
}
