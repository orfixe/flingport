// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// What a *.flingkeys file holds once opened (the plaintext JSON). Every field is optional and an
/// unknown one is ignored; a broken record is left out, the others stay.
public struct KeyBundle: Equatable, Sendable {
    /// ADB private keys, PKCS#8 DER.
    public var adb: [Data] = []
    public var tvs: [VaultTV] = []

    public init(adb: [Data] = [], tvs: [VaultTV] = []) { self.adb = adb; self.tvs = tvs }

    public init(json: Data) throws {
        guard let root = (try? SafeJSON.object(with: json)) as? [String: Any] else {
            throw KeyFile.Failure.notAKeyFile
        }
        for item in root["adb"] as? [Any] ?? [] {
            let entry = item as? [String: Any]
            guard let key = Self.data(entry?["pkcs8"]), RSAKeyDER.privateKey(pkcs8: key) != nil else { continue }
            if !adb.contains(key) { adb.append(key) }
        }
        tvs = (root["tvs"] as? [Any] ?? []).compactMap { ($0 as? [String: Any]).flatMap(Self.tv) }
    }

    public func json() throws -> Data {
        let root: [String: Any] = ["adb": adb.map { ["pkcs8": $0.base64EncodedString()] },
                                   "tvs": tvs.map(Self.object)]
        return try JSONSerialization.data(withJSONObject: root, options: [.sortedKeys])
    }

    private static func tv(_ o: [String: Any]) -> VaultTV? {
        var tv = VaultTV()
        let ids = o["ids"] as? [String: Any] ?? [:]
        for kind in TVIDs.order { tv.ids[kind] = TVIDs.clean(kind, ids[kind] as? String) }
        tv.name = text(o["name"], 120) ?? ""
        if let ip = text(o["ip"], 64) { tv.setAddress(ip) }
        if let a = o["atv"] as? [String: Any], let cert = data(a["cert"]), let key = data(a["pkcs8"]),
           RSAKeyDER.match(certificate: cert, pkcs8: key) {
            tv.atv = VaultTV.Remote(cert: cert, pkcs8: key, paired: a["paired"] as? Bool ?? false)
        }
        tv.samsung = text((o["samsung"] as? [String: Any])?["token"], 1000)
        tv.lg = text((o["lg"] as? [String: Any])?["client_key"], 1000)
        tv.home = home(o["at"])
        guard !tv.ids.isEmpty || !tv.addresses.isEmpty, tv.holdsSomething else { return nil }
        return tv
    }

    private static func object(_ tv: VaultTV) -> [String: Any] {
        var o: [String: Any] = ["ids": tv.ids]
        if !tv.name.isEmpty { o["name"] = tv.name }
        if let ip = tv.ip ?? tv.tailnet { o["ip"] = ip }
        if let a = tv.atv, let cert = a.cert, let key = a.pkcs8 {
            let remote: [String: Any] = ["cert": cert.base64EncodedString(), "pkcs8": key.base64EncodedString(),
                                         "paired": a.paired]
            o["atv"] = remote
        }
        if let t = tv.samsung { o["samsung"] = ["token": t] }
        if let k = tv.lg { o["lg"] = ["client_key": k] }
        if let home = tv.home, !home.isEmpty { o["at"] = home.mapValues { $0.map { ["ip": $0.ip, "pin": $0.pin] } } }
        return o
    }

    /// Where the keys may be sent, only what is known here (desktop fling_tvtrust.clean).
    static func home(_ raw: Any?) -> [String: [VaultTV.Home]]? {
        guard let raw = raw as? [String: Any] else { return nil }
        var out: [String: [VaultTV.Home]] = [:]
        for s in [VaultTV.Secret.samsung, .lg] {
            guard let rows = raw[s.rawValue] as? [Any] else { continue }
            out[s.rawValue] = rows.prefix(2).compactMap { row in
                guard let r = row as? [String: Any], let ip = r["ip"] as? String, (1...64).contains(ip.count),
                      let pin = r["pin"] as? String, pin.isEmpty || TVPin.isOne(pin) else { return nil }
                return VaultTV.Home(ip: ip, pin: pin)
            }
        }
        return out.isEmpty ? nil : out
    }

    private static func data(_ v: Any?) -> Data? { (v as? String).flatMap { Data(base64Encoded: $0) } }

    private static func text(_ v: Any?, _ limit: Int) -> String? {
        guard let s = (v as? String)?.trimmingCharacters(in: .whitespacesAndNewlines), !s.isEmpty else { return nil }
        return String(s.prefix(limit))
    }
}
