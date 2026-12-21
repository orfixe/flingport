// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import CryptoKit
import Security

/// Certificates that came with an imported TV, ready for TLS: one openssl run each per launch.
final class ATVImportedIdentities: @unchecked Sendable {
    private let lock = NSLock()
    private var ready: [Data: SecIdentity] = [:]

    func identity(_ cert: Data, make: () throws -> SecIdentity) throws -> SecIdentity {
        lock.lock()
        defer { lock.unlock() }
        if let have = ready[cert] { return have }
        let made = try make()
        ready[cert] = made
        return made
    }
}

/// Port: what the key vault adds to the certificate store. A TV paired from this Mac knows the
/// Mac's one certificate; an imported TV is spoken to with the certificate it was paired with.
extension ATVCertificateStore {

    func hasIdentity(for host: String) -> Bool { identityExists || vault?.importedRemote(host) != nil }

    func loadIdentity(for host: String) throws -> SecIdentity {
        guard let own = vault?.importedRemote(host) else { return try loadIdentity() }
        return try imported.identity(own.cert) {
            try Self.importIdentity(from: try pkcs12(cert: own.cert, pkcs8: own.pkcs8), certificate: own.cert)
        }
    }

    /// Paired with a code from this Mac: the TV knows the Mac's own certificate now.
    func recordPairing(_ host: String) {
        if let vault { vault.pairedHere(host) } else { recordPairedHost(host) }
    }

    /// A paired TV has a new address: its certificate and ids go along with the mark.
    func movePairing(from old: String, to new: String) {
        if let vault { vault.move(from: old, to: new); return }
        guard old != new, pairedHosts().contains(old) else { return }
        recordPairedHost(new)
        removePairedHost(old)
    }

    /// This TV was paired and the mark was dropped since; its certificate is kept.
    func hasDroppedMark(_ host: String) -> Bool {
        hasIdentity(for: host) && vault?.hasDroppedMark(host) == true
    }

    /// Another TV seems to be at this paired address.
    func doubtPairing(_ host: String) {
        if let vault { vault.doubt(host) } else { removePairedHost(host) }
    }

    /// The TV at `host` showed its certificate and took ours, or refused it.
    func sawTV(_ host: String, certificate: Data?, accepted: Bool) {
        guard let vault, let certificate else { return }
        vault.sawRemote(host, ids: Self.ids(ofTV: certificate), accepted: accepted)
    }

    /// A TV's ids from its remote certificate: the hash of its key, and the MAC most sets put last in
    /// the name ("atvremote/…/Living room/AA:BB:CC:DD:EE:FF").
    static func ids(ofTV certificate: Data) -> [String: String] {
        var out: [String: String] = [:]
        if let n = try? publicNumbers(fromCertificateDER: certificate) {
            var hash = SHA256()
            hash.update(data: n.modulus)
            hash.update(data: n.exponent)
            out["atv"] = hash.finalize().map { String(format: "%02x", $0) }.joined()
        }
        var name: CFString?
        if let cert = SecCertificateCreateWithData(nil, certificate as CFData),
           SecCertificateCopyCommonName(cert, &name) == errSecSuccess, let name = name as String? {
            out["mac"] = macInName(name)
        }
        return out
    }

    static func macInName(_ name: String) -> String? {
        guard name.contains("/"), let last = name.split(separator: "/").last else { return nil }
        return TVIDs.clean("mac", String(last))
    }

    /// Who is at this address? A TLS handshake with the remote's port, closed at once: nothing
    /// shows on the TV.
    func askWho(_ host: String) async -> [String: String]? {
        if let probe = vault?.probe { return await probe(host) }
        guard let identity = try? loadIdentity(for: host) else { return nil }
        let connection = ATVFramedConnection(host: host, port: 6466, identity: identity)
        defer { connection.cancel() }
        try? await connection.start(timeout: 5)
        return connection.serverCertificateDER.map { Self.ids(ofTV: $0) }
    }

    // MARK: - this Mac's certificate in and out of its file

