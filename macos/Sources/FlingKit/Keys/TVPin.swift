// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import CryptoKit
import Foundation

/// Port: where a Samsung token or an LG key may be sent (as desktop/fling_tvtrust.py).
///
/// Such a key opens the TV for whoever holds it. What a device says about itself (name, MAC, id) can be copied by
/// another one on the same Wi-Fi, so that only *finds* the TV's record; the key goes to the address where the TV
/// last took it (`VaultTV.home`) and nowhere else. The certificate can't do this job alone: Samsung sets of one
/// generation share one, and LG ships one with its private key on every webOS TV. It is remembered all the same
/// (`pin`): when the known address shows another one, the key stays here and the TV asks on its own screen.
public struct KeptTVKey: Equatable, Sendable {
    /// The key, when it may go to where the TV is now.
    public var key: String?
    /// The certificate the TV must show first; "": none seen yet.
    public var pin = ""
    /// This TV was paired, here or at another address.
    public var known = false
    /// It has shown a certificate before: never spoken to without one.
    public var pinned = false

    public init(key: String? = nil, pin: String = "", known: Bool = false, pinned: Bool = false) {
        self.key = key; self.pin = pin; self.known = known; self.pinned = pinned
    }

    /// There is a key, but it isn't sent: the TV asks once more.
    public var heldBack: Bool { known && key == nil }
}

public enum TVKeyText {
    /// Why a TV that was paired asks again.
    public static let again = "The TV has a new address or a new certificate. Allow the connection on its screen once more."
}

enum TVPin {
    static let unreadable = "unreadable"

    /// The SHA-256 of the certificate's public key (SubjectPublicKeyInfo, DER), as on the PC. The key, not the whole
    /// certificate: a set may renew its certificate around the same key. A certificate that can't be read is no known one.
    static func of(certificate der: Data) -> String {
        guard let info = publicKeyInfo([UInt8](der)) else { return unreadable }
        return SHA256.hash(data: Data(info)).map { String(format: "%02x", $0) }.joined()
    }

    static func isOne(_ s: String) -> Bool {
        s.utf8.count == 64 && s.utf8.allSatisfy { (48...57).contains($0) || (97...102).contains($0) }
    }

    /// Certificate ::= SEQUENCE { tbs SEQUENCE { [0] version?, serial, algorithm, issuer, validity, subject, key info … } … }
    private static func publicKeyInfo(_ b: [UInt8]) -> ArraySlice<UInt8>? {
        guard let certificate = element(b[...]), certificate.tag == 0x30,
              let tbs = element(certificate.body), tbs.tag == 0x30 else { return nil }
        var rest = tbs.body
        if rest.first == 0xA0 { guard let v = element(rest) else { return nil }; rest = v.after }
        for _ in 0..<5 { guard let e = element(rest) else { return nil }; rest = e.after }
        guard let info = element(rest), info.tag == 0x30 else { return nil }
        return info.whole
    }

    private static func element(_ b: ArraySlice<UInt8>)
        -> (tag: UInt8, body: ArraySlice<UInt8>, whole: ArraySlice<UInt8>, after: ArraySlice<UInt8>)? {
        guard b.count >= 2 else { return nil }
        var at = b.startIndex + 1
        var length = Int(b[at])
        at += 1
        if length >= 0x80 {
            let n = length & 0x7F
            guard (1...3).contains(n), b.endIndex - at >= n else { return nil }
            length = b[at..<at + n].reduce(0) { $0 << 8 | Int($1) }
            at += n
        }
        guard b.endIndex - at >= length else { return nil }
        return (b[b.startIndex], b[at..<at + length], b[b.startIndex..<at + length], b[(at + length)...])
    }
}
