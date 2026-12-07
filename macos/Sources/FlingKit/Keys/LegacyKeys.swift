// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Where the keys were before the vault (up to 0.10.9). Copied once, never deleted:
/// - `Application Support/Fling`: this Mac's certificate and the addresses of the paired TVs;
/// - UserDefaults: `samsungTokens` (by MAC or address), `webosKeys` (by UPnP id and address).
struct LegacyKeys {
    var defaults: UserDefaults = .standard
    var atvDirectory: URL = ATVCertificateStore.defaultDirectory
    // As SamsungHub, DefaultsSamsungTokens and NetTVHub name them.
    static let samsungTVs = "samsungTVs", samsungTokens = "samsungTokens"
    static let netTVs = "netTVs", webosKeys = "webosKeys"

    /// The certificate stays the same one: every paired TV knows this Mac by it.
    func copyIdentity(to directory: URL) {
        let fm = FileManager.default
        let key = directory.appendingPathComponent("atv-identity.p12")
        guard !fm.fileExists(atPath: key.path) else { return }
        // the key last: the pair counts as there only when both are
        for name in ["atv-client-cert.der", "atv-identity.p12"] {
            guard let data = try? Data(contentsOf: atvDirectory.appendingPathComponent(name)) else { continue }
            try? OwnerOnly.write(data, to: directory.appendingPathComponent(name))
        }
    }

    func tvs() -> [VaultTV] { samsung() + lg() + paired() }

    private func list<T: Decodable>(_ key: String, _ type: T.Type) -> T? {
        defaults.data(forKey: key).flatMap { try? JSONDecoder().decode(type, from: $0) }
    }

    private func strings(_ key: String) -> [String: String] {
        (defaults.dictionary(forKey: key) as? [String: String] ?? [:]).filter { !$0.value.isEmpty }
    }

    private func paired() -> [VaultTV] {
        let url = atvDirectory.appendingPathComponent("atv-paired-hosts.json")
        let hosts = (try? Data(contentsOf: url)).flatMap { try? JSONDecoder().decode([String].self, from: $0) } ?? []
        let names = DeviceMemory(defaults: defaults).load().known
        return hosts.map { host in
            var tv = VaultTV()
            tv.atv = VaultTV.Remote(paired: true)
            tv.name = names.first { $0.ip == host }?.name ?? ""
            tv.setAddress(host)
            return tv
        }
    }

    private func samsung() -> [VaultTV] {
        let known = list(Self.samsungTVs, [SamsungTV].self) ?? []
        return strings(Self.samsungTokens).sorted { $0.key < $1.key }.map { key, token in
            var tv = VaultTV()
            tv.samsung = token
            let mac = TVIDs.clean("mac", key)
            if let mac { tv.ids["mac"] = mac } else { tv.setAddress(key) }
            if let s = known.first(where: { mac == nil ? $0.ip == key : TVIDs.clean("mac", $0.mac) == mac }) {
                tv.name = s.name
                if mac != nil { tv.setAddress(s.ip) }
            }
            return tv
        }
    }

    private func lg() -> [VaultTV] {
        var left = strings(Self.webosKeys)
        let all = left
        var out: [VaultTV] = []
        for tv in list(Self.netTVs, [NetTV].self) ?? [] where tv.kind == .webos {
            var key = tv.uuid.isEmpty ? nil : all[tv.uuid]
            if key == nil, let byAddress = all[tv.ip] {
                // an address another LG had before: the key is that one's when it is under its id too
                let others = all.contains { $0.key != tv.ip && $0.key != tv.uuid && $0.value == byAddress }
                if !others { key = byAddress }
            }
            guard let key else { continue }
            var v = VaultTV()
            v.lg = key
            v.ids = TVIDs.of(mac: tv.mac, upnp: tv.uuid)
            v.name = tv.name
            v.setAddress(tv.ip)
            out.append(v)
            left = left.filter { $0.value != key }
        }
        for (id, key) in left.sorted(by: { $0.key.count > $1.key.count }) where !out.contains(where: { $0.lg == key }) {
            var v = VaultTV()
            v.lg = key
            if AppState.isIPv4(id) { v.setAddress(id) } else { v.ids["upnp"] = id }
            out.append(v)
        }
        return out
    }

    /// "Forget" means the old copies too.
    func forget(_ tv: VaultTV) {
        for (key, secret) in [(Self.samsungTokens, tv.samsung), (Self.webosKeys, tv.lg)] {
            guard let secret else { continue }
            let all = strings(key)
            let left = all.filter { $0.value != secret }
            if left.count != all.count { defaults.set(left, forKey: key) }
        }
    }
}
