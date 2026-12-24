// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation

/// Port: widgets the person dragged from the second window into the panel, and where each one
/// stands there. A slot is a place between the panel's blocks: "top" (under the header),
/// "after:<block>" (after "cast" or one of the remote's blocks: tv, apps, modes, volume, keyboard)
/// or "bottom" (above the TV's status line). In a slot, widgets keep the order they were put in.
/// A widget not listed here stays in the second window. Kept in UserDefaults ("panelWidgetPlaces").
public struct PanelWidgetPlaces: Codable, Equatable, Sendable {
    public struct Entry: Codable, Equatable, Sendable {
        public var id: String
        public var slot: String
    }

    public private(set) var entries: [Entry] = []
    public init(entries: [Entry] = []) { self.entries = entries.filter { Self.isSlot($0.slot) } }

    /// Every place a widget can go, from the top of the panel down.
    public static let slots: [String] = ["top"]
        + PanelLayout.ids.filter { $0 != "widgets" }.map { "after:" + $0 } + ["bottom"]
    public static func isSlot(_ s: String) -> Bool { slots.contains(s) }
    /// What a drag carries: the widget's id with a prefix no text dropped by chance has.
    public static let dragPrefix = "flingport-widget:"
    public static func dragged(_ text: String) -> String? {
        guard text.hasPrefix(dragPrefix) else { return nil }
        let id = String(text.dropFirst(dragPrefix.count))
        return id.isEmpty ? nil : id
    }

    public func ids(in slot: String) -> [String] { entries.filter { $0.slot == slot }.map(\.id) }
    public func slot(of id: String) -> String? { entries.first { $0.id == id }?.slot }
    public func contains(_ id: String) -> Bool { slot(of: id) != nil }

    /// Puts the widget in `slot` (taken from wherever it was), before `before` when that one is
    /// in the slot, else last in it. An unknown slot puts it at the bottom.
    public mutating func place(_ id: String, in slot: String, before: String? = nil) {
        let slot = Self.isSlot(slot) ? slot : "bottom"
        entries.removeAll { $0.id == id }
        let entry = Entry(id: id, slot: slot)
        if let before, before != id, let i = entries.firstIndex(where: { $0.id == before && $0.slot == slot }) {
            entries.insert(entry, at: i)
        } else if let last = entries.lastIndex(where: { $0.slot == slot }) {
            entries.insert(entry, at: last + 1)
        } else {
            entries.append(entry)
        }
    }

    /// Back to the second window.
    public mutating func remove(_ id: String) { entries.removeAll { $0.id == id } }

    /// The place of a card of several mini apps goes with the one the card goes by (CardGroup.cards).
    public mutating func lead(_ all: [InstalledWidget]) {
        var seen: Set<CardGroup> = []
        for w in all where w.enabled {
            guard let g = CardGroup.of(w.module), seen.insert(g).inserted else { continue }
            let others = Set(CardGroup.members(w, in: all).map(\.id)).subtracting([w.id])
            if !contains(w.id), let i = entries.firstIndex(where: { others.contains($0.id) }) { entries[i].id = w.id }
            entries.removeAll { others.contains($0.id) }
        }
    }

    /// Widgets removed or turned off leave the panel too.
    public mutating func keepOnly(_ ids: Set<String>) { entries.removeAll { !ids.contains($0.id) } }

    static let storeKey = "panelWidgetPlaces"

    public static func load(_ defaults: UserDefaults = .standard) -> PanelWidgetPlaces {
        guard let d = defaults.data(forKey: storeKey),
              let p = try? JSONDecoder().decode(PanelWidgetPlaces.self, from: d) else { return PanelWidgetPlaces() }
        return PanelWidgetPlaces(entries: p.entries)
    }

    public func save(_ defaults: UserDefaults = .standard) {
        if entries.isEmpty { defaults.removeObject(forKey: Self.storeKey); return }
        if let d = try? JSONEncoder().encode(self) { defaults.set(d, forKey: Self.storeKey) }
    }
}
