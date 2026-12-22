// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Security

/// Port: the login of a Kodi's web server, asked once per Kodi and kept (the PC keeps it in its
/// settings file; the Mac keeps it in the login Keychain).
public protocol KodiLoginStore: AnyObject {
    func login(for ip: String) -> (user: String, password: String)?
    func save(user: String, password: String, for ip: String)
    func remove(for ip: String)
}

/// The Keychain: an internet password per Kodi address ("Flingport · Kodi" in Keychain Access).
public final class KeychainKodiLogins: KodiLoginStore {
    public static let label = "Flingport · Kodi"
    public init() {}

    private func query(_ ip: String) -> [String: Any] {
        [kSecClass as String: kSecClassInternetPassword,
         kSecAttrServer as String: ip,
         kSecAttrProtocol as String: kSecAttrProtocolHTTP,
         kSecAttrLabel as String: Self.label]
    }

    public func login(for ip: String) -> (user: String, password: String)? {
        var q = query(ip)
        q[kSecReturnAttributes as String] = true
        q[kSecReturnData as String] = true
        q[kSecMatchLimit as String] = kSecMatchLimitOne
        var out: CFTypeRef?
        guard SecItemCopyMatching(q as CFDictionary, &out) == errSecSuccess,
              let item = out as? [String: Any], let data = item[kSecValueData as String] as? Data else { return nil }
        return (item[kSecAttrAccount as String] as? String ?? "", String(decoding: data, as: UTF8.self))
    }

    public func save(user: String, password: String, for ip: String) {
        remove(for: ip)
        var q = query(ip)
        q[kSecAttrAccount as String] = user
        q[kSecValueData as String] = Data(password.utf8)
        SecItemAdd(q as CFDictionary, nil)
    }

    public func remove(for ip: String) { SecItemDelete(query(ip) as CFDictionary) }
}

extension KeychainKodiLogins {
    /// The addresses that have a login. Asks for no passwords, so macOS doesn't ask the user.
    public func hosts() -> [String] {
        let q: [String: Any] = [kSecClass as String: kSecClassInternetPassword,
                                kSecAttrLabel as String: Self.label,
                                kSecReturnAttributes as String: true,
                                kSecMatchLimit as String: kSecMatchLimitAll]
        var out: CFTypeRef?
        guard SecItemCopyMatching(q as CFDictionary, &out) == errSecSuccess,
              let items = out as? [[String: Any]] else { return [] }
        return items.compactMap { $0[kSecAttrServer as String] as? String }.sorted()
    }
}

/// For tests and previews: nothing leaves memory.
public final class MemoryKodiLogins: KodiLoginStore {
    private var all: [String: (String, String)] = [:]
    public init() {}
    public func login(for ip: String) -> (user: String, password: String)? { all[ip].map { ($0.0, $0.1) } }
    public func save(user: String, password: String, for ip: String) { all[ip] = (user, password) }
    public func remove(for ip: String) { all[ip] = nil }
}
