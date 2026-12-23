// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import AppKit
import SwiftUI
import FlingKit
import WebKit

#if DEBUG

/// Port, development only, not in a release build: `FLING_SHOT_LIVE=cards` draws every mini app FlingPort comes with in the
/// app's own web view (WidgetRunner), on a made-up TV and thermostat, and prints which of their texts don't fit.
/// Nothing is asked of any site: no host is approved. FLING_SHOT_WIDTH: the cards' width, 312 without it.
@MainActor
enum ShotCards {
    private final class TV: WidgetTV {
        var state = WidgetState()
        func widgetState() -> WidgetState { state }
        func widgetKey(_ code: Int32) async throws {}
        func widgetVolume(_ percent: Int) async throws {}
        func widgetLaunch(_ url: URL) async throws {}
    }

    private final class Says: WidgetProvider {
        let answer: (String) -> Any
        var widgetEvent: ((Any) -> Void)?
        init(_ answer: @escaping (String) -> Any) { self.answer = answer }
        func widgetCall(_ method: String, _ args: [String: Any]) async throws -> Any { answer(method) }
        func widgetsActive(_ active: Bool) {}
    }

    /// Texts cut or pushed out of their card, a word broken in two, and the page's language and direction.
    private static let look = """
    (() => {
      const out = [], w = document.documentElement.clientWidth;
      const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      while (walk.nextNode()) {
        const t = walk.currentNode, s = t.data.trim(), e = t.parentElement;
        if (!s || !e || e.closest("script,style") || !e.getClientRects().length || getComputedStyle(e).visibility === "hidden") continue;
        const r = document.createRange(); r.selectNodeContents(t);
        const b = r.getBoundingClientRect();
        if (b.width < 1) continue;
        if (b.left < -1 || b.right > w + 1) out.push("OUTSIDE " + s);
        for (let p = e; p && p !== document.body; p = p.parentElement) {
          const c = getComputedStyle(p), q = p.getBoundingClientRect();
          if (c.overflowX !== "visible" && (b.left < q.left - 1.5 || b.right > q.right + 1.5)) { out.push((c.textOverflow === "ellipsis" ? "DOTS " : "CUT ") + s); break; }
          if (c.overflowY === "hidden" && b.bottom > q.bottom + 3) { out.push("CUT BELOW " + s); break; }
        }
        for (const m of t.data.matchAll(/[\\p{L}\\p{M}]{3,}/gu)) {
          if (/[\\u0E00-\\u0E7F\\u3040-\\u30FF\\u4E00-\\u9FFF]/.test(m[0])) continue;
          r.setStart(t, m.index); r.setEnd(t, m.index + m[0].length);
          const rows = new Set([...r.getClientRects()].filter(x => x.width > 1).map(x => Math.round(x.top)));
          if (rows.size > 1) out.push("BROKEN " + m[0]);
        }
      }
      return JSON.stringify({ lang: document.documentElement.lang, dir: getComputedStyle(document.documentElement).direction, out, text: document.body.innerText.length });
    })()
    """

