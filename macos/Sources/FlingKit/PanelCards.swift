// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation

/// Port: what the panel shows by itself, as far as a mini app could repeat it.
public struct PanelNow: Equatable, Sendable {
    public var layout: PanelLayout
    /// The remote's pages there are, whichever is in front: a card doesn't come and go with a tab.
    public var pages: Set<RemoteMode>
    /// The remote is there: a TV that is paired.
    public var paired: Bool
    /// The remote's blocks this TV has.
    public var blocks: Set<String>
    /// Something is cast: its keys and its volume are shown.
    public var casting: Bool
    /// No remote: the volume is under the casting block (PanelView.idle).
    public var castRow: Bool
    /// The panel's own "Now on TV" is there.
    public var ownNow: Bool
    /// The app tiles on the panel (packages).
    public var apps: Set<String>

    public init(layout: PanelLayout, pages: Set<RemoteMode> = Set(RemoteMode.allCases), paired: Bool = true, blocks: Set<String> = Set(PanelLayout.ids),
                casting: Bool = false, castRow: Bool = false, ownNow: Bool = false, apps: Set<String> = []) {
        self.layout = layout; self.pages = pages; self.paired = paired; self.blocks = blocks
        self.casting = casting; self.castRow = castRow; self.ownNow = ownNow; self.apps = apps
    }

    private func remote(_ block: String) -> Bool { paired && layout.shows(block) && blocks.contains(block) }
    private var cast: Bool { layout.shows("cast") }

    /// The volume can be changed on the panel.
    public var hasVolume: Bool { remote("volume") || (cast && (casting || castRow)) }

    /// This key is on one of the remote's pages, or among those of what is cast.
    public func has(key: Int32) -> Bool {
        if [ATVKeyCode.volumeUp, ATVKeyCode.volumeDown, ATVKeyCode.volumeMute].contains(key) { return hasVolume }
        if key == ATVKeyCode.mediaPlayPause, cast, casting { return true }
        if key == ATVKeyCode.power { return remote("tv") }
        guard remote("modes") else { return false }
        return (layout.onlyMode.map { [$0] } ?? pages).contains { page in
            switch page {
            case .dpad, .touch: return [ATVKeyCode.back, ATVKeyCode.home, ATVKeyCode.dpadCenter, ATVKeyCode.dpadUp, ATVKeyCode.dpadDown,
                                        ATVKeyCode.dpadLeft, ATVKeyCode.dpadRight].contains(key)
            case .num: return key == ATVKeyCode.back || page.ownKeys.contains(key)
            case .media: return page.ownKeys.contains(key)
            }
        }
    }

    /// The app this address opens has a tile here (a site's front page; a film's own page is no repeat).
    func has(link: String) -> Bool {
        guard remote("apps") else { return false }
        return Self.app(of: link).map(apps.contains) ?? false
    }

    /// The app an address opens, by its package: a site's front page only. A film's own page or another site names none.
    public static func app(of link: String) -> String? {
        guard let u = URLComponents(string: link), ["", "/"].contains(u.path), u.query == nil, let host = u.host?.lowercased() else { return nil }
        return ["youtube.com": "com.google.android.youtube.tv", "netflix.com": "com.netflix.ninja"].first { host == $0.key || host.hasSuffix("." + $0.key) }?.value
    }

    /// All that these steps of a quick key do is on the panel already. Several steps in one press are no repeat.
    func has(steps: Any?) -> Bool {
        guard let steps = steps as? [[String: Any]], steps.count == 1, let s = steps.first else { return false }
        if let k = s["key"] as? String { return WidgetKeys.code(k).map(has(key:)) ?? false }
        if let l = s["launch"] as? String { return has(link: l) }
        return hasVolume && (s["volume"] != nil || s["quiet"] != nil)
    }
}

public enum PanelCards {
    /// Cards that are nothing but one or two of the remote's keys, a whole card high each. On the Mac they are gone: not
    /// shown, listed or offered. A card saved before stays in its file, and "Quick keys" takes any of these keys.
    public static let oneKey: Set<String> = Set(["Back", "Home", "Play", "Mute", "VolStep", "Source", "Info", "Channels"].map { "MMM-FlingPort" + $0 })

