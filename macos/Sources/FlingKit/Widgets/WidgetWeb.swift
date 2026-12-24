// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import Foundation
import Network
import WebKit

/// The files one widget's page can load, by their path in its private origin: /index.html,
/// /runtime/…, /vendor/… (FlingPort's shared runtime) and /modules/<name>/… (the module).
/// Requests are looked up here; a path from a page never becomes a path on disk.
public struct WidgetFiles: Sendable {
    enum Source: Sendable { case disk(URL), memory(Data) }
    private(set) var map: [String: Source] = [:]

    init(map: [String: Source]) { self.map = map }

    public init(module: String, files: URL, runtime: URL) throws {
        for path in try WidgetPackage.list(runtime, limited: false) where Self.isRuntime(path) {
            map[path] = .disk(runtime.appendingPathComponent(path))
        }
        try add(module: module, files: files)
    }

    mutating func add(module: String, files: URL) throws {
        for path in try WidgetPackage.list(files) where path != WidgetModule.helper {
            map["modules/\(module)/\(path)"] = .disk(files.appendingPathComponent(path))
        }
    }

    static func isRuntime(_ path: String) -> Bool {
        path == "index.html" || path.hasPrefix("runtime/") || path.hasPrefix("vendor/")
    }

    public func read(_ path: String) -> Data? {
        switch map[path] {
        case .disk(let url)?: return try? Data(contentsOf: url)
        case .memory(let data)?: return data
        case nil: return nil
        }
    }
}

/// Serves `flingwidget://<key>/…` for one web view. Each view has its own handler, so another
/// widget's origin is simply not there.
@MainActor
final class WidgetSchemeHandler: NSObject, WKURLSchemeHandler {
    private let key: String, hosts: [String], files: WidgetFiles
    private let session: URLSession
    /// Second tries under way (WidgetFetch). One that WebKit stopped is out of here and not touched again.
    private var asking: [ObjectIdentifier: Task<Void, Never>] = [:]
    private static let maxAsking = 8

    init(key: String, hosts: [String], files: WidgetFiles, proxy: ProxyConfiguration) {
        self.key = key
        self.hosts = hosts
        self.files = files
        session = WidgetFetch.session(proxy: proxy)
    }

    deinit { session.invalidateAndCancel() }

    private func ask(_ target: URL, from url: URL, _ task: any WKURLSchemeTask) {
        let id = ObjectIdentifier(task)
        asking[id] = Task { [weak self, key, hosts, session] in
            let got = await WidgetFetch.get(target, key: key, session: session)
            guard let self, self.asking.removeValue(forKey: id) != nil else { return }
            var headers = WidgetNetwork.headers(path: "", length: got?.1.count ?? 0, hosts: hosts)
            headers[WidgetFetch.mark] = got == nil ? "0" : "1"
            guard let response = HTTPURLResponse(url: url, statusCode: got?.0 ?? 502, httpVersion: "HTTP/1.1",
                                                 headerFields: headers) else {
                task.didFailWithError(URLError(.badServerResponse))
                return
            }
            task.didReceive(response)
            task.didReceive(got?.1 ?? Data())
            task.didFinish()
        }
    }

    // a file is answered before it returns, so its task is never touched after `stop`
    func webView(_ webView: WKWebView, start task: any WKURLSchemeTask) {
        let method = task.request.httpMethod ?? "GET"
        guard let url = task.request.url else {
            task.didFailWithError(URLError(.badURL))
            return
        }
        if method == "GET", asking.count < Self.maxAsking, let target = WidgetFetch.target(url, key: key, hosts: hosts) {
            ask(target, from: url, task)
            return
        }
        let path = WidgetNetwork.file(for: url, key: key)
        let body = method == "GET" ? path.flatMap { files.read($0) } : nil
        let headers = WidgetNetwork.headers(path: path ?? "", length: body?.count ?? 0, hosts: hosts)
        guard let response = HTTPURLResponse(url: url, statusCode: body == nil ? 404 : 200,
                                             httpVersion: "HTTP/1.1", headerFields: headers) else {
            task.didFailWithError(URLError(.badServerResponse))
            return
        }
        task.didReceive(response)
        task.didReceive(body ?? Data())
        task.didFinish()
    }

    func webView(_ webView: WKWebView, stop task: any WKURLSchemeTask) {
        asking.removeValue(forKey: ObjectIdentifier(task))?.cancel()
    }
}

