// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation

/// Port: mini apps that belong together are one card on the Mac's panel, not a card each. The list on disk stays as it
/// was, one entry a mini app, so an older FlingPort still reads it.
public enum CardGroup: String, CaseIterable, Sendable {
    /// Turning the TV off on a timer, dimming the picture, a break.
    case night
    /// Fling Agent (memory, storage, temperature, network) and the TV tools.
    case tv
    /// The person's own keys and links.
    case quick
    /// What is on, and what it is.
    case now

    /// Catalog names, in the order they stand in the card.
    public var modules: [String] {
        switch self {
        case .night: return [BundledWidget.sleepModule, AgentWidgetProvider.dimModule, "MMM-FlingPortBreak"]
        case .tv: return [AgentWidgetProvider.module, ToolsWidgetProvider.module]
        case .quick: return [BundledWidget.keysModule, "MMM-FlingPortFavorites"]
        case .now: return [BundledWidget.nowModule, "MMM-FlingPortAbout"]
        }
    }

    /// Drawn by the app itself: no web page. All of a group's come together.
    public var native: [String] {
        switch self {
        case .night, .tv: return modules
        case .quick, .now: return []
        }
    }
    public static let allNative: Set<String> = Set(allCases.flatMap(\.native))
    /// Drawn by the app, but each with settings of its own: two entries in the list, one card (QuickCard.swift).
    public static let drawn: Set<String> = allNative.union(CardGroup.quick.modules)

    /// What a card drawn by the app asks for, whichever of its mini apps was added.
    var providers: [String] {
        switch self {
        case .night: return ["sleep", "agent"]
        case .tv: return ["agent", "tools"]
        case .quick, .now: return []
        }
    }

    public static func of(_ module: String) -> CardGroup? {
        let name = BundledWidget.catalogName(module)
        return allCases.first { $0.modules.contains(name) }
    }

    /// One entry for each card: the first mini app of a group stands for all of it (its place, fold and slot are the card's),
    /// also while that one itself has nothing to do.
    public static func cards(_ all: [InstalledWidget], shown: [InstalledWidget]) -> [InstalledWidget] {
        let ids = Set(shown.map(\.id))
        var seen: Set<CardGroup> = []
        return all.filter(\.enabled).filter { w in
            guard let g = of(w.module) else { return ids.contains(w.id) }
            guard seen.insert(g).inserted else { return false }
            return shown.contains { of($0.module) == g }
        }
    }

    /// The mini apps of the card `lead` stands for, in the card's order.
    public static func members(_ lead: InstalledWidget, in list: [InstalledWidget]) -> [InstalledWidget] {
        guard let g = of(lead.module) else { return list.filter { $0.id == lead.id } }
        return g.modules.flatMap { name in list.filter { BundledWidget.catalogName($0.module) == name } }
    }

    /// The list's new order when card `id` changes places with card `other`; a card's mini apps move together.
    public static func swapped(_ all: [InstalledWidget], _ id: String, _ other: String) -> [String] {
        guard let a = all.first(where: { $0.id == id }), let b = all.first(where: { $0.id == other }), a.id != b.id else { return all.map(\.id) }
        let mine = Set(members(a, in: all).map(\.id))
        guard !mine.contains(other), let from = all.firstIndex(where: { $0.id == id }), let to = all.firstIndex(where: { $0.id == other }) else { return all.map(\.id) }
        let theirs = Set(members(b, in: all).map(\.id))
        let block = all.filter { mine.contains($0.id) }.map(\.id)
        var rest = all.map(\.id).filter { !mine.contains($0) }
        let at = from < to ? (rest.lastIndex { theirs.contains($0) } ?? rest.count - 1) + 1 : rest.firstIndex(of: other) ?? 0
        rest.insert(contentsOf: block, at: at)
        return rest
    }

    /// "Included with FlingPort" without a second entry for a card there is already; one for the card, not one a mini app.
    public static func offered(_ names: [String], installed: [String]) -> [String] {
        let have = Set(installed.map(BundledWidget.catalogName))
        var seen: Set<CardGroup> = []
        return names.filter { name in
            guard let g = of(name), g.native.contains(name) else { return true }
            return have.isDisjoint(with: g.native) && seen.insert(g).inserted
        }
    }
}

/// How the TV and Fling Agent are, for the card drawn by the app: the answer of `agent.get` (AgentWidgetProvider).
public struct HelperNow: Equatable, Sendable {
    public var state = "checking", busy = "", online = false, dims = false
    public var dim: Int?
    public var problems: Set<String> = []
    public var numbers: [String: Int] = [:]
    public var wired = false
    public init() {}

    public init(_ value: Any) {
        guard let d = value as? [String: Any] else { return }
        state = d["state"] as? String ?? state
        busy = d["busy"] as? String ?? ""
        online = d["online"] as? Bool ?? false
        dims = d["dims"] as? Bool ?? false
        dim = d["dim"] as? Int
        problems = Set((d["problems"] as? [[String: Any]] ?? []).compactMap { $0["code"] as? String })
        let facts = d["facts"] as? [String: Any] ?? [:]
        wired = facts["wired"] as? Bool ?? false
        for (k, v) in facts where k != "wired" { if let n = v as? Int { numbers[k] = n } }
    }

    public static let whyADBAgain = "WHY_ADB_AGAIN"
    /// The card's line with no ADB: for a TV that ADB worked with and may connect to again by itself, the module's own line
    /// for that (1.1.1), where this copy of the module has it; else the line about connecting first.
    public static func whyADB(again: Bool, hasWords: Bool) -> String { again && hasWords ? whyADBAgain : "WHY_ADB" }

    /// The Wi-Fi's four bars, the same steps as the mini app's (agent-model.js).
    public static func bars(_ rssi: Int) -> Int { rssi >= -55 ? 4 : rssi >= -67 ? 3 : rssi >= -75 ? 2 : 1 }

    /// How full, 0…1; nil when the TV didn't say both.
    public func used(_ free: String, of total: String) -> Double? {
        guard let f = numbers[free], let t = numbers[total], t > 0, f >= 0, f <= t else { return nil }
        return 1 - Double(f) / Double(t)
    }
}
