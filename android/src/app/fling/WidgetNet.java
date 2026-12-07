// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import java.io.FilterInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.InetAddress;
import java.net.InterfaceAddress;
import java.net.NetworkInterface;
import java.net.Proxy;
import java.net.Socket;
import java.net.URI;
import java.util.Collection;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLSocketFactory;

/** A widget's requests to its hosts. The web view itself loads nothing from the network: this is the
 *  only way out, so each address and each redirect is checked here. GET and HEAD only (Android
 *  doesn't show a request's body), no cookies. Plain Java: test/WidgetCheck.java. */
final class WidgetNet {
    private WidgetNet() {}

    static final int MAX_BODY = 10 << 20, MAX_HOPS = 5;
    private static final long MAX_MS = 60_000;

    /** Not let through; host: the public one it wanted, when that is the reason. */
    static final class Refused extends IOException {
        final String host;
        Refused(String m, String host) { super(m); this.host = host; }
        Refused(String m) { this(m, null); }
    }

    static final class Answer {
        final int status;
        final Map<String, String> headers;     // lower-case names
        final InputStream body;
        Answer(int status, Map<String, String> headers, InputStream body) { this.status = status; this.headers = headers; this.body = body; }
    }

    interface Dns { InetAddress[] all(String host) throws IOException; }
    interface Wire { Answer send(URI u, String method, Map<String, String> headers) throws IOException; }

    private static final Set<String> NOT_SENT = Set.of("cookie", "host", "connection", "accept-encoding", "x-requested-with", "user-agent",
            "content-length", "transfer-encoding", "referer", "proxy-authorization", "te", "upgrade", "keep-alive", "if-none-match", "if-modified-since");
    private static final Set<String> NOT_BACK = Set.of("set-cookie", "set-cookie2", "content-length", "content-encoding", "transfer-encoding",
            "connection", "keep-alive", "strict-transport-security", "alt-svc", "content-type", "link", "refresh", "clear-site-data",
            "report-to", "nel", "reporting-endpoints", "content-security-policy", "content-security-policy-report-only");

    static Answer fetch(String url, String method, Map<String, String> headers, Collection<String> hosts) throws IOException {
        return fetch(url, method, headers, hosts, InetAddress::getAllByName, WidgetNet::send);
    }

    static Answer fetch(String url, String method, Map<String, String> headers, Collection<String> hosts, Dns dns, Wire wire) throws IOException {
        if (!"GET".equals(method) && !"HEAD".equals(method)) throw new Refused("method");
        Map<String, String> send = new LinkedHashMap<>();
        for (Map.Entry<String, String> e : headers.entrySet())
            if (!NOT_SENT.contains(e.getKey().toLowerCase(Locale.ROOT))) send.put(e.getKey(), e.getValue());
        URI u = allowed(url, hosts);
        for (int hop = 0; hop <= MAX_HOPS; hop++) {
            InetAddress[] to = dns.all(u.getHost());
            if (to.length == 0) throw new Refused("address");
            for (InetAddress a : to) if (!reachable(a)) throw new Refused("address");
            Answer a = wire.send(u, method, send);
            if (a.status < 300 || a.status >= 400) return a;
            String next = a.headers.get("location");
            a.body.close();
            if (next == null) throw new Refused("redirect");
            URI from = u;
            try { u = allowed(from.resolve(next).toString(), hosts); }
            catch (IllegalArgumentException e) { throw new Refused("redirect"); }
            if (!u.getHost().equalsIgnoreCase(from.getHost()))                      // keys meant for one host stay with it
                send.keySet().removeIf(k -> !k.equalsIgnoreCase("accept") && !k.equalsIgnoreCase("accept-language") && !k.equalsIgnoreCase("origin"));
        }
        throw new Refused("redirects");
    }

    private static URI allowed(String url, Collection<String> hosts) throws Refused {
        URI u = WidgetRules.allowed(url, hosts);
        if (u != null) return u;
        URI other = WidgetRules.link(url);
        throw new Refused("host", other == null ? null : other.getHost().toLowerCase(Locale.ROOT));
    }