    /// The certificate and key as the key file takes them; nil when this Mac has none yet.
    func exportIdentity() throws -> (cert: Data, pkcs8: Data)? {
        guard FileManager.default.fileExists(atPath: identityURL.path) else { return nil }
        _ = try loadIdentity()                               // (puts a lost certificate copy back)
        let cert = try Data(contentsOf: certificateURL)
        let key = try inWorkDirectory { dir -> Data? in
            let out = dir.appendingPathComponent("key.pem")
            try OwnerOnly.write(Data(), to: out)             // openssl writes into the 0600 file
            _ = try runner.run(opensslPath, ["pkcs12", "-in", identityURL.path, "-nocerts", "-nodes",
                                             "-passin", "pass:\(Self.passphrase)", "-out", out.path])
            return RSAKeyDER.pkcs8(fromPEM: String(decoding: try Data(contentsOf: out), as: UTF8.self))
        }
        guard let key, RSAKeyDER.match(certificate: cert, pkcs8: key) else {
            throw ATVError.certificateFailure("could not read this Mac's key")
        }
        return (cert, key)
    }

    /// atv-client-cert.der again from the .p12.
    func recoverCertificate() throws {
        let der = try inWorkDirectory { dir -> Data in
            let pem = dir.appendingPathComponent("cert.pem"), out = dir.appendingPathComponent("cert.der")
            try runOpenSSL(["pkcs12", "-in", identityURL.path, "-nokeys", "-clcerts",
                            "-passin", "pass:\(Self.passphrase)", "-out", pem.path], produces: pem.path)
            try runOpenSSL(["x509", "-in", pem.path, "-outform", "der", "-out", out.path], produces: out.path)
            return try Data(contentsOf: out)
        }
        guard SecCertificateCreateWithData(nil, der as CFData) != nil else {
            throw ATVError.certificateFailure("the saved key can't be read")
        }
        try OwnerOnly.write(der, to: certificateURL)
    }

    /// This Mac's key is there but can't be read (a damaged file): its TVs can't be reached with it.
    public var identityUnreadable: Bool {
        guard FileManager.default.fileExists(atPath: identityURL.path) else { return false }
        return (try? loadIdentity()) == nil
    }

    /// The unreadable key is set aside (not deleted), and the one kept before the vault comes back if
    /// it is another file. Without one, a new key is made at the next pairing.
    public func repairIdentity() { repairIdentity(from: LegacyKeys()) }

    func repairIdentity(from old: LegacyKeys) {
        guard identityUnreadable, let bad = try? Data(contentsOf: identityURL) else { return }
        let stamp = Int(Date().timeIntervalSince1970)
        for url in [identityURL, certificateURL] where FileManager.default.fileExists(atPath: url.path) {
            let aside = url.deletingLastPathComponent().appendingPathComponent("unreadable-\(stamp)-\(url.lastPathComponent)")
            try? FileManager.default.moveItem(at: url, to: aside)
        }
        let before = try? Data(contentsOf: old.atvDirectory.appendingPathComponent("atv-identity.p12"))
        if old.atvDirectory != directory, let before, before != bad { old.copyIdentity(to: directory) }
    }

    private func pkcs12(cert: Data, pkcs8: Data) throws -> Data {
        try inWorkDirectory { dir in
            let key = dir.appendingPathComponent("key.pem"), crt = dir.appendingPathComponent("cert.pem")
            let out = dir.appendingPathComponent("identity.p12")
            try OwnerOnly.write(Data(RSAKeyDER.pem(pkcs8, label: "PRIVATE KEY").utf8), to: key)
            try OwnerOnly.write(Data(RSAKeyDER.pem(cert, label: "CERTIFICATE").utf8), to: crt)
            try runOpenSSL(["pkcs12", "-export", "-inkey", key.path, "-in", crt.path, "-name", Self.keychainLabel,
                            "-passout", "pass:\(Self.passphrase)", "-out", out.path], produces: out.path)
            return try Data(contentsOf: out)
        }
    }

    private func inWorkDirectory<T>(_ body: (URL) throws -> T) throws -> T {
        let dir = FileManager.default.temporaryDirectory
            .appendingPathComponent("fling-keys-\(UUID().uuidString)", isDirectory: true)
        try OwnerOnly.makeDirectory(dir)
        defer { try? FileManager.default.removeItem(at: dir) }
        return try body(dir)
    }
}
