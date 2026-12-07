// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
package app.fling;

import android.annotation.SuppressLint;
import android.content.Context;
import android.graphics.Bitmap;
import android.net.Uri;
import android.os.Build;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.Looper;
import android.os.Message;
import android.os.SystemClock;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewConfiguration;
import android.webkit.ConsoleMessage;
import android.webkit.CookieManager;
import android.webkit.GeolocationPermissions;
import android.webkit.JsPromptResult;
import android.webkit.JsResult;
import android.webkit.PermissionRequest;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.ServiceWorkerClient;
import android.webkit.ServiceWorkerController;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebMessage;
import android.webkit.WebMessagePort;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;

import androidx.webkit.ProxyConfig;
import androidx.webkit.ProxyController;
import androidx.webkit.WebViewFeature;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.util.Collection;
import java.util.Map;

/** One running widget: a web view that can only see its own site (WidgetRules.site) and, through
 *  WidgetNet, its approved hosts.
 *
 *  The bridge is a message port, not addJavascriptInterface: that one is put into every frame of the
 *  page and can't tell who calls. The port goes to the main frame of this widget's own origin, and
 *  what comes out of it belongs to this object, so a widget can't speak for another one.
 *
 *  WebSocket, WebRTC and the like never reach shouldInterceptRequest: the page's policy (csp)
 *  refuses them. Ordinary loads can't go around it either way: the web view's network is off, and what is below
 *  loads (rel=preconnect) meets a proxy that isn't there. WebRTC has no switch: see bridge.js. */
@SuppressLint("ViewConstructor")
final class WidgetView extends FrameLayout {
    interface Owner {
        /** Main thread. The page is gone (crashed, hung, left its site): this view is no more use. */
        void stopped(String why);
    }

    private static final long PING_MS = 5000, HUNG_MS = 15000;
    private static Handler worker;

    private final Handler main = new Handler(Looper.getMainLooper());
    private final WidgetPackage pkg;
    private final Collection<String> hosts;
    private final WidgetRules.Runtime runtime;
    private final WidgetApi.Host host;
    private final Owner owner;
    private final String origin, page;
    private final WidgetRules.Limit connects = new WidgetRules.Limit(5, 10000);
    private final int slop;
    final WidgetApi api;

    private WebView web;
    private WebMessagePort port;
    private boolean shown, dead;
    private long pings, aliveAt;
    private float downX, downY;

    /** No web view of the app may connect anywhere: all it asks for goes to a proxy that isn't there
     *  (port 1; only the system could listen on it). Calls back on the main thread; false: too old a web view. */
    static void seal(java.util.function.Consumer<Boolean> done) {
        if (WebView.getCurrentWebViewPackage() == null || !WebViewFeature.isFeatureSupported(WebViewFeature.PROXY_OVERRIDE)) { done.accept(false); return; }
        ProxyConfig none = new ProxyConfig.Builder().addProxyRule("127.0.0.1:1").removeImplicitRules().build();
        ProxyController.getInstance().setProxyOverride(none, r -> new Handler(Looper.getMainLooper()).post(r), () -> done.accept(true));
    }

    /** After seal(). Fails when the phone's web view is missing or switched off. */
    WidgetView(Context c, WidgetPackage pkg, String site, Collection<String> granted, Collection<String> hosts, WidgetStore.Data data, String boot,
               WidgetRules.Runtime runtime, WidgetApi.Host host, Owner owner) {
        super(c);
        this.pkg = pkg;
        this.hosts = java.util.Collections.unmodifiableSet(new java.util.LinkedHashSet<>(hosts));
        this.runtime = runtime;
        this.host = host;
        this.owner = owner;
        origin = WidgetRules.origin(site);
        page = origin + "/index.html";
        slop = ViewConfiguration.get(c).getScaledTouchSlop();
        api = new WidgetApi(granted, data, boot, host, this::send);
        web = new WebView(c);
        setUp(web);
        addView(web, new LayoutParams(-1, -1));
        web.loadUrl(page);
    }

    /** Where the pages' messages are read: never the main thread, so a flood can't slow the panel. */
    static synchronized Handler worker() {
        if (worker == null) {
            HandlerThread t = new HandlerThread("widgets");
            t.start();
            worker = new Handler(t.getLooper());
        }
        return worker;
    }

