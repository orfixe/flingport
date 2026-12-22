// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation

/// Port: what a TV hands out or asks for to let its remote in - a Vizio SmartCast token, a Sony
/// Bravia pre-shared key, a Hisense VIDAA token. Kept per TV address, never in the settings file
/// and never in a log.
public protocol NetTVSecretStore: AnyObject {
    func secret(_ kind: NetTVKind, ip: String) -> String?
    func save(_ secret: String, kind: NetTVKind, ip: String)
    func remove(kind: NetTVKind, ip: String)
}

/// The login Keychain ("Flingport · TV keys" in Keychain Access), as KeychainKodiLogins and
/// KeychainClimateSecrets: a generic password per TV, its account "<kind>:<address>".
public final class KeychainNetTVSecrets: NetTVSecretStore {
    public static let service = "Flingport · TV keys"
    public init() {}

    private func query(_ kind: NetTVKind, _ ip: String) -> [String: Any] {
        [kSecClass as String: kSecClassGenericPassword,
         kSecAttrService as String: Self.service,
         kSecAttrAccount as String: kind.rawValue + ":" + ip]
    }

    public func secret(_ kind: NetTVKind, ip: String) -> String? {
        var q = query(kind, ip)
        q[kSecReturnData as String] = true
        q[kSecMatchLimit as String] = kSecMatchLimitOne
        var out: CFTypeRef?
        guard SecItemCopyMatching(q as CFDictionary, &out) == errSecSuccess, let data = out as? Data else { return nil }
        let s = String(decoding: data, as: UTF8.self)
        return s.isEmpty ? nil : s
    }

    public func save(_ secret: String, kind: NetTVKind, ip: String) {
        remove(kind: kind, ip: ip)
        guard !secret.isEmpty else { return }
        var q = query(kind, ip)
        q[kSecValueData as String] = Data(secret.utf8)
        SecItemAdd(q as CFDictionary, nil)
    }

    public func remove(kind: NetTVKind, ip: String) { SecItemDelete(query(kind, ip) as CFDictionary) }
}

/// For tests and previews: nothing leaves memory.
public final class MemoryNetTVSecrets: NetTVSecretStore {
    private var all: [String: String] = [:]
    public init() {}
    public func secret(_ kind: NetTVKind, ip: String) -> String? { all[kind.rawValue + ":" + ip] }
    public func save(_ secret: String, kind: NetTVKind, ip: String) { all[kind.rawValue + ":" + ip] = secret.isEmpty ? nil : secret }
    public func remove(kind: NetTVKind, ip: String) { all[kind.rawValue + ":" + ip] = nil }
}
