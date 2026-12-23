// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// What tells one TV from another, whatever its address. Kinds of the key file (mac, serial, cast,
/// mdns) plus two the Mac knows: `atv`, the hash of the key in the TV's own remote certificate (the
/// TV proves it in every TLS handshake), and `upnp`, an LG's UPnP id.
public enum TVIDs {
    /// Strongest first: the first kind known on both sides decides.
    public static let order = ["atv", "upnp", "mac", "serial", "cast", "mdns"]

    public enum Match: Equatable, Sendable { case same, different, unknown }

    public static func compare(_ a: [String: String], _ b: [String: String]) -> Match {
        for kind in order {
            if let x = a[kind], let y = b[kind] { return x == y ? .same : .different }
        }
        return .unknown
    }

    /// Nil for an empty one, and for a MAC that isn't one TV's (Android's 02:00:00:00:00:00 placeholder).
    public static func clean(_ kind: String, _ value: String?) -> String? {
        guard let v = value?.trimmingCharacters(in: .whitespacesAndNewlines), !v.isEmpty else { return nil }
        guard kind == "mac" else { return String(v.prefix(200)) }
        guard let mac = NetTVProto.mac(v), mac != "02:00:00:00:00:00", mac != "ff:ff:ff:ff:ff:ff" else { return nil }
        return mac
    }

    static func of(mac: String = "", upnp: String = "") -> [String: String] {
        var out: [String: String] = [:]
        out["mac"] = clean("mac", mac)
        out["upnp"] = clean("upnp", upnp)
        return out
    }
}

/// One TV in the vault: how to recognise it, where it was last, and what it gave this Mac.
public struct VaultTV: Codable, Equatable, Sendable, Identifiable {
    /// The Android TV remote. No certificate here = this Mac's own one (the usual case); an
    /// imported TV brings the certificate it was paired with.
    public struct Remote: Codable, Equatable, Sendable {
        public var cert: Data?
        public var pkcs8: Data?
        public var paired: Bool
        public init(cert: Data? = nil, pkcs8: Data? = nil, paired: Bool) {
            self.cert = cert; self.pkcs8 = pkcs8; self.paired = paired
        }
    }

    /// An address where this TV took its key, and the certificate it showed there ("": none seen).
    public struct Home: Codable, Equatable, Sendable {
        public var ip: String
        public var pin: String
        public init(ip: String, pin: String = "") { self.ip = ip; self.pin = pin }
    }

    public enum Secret: String, CaseIterable, Sendable { case remote, samsung, lg }

    public var id = UUID()
    public var ids: [String: String] = [:]
    public var name = ""
    /// The last address at home, and the one over Tailscale: the same TV may have both.
    public var ip: String?
    public var tailnet: String?
    public var atv: Remote?
    public var samsung: String?
    public var lg: String?
    /// Where the key of each kind ("samsung", "lg") may be sent: at most one address at home and one over Tailscale
    /// (which proves by itself who is there). Changed only when the TV takes its key: a search that sees the TV
    /// elsewhere moves the record, not this. A kind that isn't here: kept by a version that didn't remember it.
    public var home: [String: [Home]]?

    public init() {}

    public var addresses: [String] { [ip, tailnet].compactMap { $0 } }

    public func has(_ s: Secret) -> Bool {
        switch s {
        case .remote: return atv != nil
        case .samsung: return samsung != nil
        case .lg: return lg != nil
        }
    }

    /// What is worth listing: a remote counts when it is paired or has a certificate of its own.
    public var secrets: [Secret] {
        Secret.allCases.filter { s in
            s == .remote ? (atv?.paired == true || atv?.cert != nil) : has(s)
        }
    }

    public var holdsSomething: Bool { !secrets.isEmpty }

    func homes(_ s: Secret) -> [Home] { home?[s.rawValue] ?? [] }

    /// The TV at `host` let this Mac in with this key.
    mutating func good(_ s: Secret, at host: String, pin: String) {
        guard !host.isEmpty else { return }
        let old = homes(s)
        let seen = TVPin.isOne(pin) ? pin : old.first { $0.ip == host }?.pin ?? ""
        let others = old.filter { $0.ip != host && Tailnet.isTailnetIP($0.ip) != Tailnet.isTailnetIP(host) }
        home = (home ?? [:]).merging([s.rawValue: [Home(ip: host, pin: seen)] + others]) { $1 }
    }

    /// A key kept by a version that didn't remember where it works: its last addresses count, once. And no
    /// addresses for a key that is gone.
    mutating func settleHome() {
        var all = home ?? [:]
        for s in [Secret.samsung, .lg] {
            if !has(s) { all[s.rawValue] = nil } else if all[s.rawValue] == nil { all[s.rawValue] = addresses.map { Home(ip: $0) } }
        }
        home = all.isEmpty ? nil : all
    }

    mutating func setAddress(_ host: String) {
        if Tailnet.isTailnetIP(host) { tailnet = host } else { ip = host }
    }

    mutating func dropAddress(_ host: String) {
        if ip == host { ip = nil }
        if tailnet == host { tailnet = nil }
    }

    /// Ids it didn't have; one already known is not replaced.
    mutating func learn(_ more: [String: String]) {
        ids.merge(more) { old, _ in old }
    }
}