    @SuppressLint("SetJavaScriptEnabled")
    private void setUp(WebView w) {
        WebSettings s = w.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);                                  // modules expect it; each has its own origin
        s.setBlockNetworkLoads(true);                                  // only what shouldInterceptRequest answers
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setAllowFileAccessFromFileURLs(false);
        s.setAllowUniversalAccessFromFileURLs(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setGeolocationEnabled(false);
        s.setJavaScriptCanOpenWindowsAutomatically(false);
        s.setSupportMultipleWindows(true);                             // so that window.open comes to onCreateWindow: refused
        s.setMediaPlaybackRequiresUserGesture(true);
        s.setSafeBrowsingEnabled(false);                               // it would ask Google about the made-up addresses
        s.setCacheMode(WebSettings.LOAD_NO_CACHE);
        s.setSupportZoom(false);
        s.setTextZoom(100);                                            // the card's height is in dp
        CookieManager.getInstance().setAcceptCookie(false);
        ServiceWorkerController sw = ServiceWorkerController.getInstance();   // they don't pass WebViewClient: none at all
        sw.getServiceWorkerWebSettings().setBlockNetworkLoads(true);
        sw.getServiceWorkerWebSettings().setAllowFileAccess(false);
        sw.getServiceWorkerWebSettings().setAllowContentAccess(false);
        sw.setServiceWorkerClient(new ServiceWorkerClient() {
            @Override public WebResourceResponse shouldInterceptRequest(WebResourceRequest r) { return empty(403); }
        });
        w.setBackgroundColor(0);
        w.setOverScrollMode(OVER_SCROLL_NEVER);
        w.setVerticalScrollBarEnabled(false);
        w.setHorizontalScrollBarEnabled(false);
        w.setImportantForAutofill(IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS);
        w.setHapticFeedbackEnabled(false);
        w.setOnLongClickListener(v -> true);
        w.setDownloadListener((url, ua, cd, mime, len) -> {});
        w.setWebViewClient(new Client());
        w.setWebChromeClient(new Chrome());
    }

    // ------------------------------------------------------------ the page's requests

    private WebResourceResponse empty(int status) {
        return new WebResourceResponse("text/plain", "utf-8", status, status == 204 ? "No Content" : "Refused", WidgetRules.headers(hosts), new ByteArrayInputStream(new byte[0]));
    }

    private final class Client extends WebViewClient {
        /** On a web view's own thread. */
        @Override public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
            try {
                Uri u = r.getUrl();
                if (("https://" + u.getEncodedAuthority()).equals(origin)) {
                    if (WidgetRules.READY.equals(u.getPath())) { main.post(WidgetView.this::connect); return empty(204); }
                    byte[] b = WidgetRules.site(u.getPath(), pkg, runtime);
                    if (b == null) return empty(404);
                    return new WebResourceResponse(WidgetRules.mime(u.getPath()), "utf-8", 200, "OK", WidgetRules.headers(hosts), new ByteArrayInputStream(b));
                }
                if (r.isForMainFrame()) return empty(403);
                WidgetNet.Answer a = WidgetNet.fetch(u.toString(), r.getMethod(), r.getRequestHeaders(), hosts);
                String type = a.headers.getOrDefault("content-type", "application/octet-stream");
                String charset = type.replaceFirst("(?i)^.*?charset=\"?([\\w-]+).*$", "$1");
                return new WebResourceResponse(type.split(";")[0].trim(), charset.equals(type) ? null : charset, a.status, "Answer", WidgetNet.back(a.headers), a.body);
            } catch (WidgetNet.Refused e) {
                if (e.host != null) host.blocked(e.host);
            } catch (IOException | RuntimeException ignored) {}
            return empty(403);
        }

