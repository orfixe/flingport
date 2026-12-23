// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Network
import Testing
import WebKit
@testable import FlingKit

/// Counts who connects to a port of this Mac; stands for a device at home.
private final class HomeDevice: @unchecked Sendable {
    private let lock = NSLock()
    private var seen = 0
    private let listener: NWListener
    var count: Int { lock.withLock { seen } }
    var port: UInt16 { listener.port?.rawValue ?? 0 }

    init() throws {
        let params = NWParameters.tcp
        params.requiredLocalEndpoint = .hostPort(host: "127.0.0.1", port: TestPort.next())
        listener = try NWListener(using: params)
        listener.newConnectionHandler = { [weak self] c in
            guard let self else { return }
            self.lock.withLock { self.seen += 1 }
            c.cancel()
        }
        listener.start(queue: DispatchQueue(label: "home-device"))
    }

    func stop() { listener.cancel() }
}

private final class HostLog: @unchecked Sendable {
    private let lock = NSLock()
    private var list: [String] = []
    func add(_ h: String) { lock.withLock { list.append(h) } }
    var hosts: [String] { lock.withLock { list } }
}

/// The closed-in web view itself, with a page that tries to get out. No address outside this Mac is contacted.
@MainActor
@Suite(.serialized)
struct WidgetLiveTests {
    let key = WidgetModule.key("MMM-Live")

    private func until(_ seconds: Double = 30, _ done: () async -> Bool) async -> Bool {
        let end = ContinuousClock.now + .seconds(seconds)
        while ContinuousClock.now < end {
            if await done() { return true }
            try? await Task.sleep(for: .milliseconds(100))
        }
        return false
    }

    /// Loads the script as a page and returns its `window.result` (a string).
    private func run(_ script: String, rules: WKContentRuleList, hosts: [String] = [], proxy: WidgetProxy) async throws -> String {
        let html = "<!DOCTYPE html><meta charset=utf-8><body><script>\(script)</script>"
        let files = WidgetFiles(map: ["index.html": .memory(Data(html.utf8))])
        let port = try await proxy.start()
        let c = try WidgetWeb.configuration(key: key, hosts: hosts, files: files, rules: rules, proxyPort: port, messages: nil)
        c.preferences.inactiveSchedulingPolicy = .none
        let view = WidgetWeb.view(c)
        let page = WidgetPageGuard(key: key)
        view.navigationDelegate = page
        view.uiDelegate = page
        view.load(URLRequest(url: try #require(WidgetNetwork.url(key, path: "index.html"))))
        var out = ""
        _ = await until {
            let v = try? await view.evaluateJavaScript("String(window.result || '')")
            out = v as? String ?? ""
            return !out.isEmpty
        }
        withExtendedLifetime(page) { view.stopLoading() }
        proxy.stop()
        return out
    }

    @Test func pageCantReachHome() async throws {
        let home = try HomeDevice()
        defer { home.stop() }
        let up = await until(10) { home.port != 0 }
        #expect(up)
        // the counter works
        let control = try #require(URL(string: "http://127.0.0.1:\(home.port)/"))
        _ = try? await URLSession(configuration: .ephemeral).data(from: control)
        let counted = await until(10) { home.count > 0 }
        #expect(counted)
        let before = home.count

        let script = """
        const at = "127.0.0.1:\(home.port)", out = {};
        const add = (tag, set) => { const e = Object.assign(document.createElement(tag), set); document.body.append(e); };
        add("link", { rel: "preconnect", href: "https://" + at });
        add("link", { rel: "stylesheet", href: "https://" + at + "/a.css" });
        add("img", { src: "http://" + at + "/a.png" });
        add("script", { src: "https://" + at + "/a.js" });
        add("iframe", { src: "http://" + at + "/" });
        try { navigator.sendBeacon("http://" + at + "/b"); } catch { }
        try { new WebSocket("ws://" + at + "/"); } catch { }
        try { window.open("http://" + at + "/"); } catch { }
        out.rtc = typeof RTCPeerConnection;
        const get = u => fetch(u).then(r => r.ok ? "open" : "closed", () => "closed");
        (async () => {
          out.http = await get("http://" + at + "/");
          out.https = await get("https://" + at + "/");
          out.other = await get("flingwidget://\(WidgetModule.key("MMM-Other"))/index.html");
          out.file = await get("file:///etc/hosts");
          out.own = await get("index.html");
          location.href = "http://" + at + "/";
          setTimeout(() => { window.result = JSON.stringify(out); }, 1500);
        })();
        """
        let rules = try await WidgetWeb.rules(key: key, hosts: [], name: "test-")
        let text = try await run(script, rules: rules, proxy: WidgetProxy(hosts: []))
        let out = try #require(WidgetJSON.object(text) as? [String: String])
        #expect(out == ["rtc": "undefined", "http": "closed", "https": "closed", "other": "closed", "file": "closed", "own": "open"])
        #expect(home.count == before)
    }

    /// With the CSP and the rule list out of the way, the request still ends at the proxy.
    @Test func theProxyIsTheOnlyWayOut() async throws {
        let store = try #require(WKContentRuleListStore.default() as WKContentRuleListStore?)
        let open = #"[{"trigger":{"url-filter":"^nothing:"},"action":{"type":"block"}}]"#
        let list: WKContentRuleList? = try await store.compileContentRuleList(forIdentifier: "test-open", encodedContentRuleList: open)
        let rules = try #require(list)
        let log = HostLog()
        let proxy = WidgetProxy(hosts: [])
        proxy.onRefused = { log.add($0) }
        let script = "fetch('https://probe.example.com/').then(() => { window.result = 'open'; }, () => { window.result = 'closed'; });"
        let out = try await run(script, rules: rules, hosts: ["probe.example.com"], proxy: proxy)
        #expect(out == "closed")
        #expect(log.hosts.contains("probe.example.com"))
    }

    /// The whole way: page → message → bridge → store, and a call without permission.
    @Test func bridgeAnswersThePage() async throws {
        let root = FakeModule.tempFolder()
        defer { try? FileManager.default.removeItem(at: root) }
        let w = InstalledWidget(module: "MMM-Live", version: "", permissions: [], needsServer: false, hosts: [],
                                config: #"{"a":7}"#, height: 0, enabled: true)
        let kv = WidgetKV(file: root.appendingPathComponent("store.json"))
        let html = """
        <!DOCTYPE html><body><script>(async () => {
          const call = (m, a) => window.__flingportCall(m, JSON.stringify(a));
          const boot = JSON.parse(await call("boot", {}));
          const state = await call("state", {}).then(() => "open", () => "refused");
          await call("store.set", { key: "seen", value: [boot.module, boot.config.a, state] });
        })();</script>
        """
        let bridge = WidgetBridge(widget: w, store: kv, tv: nil)
        let runner = WidgetRunner(bridge: bridge) { WidgetFiles(map: ["index.html": .memory(Data(html.utf8))]) }
        runner.setVisible(true)
        let answered = await until { kv.get("seen") != nil }
        #expect(answered)
        #expect(kv.get("seen") == #"["MMM-Live",7,"refused"]"#)
        runner.shutDown()
        #expect(runner.webView == nil)
    }
}