/// A web view that leaves the keyboard and the wheel to the panel: the Mac's keys keep driving
/// the TV (KeyRemote) and a click on a widget doesn't take them away.
public final class WidgetWebView: WKWebView {
    public override var acceptsFirstResponder: Bool { false }
    public override func becomeFirstResponder() -> Bool { false }
    public override func performKeyEquivalent(with event: NSEvent) -> Bool { false }
    public override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
    /// The module is taller than its card: the wheel moves it. Otherwise the wheel is the panel's.
    public internal(set) var scrolls = false
    public override func scrollWheel(with event: NSEvent) {
        if scrolls { super.scrollWheel(with: event) } else { nextResponder?.scrollWheel(with: event) }
    }

    /// The panel has more cards than it shows at once.
    public static var listScrolls = false

    /// The wheel is over a widget that uses it itself (asked by the panel's "scroll moves around the TV").
    public static func takesScroll(_ event: NSEvent) -> Bool {
        var v = event.window?.contentView?.hitTest(event.locationInWindow)
        while let view = v {
            if let w = view as? WidgetWebView { return w.scrolls || listScrolls }
            v = view.superview
        }
        return false
    }
    /// The card's own menu, in place of "Reload", "Download Image", "Open Link in New Window".
    var cardMenu: (() -> NSMenu?)?
    public override func willOpenMenu(_ menu: NSMenu, with event: NSEvent) {
        menu.removeAllItems()
        guard let mine = cardMenu?() else { return }
        menu.autoenablesItems = false
        for i in mine.items { mine.removeItem(i); menu.addItem(i) }
    }
}

/// Builds the closed-in web view.
@MainActor
enum WidgetWeb {
    static let messageName = "flingport"
    static let noSandbox = WidgetError("This macOS can't keep mini apps apart from the home network, so they stay off.")

    /// Runs before the page's own scripts. `__flingportCall` is all the page gets; the checks are native.
    static let script = """
    (() => {
      "use strict";
      const handler = window.webkit.messageHandlers.\(messageName);
      const post = handler.postMessage.bind(handler);
      const call = (method, args) =>
        post([String(method), typeof args === "string" ? args : JSON.stringify(args === undefined ? null : args)])
          .catch(e => { const code = String(e && e.message || e); throw Object.assign(new Error(code), { code }); });     // as on the PC
      Object.defineProperty(window, "__flingportCall", { value: call });
      // the runtime reports what the CSP stopped; a picture or script the rule list stopped first is told here
      window.addEventListener("error", e => {
        const t = e.target, uri = t && t !== window && (t.src || t.href) || "";
        if (!/^https:/i.test(uri)) return;
        try { call("blocked", { host: new URL(uri).hostname }).catch(() => {}); } catch { }
      }, true);
    })();
    """

    /// The card's own controls (drag, fold, menu: WidgetCard) lie over the page's top right corner. The page
    /// keeps that much of its top edge empty, in its own colour, so they cover no first line of it. Set as a
    /// style of the element, which the page's rules for inline styles allow; the page counts its height with it.
    public static let controlsRoom = 12
    static let controlsRoomScript = """
    (function () {
        var b = document.body;
        if (!b) return;
        var top = parseFloat(getComputedStyle(b).paddingTop) || 0;
        b.style.paddingTop = (top + \(controlsRoom)) + "px";
    })();
    """

    static func rules(key: String, hosts: [String], name: String = "flingport-") async throws -> WKContentRuleList {
        let text = WidgetNetwork.contentRules(key: key, hosts: hosts)
        let store: WKContentRuleListStore? = WKContentRuleListStore.default()
        guard let store else { throw noSandbox }
        let list: WKContentRuleList? = try await store.compileContentRuleList(forIdentifier: name + key,
                                                                              encodedContentRuleList: text)
        guard let list else { throw noSandbox }
        return list
    }

