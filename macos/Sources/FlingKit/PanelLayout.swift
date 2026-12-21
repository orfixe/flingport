// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port (desktop `fling_layout.py`): the panel's layout, chosen by the person — the order of the
/// blocks, which ones show, tiles per row and the size of the keys, with three presets. Kept in
/// UserDefaults ("panelLayout"). Only these blocks move or hide: the ADB and LIVE blocks, the
/// menu rows and the TV chooser are not in the list, so no stored value can move or hide them.
/// The remote's blocks (tv … keyboard) stay together; "cast" and "widgets" go above or below them.
/// `pad`: nil shows the remote's tabs (Arrows · Touchpad · Numbers · Media); "dpad" or "media"
/// shows only that page, without the tabs (presets «Крестик» / D-pad and «Медиа» / Media).
public struct PanelLayout: Codable, Equatable, Sendable {
    public var preset: String?
    public var order: [String]
    public var hidden: [String]
    public var tiles: Int            // 0: FlingPort picks (4 per row)
    public var keys: String          // "s" | "m" | "l"
    public var pad: String?          // nil (the tabs) | "dpad" | "media"; absent in older stored layouts

    public init(preset: String?, order: [String], hidden: [String], tiles: Int, keys: String, pad: String? = nil) {
        self.preset = preset; self.order = order; self.hidden = hidden
        self.tiles = tiles; self.keys = keys; self.pad = pad
    }

    /// id → English name (the editor translates).
    public static let blocks: [(id: String, name: String)] = [
        ("cast", "Now playing and casting"), ("tv", "On the TV"), ("apps", "Apps"),
        ("modes", "Arrows and modes"), ("volume", "Volume"), ("keyboard", "Keyboard"),
        ("widgets", "Mini apps"),
    ]
    public static let ids = blocks.map(\.id)
    public static let tileChoices = [0, 2, 3, 4, 5]
    public static let keyScales: [String: Double] = ["s": 0.85, "m": 1.0, "l": 1.25]
    public static let presetIDs = ["classic", "compact", "big", "dpad", "media"]
    public static let presetNames = ["classic": "Classic", "compact": "Compact", "big": "Big keys",
                                     "dpad": "D-pad", "media": "Media"]
    /// The remote's page: nil = the tabs, else only that page.
    public static let pads: [String?] = [nil, "dpad", "media"]
    public static let padNames: [String: String] = ["": "Tabs", "dpad": "D-pad", "media": "Media"]
    /// The ring on its own ("pad": "dpad") is this much bigger.
    public static let ringBig = 1.2
    public static let defaultPreset = "classic"
    static let storeKey = "panelLayout"

    public static func preset(_ id: String) -> PanelLayout {
        switch id {
        case "compact":
            return PanelLayout(preset: "compact", order: ["cast", "tv", "modes", "volume", "apps", "keyboard", "widgets"],
                               hidden: [], tiles: 5, keys: "s")
        case "big":
            return PanelLayout(preset: "big", order: ["tv", "modes", "volume", "apps", "keyboard", "cast", "widgets"],
                               hidden: [], tiles: 3, keys: "l")
        case "dpad":     // the TV row with power, a bigger ring, Back, Home and volume
            return PanelLayout(preset: "dpad", order: ids, hidden: ["apps", "keyboard", "cast"],
                               tiles: 0, keys: "l", pad: "dpad")
        case "media":    // now playing, play / pause, previous / next, seek and volume
            return PanelLayout(preset: "media", order: ["cast", "tv", "modes", "volume", "apps", "keyboard", "widgets"],
                               hidden: ["apps", "keyboard"], tiles: 0, keys: "l", pad: "media")
        default:
            return PanelLayout(preset: "classic", order: ids, hidden: [], tiles: 0, keys: "m")
        }
    }

    public static var standard: PanelLayout { preset(defaultPreset) }

    /// Whatever was stored → a layout the panel can show: unknown ids, duplicates and wrong
    /// values dropped; blocks it doesn't mention come back after their default neighbour.
    public func normalized() -> PanelLayout {
        var order: [String] = []
        for b in self.order where Self.ids.contains(b) && !order.contains(b) { order.append(b) }
        for (i, b) in Self.ids.enumerated() where !order.contains(b) {
            let before = Self.ids[..<i].compactMap { order.firstIndex(of: $0) }
            order.insert(b, at: (before.max() ?? -1) + 1)
        }
        var hidden: [String] = []
        for h in self.hidden where Self.ids.contains(h) && !hidden.contains(h) { hidden.append(h) }
        var out = PanelLayout(preset: nil, order: order, hidden: hidden,
                              tiles: Self.tileChoices.contains(tiles) ? tiles : 0,
                              keys: Self.keyScales[keys] != nil ? keys : "m",
                              pad: Self.pads.contains(pad) ? pad : nil)
        if let p = preset, Self.presetIDs.contains(p), out.same(as: Self.preset(p)) { out.preset = p }
        return out
    }

    public func same(as b: PanelLayout) -> Bool {
        order == b.order && tiles == b.tiles && keys == b.keys && pad == b.pad && Set(hidden) == Set(b.hidden)
    }

    public func moving(_ block: String, by step: Int) -> PanelLayout {
        var l = self
        if let i = l.order.firstIndex(of: block) {
            let j = max(0, min(l.order.count - 1, i + step))
            l.order.insert(l.order.remove(at: i), at: j)
        }
        l.preset = nil
        return l.normalized()
    }

    public func toggling(_ block: String) -> PanelLayout {
        var l = self
        if let i = l.hidden.firstIndex(of: block) { l.hidden.remove(at: i) } else if Self.ids.contains(block) { l.hidden.append(block) }
        l.preset = nil
        return l.normalized()
    }

    public func shows(_ block: String) -> Bool { !hidden.contains(block) }
    public var keyScale: Double { Self.keyScales[keys] ?? 1 }
    /// The ring's size: the key size, and bigger again when the ring is the only page.
    public var ringScale: Double { keyScale * (pad == "dpad" ? Self.ringBig : 1) }
    /// The one remote page shown without tabs; nil shows the tabs.
    public var onlyMode: RemoteMode? { pad.flatMap(RemoteMode.init(rawValue:)) }

    public func withPad(_ p: String?) -> PanelLayout {
        var l = self
        l.pad = p
        l.preset = nil
        return l.normalized()
    }
    public var tilesPerRow: Int { tiles == 0 ? 4 : tiles }
    /// The casting block goes above the remote when it comes before every remote block.
    public var castFirst: Bool { order.first { $0 != "widgets" } == "cast" }
    static let outside: Set<String> = ["cast", "widgets"]
    /// The remote's blocks in order (cast and widgets left out).
    public var remoteOrder: [String] { order.filter { !Self.outside.contains($0) } }
    /// The panel from the top: "cast", "remote" and "widgets", each once.
    public var parts: [String] {
        let start = order.firstIndex { !Self.outside.contains($0) } ?? order.count
        return Array(order[..<start]) + ["remote"] + order[start...].filter(Self.outside.contains)
    }

    public static func load(_ defaults: UserDefaults = .standard) -> PanelLayout {
        guard let d = defaults.data(forKey: storeKey), let l = try? JSONDecoder().decode(PanelLayout.self, from: d) else {
            return standard
        }
        return l.normalized()
    }

    public func save(_ defaults: UserDefaults = .standard) {
        let l = normalized()
        if l.same(as: Self.standard) { defaults.removeObject(forKey: Self.storeKey); return }
        if let d = try? JSONEncoder().encode(l) { defaults.set(d, forKey: Self.storeKey) }
    }
}
