// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Combine
import Foundation

/// "Quick keys" and "Favourites" as the app draws them: the settings, rules and words of the mini apps
/// (MMM-FlingPortKeys.js, MMM-FlingPortFavorites.js), over the same bridge a page has, with its permissions and limits.
@MainActor
public final class QuickCard: ObservableObject {
    public struct Key: Identifiable {
        public let id: Int, name: String, icon: String
        let steps: [[String: Any]]
        /// "quiet": the next press brings the old volume back.
        public var quiet: Bool { steps.contains { $0["quiet"] is NSNumber } }
    }
    public struct Link: Identifiable, Equatable {
        public let id: Int, name: String, url: String
        /// "#rrggbb"
        public let color: String?
        /// A YouTube video, for its picture.
        public let video: String?
    }
    /// The line under the keys or tiles: a phrase of the mini app, and the name it speaks of.
    public struct Said: Equatable { public var key: String, name = "" }

    public static let pictures = "i.ytimg.com"

    public private(set) var widget: InstalledWidget
    @Published public private(set) var keys: [Key] = []
    @Published public private(set) var links: [Link] = []
    @Published public private(set) var busy = false
    @Published public private(set) var note: Said?
    /// The volume to come back to after "quiet".
    @Published public private(set) var before: Double?
    /// Only to redraw: what the card shows of the TV changed.
    @Published private(set) var tv = WidgetState()
    private var heard = false
    /// The key that failed: the line under the keys runs it once more.
    private var again: Key?
    let bridge: WidgetBridge

    init(bridge: WidgetBridge) {
        self.bridge = bridge
        widget = bridge.widget
        read()
        if !keys.isEmpty { Task { await remembered() } }
    }

    // MARK: - the settings

    func update(_ w: InstalledWidget) {
        guard w != widget else { return }
        widget = w
        bridge.update(w)
        (again, note) = (nil, nil)
        read()
    }

    private func read() {
        let config = WidgetJSON.object(widget.config) ?? [:]
        if BundledWidget.catalogName(widget.module) == BundledWidget.keysModule {
            let all = config["keys"].map { $0 as? [Any] ?? [] } ?? Self.unset
            keys = all.prefix(8).enumerated().compactMap { i, k in
                guard let k = k as? [String: Any] else { return nil }
                return Key(id: i, name: k["name"] as? String ?? "", icon: k["icon"] as? String ?? "",
                           steps: ((k["steps"] as? [Any])?.prefix(20) ?? []).compactMap { $0 as? [String: Any] })
            }
        } else {
            links = Self.links(config["items"] as? [Any] ?? [])
        }
    }

    /// What the module has with no keys set up.
    private static let unset: [Any] = [
        ["name": "MOVIE", "icon": "film", "steps": [["launch": "https://www.youtube.com/"]]],
        ["name": "PAUSE", "icon": "play", "steps": [["key": "PLAY_PAUSE"]]],
        ["name": "HOME", "icon": "home", "steps": [["key": "HOME"]]],
    ] as [[String: Any]]

    static func links(_ items: [Any]) -> [Link] {
        var seen: Set<String> = [], out: [Link] = []
        for case let i as [String: Any] in items {
            guard out.count < 12, let url = i["url"] as? String, let u = URLComponents(string: url), u.scheme?.lowercased() == "https", let host = u.host else { continue }
            func bare(_ h: String) -> String { h.hasPrefix("www.") ? String(h.dropFirst(4)) : h }
            // one place on the web is one tile: "www." and the last "/" make no other
            let path = u.percentEncodedPath.hasSuffix("/") ? String(u.percentEncodedPath.dropLast()) : u.percentEncodedPath
            guard seen.insert("\(bare(host.lowercased())):\(u.port ?? 443)\(path)?\(u.percentEncodedQuery ?? "")#\(u.percentEncodedFragment ?? "")").inserted else { continue }
            let color = (i["color"] as? String).flatMap { $0.range(of: "^#[0-9a-fA-F]{6}$", options: .regularExpression) == nil ? nil : $0 }
            let name = i["name"] as? String ?? ""
            out.append(Link(id: out.count, name: name.isEmpty ? bare(host) : name, url: url, color: color, video: video(url)))
        }
        return out
    }

    static func video(_ url: String) -> String? {
        let form = #"^https://(?:(?:www\.|m\.)?youtube\.com/(?:watch\?(?:[^#]*&)?v=|live/|shorts/)|youtu\.be/)([\w-]{11})(?![\w-])"#
        guard let m = try? NSRegularExpression(pattern: form).firstMatch(in: url, range: NSRange(url.startIndex..., in: url)),
              let r = Range(m.range(at: 1), in: url) else { return nil }
        return String(url[r])
    }

    /// The host of the videos' pictures while the person hasn't approved it.
    var blocked: [String] { links.contains { $0.video != nil } && !showsPictures ? [Self.pictures] : [] }
    public var showsPictures: Bool { widget.hosts.contains(Self.pictures) }