    static func configuration(key: String, hosts: [String], files: WidgetFiles, rules: WKContentRuleList,
                              proxyPort: UInt16, messages: WKScriptMessageHandlerWithReply?, ownCard: Bool = false) throws -> WKWebViewConfiguration {
        let c = WKWebViewConfiguration()
        // its own cookies, cache and localStorage, in memory only: flingport.store is what lasts
        let data = WKWebsiteDataStore.nonPersistent()
        guard let port = NWEndpoint.Port(rawValue: proxyPort) else { throw noSandbox }
        var proxy = ProxyConfiguration(httpCONNECTProxy: .hostPort(host: "127.0.0.1", port: port))
        proxy.allowFailover = false
        data.proxyConfigurations = [proxy]
        c.websiteDataStore = data
        c.setURLSchemeHandler(WidgetSchemeHandler(key: key, hosts: hosts, files: files, proxy: proxy),
                              forURLScheme: WidgetNetwork.scheme)
        c.userContentController.add(rules)
        if let messages {
            c.userContentController.addScriptMessageHandler(messages, contentWorld: .page, name: messageName)
            for s in [script, WidgetFetch.script] {
                c.userContentController.addUserScript(WKUserScript(source: s, injectionTime: .atDocumentStart,
                                                                   forMainFrameOnly: true, in: .page))
            }
            c.userContentController.addUserScript(WKUserScript(source: Self.controlsRoomScript, injectionTime: .atDocumentEnd,
                                                               forMainFrameOnly: true, in: .page))
        }
        if ownCard {
            c.userContentController.addUserScript(WKUserScript(source: Self.ownCardScript, injectionTime: .atDocumentEnd, forMainFrameOnly: true, in: .page))
        }
        c.mediaTypesRequiringUserActionForPlayback = .all
        c.allowsAirPlayForMediaPlayback = false
        c.preferences.javaScriptCanOpenWindowsAutomatically = false
        c.preferences.isElementFullscreenEnabled = false
        try closeWebRTC(c.preferences)
        return c
    }

    /// WebRTC sends UDP past the proxy, the rule list and the CSP, also to addresses at home, and
    /// WebKit has no public switch for it. The setter is WebKit's own (WKPreferencesPrivate.h,
    /// since macOS 10.13.4). Without it, or when it doesn't take, widgets don't run.
    static func closeWebRTC(_ p: WKPreferences) throws {
        let key = "peerConnectionEnabled"
        guard p.responds(to: NSSelectorFromString("_setPeerConnectionEnabled:")),
              p.responds(to: NSSelectorFromString("_peerConnectionEnabled")) else { throw noSandbox }
        p.setValue(false, forKey: key)
        guard p.value(forKey: key) as? Bool == false else { throw noSandbox }
    }

    /// FlingPort's own pages lie on the panel's card like the cards the app draws: no background of theirs, the same keys.
    /// Not for others': a page may need the background it was made for (runtime `needsDark`).
    static let ownCardScript = """
    (() => { const s = document.createElement("style");
      s.textContent = "body{background:transparent!important}" +
        ".fpkeys{--fpk-key:color-mix(in srgb,var(--color-text) 13%,transparent)!important;--fpk-over:color-mix(in srgb,var(--color-text) 22%,transparent)!important}";
      document.head.append(s) })()
    """

    static func view(_ c: WKWebViewConfiguration) -> WidgetWebView {
        let v = WidgetWebView(frame: NSRect(x: 0, y: 0, width: 312, height: 100), configuration: c)
        v.allowsLinkPreview = false
        v.allowsMagnification = false
        v.allowsBackForwardNavigationGestures = false
        v.unregisterDraggedTypes()                       // files dropped on the panel aren't the widget's
        if v.responds(to: NSSelectorFromString("_setDrawsBackground:")) { v.setValue(false, forKey: "drawsBackground") }
        return v
    }
}

/// Refuses everything a page could ask the browser for, and tells its owner how the page is doing.
@MainActor
final class WidgetPageGuard: NSObject, WKNavigationDelegate, WKUIDelegate {
    private let key: String
    var onFinish: ((WKWebView) -> Void)?
    var onFail: ((WKWebView) -> Void)?
    var onCrash: ((WKWebView) -> Void)?

    init(key: String) { self.key = key }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) { onFinish?(webView) }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        onFail?(webView)
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) { onFail?(webView) }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) { onCrash?(webView) }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction) async -> WKNavigationActionPolicy {
        let ok = WidgetNetwork.allowsNavigation(to: action.request.url, mainFrame: action.targetFrame?.isMainFrame ?? false,
                                                download: action.shouldPerformDownload, key: key)
        return ok ? .allow : .cancel
    }

    func webView(_ webView: WKWebView, decidePolicyFor response: WKNavigationResponse) async -> WKNavigationResponsePolicy {
        let ok = WidgetNetwork.allowsNavigation(to: response.response.url, mainFrame: response.isForMainFrame,
                                                download: !response.canShowMIMEType, key: key)
        return ok ? .allow : .cancel
    }

    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                 for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? { nil }

    func webView(_ webView: WKWebView, decideMediaCapturePermissionsFor origin: WKSecurityOrigin,
                 initiatedBy frame: WKFrameInfo, type: WKMediaCaptureType) async -> WKPermissionDecision { .deny }

    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                 initiatedByFrame frame: WKFrameInfo) async -> [URL]? { nil }
}

