// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Security

/// Where the token is kept. Anything with these three methods can take the Keychain's place (the
/// key vault). get() gives nil when there is nothing and throws when there is something it can't read.
public protocol ClimateSecrets: Sendable {
    func get(_ name: String) throws -> String?
    func set(_ name: String, _ value: String) throws
    func delete(_ name: String) throws
}

/// The login Keychain ("Flingport · Climate" in Keychain Access), as KeychainKodiLogins.
public struct KeychainClimateSecrets: ClimateSecrets {
    static let service = "Flingport · Climate"
    public init() {}

    private func query(_ name: String) -> [String: Any] {
        [kSecClass as String: kSecClassGenericPassword,
         kSecAttrService as String: Self.service,
         kSecAttrAccount as String: name]
    }

    public func get(_ name: String) throws -> String? {
        var q = query(name)
        q[kSecReturnData as String] = true
        q[kSecMatchLimit as String] = kSecMatchLimitOne
        var out: CFTypeRef?
        let status = SecItemCopyMatching(q as CFDictionary, &out)
        if status == errSecItemNotFound { return nil }
        guard status == errSecSuccess, let data = out as? Data else { throw ClimateError(.locked) }
        return String(decoding: data, as: UTF8.self)
    }

    public func set(_ name: String, _ value: String) throws {
        // changed in place: a refusal leaves the old one as it was
        let data = [kSecValueData as String: Data(value.utf8)]
        var status = SecItemUpdate(query(name) as CFDictionary, data as CFDictionary)
        if status == errSecItemNotFound {
            status = SecItemAdd(query(name).merging(data) { $1 } as CFDictionary, nil)
        }
        guard status == errSecSuccess else { throw ClimateError(.locked) }
    }

    public func delete(_ name: String) throws {
        let status = SecItemDelete(query(name) as CFDictionary)
        guard status == errSecSuccess || status == errSecItemNotFound else { throw ClimateError(.locked) }
    }
}

/// What the form reads and writes. The address is kept with the token it belongs to.
public final class ClimateSettings: @unchecked Sendable {
    public enum Kind: String, Codable, Sendable { case homeAssistant, shortcuts }

    public struct Chosen: Codable, Equatable, Sendable {
        public var kind: Kind = .homeAssistant
        public var thermostats: [ClimateChoice] = []
        public var temperature = ""
        public var humidity = ""
        public var readShortcut = ""
        public var setShortcut = ""
        public init() {}
    }

    private struct Login: Codable {
        var url: String
        var token: String
    }

    static let secret = "climate_token", key = "climate"
    private let defaults: UserDefaults
    private let secrets: ClimateSecrets

    public init(defaults: UserDefaults = .standard, secrets: ClimateSecrets = KeychainClimateSecrets()) {
        self.defaults = defaults
        self.secrets = secrets
    }

    public func chosen() -> Chosen? {
        guard let data = defaults.data(forKey: Self.key) else { return nil }
        return try? JSONDecoder().decode(Chosen.self, from: data)
    }

    /// nil when there is none; ClimateError(.locked) when it can't be read.
    public func login() throws -> (url: String, token: String)? {
        let raw: String?
        do { raw = try secrets.get(Self.secret) } catch { throw ClimateError(.locked) }
        guard let raw else { return nil }
        guard let l = try? JSONDecoder().decode(Login.self, from: Data(raw.utf8)) else { throw ClimateError(.locked) }
        return (l.url, l.token)
    }

    private func save(_ c: Chosen) throws { defaults.set(try JSONEncoder().encode(c), forKey: Self.key) }

    public func saveHomeAssistant(url: String, token: String, thermostats: [ClimateChoice],
                                  temperature: String, humidity: String) throws {
        let login = Login(url: try ClimateProto.cleanURL(url), token: try ClimateProto.cleanToken(token))
        let data = try JSONEncoder().encode(login)
        try secrets.set(Self.secret, String(decoding: data, as: UTF8.self))
        var c = chosen() ?? Chosen()
        c.kind = .homeAssistant
        c.thermostats = thermostats
        c.temperature = temperature
        c.humidity = humidity
        try save(c)
    }

    public func saveShortcuts(read: String, set: String) throws {
        _ = try ShortcutsClimate(read: read, set: set)
        var c = chosen() ?? Chosen()
        c.kind = .shortcuts
        c.readShortcut = read
        c.setShortcut = set
        try save(c)
    }

    public func forget() throws {
        try secrets.delete(Self.secret)
        defaults.removeObject(forKey: Self.key)
    }

    /// The configured source of the temperature, nil when nothing is set up.
    public func provider() throws -> ClimateProvider? {
        guard let c = chosen() else { return nil }
        if c.kind == .shortcuts { return try ShortcutsClimate(read: c.readShortcut, set: c.setShortcut) }
        if c.thermostats.isEmpty && c.temperature.isEmpty && c.humidity.isEmpty { return nil }
        guard let l = try login() else { return nil }
        return try HomeAssistant(url: l.url, token: l.token, thermostats: c.thermostats,
                                 temperature: c.temperature, humidity: c.humidity)
    }
}