    // MARK: - the TV

    func take(_ s: WidgetState) {
        guard bridge.has(.state) else { return }
        let was = id, now = bridge.seen(s), first = !heard
        heard = true
        if now != tv { tv = now }
        if first, before == nil, !keys.isEmpty { Task { await remembered() } }        // before this it wasn't known which TV it is
        if id != was, !was.isEmpty, now.tvName != nil {        // the old TV's volume and its unfinished key are no use here
            (again, note) = (nil, nil)
            if before != nil { Task { await keep(nil) } }
        }
    }

    private var id: String { tv.tvID ?? tv.tvName ?? "" }
    public var away: Bool { heard && !tv.online }
    public var playing: Bool { tv.playing }

    /// What stands under the keys or tiles.
    public var line: Said? {
        if let note { return note }
        if widget.module != "", keys.isEmpty, links.isEmpty { return BundledWidget.catalogName(widget.module) == BundledWidget.keysModule ? nil : Said(key: "EMPTY") }
        guard away, !tv.told else { return nil }
        return Said(key: (tv.tvName ?? "").trimmingCharacters(in: .whitespaces).isEmpty ? "NO_TV" : "AWAY")
    }
    public var canRepeat: Bool { again != nil && !busy }

    /// Without the keys that can do nothing on this TV, or only repeat the panel.
    public var shown: [Key] { keys.filter { k in k.steps.isEmpty || k.steps.contains(where: works) } }

    /// 1.1.1, as on the PC: "Favourites" stands in the same card, and a tile of it that opens an app makes the key that only
    /// opens the same app a double ("YouTube" twice). The key steps aside, the tile stays. A tile for a film or a site names
    /// no app: its key stays. A key of several steps stays too.
    public func shown(beside tiles: [Link]) -> [Key] {
        let apps = Set(tiles.prefix(12).compactMap { PanelNow.app(of: $0.url) })
        guard !apps.isEmpty else { return shown }
        return shown.filter { k in
            guard k.steps.count == 1, let link = k.steps[0]["launch"] as? String, let app = PanelNow.app(of: link) else { return true }
            return !apps.contains(app)
        }
    }
    private func works(_ step: [String: Any]) -> Bool { tv.can.map { $0.works([step]) } ?? true }

    // MARK: - presses

    public func repeatLast() async { if let again { await press(again) } }

    public func press(_ k: Key) async {
        guard !busy else { return }
        busy = true
        (again, note) = (nil, nil)
        defer { busy = false }
        let tv = id
        for step in k.steps {
            guard id == tv else { note = Said(key: "SWITCHED"); return }
            if step["wait"] is NSNumber || works(step), let why = await run(step) {
                if why == WidgetBridge.Refusal.switched { note = Said(key: "SWITCHED") } else { (again, note) = (k, Said(key: "AGAIN")) }
                return
            }
        }
    }

    /// nil: done.
    private func run(_ s: [String: Any]) async -> String? {
        if let key = s["key"] as? String { return await call("key", ["key": key]) }
        if let link = s["launch"] as? String { return await call("launch", ["url": link]) }
        if let v = s["volume"] as? NSNumber { return await call("volume", ["level": v]) }
        if let ms = s["wait"] as? NSNumber {
            try? await Task.sleep(for: .milliseconds(Int(min(10_000, max(0, ms.doubleValue)))))
            return nil
        }
        guard let quiet = s["quiet"] as? NSNumber else { return nil }
        if let old = before {
            if let why = await call("volume", ["level": old]) { return why }
            await keep(nil)
        } else {
            let was = tv.volume.map(Double.init)
            if let why = await call("volume", ["level": quiet]) { return why }
            await keep(was)                                  // a TV that doesn't tell its level has none to go back to
        }
        return nil
    }

    public func open(_ l: Link) async {
        guard !busy else { return }
        busy = true
        note = Said(key: "OPENING", name: l.name)
        let why = await call("launch", ["url": l.url])
        busy = false
        if why != nil { note = Said(key: "FAILED", name: l.name); return }
        let mine = note
        try? await Task.sleep(for: .seconds(4))
        if !busy, note == mine { note = nil }
    }

    private func call(_ method: String, _ args: [String: Any]) async -> String? {
        if case .error(let why) = await bridge.call(method, WidgetJSON.text(args) ?? "{}") { return why }
        return nil
    }

    // MARK: - the level to come back to, kept over a restart; it belongs to one TV

    private func keep(_ level: Double?) async {
        before = level
        _ = await call("store.set", ["key": "before", "value": level.map { ["level": $0, "tv": tv.tvMark ?? id] as [String: Any] } ?? NSNull()])
    }
    private func remembered() async {
        guard before == nil, let v = bridge.stored("before") as? [String: Any], let level = v["level"] as? NSNumber, v["tv"] as? String == tv.tvMark ?? id else { return }
        before = level.doubleValue
    }
}