/// Takes the page's messages. The content controller keeps its handler alive, so this one only
/// knows the runner weakly.
@MainActor
final class WidgetMessages: NSObject, WKScriptMessageHandlerWithReply {
    weak var runner: WidgetRunner?

    func userContentController(_ controller: WKUserContentController,
                               didReceive message: WKScriptMessage) async -> (Any?, String?) {
        let frame = message.frameInfo
        guard let runner, let view = message.webView, view === runner.webView,
              Self.accepts(mainFrame: frame.isMainFrame, scheme: frame.securityOrigin.protocol,
                           host: frame.securityOrigin.host, key: runner.key),
              let parts = message.body as? [String], parts.count == 2 else { return (nil, "refused") }
        switch await runner.bridge.call(parts[0], parts[1]) {
        case .json(let text): return (text, nil)
        case .error(let why): return (nil, why)
        }
    }

    /// Only the widget's own page itself, no frame inside it.
    nonisolated static func accepts(mainFrame: Bool, scheme: String, host: String, key: String) -> Bool {
        mainFrame && scheme.lowercased() == WidgetNetwork.scheme && host.lowercased() == key
    }
}

/// How often a widget that crashed is started again by itself.
struct WidgetRestarts {
    private var rate = WidgetRate(2, per: 300)
    mutating func again(at now: TimeInterval) -> Bool { rate.allow(at: now) }
}

/// One widget on the panel: its page, its bridge and its way out, and what happens when the page
/// crashes or hangs. The page runs in a process of WebKit's, so neither stops the panel.
@MainActor
public final class WidgetRunner: ObservableObject {
    /// The room a page keeps free at its top for the card's controls (WidgetWeb.controlsRoom), for the app's layout.
    public static let controlsRoom = WidgetWeb.controlsRoom
    public enum Phase: Equatable {
        case off, loading, running
        /// Text for the person; the card offers "Reload".
        case stopped(String)
    }

    public enum Stop {
        public static let crashed = "The mini app stopped working."
        public static let hung = "The mini app doesn't respond."
        public static let broken = "The mini app couldn't be opened."
        public static let noRuntime = "This FlingPort was installed without its mini app files. Install it again from the app's zip file."
    }

    @Published public private(set) var phase: Phase = .off
    @Published public private(set) var webView: WidgetWebView?
    /// What the page asked for with "resize", 40…400.
    @Published private var contentHeight = 100
    /// Hosts the page tried to reach without approval, for "Wants to connect to X: Allow".
    @Published public private(set) var blocked: [String] = []

    public let bridge: WidgetBridge
    var menu: (() -> NSMenu?)?
    let key: String
    private let files: () throws -> WidgetFiles
    private var proxy: WidgetProxy?
    private let messages = WidgetMessages()
    private let page: WidgetPageGuard
    private var starting: Task<Void, Never>?
    private var watching: Task<Void, Never>?
    private var leaving: Task<Void, Never>?
    private var restarts = WidgetRestarts()
    private var visible = false
    private var lastState: String?, lastLook: String?

    static let maxBlocked = 8
    /// A page that doesn't answer for this long is stopped.
    var patience: Duration = .seconds(8)
    /// A closed panel keeps the suspended page this long, then frees its memory.
    var keepHidden: Duration = .seconds(120)

    public var widget: InstalledWidget { bridge.widget }
    public var height: Int { widget.height > 0 ? widget.height : contentHeight }

    init(bridge: WidgetBridge, files: @escaping () throws -> WidgetFiles) {
        self.bridge = bridge
        self.files = files
        key = bridge.widget.key
        page = WidgetPageGuard(key: bridge.widget.key)
        messages.runner = self
        page.onFinish = { [weak self] v in self?.finished(v) }
        page.onFail = { [weak self] v in self?.failed(v) }
        page.onCrash = { [weak self] v in self?.crashed(v) }
        bridge.onResize = { [weak self] h in self?.resized(h) }
        bridge.onBlocked = { [weak self] host in self?.noteBlocked(host) }
    }