    static func run(into folder: String, suffix: String) {
        let width = Double(ProcessInfo.processInfo.environment["FLING_SHOT_WIDTH"] ?? "") ?? 312
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("cards-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: root) }
        let center = WidgetCenter(library: WidgetLibrary(root: root)), tv = TV()
        guard let resources = WidgetGlue.resources else { print("cards: no widget files in this app"); return }
        center.runtime = resources
        center.tv = tv
        let now = Date().timeIntervalSince1970 * 1000
        let climate = Says { _ in
            ["configured": true, "sources": [["id": "demo", "name": "Hall", "current": 21.5, "target": 22, "low": NSNull(), "high": NSNull(), "min": 7, "max": 30,
             "step": 0.5, "unit": "C", "humidity": 40, "mode": "heat", "modes": ["off", "heat", "cool", "auto"], "canSet": true, "readAt": now, "error": NSNull(), "kind": "thermostat"] as [String: Any]]] as [String: Any]
        }
        let sleep = Says { _ in ["until": NSNull(), "fired": false] as [String: Any] }
        // FLING_SHOT_WIFI=1: with the code on the card, else the list to choose from; the network is made up
        let code = ProcessInfo.processInfo.environment["FLING_SHOT_WIFI"] != nil
        let wifi = Says { m in
            m == "networks" ? ["networks": ["Demo-WiFi", "Demo-Guest"], "kept": ["Demo-WiFi"]] as [String: Any]
                : ["ssid": "Demo-WiFi", "password": "demo-password", "security": "WPA", "hidden": false, "kept": true, "qr": "data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg'/>"] as [String: Any]
        }
        WidgetBridge.ownWiFiModule = { $0.module == WidgetGlue.wifiModule }
        // the agent's states, one a picture: well, with problems, not installed, no ADB
        var agent: [String: Any] = [:]
        func agentIs(_ name: String) {
            agent = ["state": ["on": "ok", "long": "ok", "clean": "ok", "away": "missing"][name] ?? "noadb", "code": 9, "busy": name == "clean" ? "clean" : "", "online": name != "none",
                     "problems": name == "long" ? [["code": "disk_low", "detail": "348 MB"], ["code": "hot", "detail": "91 °C"]] : [],
                     "dim": (name == "on" || name == "clean" ? 0 : name == "long" ? 40 : nil as Int?).map { $0 as Any } ?? NSNull()] as [String: Any]
            if on.contains(name) {
                agent["facts"] = ["ramFree": 734_003_200, "ramTotal": 2_147_483_648, "diskFree": name == "long" ? 364_904_448 : 3_435_973_836,
                                  "diskTotal": 8_589_934_592, "temp": name == "long" ? 91 : 47, "rssi": -58] as [String: Any]
            }
        }
        let on = ["on", "long", "clean"]
        agentIs("on")
        let agents = Says { _ in agent }, tools = Says { _ in ["actions": TVTool.allCases.dropLast().map(\.rawValue), "online": true] as [String: Any] }
        WidgetBridge.ownToolsModule = { $0.module == ToolsWidgetProvider.module }
        WidgetBridge.ownAgentModule = { $0.module == AgentWidgetProvider.module }
        center.register(agents, for: "agent"); center.register(tools, for: "tools")
        center.register(climate, for: "climate"); center.register(sleep, for: "sleep"); center.register(wifi, for: "wifi")

        let bundled = WidgetGlue.bundled
        // FLING_SHOT_ONLY=<module>: that card alone
        let only = ProcessInfo.processInfo.environment["FLING_SHOT_ONLY"]
        for dir in WidgetGlue.samples where only == nil || dir.lastPathComponent == only {
            guard let p = try? WidgetPackage.read(folder: dir) else { print("cards: \(dir.lastPathComponent) can't be read"); continue }
            if !center.install(p, hosts: [], start: bundled[p.module.name]) { print("cards: \(p.module.name) isn't installed: \(String(describing: center.error))") }
        }
        let cards = center.widgets
        print("cards: \(cards.map { bundled[$0.module]?.title ?? "?" + $0.module }.joined(separator: " | "))")

        // three columns; behind the other windows, taking nothing from the person at the Mac
        let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: width * 3 + 40, height: 1700), styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSApp.appearance
        window.orderBack(nil)
        for (name, on, long) in [("on", true, false), ("long", true, true), ("clean", true, false), ("away", false, false), ("none", false, false)] {
            var s = WidgetState()
            s.look = WidgetGlue.look()
            if name != "none" { s.tvName = long ? ShotFit.names[0] : "Demo TV"; s.online = on }
            if on {
                s.app = long ? "A very long name of an application on this TV" : "Demo Video"
                s.title = long ? "Donaudampfschifffahrtselektrizitätenhauptbetriebswerk: the whole story, part two" : "Big Buck Bunny"
                s.playing = true
                s.volume = 25
            }
            tv.state = s
            if name == "on" {
                center.setVisible(true)
                let end = Date(timeIntervalSinceNow: 20)
                while Date() < end, cards.contains(where: { center.runner($0).phase != .running }) { ShotLive.settle(0.1) }
                for c in cards {
                    if let v = center.runner(c).webView { window.contentView?.addSubview(v); v.frame = NSRect(x: 0, y: 0, width: width, height: 100) }
                }
            }
            agentIs(name)
            agents.widgetEvent?(agent)
            center.stateChanged()
            ShotLive.settle(1.2)
            if code, name == "on", let v = center.runner(cards.first { $0.module == WidgetGlue.wifiModule }!).webView {
                v.evaluateJavaScript("document.querySelector('.fw-main')?.click(); null", completionHandler: nil)
                ShotLive.settle(0.8)
            }
            var x = 10.0, y = 10.0, tallest = 0.0, places: [(WidgetWebView, NSRect)] = []
            for (i, c) in cards.enumerated() {
                let r = center.runner(c)
                guard r.phase == .running, let v = r.webView else { print("cards: \(c.module) \(r.phase)"); continue }
                let h = Double(r.height)
                if i % 3 == 0 { x = 10; y += tallest + 10; tallest = 0 }
                v.frame = NSRect(x: x, y: 0, width: width, height: h)
                places.append((v, NSRect(x: x, y: y, width: width, height: h)))
                x += width + 10; tallest = max(tallest, h)
            }
            ShotLive.settle(0.3)
            for (c, p) in zip(cards, places) {
                if let o = wait({ done in p.0.evaluateJavaScript(look) { r, e in done(r as? String ?? "\(String(describing: e))") } }) { print("cards-\(name) \(c.module) h=\(Int(p.1.height)) \(o)") }
            }
            let size = NSSize(width: width * 3 + 40, height: y + tallest + 10)
            let sheet = NSImage(size: size, flipped: true) { all in
                (NSApp.effectiveAppearance.bestMatch(from: [.aqua, .darkAqua]) == .darkAqua ? NSColor(white: 0.17, alpha: 1) : NSColor(white: 0.93, alpha: 1)).setFill()
                all.fill()
                return true
            }
            sheet.lockFocusFlipped(true)
            for (v, at) in places {
                let shot: NSImage? = wait { done in v.takeSnapshot(with: nil) { i, _ in done(i) } } ?? nil
                shot?.draw(in: at, from: .zero, operation: .sourceOver, fraction: 1, respectFlipped: true, hints: nil)
            }
            sheet.unlockFocus()
            if let t = sheet.tiffRepresentation, let png = NSBitmapImageRep(data: t)?.representation(using: .png, properties: [:]) {
                try? png.write(to: URL(fileURLWithPath: "\(folder)/cards-\(name)-\(suffix).png"))
            }
        }
        center.setVisible(false)
        window.orderOut(nil)
    }

    private static func wait<T>(_ ask: (@escaping (T) -> Void) -> Void) -> T? {
        var got: T?
        ask { got = $0 }
        let end = Date(timeIntervalSinceNow: 5)
        while got == nil, Date() < end { ShotLive.settle(0.02) }
        return got
    }
}
#endif