    public static func isOneKey(_ module: String) -> Bool { oneKey.contains(BundledWidget.catalogName(module)) }

    /// FlingPort's own mini apps that are not to be seen now (the PC's fling_deck.covered): the one-key cards, and those
    /// that would only repeat the panel; the latter are back when the panel no longer has it. One answer for the panel and for "Add".
    public static func covered(_ p: PanelNow) -> Set<String> {
        var out = oneKey
        if p.hasVolume { out.insert("MMM-FlingPortVolume") }
        if p.ownNow { out.insert(BundledWidget.nowModule) }
        return out
    }

    /// The keys "Quick keys" comes with, now or in an earlier version, by name and by what they do: another name, or another
    /// step, and the key is the person's own.
    static func isStock(_ key: [String: Any]) -> Bool {
        let steps = (key["steps"] as? [[String: Any]] ?? []) as NSArray
        return stock[key["name"] as? String ?? ""]?.contains { steps.isEqual(to: $0) } ?? false
    }
    private static let youtube: [String: Any] = ["launch": "https://www.youtube.com/"]
    private static let stock: [String: [[[String: Any]]]] = [
        "YouTube": [[youtube]], "MOVIE": [[youtube], [youtube, ["volume": 25]]],
        "PAUSE": [[["key": "PLAY_PAUSE"]]], "HOME": [[["key": "HOME"]]], "QUIET": [[["quiet": 10]]],
    ]

    /// "Quick keys" as it came, with fewer than two keys that do something here and aren't on the panel: a card for one key is
    /// no use. A key of the person's own, and the card stays. "Favourites" with nothing in it that the panel doesn't have.
    /// Still offered: it may be set up otherwise. An empty config: the card's own first set decides, nothing is known.
    public static func repeats(_ w: InstalledWidget, _ p: PanelNow, can: WidgetCan? = nil) -> Bool {
        let config = WidgetJSON.object(w.config)
        switch BundledWidget.catalogName(w.module) {
        case BundledWidget.keysModule:
            guard let keys = config?["keys"] as? [[String: Any]], !keys.isEmpty else { return false }
            guard keys.allSatisfy(isStock) else { return false }
            return keys.filter { !p.has(steps: $0["steps"]) && can?.works($0["steps"]) != false }.count < 2
        case "MMM-FlingPortFavorites":
            guard let items = config?["items"] as? [[String: Any]], !items.isEmpty else { return false }
            return items.allSatisfy { ($0["url"] as? String).map(p.has(link:)) ?? false }
        default: return false
        }
    }

    /// "Quick keys" shows no key that can do nothing (its own rule), so what the panel has is taken out of what it can. Only
    /// what no key of several steps, and none of the person's own, needs: such a key keeps every step.
    static func trimmed(_ can: WidgetCan, for w: InstalledWidget, _ p: PanelNow) -> WidgetCan {
        guard BundledWidget.catalogName(w.module) == BundledWidget.keysModule,
              let keys = WidgetJSON.object(w.config)?["keys"] as? [[String: Any]] else { return can }
        let inSeveral = keys.filter { !isStock($0) || ($0["steps"] as? [Any] ?? []).count > 1 }.compactMap { $0["steps"] as? [[String: Any]] }.joined()
        let needed = Set(inSeveral.compactMap { ($0["key"] as? String).flatMap(WidgetKeys.code) })
        var out = can
        if p.hasVolume, !inSeveral.contains(where: { $0["volume"] != nil || $0["quiet"] != nil }) { out.volume = false }
        out.keys = can.keys.filter { name in WidgetKeys.codes[name].map { !p.has(key: $0) || needed.contains($0) } ?? true }
        return out
    }
}

public extension AppState {
    func panelNow(layout: PanelLayout, ownNow: Bool, apps: Set<String> = []) -> PanelNow {
        PanelNow(layout: layout, pages: Set(remotePages), paired: tvPaired, blocks: Set(layout.remoteOrder.filter(remoteShows)),
                 casting: panel == .casting, castRow: !tvPaired && !isSamsungSelected && selectedDevice != nil, ownNow: ownNow, apps: apps)
    }
}
