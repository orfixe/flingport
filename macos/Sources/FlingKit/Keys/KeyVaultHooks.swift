// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// The vault as the Samsung remote's token store.
public final class VaultSamsungTokens: SamsungTokenStore {
    private let vault: KeyVault
    public init(_ vault: KeyVault) { self.vault = vault }

    /// `key` is the address of a TV. A MAC alone (`SamsungTV.tokenKey`) doesn't say where the token would go: none.
    public func token(for key: String) -> String? {
        TVIDs.clean("mac", key) == nil ? vault.samsungToken(mac: "", ip: key) : nil
    }

    public func setToken(_ token: String, for key: String) {
        let isMAC = TVIDs.clean("mac", key) != nil
        vault.setSamsungToken(token, mac: isMAC ? key : "", ip: isMAC ? "" : key, name: "")
    }

    public func token(for tv: SamsungTV) -> String? { vault.samsungToken(mac: tv.mac, ip: tv.ip) }

    public func kept(for tv: SamsungTV) -> KeptTVKey { vault.samsungKept(mac: tv.mac, ip: tv.ip) }

    public func accepted(_ tv: SamsungTV, token: String?, pin: String, sent: Bool) {
        if let token { vault.setSamsungToken(token, mac: tv.mac, ip: tv.ip, name: tv.name, pin: pin) }
        else { vault.samsungAccepted(mac: tv.mac, ip: tv.ip, name: tv.name, pin: pin, sent: sent) }
    }
}

public enum SamsungTokens {
    /// The vault in the app, UserDefaults elsewhere.
    public static var standard: SamsungTokenStore {
        if let vault = KeyVault.standard { return VaultSamsungTokens(vault) }
        return DefaultsSamsungTokens()
    }
}

extension NetTVHub {
    /// The LG keys by the ids `BehindBox` looks a TV up by.
    static func savedWebOSKeys(_ known: [NetTV]? = nil) -> [String: String] {
        guard let vault = KeyVault.standard else {
            return (UserDefaults.standard.dictionary(forKey: keysKey) as? [String: String]) ?? [:]
        }
        let saved = UserDefaults.standard.data(forKey: knownKey)
            .flatMap { try? JSONDecoder().decode([NetTV].self, from: $0) }
        return vault.webosKeys(known ?? saved ?? [])
    }

    /// The key kept under `id` (an LG's UPnP id or address), if it may go to `host`.
    static func savedWebOSKey(_ id: String, host: String) -> KeptTVKey {
        guard let vault = KeyVault.standard else { return KeptTVKey(key: savedWebOSKeys()[id]) }
        return vault.lgKept(lg(id, host))
    }

    /// It took that key; `pin`: the certificate it showed.
    static func savedWebOSKeyTaken(_ id: String, host: String, pin: String) { KeyVault.standard?.lgTook(lg(id, host), pin: pin) }

    private static func lg(_ id: String, _ host: String) -> NetTV {
        var tv = NetTV(kind: .webos, ip: host, name: "", model: "")
        if id != host, !AppState.isIPv4(id) { tv.uuid = id }
        return tv
    }
}

extension AppState {
    /// Keys were imported or forgotten: the chosen TV may be paired now, or not any more.
    public func keysChanged() { refreshTVPairedState() }

    /// The chosen TV isn't paired at this address: it may be a paired one the router moved. Its
    /// certificate says which (asked at most once a minute); then it is simply paired again.
    func followTV(_ atv: AndroidTVRemote, _ host: String) {
        guard let vault = atv.store.vault else { return }
        vault.fillNames(devices)
        guard !tvPaired, vault.mayProbe(host) else { return }
        let store = atv.store
        Task { [weak self] in
            guard let ids = await store.askWho(host) else { return }
            vault.sawRemote(host, ids: ids, accepted: false)
            guard let self, self.selectedDevice?.ip == host, atv.hasPairing(host: host) else { return }
            ATVLog.shared.log("keys", "\(host) is a paired TV at a new address")
            self.refreshTVPairedState()
        }
    }
}
