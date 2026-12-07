// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Export and import of the vault (Settings → Keys). Both take a moment (PBKDF2, openssl): off the main thread.
extension KeyVault {
    public struct ImportResult: Equatable, Sendable {
        public var tvs: Int
        public var adbKeys: Int
        /// TVs whose different key here would be (or was) replaced.
        public var differing: [String]
    }

    public enum TransferError: Error, Equatable { case nothingToExport, notSaved, unreadable }

    /// Everything here as a *.flingkeys file. TVs paired from this Mac go with its certificate.
    public func export(passphrase: String, store: ATVCertificateStore = .shared,
                       iterations: Int = KeyFile.iterations) throws -> Data {
        guard KeyFile.longEnough(passphrase) else { throw KeyFile.Failure.shortPassphrase }
        guard !unreadable else { throw TransferError.unreadable }
        let bundle = try self.bundle(store: store)
        guard !bundle.tvs.isEmpty || !bundle.adb.isEmpty else { throw TransferError.nothingToExport }
        return try KeyFile.seal(try bundle.json(), passphrase: passphrase, iterations: iterations)
    }

    func bundle(store: ATVCertificateStore) throws -> KeyBundle {
        var tvs = self.tvs
        if tvs.contains(where: { $0.atv != nil && $0.atv?.cert == nil }), let own = try store.exportIdentity() {
            for i in tvs.indices where tvs[i].atv != nil && tvs[i].atv?.cert == nil {
                tvs[i].atv?.cert = own.cert
                tvs[i].atv?.pkcs8 = own.pkcs8
            }
        }
        return KeyBundle(adb: adbKeys(), tvs: tvs)
    }

    public static func read(_ file: Data, passphrase: String) throws -> KeyBundle {
        try KeyBundle(json: try KeyFile.open(file, passphrase: passphrase))
    }

    /// The TVs whose key here differs from the file's: ask before replacing. Changes nothing.
    public func differing(_ bundle: KeyBundle, store: ATVCertificateStore = .shared) -> [String] {
        let own = try? Data(contentsOf: store.certificateURL)
        var trial = VaultBook()
        change { trial = $0 }
        return Self.names(trial.merge(bundle.tvs, ownCert: own, replace: false))
    }

    /// Adds the file's keys. `replace`: also over different ones already here.
    public func take(_ bundle: KeyBundle, replace: Bool, store: ATVCertificateStore = .shared) throws -> ImportResult {
        guard !unreadable else { throw TransferError.unreadable }
        let own = try? Data(contentsOf: store.certificateURL)
        for key in bundle.adb { try addADBKey(key) }
        let conflicts = change { $0.merge(bundle.tvs, ownCert: own, replace: replace) }
        guard !saveFailed else { throw TransferError.notSaved }
        return ImportResult(tvs: bundle.tvs.count, adbKeys: bundle.adb.count, differing: Self.names(conflicts))
    }

    private static func names(_ conflicts: [VaultBook.Conflict]) -> [String] {
        var out: [String] = []
        for c in conflicts where !out.contains(c.tv) { out.append(c.tv) }
        return out
    }
}