    /** On the internet, and not in a network the phone itself is in. */
    static boolean reachable(InetAddress a) {
        if (!WidgetRules.publicAddress(a)) return false;
        try {
            for (NetworkInterface n : Collections.list(NetworkInterface.getNetworkInterfaces()))
                for (InterfaceAddress i : n.getInterfaceAddresses())
                    if (WidgetRules.sameNet(a, i.getAddress(), i.getNetworkPrefixLength())) return false;
        } catch (IOException | RuntimeException ignored) {}                         // no list: the ranges above still hold
        return true;
    }

    private static Answer send(URI u, String method, Map<String, String> headers) throws IOException {
        HttpsURLConnection c = (HttpsURLConnection) u.toURL().openConnection(Proxy.NO_PROXY);
        c.setSSLSocketFactory(Checked.ONE);
        c.setInstanceFollowRedirects(false);
        c.setUseCaches(false);
        c.setConnectTimeout(10_000);
        c.setReadTimeout(15_000);
        c.setRequestMethod(method);
        c.setRequestProperty("User-Agent", "Flingport-widget");
        for (Map.Entry<String, String> e : headers.entrySet()) c.setRequestProperty(e.getKey(), e.getValue());
        try {
            int status = c.getResponseCode();
            Map<String, String> h = new LinkedHashMap<>();
            for (Map.Entry<String, List<String>> e : c.getHeaderFields().entrySet())
                if (e.getKey() != null) h.put(e.getKey().toLowerCase(Locale.ROOT), String.join(", ", e.getValue()));
            InputStream in = status >= 400 ? c.getErrorStream() : c.getInputStream();
            return new Answer(status, h, new Capped(in == null ? new java.io.ByteArrayInputStream(new byte[0]) : in, c));
        } catch (IOException | RuntimeException e) {
            c.disconnect();
            throw e;
        }
    }

    /** What of the answer's headers the page gets (the type goes apart). */
    static Map<String, String> back(Map<String, String> h) {
        Map<String, String> out = new LinkedHashMap<>();
        for (Map.Entry<String, String> e : h.entrySet()) if (!NOT_BACK.contains(e.getKey())) out.put(e.getKey(), e.getValue());
        return out;
    }

    static final class Capped extends FilterInputStream {
        private final HttpsURLConnection c;
        private final long end = System.nanoTime() + MAX_MS * 1_000_000;
        private long left = MAX_BODY;

        Capped(InputStream in, HttpsURLConnection c) { super(in); this.c = c; }

        private int count(int n) throws IOException {
            if (n > 0 && (left -= n) < 0 || System.nanoTime() - end > 0) throw new Refused("big or slow");
            return n;
        }
        @Override public int read() throws IOException { int b = super.read(); if (b >= 0) count(1); return b; }
        @Override public int read(byte[] b, int off, int len) throws IOException { return count(super.read(b, off, len)); }
        @Override public long skip(long n) throws IOException { byte[] b = new byte[(int) Math.min(n, 8192)]; return Math.max(0, read(b, 0, b.length)); }
        @Override public boolean markSupported() { return false; }
        @Override public void close() throws IOException { super.close(); if (c != null) c.disconnect(); }
    }

    /** The address a connection really went to, checked before anything is sent: the name may have
     *  been given another one since fetch() asked. */
    static final class Checked extends SSLSocketFactory {
        static final Checked ONE = new Checked();
        private final SSLSocketFactory f = HttpsURLConnection.getDefaultSSLSocketFactory();

        static void check(Socket s) throws IOException {
            InetAddress a = s.getInetAddress();
            if (a == null || !reachable(a)) { s.close(); throw new Refused("address"); }
        }
        @Override public String[] getDefaultCipherSuites() { return f.getDefaultCipherSuites(); }
        @Override public String[] getSupportedCipherSuites() { return f.getSupportedCipherSuites(); }
        @Override public Socket createSocket(Socket s, String host, int port, boolean close) throws IOException { check(s); return f.createSocket(s, host, port, close); }
        // the HTTP client only wraps a connected socket; there must be no way around the check
        @Override public Socket createSocket(String h, int p) throws IOException { throw new Refused("address"); }
        @Override public Socket createSocket(String h, int p, InetAddress l, int lp) throws IOException { throw new Refused("address"); }
        @Override public Socket createSocket(InetAddress h, int p) throws IOException { throw new Refused("address"); }
        @Override public Socket createSocket(InetAddress h, int p, InetAddress l, int lp) throws IOException { throw new Refused("address"); }
    }
}
