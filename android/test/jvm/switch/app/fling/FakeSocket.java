// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.math.BigInteger;
import java.security.KeyPairGenerator;
import java.security.Principal;
import java.security.PublicKey;
import java.security.cert.X509Certificate;
import java.security.interfaces.RSAPublicKey;
import java.util.Date;
import java.util.Set;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.LinkedBlockingQueue;

import javax.net.ssl.HandshakeCompletedListener;
import javax.net.ssl.SSLSession;
import javax.net.ssl.SSLSocket;

/** JVM-only: the phone's end of a connection to a fake TV. The check reads what the phone wrote
 *  (`sent`, one write+flush each) and writes what the TV says (say). */
final class FakeSocket extends SSLSocket {
    static final RSAPublicKey KEY = key();
    static final X509Certificate CERT = new Cert();
    final BlockingQueue<byte[]> sent = new LinkedBlockingQueue<>();
    volatile boolean shut;
    /** How long after it was closed the phone's reader hears of it (ms): a real one ends on its own thread, later. */
    volatile int lateEnd;
    private java.net.SocketException closed() {
        try { Thread.sleep(lateEnd); } catch (InterruptedException ignored) {}
        return new java.net.SocketException("Socket closed");
    }
    /** The TV hangs up. Set slowClose first, and the phone's reader stops in its own close() until that is
     *  counted down (a real close writes to the network): what the check does meanwhile is surely before the reader's end. */
    void bye() { said.add(END); }
    volatile java.util.concurrent.CountDownLatch slowClose;
    private volatile Thread reader;
    /** Set: a word on its way stops here until it is counted down, so that what comes meanwhile is surely behind it. */
    volatile java.util.concurrent.CountDownLatch gate;
    /** How long the phone waits for the next word; hush(): the TV is unplugged, that time is over. */
    volatile int soTimeout;
    private static final byte[] HUSH = new byte[0];
    void hush() { said.add(HUSH); }
    private final BlockingQueue<byte[]> said = new LinkedBlockingQueue<>();
    private static final byte[] END = new byte[0];

    private static RSAPublicKey key() {
        try {
            KeyPairGenerator g = KeyPairGenerator.getInstance("RSA");
            g.initialize(1024);
            return (RSAPublicKey) g.generateKeyPair().getPublic();
        } catch (Exception e) { throw new IllegalStateException(e); }
    }

    void say(byte[] raw) { said.add(raw); }

    private final InputStream in = new InputStream() {
        private byte[] now = END;
        private int at;
        @Override public int read() throws IOException {
            reader = Thread.currentThread();
            while (at >= now.length) {
                if (shut) throw closed();
                try { now = said.take(); } catch (InterruptedException e) { throw new IOException(e); }
                at = 0;
                if (now == HUSH) { now = END; if (soTimeout > 0) throw new java.net.SocketTimeoutException("Read timed out"); continue; }
                if (now == END) { if (shut) throw closed(); said.add(END); return -1; }
            }
            return now[at++] & 255;
        }
        @Override public int read(byte[] b, int off, int n) throws IOException {
            int c = read();
            if (c < 0) return -1;
            b[off] = (byte) c;
            return 1;
        }
    };
    private final OutputStream out = new OutputStream() {
        private final java.io.ByteArrayOutputStream b = new java.io.ByteArrayOutputStream();
        @Override public void write(int c) throws IOException {
            java.util.concurrent.CountDownLatch g = gate;
            if (g != null) try { g.await(); } catch (InterruptedException e) { throw new IOException(e); }
            if (shut) throw new java.net.SocketException("Socket closed"); b.write(c); }
        @Override public void flush() { if (b.size() > 0) { sent.add(b.toByteArray()); b.reset(); } }
    };

    @Override public InputStream getInputStream() { return in; }
    @Override public OutputStream getOutputStream() { return out; }
    @Override public void close() {
        java.util.concurrent.CountDownLatch slow = slowClose;
        if (slow != null && Thread.currentThread() == reader)
            try { slow.await(5, java.util.concurrent.TimeUnit.SECONDS); } catch (InterruptedException ignored) {}
        shut = true; said.add(END);
    }
    @Override public void setSoTimeout(int ms) { soTimeout = ms; }

    @Override public SSLSession getSession() {
        return (SSLSession) java.lang.reflect.Proxy.newProxyInstance(FakeSocket.class.getClassLoader(), new Class<?>[]{SSLSession.class},
                (p, m, a) -> m.getName().equals("getPeerCertificates") ? new java.security.cert.Certificate[]{new Cert()} : null);
    }

    @Override public String[] getSupportedCipherSuites() { return new String[0]; }
    @Override public String[] getEnabledCipherSuites() { return new String[0]; }
    @Override public void setEnabledCipherSuites(String[] s) {}
    @Override public String[] getSupportedProtocols() { return new String[0]; }
    @Override public String[] getEnabledProtocols() { return new String[0]; }
    @Override public void setEnabledProtocols(String[] p) {}
    @Override public void addHandshakeCompletedListener(HandshakeCompletedListener l) {}
    @Override public void removeHandshakeCompletedListener(HandshakeCompletedListener l) {}
    @Override public void startHandshake() {}
    @Override public void setUseClientMode(boolean m) {}
    @Override public boolean getUseClientMode() { return true; }
    @Override public void setNeedClientAuth(boolean n) {}
    @Override public boolean getNeedClientAuth() { return false; }
    @Override public void setWantClientAuth(boolean w) {}
    @Override public boolean getWantClientAuth() { return false; }
    @Override public void setEnableSessionCreation(boolean f) {}
    @Override public boolean getEnableSessionCreation() { return true; }

    /** A certificate with a key and nothing else. */
    private static final class Cert extends X509Certificate {
        @Override public PublicKey getPublicKey() { return KEY; }
        @Override public byte[] getEncoded() { return new byte[0]; }
        @Override public void verify(PublicKey k) {}
        @Override public void verify(PublicKey k, String p) {}
        @Override public String toString() { return "fake"; }
        @Override public void checkValidity() {}
        @Override public void checkValidity(Date d) {}
        @Override public int getVersion() { return 3; }
        @Override public BigInteger getSerialNumber() { return BigInteger.ONE; }
        @Override public Principal getIssuerDN() { return null; }
        @Override public Principal getSubjectDN() { return null; }
        @Override public Date getNotBefore() { return null; }
        @Override public Date getNotAfter() { return null; }
        @Override public byte[] getTBSCertificate() { return null; }
        @Override public byte[] getSignature() { return null; }
        @Override public String getSigAlgName() { return null; }
        @Override public String getSigAlgOID() { return null; }
        @Override public byte[] getSigAlgParams() { return null; }
        @Override public boolean[] getIssuerUniqueID() { return null; }
        @Override public boolean[] getSubjectUniqueID() { return null; }
        @Override public boolean[] getKeyUsage() { return null; }
        @Override public int getBasicConstraints() { return -1; }
        @Override public boolean hasUnsupportedCriticalExtension() { return false; }
        @Override public Set<String> getCriticalExtensionOIDs() { return null; }
        @Override public Set<String> getNonCriticalExtensionOIDs() { return null; }
        @Override public byte[] getExtensionValue(String o) { return null; }
    }
}