    private func resized(_ h: Int) {
        let range = InstalledWidget.heights
        webView?.scrolls = widget.height > 0 || h > range.upperBound
        let clean = min(range.upperBound, max(range.lowerBound, h))
        if clean != contentHeight { contentHeight = clean }
    }

    private func noteBlocked(_ host: String) {
        guard !widget.hosts.contains(host), !blocked.contains(host), blocked.count < Self.maxBlocked else { return }
        blocked.append(host)
    }

    // MARK: - start and stop

    /// The panel opened or closed.
    public func setVisible(_ on: Bool) {
        guard on != visible else { return }
        if !on { emit("visible", #"{"visible":false}"#) }
        visible = on
        if on { bridge.active = true } else { bridge.closing() }
        leaving?.cancel()
        leaving = nil
        if on {
            proxy?.resume()
            webView?.setAllMediaPlaybackSuspended(false, completionHandler: nil)
            if webView == nil, phase == .off { start() } else if webView != nil { watch() }
            lastState = nil                              // what changed meanwhile goes out again
            lastLook = nil
            emit("visible", #"{"visible":true}"#)
        } else {
            // WebKit suspends the page itself once the popover takes its view out of the window
            watching?.cancel()
            proxy?.pause()
            webView?.setAllMediaPlaybackSuspended(true, completionHandler: nil)
            leaving = Task { [weak self, keepHidden = self.keepHidden] in
                try? await Task.sleep(for: keepHidden)
                guard !Task.isCancelled, let self else { return }
                self.close()
                if case .stopped = self.phase {} else { self.phase = .off }
            }
        }
    }

    /// "Reload", or changed settings.
    public func reload() {
        close()
        blocked = []
        phase = .off
        if visible { start() }
    }

    /// Removed or turned off.
    public func shutDown() {
        visible = false
        bridge.active = false
        leaving?.cancel()
        close()
        phase = .off
    }

    private func start() {
        phase = .loading
        starting = Task { [weak self] in await self?.open() }
    }

    private func open() async {
        let hosts = widget.hosts
        let proxy = WidgetProxy(hosts: hosts)
        proxy.onRefused = { [weak self] host in
            Task { @MainActor [weak self] in
                if let h = WidgetHostName.checked(host) { self?.noteBlocked(h) }
            }
        }
        do {
            let files = try self.files()
            let rules = try await WidgetWeb.rules(key: key, hosts: hosts)
            let port = try await proxy.start()
            guard !Task.isCancelled else { proxy.stop(); return }
            let c = try WidgetWeb.configuration(key: key, hosts: hosts, files: files, rules: rules,
                                                proxyPort: port, messages: messages,
                                                ownCard: BundledWidget.catalogName(widget.module).hasPrefix("MMM-FlingPort"))
            c.preferences.inactiveSchedulingPolicy = .suspend
            guard let url = WidgetNetwork.url(key, path: "index.html") else { throw WidgetError(Stop.broken) }
            let v = WidgetWeb.view(c)
            v.navigationDelegate = page
            v.uiDelegate = page
            self.proxy = proxy
            if !visible { proxy.pause() }
            v.scrolls = widget.height > 0
            v.cardMenu = { [weak self] in self?.menu?() }
            webView = v
            v.load(URLRequest(url: url))
            if visible { watch() }
        } catch {
            proxy.stop()
            guard !Task.isCancelled else { return }
            phase = .stopped((error as? WidgetError)?.message ?? Stop.broken)
        }
    }

    private func close() {
        starting?.cancel()
        watching?.cancel()
        proxy?.stop()
        proxy = nil
        lastState = nil
        lastLook = nil
        guard let v = webView else { return }
        webView = nil
        v.navigationDelegate = nil
        v.uiDelegate = nil
        v.stopLoading()
        v.configuration.userContentController.removeAllScriptMessageHandlers()
        v.configuration.userContentController.removeAllUserScripts()
        v.removeFromSuperview()
    }

    private func stop(_ why: String) {
        close()
        phase = .stopped(why)
    }

    // MARK: - a page that crashes or hangs

    private func watch() {
        watching?.cancel()
        watching = Task { [weak self, patience = self.patience] in
            while !Task.isCancelled {
                try? await Task.sleep(for: .seconds(3))
                guard !Task.isCancelled, let view = self?.webView else { return }
                if view.window == nil { continue }           // not shown: WebKit has suspended it
                let answer = WidgetPulse()
                view.evaluateJavaScript("1", completionHandler: { _, _ in answer.came = true })
                let until = ContinuousClock.now + patience
                while !answer.came, ContinuousClock.now < until {
                    try? await Task.sleep(for: .milliseconds(200))
                    if Task.isCancelled { return }
                }
                guard answer.came else {
                    if let self, self.webView === view { self.stop(Stop.hung) }
                    return
                }
            }
        }
    }

    private func crashed(_ view: WKWebView) {
        guard view === webView else { return }
        close()
        // hidden: it starts when the panel opens
        guard visible else { phase = .off; return }
        if restarts.again(at: ProcessInfo.processInfo.systemUptime) { start() } else { phase = .stopped(Stop.crashed) }
    }

    private func finished(_ view: WKWebView) {
        if view === webView, phase == .loading { phase = .running }
    }

    /// Only the first load counts: a page that tried to go elsewhere later was just refused.
    private func failed(_ view: WKWebView) {
        if view === webView, phase == .loading { stop(Stop.broken) }
    }

    // MARK: - events

    /// `__flingportEvent("state", …)`, when the widget may see it and it changed.
    func send(state: String) {
        guard bridge.has(.state), state != lastState, emit("state", state) else { return }
        lastState = state
    }

    /// The theme or the Animations setting: for every widget, nothing about the TV in it.
    func send(look: String) {
        if look != lastLook, emit("theme", look) { lastLook = look }
    }

    @discardableResult
    func emit(_ name: String, _ json: String) -> Bool {
        guard visible, phase == .running, let v = webView,
              let quotedName = WidgetJSON.text(name), let quoted = WidgetJSON.text(json) else { return false }
        v.evaluateJavaScript("window.__flingportEvent && window.__flingportEvent(\(quotedName), \(quoted)); 0",
                             completionHandler: nil)
        return true
    }
}

/// Set and read on the main thread.
private final class WidgetPulse: @unchecked Sendable {
    var came = false
    var text: String?
}

/// The module's `defaults`, the starting point of its settings. They are JavaScript, so the
/// module's file runs for it: in the same closed-in view, without a host, a bridge or the runtime.
@MainActor
enum WidgetDefaults {
    static func page(_ module: String) -> String {
        """
        <!DOCTYPE html><meta charset="utf-8">
        <script>var found = {}; var Log = console;
        var Module = { register: (name, body) => { found = (body && body.defaults) || {}; } };</script>
        <script src="modules/\(module)/\(module).js"></script>
        """
    }

    /// A JSON object as text, nil when the module has no defaults that could be read.
    static func read(module: String, files folder: URL, timeout: Duration = .seconds(6)) async -> String? {
        let key = WidgetModule.key(module)
        let proxy = WidgetProxy(hosts: [])
        defer { proxy.stop() }
        var files = WidgetFiles(map: ["index.html": .memory(Data(page(module).utf8))])
        guard (try? files.add(module: module, files: folder)) != nil,
              let rules = try? await WidgetWeb.rules(key: key, hosts: [], name: "flingport-defaults-"),
              let port = try? await proxy.start(),
              let c = try? WidgetWeb.configuration(key: key, hosts: [], files: files, rules: rules,
                                                   proxyPort: port, messages: nil),
              let url = WidgetNetwork.url(key, path: "index.html") else { return nil }
        c.preferences.inactiveSchedulingPolicy = .none         // this view is never on screen
        let view = WidgetWeb.view(c)
        let page = WidgetPageGuard(key: key)
        view.navigationDelegate = page
        view.uiDelegate = page
        let answer = WidgetPulse()
        page.onFinish = { v in
            v.evaluateJavaScript("JSON.stringify(found)", completionHandler: { value, _ in
                answer.text = value as? String
                answer.came = true
            })
        }
        page.onFail = { _ in answer.came = true }
        page.onCrash = { _ in answer.came = true }
        view.load(URLRequest(url: url))
        let until = ContinuousClock.now + timeout
        while !answer.came, ContinuousClock.now < until { try? await Task.sleep(for: .milliseconds(50)) }
        view.navigationDelegate = nil
        view.stopLoading()
        guard let text = answer.text, text.utf8.count <= WidgetLibrary.maxConfig,
              let o = WidgetJSON.object(text), !o.isEmpty else { return nil }
        return WidgetJSON.pretty(o)
    }
}