        @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) { return !r.getUrl().toString().equals(page); }

        @Override public void onPageStarted(WebView v, String url, Bitmap icon) { if (!page.equals(url)) stop("left"); }

        /** The sandboxed process died (or Android took its memory). Without "true" the app dies with it. */
        @Override public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail d) {
            Diag.log("widget", pkg.name + ": page process gone, crash " + d.didCrash());
            stop("gone");
            return true;
        }
    }

    private static final class Chrome extends WebChromeClient {
        @Override public void onPermissionRequest(PermissionRequest r) { r.deny(); }      // camera, microphone: Flingport itself may have the latter
        @Override public void onGeolocationPermissionsShowPrompt(String o, GeolocationPermissions.Callback c) { c.invoke(o, false, false); }
        @Override public boolean onCreateWindow(WebView v, boolean dialog, boolean user, Message m) { return false; }
        @Override public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams p) { cb.onReceiveValue(null); return true; }
        @Override public boolean onJsAlert(WebView v, String u, String m, JsResult r) { r.cancel(); return true; }
        @Override public boolean onJsConfirm(WebView v, String u, String m, JsResult r) { r.cancel(); return true; }
        @Override public boolean onJsPrompt(WebView v, String u, String m, String d, JsPromptResult r) { r.cancel(); return true; }
        @Override public boolean onJsBeforeUnload(WebView v, String u, String m, JsResult r) { r.confirm(); return true; }
        @Override public void onShowCustomView(View v, CustomViewCallback cb) { cb.onCustomViewHidden(); }
        @Override public Bitmap getDefaultVideoPoster() { return Bitmap.createBitmap(1, 1, Bitmap.Config.ARGB_8888); }
        @Override public boolean onConsoleMessage(ConsoleMessage m) {
            if (BuildConfig.DEBUG) android.util.Log.d("FlingWidget", m.message() + " (" + m.sourceId() + ":" + m.lineNumber() + ")");
            return true;                                              // not into the phone's log, nor the report
        }
    }

    // ------------------------------------------------------------ the bridge

    /** The page asks for its port as its first act (WidgetRules.BRIDGE); a reloaded page gets a new one. */
    private void connect() {
        if (dead || !connects.take(SystemClock.elapsedRealtime())) return;
        if (port != null) port.close();
        WebMessagePort[] p = web.createWebMessageChannel();
        port = p[0];
        final WebMessagePort mine = p[0];
        mine.setWebMessageCallback(new WebMessagePort.WebMessageCallback() {
            @Override public void onMessage(WebMessagePort from, WebMessage m) {
                if (dead || api.message(m.getData(), SystemClock.elapsedRealtime())) return;
                mine.close();
                main.post(() -> stop("flood or frame"));
            }
        }, worker());
        web.postWebMessage(new WebMessage("flingport-port", new WebMessagePort[]{p[1]}), Uri.parse(origin));
        aliveAt = SystemClock.elapsedRealtime();
    }

    private void send(String json) {
        main.post(() -> {
            if (dead || port == null) return;
            try { port.postMessage(new WebMessage(json)); } catch (IllegalStateException ignored) {}      // closed meanwhile
        });
    }

    // ------------------------------------------------------------ shown, hidden, hung

    private final Runnable pause = () -> { if (!dead) { web.onPause(); web.pauseTimers(); } };

    /** Hidden: nothing in the page runs (timers stop for every web view of the app: all are widgets). */
    void show(boolean on) {
        if (dead || on == shown) return;
        shown = on;
        main.removeCallbacks(pause);
        main.removeCallbacks(watch);
        if (on) {
            web.resumeTimers();
            web.onResume();
            aliveAt = SystemClock.elapsedRealtime();
            main.postDelayed(watch, PING_MS);
        }
        api.visible(on);
        if (!on) main.postDelayed(pause, 250);                         // the module hears it first
    }

    private final Runnable watch = new Runnable() {
        @Override public void run() {
            if (dead || !shown) return;
            long now = SystemClock.elapsedRealtime();
            if (pings > 0 && api.pong() == pings) aliveAt = now;
            if (now - aliveAt > HUNG_MS) {
                Diag.log("widget", pkg.name + ": page hangs");
                // one process runs all widgets' pages: end it, or the others hang too
                if (Build.VERSION.SDK_INT >= 29 && web.getWebViewRenderProcess() != null) web.getWebViewRenderProcess().terminate();
                stop("hung");
                return;
            }
            send("{\"ping\":" + ++pings + "}");
            main.postDelayed(this, PING_MS);
        }
    };

    private void stop(String why) {
        if (dead) return;
        destroy();
        owner.stopped(why);
    }

    void destroy() {
        if (dead) return;
        dead = true;
        main.removeCallbacksAndMessages(null);
        if (port != null) port.close();
        removeView(web);
        web.destroy();
    }

    // ------------------------------------------------------------ touch

    /** The panel scrolls over a widget like over any card. The page keeps a gesture only when it is
     *  clearly sideways, or when its content is higher than the card and can still move that way. */
    @Override public boolean dispatchTouchEvent(MotionEvent e) {
        if (e.getActionMasked() == MotionEvent.ACTION_DOWN) { downX = e.getX(); downY = e.getY(); }
        else if (e.getActionMasked() == MotionEvent.ACTION_MOVE && getParent() != null && !dead) {
            float dx = Math.abs(e.getX() - downX), dy = e.getY() - downY;
            boolean mine = dx > slop && dx > 2 * Math.abs(dy) || Math.abs(dy) > slop / 2f && web.canScrollVertically(dy > 0 ? -1 : 1);
            if (mine) getParent().requestDisallowInterceptTouchEvent(true);
        }
        return super.dispatchTouchEvent(e);
    }

    @Override public void requestDisallowInterceptTouchEvent(boolean no) {}                  // the page doesn't decide
    @Override public boolean requestChildRectangleOnScreen(View c, android.graphics.Rect r, boolean now) { return false; }   // nor scrolls the panel
}
