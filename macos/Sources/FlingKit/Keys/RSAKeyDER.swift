// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Security

/// RSA private keys between the shapes they come in: PEM (adb, openssl), PKCS#8 DER (the key
/// file), PKCS#1 DER (Security.framework).
enum RSAKeyDER {
    /// SEQUENCE { OID rsaEncryption, NULL }
    private static let rsaAlgorithm: [UInt8] = [0x30, 0x0D, 0x06, 0x09, 0x2A, 0x86, 0x48, 0x86, 0xF7, 0x0D,
                                                0x01, 0x01, 0x01, 0x05, 0x00]

    static func pem(_ der: Data, label: String) -> String {
        let body = der.base64EncodedString(options: [.lineLength64Characters, .endLineWithLineFeed])
        return "-----BEGIN \(label)-----\n\(body)\n-----END \(label)-----\n"
    }

    /// The first private key in a PEM text, as PKCS#8; nil when there is none (or it is encrypted).
    static func pkcs8(fromPEM text: String) -> Data? {
        if let der = block(text, "PRIVATE KEY") { return pkcs1(fromPKCS8: der) == nil ? nil : der }
        if let der = block(text, "RSA PRIVATE KEY") { return pkcs8(fromPKCS1: der) }
        return nil
    }

    private static func block(_ text: String, _ label: String) -> Data? {
        guard let from = text.range(of: "-----BEGIN \(label)-----"),
              let to = text.range(of: "-----END \(label)-----", range: from.upperBound..<text.endIndex) else { return nil }
        let body = text[from.upperBound..<to.lowerBound].filter { !$0.isWhitespace }
        return Data(base64Encoded: String(body))
    }

    static func pkcs8(fromPKCS1 der: Data) -> Data {
        var content: [UInt8] = [0x02, 0x01, 0x00]
        content += rsaAlgorithm
        content += tlv(0x04, [UInt8](der))
        return Data(tlv(0x30, content))
    }

    static func pkcs1(fromPKCS8 der: Data) -> Data? {
        let bytes = [UInt8](der)
        guard let outer = read(bytes[...], tag: 0x30), let version = read(outer.value, tag: 0x02) else { return nil }
        guard outer.value[version.next...].starts(with: rsaAlgorithm) else { return nil }
        let rest = outer.value[(version.next + rsaAlgorithm.count)...]
        return read(rest, tag: 0x04).map { Data($0.value) }
    }

    /// The private key itself, nil when the bytes are not an RSA key.
    static func privateKey(pkcs8: Data) -> SecKey? {
        guard let der = pkcs1(fromPKCS8: pkcs8) else { return nil }
        let attributes: [String: Any] = [kSecAttrKeyType as String: kSecAttrKeyTypeRSA,
                                         kSecAttrKeyClass as String: kSecAttrKeyClassPrivate]
        return SecKeyCreateWithData(der as CFData, attributes as CFDictionary, nil)
    }

    /// Does this certificate belong to this key?
    static func match(certificate: Data, pkcs8: Data) -> Bool {
        guard let key = privateKey(pkcs8: pkcs8), let own = SecKeyCopyPublicKey(key),
              let cert = SecCertificateCreateWithData(nil, certificate as CFData),
              let theirs = SecCertificateCopyKey(cert),
              let a = SecKeyCopyExternalRepresentation(own, nil) as Data?,
              let b = SecKeyCopyExternalRepresentation(theirs, nil) as Data? else { return false }
        return a == b
    }

    private static func tlv(_ tag: UInt8, _ value: [UInt8]) -> [UInt8] {
        var length: [UInt8] = []
        var n = value.count
        if n < 0x80 { return [tag, UInt8(n)] + value }
        while n > 0 { length.insert(UInt8(n & 0xFF), at: 0); n >>= 8 }
        return [tag, 0x80 | UInt8(length.count)] + length + value
    }

    /// One element at the start of `bytes`: its value, and the index after it.
    private static func read(_ bytes: ArraySlice<UInt8>, tag: UInt8) -> (value: ArraySlice<UInt8>, next: Int)? {
        var i = bytes.startIndex
        guard bytes.count >= 2, bytes[i] == tag else { return nil }
        i += 1
        var length = Int(bytes[i])
        i += 1
        if length >= 0x80 {
            let count = length & 0x7F
            guard (1...4).contains(count), bytes.endIndex - i >= count else { return nil }
            length = 0
            for _ in 0..<count { length = length << 8 | Int(bytes[i]); i += 1 }
        }
        guard bytes.endIndex - i >= length else { return nil }
        return (bytes[i..<(i + length)], i + length)
    }
}
