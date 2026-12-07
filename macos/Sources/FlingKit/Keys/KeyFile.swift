// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import CommonCrypto
import CryptoKit

/// The *.flingkeys file: TV keys moved from one Flingport to another (PC, Mac, phone), always
/// under a passphrase. The same format on every platform (desktop fling_keyfile.py):
/// AES-256-GCM, PBKDF2-HMAC-SHA256, AAD "flingport-keys:1", the tag after the ciphertext, the
/// passphrase in UTF-8 after NFC. Bytes in, bytes out: no files and no network here.
public enum KeyFile {
    public static let format = "flingport-keys", version = 1, kdf = "PBKDF2-HMAC-SHA256"
    public static let fileExtension = "flingkeys"
    public static let iterations = 600_000
    static let allowedIterations = 100_000...5_000_000
    public static let maxFile = 4 * 1024 * 1024
    public static let minPassphrase = 8
    private static let aad = Data("flingport-keys:1".utf8)
    private static let tagLength = 16

    public enum Failure: Error, Equatable {
        case shortPassphrase
        case tooBig
        /// Not such a file, or damaged.
        case notAKeyFile
        case newerVersion
        /// GCM only says "no": a wrong passphrase and a changed file look the same.
        case wrongPassphraseOrChanged
        case crypto
    }

    private struct Envelope: Codable {
        var format: String
        var v: Int
        var kdf: String
        var iter: Int
        var salt: String
        var nonce: String
        var data: String
    }

    private struct Head: Decodable { var format: String; var v: Int; var kdf: String }

    public static func longEnough(_ passphrase: String) -> Bool {
        passphrase.precomposedStringWithCanonicalMapping.unicodeScalars.count >= minPassphrase
    }

    /// The plaintext JSON → the bytes of a file.
    public static func seal(_ plain: Data, passphrase: String, iterations: Int = KeyFile.iterations) throws -> Data {
        guard longEnough(passphrase) else { throw Failure.shortPassphrase }
        let salt = SymmetricKey(size: .bits128).withUnsafeBytes { Data($0) }
        let nonce = AES.GCM.Nonce()
        let key = try derive(passphrase, salt: salt, iterations: iterations)
        let box = try AES.GCM.seal(plain, using: key, nonce: nonce, authenticating: aad)
        let envelope = Envelope(format: format, v: version, kdf: kdf, iter: iterations,
                                salt: salt.base64EncodedString(),
                                nonce: Data(nonce).base64EncodedString(),
                                data: (box.ciphertext + box.tag).base64EncodedString())
        let enc = JSONEncoder()
        enc.outputFormatting = [.prettyPrinted, .sortedKeys]
        let out = try enc.encode(envelope)
        guard out.count <= maxFile else { throw Failure.tooBig }
        return out
    }

    /// The bytes of a file → the plaintext JSON.
    public static func open(_ file: Data, passphrase: String) throws -> Data {
        guard file.count <= maxFile else { throw Failure.tooBig }
        let bom = Data([0xEF, 0xBB, 0xBF])
        let json = file.starts(with: bom) ? Data(file.dropFirst(3)) : file
        let dec = JSONDecoder()
        guard let head = try? dec.decode(Head.self, from: json), head.format == format else { throw Failure.notAKeyFile }
        guard head.v == version, head.kdf == kdf else { throw Failure.newerVersion }
        guard let e = try? dec.decode(Envelope.self, from: json), allowedIterations.contains(e.iter),
              let salt = Data(base64Encoded: e.salt), salt.count == 16,
              let nonceData = Data(base64Encoded: e.nonce), nonceData.count == 12,
              let data = Data(base64Encoded: e.data), data.count >= tagLength,
              let nonce = try? AES.GCM.Nonce(data: nonceData) else { throw Failure.notAKeyFile }
        guard !passphrase.isEmpty else { throw Failure.wrongPassphraseOrChanged }
        let key = try derive(passphrase, salt: salt, iterations: e.iter)
        let box = try AES.GCM.SealedBox(nonce: nonce, ciphertext: data.dropLast(tagLength), tag: data.suffix(tagLength))
        do {
            return try AES.GCM.open(box, using: key, authenticating: aad)
        } catch {
            throw Failure.wrongPassphraseOrChanged
        }
    }

    private static func derive(_ passphrase: String, salt: Data, iterations: Int) throws -> SymmetricKey {
        let password = passphrase.precomposedStringWithCanonicalMapping.utf8.map { CChar(bitPattern: $0) }
        let saltBytes = [UInt8](salt)
        var out = [UInt8](repeating: 0, count: 32)
        let status = CCKeyDerivationPBKDF(CCPBKDFAlgorithm(kCCPBKDF2), password, password.count,
                                          saltBytes, saltBytes.count,
                                          CCPseudoRandomAlgorithm(kCCPRFHmacAlgSHA256), UInt32(iterations),
                                          &out, 32)
        guard status == Int32(kCCSuccess) else { throw Failure.crypto }
        defer { for i in out.indices { out[i] = 0 } }
        return SymmetricKey(data: out)
    }
}
