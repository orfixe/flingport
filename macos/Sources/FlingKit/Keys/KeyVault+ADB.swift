// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import CryptoKit

/// Flingport's copies of ADB keys: `keys/adb/*.adb_key`, which Flingport's own adb server (port 15037)
/// is given in ADB_VENDOR_KEYS, beside ~/.android/adbkey. A TV that allowed one of them doesn't ask
/// again when ~/.android is gone, or on another Mac. adb reads plain PEM files: 0600, as its own key.
extension KeyVault {
    public static var androidKey: URL {
        FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(".android/adbkey")
    }

    public func adbKeys() -> [Data] {
        let files = (try? FileManager.default.contentsOfDirectory(at: adbDirectory, includingPropertiesForKeys: nil)) ?? []
        return files.filter { $0.pathExtension == "adb_key" }
            .sorted { $0.path < $1.path }
            .compactMap { (try? String(contentsOf: $0, encoding: .utf8)).flatMap(RSAKeyDER.pkcs8(fromPEM:)) }
    }

    /// The same key is one file, whatever it came from.
    func addADBKey(_ pkcs8: Data) throws {
        let name = SHA256.hash(data: pkcs8).prefix(8).map { String(format: "%02x", $0) }.joined()
        let url = adbDirectory.appendingPathComponent("\(name).adb_key")
        guard !FileManager.default.fileExists(atPath: url.path) else { return }
        try OwnerOnly.makeDirectory(directory)
        try OwnerOnly.makeDirectory(adbDirectory)
        try OwnerOnly.write(Data(RSAKeyDER.pem(pkcs8, label: "PRIVATE KEY").utf8), to: url)
    }

    /// Copies adb's own key in (it stays where it is). adb makes it on its first run, so this
    /// is done at every start and before an export.
    public func copyADBKey(from url: URL = KeyVault.androidKey) {
        guard let text = try? String(contentsOf: url, encoding: .utf8), let key = RSAKeyDER.pkcs8(fromPEM: text) else { return }
        do { try addADBKey(key) } catch { ATVLog.shared.log("keys", "the ADB key wasn't copied: \(error)") }
    }

    /// ADB_VENDOR_KEYS with our folder added to what the user has there.
    static func vendorKeys(_ current: String?, adding folder: String) -> String {
        var parts = (current ?? "").split(separator: ":").map(String.init)
        if !parts.contains(folder) { parts.append(folder) }
        return parts.joined(separator: ":")
    }

    /// For every adb this process starts from now on.
    public func offerADBKeys() {
        guard !adbKeys().isEmpty else { return }
        let current = getenv("ADB_VENDOR_KEYS").map { String(cString: $0) }
        setenv("ADB_VENDOR_KEYS", Self.vendorKeys(current, adding: adbDirectory.path), 1)
    }
}
