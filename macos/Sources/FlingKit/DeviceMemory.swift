// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: the chosen TV and the known TVs survive a restart (an update), and a
/// TV search that fails or misses the chosen TV doesn't swap it for another
/// one — the same rules as the Windows / Linux build (0.5.6).
public struct DeviceMemory {
    private let defaults: UserDefaults
    private static let selectedKey = "port.selectedDevice"
    private static let knownKey = "port.knownDevices"

    public init(defaults: UserDefaults) { self.defaults = defaults }

    /// Only inside the real app: test runs must not read or write the user's choice.
    public static var standard: DeviceMemory? {
        Bundle.main.bundleURL.pathExtension == "app" ? DeviceMemory(defaults: .standard) : nil
    }

    private struct Stored: Codable { let ip, name, model: String }

    public func load() -> (selected: DeviceInfo?, known: [DeviceInfo]) {
        let dec = JSONDecoder()
        let sel = defaults.data(forKey: Self.selectedKey).flatMap { try? dec.decode(Stored.self, from: $0) }
        let known = defaults.data(forKey: Self.knownKey).flatMap { try? dec.decode([Stored].self, from: $0) } ?? []
        func dev(_ s: Stored) -> DeviceInfo { DeviceInfo(ip: s.ip, name: s.name, model: s.model) }
        return (sel.map(dev), known.map(dev))
    }

    public func save(selected: DeviceInfo?, known: [DeviceInfo]) {
        let enc = JSONEncoder()
        func st(_ d: DeviceInfo) -> Stored { Stored(ip: d.ip, name: d.name, model: d.model) }
        if let selected, let data = try? enc.encode(st(selected)) {
            defaults.set(data, forKey: Self.selectedKey)
        }
        if let data = try? enc.encode(known.map(st)) { defaults.set(data, forKey: Self.knownKey) }
    }

    /// A TV removed by hand, also when it was the chosen one and none is chosen after it
    /// (`save` keeps the last choice then).
    public func forget(ip: String) {
        let now = load()
        if now.selected?.ip == ip { defaults.removeObject(forKey: Self.selectedKey) }
        if now.known.contains(where: { $0.ip == ip }) { save(selected: nil, known: now.known.filter { $0.ip != ip }) }
    }

    /// What a finished TV search means for the list and the chosen TV.
    /// - `found` nil or empty: the search failed (cut off, crashed, timed out)
    ///   or saw nothing — that says nothing about which TVs are there, so the
    ///   known list and the chosen TV stay.
    /// - The chosen TV seen under a new address (DHCP) is followed only when
    ///   that is unambiguous: exactly one TV with its name (and model, if known).
    /// - The chosen TV not seen this time (asleep, off, a slow mDNS reply) stays
    ///   chosen and stays in the list, shown offline.
    /// - Another TV answering on the chosen TV's old address doesn't silently become the
    ///   chosen one (it would inherit its pairing): nothing is chosen until the user picks
    ///   (upstream PR #16). `alsoSeen`: the same search before its duplicates were dropped —
    ///   a Samsung goes by another name over Cast.
    /// - `mac`: the network card a TV at an address has (TVMACBook), when known. The chosen TV
    ///   under a new address is found by it first, and a TV of the same name whose card is
    ///   another one is not taken for it: two "Samsung TV"s are not told apart by name (PC 4e95b4d).
    /// - `castID`: the Cast id at an address (its mDNS record), the same way after the card: the
    ///   first of the two both addresses have decides (PC same_device).
    public static func merge(found: [DeviceInfo]?, known: [DeviceInfo], selected: DeviceInfo?,
                             alsoSeen: [DeviceInfo] = [], mac: (String) -> String? = { _ in nil },
                             castID: (String) -> String? = { _ in nil })
        -> (devices: [DeviceInfo], selected: DeviceInfo?) {
        guard let found, !found.isEmpty else {
            var devices = known
            if let selected, !devices.contains(where: { $0.ip == selected.ip }) { devices.append(selected) }
            return (devices, selected ?? devices.first)
        }
        var devices = found
        guard let sel = selected else { return (devices, devices.first) }
        let there = found.first { $0.ip == sel.ip }
        let sameName = (found + alsoSeen).contains { $0.ip == sel.ip && $0.name == sel.name }
        if let there, sameName { return (devices, there) }
        func card(_ ip: String) -> String? {
            mac(ip).map { $0.lowercased().replacingOccurrences(of: "-", with: ":") }.flatMap { $0.isEmpty ? nil : $0 }
        }
        func cast(_ ip: String) -> String? { CastIDBrowse.normalized(castID(ip)) }
        /// One TV? By what the TVs themselves say; nil when no id is known at both addresses.
        func same(_ a: String, _ b: String) -> Bool? {
            if let x = card(a), let y = card(b) { return x == y }
            if let x = cast(a), let y = cast(b) { return x == y }
            return nil
        }
        let byID = found.filter { $0.ip != sel.ip && same(sel.ip, $0.ip) == true }
        if byID.count == 1 { return (devices, byID[0]) }
        let moved = found.filter {
            $0.name == sel.name && ($0.model.isEmpty || sel.model.isEmpty || $0.model == sel.model)
                && same(sel.ip, $0.ip) == nil                       // known to be another TV: not it
        }
        if moved.count == 1 { return (devices, moved[0]) }
        if there != nil { return (devices, nil) }
        devices.append(sel)
        return (devices, sel)
    }
}
