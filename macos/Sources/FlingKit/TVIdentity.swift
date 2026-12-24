// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation

/// Port: what a TV itself says it is: its network cards, its Cast id, its UDN or serial number. Its address and
/// its name are neither: the router gives the one anew, and two TVs of one model share the other.
public struct TVIdentity: Equatable, Sendable {
    public var macs: Set<String>
    public var cast: String?
    public var serial: String?

    public init(macs: [String?] = [], cast: String? = nil, serial: String? = nil) {
        self.macs = Set(macs.compactMap { $0 }.map { $0.lowercased().replacingOccurrences(of: "-", with: ":") }
            .filter { !$0.isEmpty && $0 != "00:00:00:00:00:00" })
        self.cast = CastIDBrowse.normalized(cast)
        self.serial = serial.flatMap { $0.isEmpty ? nil : $0.lowercased() }
    }

    public var isKnown: Bool { !macs.isEmpty || cast != nil || serial != nil }

    /// One TV? Any id they share says yes (a box on the cable and on Wi-Fi has two cards and one Cast id);
    /// ids of one kind on both sides and none shared: no; nil: nothing to compare.
    public func same(_ o: TVIdentity) -> Bool? {
        if !macs.isDisjoint(with: o.macs) || (cast != nil && cast == o.cast) || (serial != nil && serial == o.serial) { return true }
        let compared = (!macs.isEmpty && !o.macs.isEmpty) || (cast != nil && o.cast != nil) || (serial != nil && o.serial != nil)
        return compared ? false : nil
    }
}

extension AppState {
    /// What is known of the TV at `ip` now. `cast`: the Cast id this search heard there.
    /// The card book is by address: once the TV itself has told its card, or a search heard another TV there, it isn't asked.
    func identity(ip: String, cast heard: String? = nil) -> TVIdentity {
        let booked = CastIDBook.shared.id(for: ip), cast = heard ?? booked
        let net = netTV?.tv(ip: ip), sam = samsung?.tv(ip: ip)
        var macs = [net?.mac, net?.mac2, sam?.mac].compactMap { $0 }.filter { !$0.isEmpty }
        let another = heard != nil && booked != nil && CastIDBrowse.normalized(heard) != CastIDBrowse.normalized(booked)
        if macs.isEmpty, !another, let m = TVMACBook.shared.mac(for: ip) { macs = [m] }
        return TVIdentity(macs: macs, cast: cast, serial: net?.uuid)
    }

    /// Who is at each address on the list, before a search changes the books: a TV that moved has left its old address there.
    func rememberIdentities() {
        for d in devices + [selectedDevice].compactMap({ $0 }) {
            let id = identity(ip: d.ip)
            if id.isKnown { identities[d.ip] = id }
        }
    }

    /// Who was at `ip` when last looked at.
    public func knownIdentity(ip: String) -> TVIdentity { identities[ip] ?? identity(ip: ip) }

    /// The listed TV that is this one, at the address it had before. A tailnet address is an entry of its own.
    func listedElsewhere(_ id: TVIdentity, ip: String) -> DeviceInfo? {
        guard id.isKnown, !Tailnet.isTailnetAddress(ip) else { return nil }
        return devices.first {
            guard $0.ip != ip, !$0.isTailnet else { return false }
            let other = knownIdentity(ip: $0.ip)
            if let a = id.cast, let b = other.cast, a != b { return false }      // two Cast ids: the shared card is an old note about the address
            return other.same(id) == true
        }
    }

    /// A TV's pairing and its ADB port follow it to a new address.
    func carryLinks(from old: String, to new: String) async {
        await atv?.movePairing(from: old, to: new)
        if let port = adbPorts.port(for: old), adbPorts.port(for: new) == nil { adbPorts.setPort(port, for: new) }
    }
}
