// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import CryptoKit
import Foundation
import Network
import Testing
@testable import FlingKit

/// What one TV, or one generation of TVs, shows: a certificate of its own, made here and kept in memory.
final class TVCertificate: @unchecked Sendable {
    let identity: SecIdentity
    let der: Data
    let pin: String
    private static let openssl = "/usr/bin/openssl"

    /// `key`: the name of a certificate made before whose key this one renews.
    init(_ dir: URL, _ name: String, key old: String? = nil, rsa: Bool = false) throws {
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        func path(_ s: String) -> String { dir.appendingPathComponent(s).path }
        func run(_ args: String...) throws { _ = try SystemProcessRunner().run(Self.openssl, args, timeout: 30) }
        let key = path("\(old ?? name).key"), crt = path("\(name).der"), pem = path("\(name).pem"), p12 = path("\(name).p12")
        if old == nil {
            if rsa { try run("genrsa", "-out", key, "2048") } else { try Self.ecKey().write(toFile: key, atomically: true, encoding: .utf8) }
        }
        try run("req", "-new", "-x509", "-key", key, "-subj", "/CN=SmartViewSDK", "-days", "30", "-set_serial", "\(Int.random(in: 1...1_000_000))", "-out", pem)
        try run("x509", "-in", pem, "-outform", "DER", "-out", crt)
        try run("pkcs12", "-export", "-inkey", key, "-in", pem, "-passout", "pass:\(ATVCertificateStore.passphrase)", "-out", p12)
        der = try Data(contentsOf: URL(fileURLWithPath: crt))
        identity = try ATVCertificateStore.importIdentity(from: Data(contentsOf: URL(fileURLWithPath: p12)), certificate: der)
        pin = TVPin.of(certificate: der)
        // the same value, told by openssl
        try run("x509", "-in", pem, "-pubkey", "-noout", "-out", path("\(name).pub"))
        let pub = try SystemProcessRunner().run(Self.openssl, ["x509", "-in", pem, "-pubkey", "-noout"], timeout: 30).stdout
        let lines = pub.split(separator: "\n").filter { !$0.hasPrefix("-----") }.joined()
        spki = Data(base64Encoded: lines) ?? Data()
    }
    let spki: Data

    /// openssl runs several times for each: not on the main thread, where every other test's TV waits.
    static func made(_ dir: URL, _ name: String, key old: String? = nil, rsa: Bool = false) async throws -> TVCertificate {
        try await aside(Aside.programs) { try TVCertificate(dir, name, key: old, rsa: rsa) }
    }

    /// One key in 256 begins with a zero byte: openssl leaves it out of the .p12, and macOS then finds no identity there.
    private static func ecKey() -> String {
        var key = P256.Signing.PrivateKey()
        while key.rawRepresentation.first == 0 { key = P256.Signing.PrivateKey() }
        return key.pemRepresentation
    }
}

/// One WebSocket port of a TV on 127.0.0.1: a Samsung hears its token in the address, an LG in "register".
/// `heard`: everything that came through, so that a test can look for the key in it. No certificate: ws://.
final class FakeTLSTV: @unchecked Sendable {
    enum Kind { case samsung, lg }
    let heard = Locked("")
    let asked = Locked(0)                                          // how often "Allow?" stood on its screen
    private(set) var port = 0
    private let kind: Kind, allow: Bool
    private let listener: NWListener
    private let open = Locked<[NWConnection]>([])
    private let queue = DispatchQueue(label: "fake-tls-tv")

    init(_ kind: Kind, _ certificate: TVCertificate?, allow: Bool = true) async throws {
        self.kind = kind
        self.allow = allow
        var tls: NWProtocolTLS.Options?
        if let certificate {
            let o = NWProtocolTLS.Options()
            sec_protocol_options_set_local_identity(o.securityProtocolOptions, sec_identity_create(certificate.identity)!)
            tls = o
        }
        let p = NWParameters(tls: tls)
        p.requiredLocalEndpoint = .hostPort(host: "127.0.0.1", port: TestPort.next())
        listener = try NWListener(using: p)
        listener.newConnectionHandler = { [weak self] c in
            guard let self else { return }
            self.open.mutate { $0.append(c) }
            c.start(queue: self.queue)
            self.head(c, Data())
        }
        listener.start(queue: queue)
        for _ in 0..<250 where (listener.port?.rawValue ?? 0) == 0 { try await Task.sleep(for: .milliseconds(20)) }
        port = Int(try #require(listener.port).rawValue)
    }

    func stop() { listener.cancel(); open.get().forEach { $0.cancel() } }

    private func text(_ c: NWConnection, _ o: [String: Any]) {
        let d = try! JSONSerialization.data(withJSONObject: o)
        let size: [UInt8] = d.count < 126 ? [UInt8(d.count)] : [126, UInt8(d.count >> 8), UInt8(d.count & 255)]
        c.send(content: Data([0x81] + size) + d, completion: .idempotent)
    }

    private func head(_ c: NWConnection, _ before: Data) {
        c.receive(minimumIncompleteLength: 1, maximumLength: 65_536) { [weak self] data, _, _, error in
            guard let self, let data, error == nil else { return }
            let all = before + data
            guard let end = all.range(of: Data("\r\n\r\n".utf8)) else { return self.head(c, all) }
            let head = String(decoding: all[..<end.lowerBound], as: UTF8.self)
            self.heard.mutate { $0 += head }
            let key = head.components(separatedBy: "\r\n").first { $0.lowercased().hasPrefix("sec-websocket-key:") }?
                .dropFirst(18).trimmingCharacters(in: .whitespaces) ?? ""
            c.send(content: Data(("HTTP/1.1 101 x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: "
                                  + Self.accept(key) + "\r\n\r\n").utf8), completion: .idempotent)
            if self.kind == .samsung {
                let known = head.contains("token=old-key")
                if !known { self.asked.mutate { $0 += 1 } }
                if known || self.allow {
                    self.text(c, ["event": "ms.channel.connect", "data": known ? [:] : ["token": "new-key"]])
                }
            }
            self.frames(c, Data(all[end.upperBound...]))
        }
    }

    private static func accept(_ key: String) -> String {
        Data(Insecure.SHA1.hash(data: Data((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").utf8))).base64EncodedString()
    }

    private func frames(_ c: NWConnection, _ start: Data) {
        var b = [UInt8](start)
        while b.count >= 6 {
            var n = Int(b[1] & 127), at = 2
            if n == 126 { guard b.count >= 8 else { break }; n = Int(b[2]) << 8 | Int(b[3]); at = 4 }
            guard b.count >= at + 4 + n else { break }
            let mask = b[at..<at + 4].map { $0 }
            let d = b[(at + 4)..<(at + 4 + n)].enumerated().map { $1 ^ mask[$0 & 3] }
            if b[0] & 15 == 1 { said(c, Data(d)) }
            b.removeFirst(at + 4 + n)
        }
        let rest = Data(b)
        c.receive(minimumIncompleteLength: 1, maximumLength: 65_536) { [weak self] data, _, _, error in
            guard let self, let data, error == nil else { return }
            self.frames(c, rest + data)
        }
    }

    private func said(_ c: NWConnection, _ d: Data) {
        heard.mutate { $0 += String(decoding: d, as: UTF8.self) }
        guard kind == .lg, let m = (try? JSONSerialization.jsonObject(with: d)) as? [String: Any], m["type"] as? String == "register" else { return }
        let known = (m["payload"] as? [String: Any])?["client-key"] as? String == "old-key"
        if !known {
            asked.mutate { $0 += 1 }
            text(c, ["type": "response", "id": "reg", "payload": ["pairingType": "PROMPT"]])
        }
        if known || allow { text(c, ["type": "registered", "id": "reg", "payload": ["client-key": known ? "old-key" : "new-key"]]) }
    }
}

/// A kept Samsung token or LG key goes only where it is known to belong (desktop/tests/test_tvtrust.py): fake TVs on
/// this Mac with certificates of their own. 127.0.0.1 is the TV's address; a TV that "moved" was at 192.0.2.20.
@MainActor @Suite(.serialized) struct TVTrustTests {
    private static let home = "127.0.0.1", away = "192.0.2.20", mac = "aa:bb:cc:00:00:01"

    private func until(_ ok: () -> Bool) async -> Bool {
        for _ in 0..<500 { if ok() { return true }; try? await Task.sleep(for: .milliseconds(20)) }
        return false
    }

    private func with(_ body: (URL, KeyVault) async throws -> Void) async throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("fling-trust-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: dir) }
        try await body(dir, KeyVault(directory: dir.appendingPathComponent("keys")))
    }

    // MARK: Samsung

    private let samsung = SamsungTV(ip: "127.0.0.1", name: "Living room", model: "", mac: "aa:bb:cc:00:00:01")

    private func remote(_ vault: KeyVault, _ port: Int, plain: Int = 1) -> SamsungRemote {
        SamsungRemote(tokens: VaultSamsungTokens(vault), tlsPort: port, plainPort: plain, waitAfterOpen: .milliseconds(400))
    }

    @Test func thePinIsTheOneOfThePC() async throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("fling-trust-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: dir) }
        for rsa in [false, true] {
            let c = try await TVCertificate.made(dir, rsa ? "rsa" : "ec", rsa: rsa)
            let want = SHA256.hash(data: c.spki).map { String(format: "%02x", $0) }.joined()
            #expect(!c.spki.isEmpty && c.pin == want)
            for cut in stride(from: 0, to: c.der.count, by: 7) { _ = TVPin.of(certificate: c.der.prefix(cut)) }
        }
        for bad in [Data(), Data("not a certificate".utf8), Data([0x30, 0x84, 0xFF, 0xFF, 0xFF, 0xFF]), Data([0x30, 0x80])] {
            #expect(TVPin.of(certificate: bad) == TVPin.unreadable)
        }
    }

    @Test func aSamsungPairedBeforeIsLearntAtHome() async throws {
        try await with { dir, vault in
            let one = try await TVCertificate.made(dir, "one")
            vault.setSamsungToken("old-key", mac: Self.mac, ip: Self.home, name: "")
            let tv = try await FakeTLSTV(.samsung, one)
            defer { tv.stop() }
            let r = remote(vault, tv.port)
            r.connect(samsung)
            #expect(await until { r.state == .ready })
            #expect(tv.heard.get().contains("token=old-key") && tv.asked.get() == 0 && !r.heldBack)
            #expect(vault.samsungKept(mac: Self.mac, ip: Self.home).pin == one.pin)
            #expect(KeyVault(directory: vault.directory).tvs == vault.tvs, "and it is in the file")
            r.close()
        }
    }

    /// A firmware update, or somebody else: the TV asks, the key isn't in anything it heard.
    @Test func aSamsungWithAnotherCertificate() async throws {
        try await with { dir, vault in
            let one = try await TVCertificate.made(dir, "one"), two = try await TVCertificate.made(dir, "two")
            vault.setSamsungToken("old-key", mac: Self.mac, ip: Self.home, name: "", pin: one.pin)
            let tv = try await FakeTLSTV(.samsung, two)
            defer { tv.stop() }
            // a key press that must not ask
            let quiet = remote(vault, tv.port)
            quiet.connect(samsung, asking: .never)
            #expect(await until { quiet.state == .error })
            #expect(tv.asked.get() == 0 && tv.heard.get().isEmpty)
            let r = remote(vault, tv.port)
            r.connect(samsung)
            #expect(await until { r.state == .ready })
            #expect(!tv.heard.get().contains("old-key") && tv.asked.get() == 1 && r.heldBack)
            let now = vault.samsungKept(mac: Self.mac, ip: Self.home)
            #expect(now.key == "new-key" && now.pin == two.pin)
            r.close()
        }
    }

    /// By itself the app makes such a TV ask once, not at every check.
    @Test func aSamsungIsNotMadeToAskAgainAndAgain() async throws {
        try await with { dir, vault in
            let one = try await TVCertificate.made(dir, "one"), two = try await TVCertificate.made(dir, "two")
            vault.setSamsungToken("old-key", mac: Self.mac, ip: Self.home, name: "", pin: one.pin)
            let tv = try await FakeTLSTV(.samsung, two, allow: false)
            defer { tv.stop() }
            let r = remote(vault, tv.port)
            r.connect(samsung, asking: .once)
            #expect(await until { r.state == .waiting })
            for _ in 0..<2 {
                r.connect(samsung, asking: .once)
                #expect(await until { r.state == .error })
            }
            #expect(tv.asked.get() == 1)
            r.connect(samsung)                                     // "Try again"
            #expect(await until { r.state == .waiting })
            #expect(tv.asked.get() == 2 && !tv.heard.get().contains("old-key"))
            #expect(vault.samsungToken(mac: Self.mac, ip: Self.home) == "old-key")
            r.close()
        }
    }

    /// Even with the same certificate; the real TV still opens at its own address.
    @Test func aPretenderAtANewAddress() async throws {
        try await with { dir, vault in
            let one = try await TVCertificate.made(dir, "one")
            vault.setSamsungToken("old-key", mac: Self.mac, ip: Self.away, name: "", pin: one.pin)
            let tv = try await FakeTLSTV(.samsung, one, allow: false)
            defer { tv.stop() }
            let r = remote(vault, tv.port)
            r.resume(samsung)
            #expect(r.state == .off && !r.hasToken, "nothing appears on the TV by itself")
            r.connect(samsung)
            #expect(await until { r.state == .waiting })
            #expect(!tv.heard.get().contains("old-key") && r.heldBack)
            #expect(vault.samsungToken(mac: Self.mac, ip: Self.away) == "old-key")
            r.close()
        }
    }

    @Test func theSamsungMovedAndWasAllowedAgain() async throws {
        try await with { dir, vault in
            let one = try await TVCertificate.made(dir, "one")
            vault.setSamsungToken("old-key", mac: Self.mac, ip: Self.away, name: "", pin: one.pin)
            let tv = try await FakeTLSTV(.samsung, one)
            defer { tv.stop() }
            let r = remote(vault, tv.port)
            r.connect(samsung)
            #expect(await until { r.state == .ready })
            #expect(vault.samsungToken(mac: Self.mac, ip: Self.home) == "new-key")
            #expect(vault.samsungToken(mac: Self.mac, ip: Self.away) == nil)
            #expect(vault.tvs.count == 1)
            r.close()
        }
    }

    @Test func aRenewedCertificateAroundTheSameKey() async throws {
        try await with { dir, vault in
            let one = try await TVCertificate.made(dir, "one"), again = try await TVCertificate.made(dir, "again", key: "one")
            #expect(again.pin == one.pin && again.der != one.der)
            vault.setSamsungToken("old-key", mac: Self.mac, ip: Self.home, name: "", pin: one.pin)
            let tv = try await FakeTLSTV(.samsung, again)
            defer { tv.stop() }
            let r = remote(vault, tv.port)
            r.connect(samsung)
            #expect(await until { r.state == .ready })
            #expect(tv.asked.get() == 0)
            r.close()
        }
    }

    /// The open port gets neither the token nor, from a TV that has been let in, a connection.
    @Test func aKnownSamsungIsNotAskedOnTheOpenPort() async throws {
        try await with { _, vault in
            let trap = try await FakeTLSTV(.samsung, nil)
            defer { trap.stop() }
            vault.setSamsungToken("old-key", mac: Self.mac, ip: Self.home, name: "")
            let r = remote(vault, 1, plain: trap.port)
            r.connect(samsung)
            #expect(await until { r.state == .error })
            #expect(trap.heard.get().isEmpty)
            r.connect(samsung, plain: true)
            #expect(await until { r.state == .ready })
            #expect(!trap.heard.get().contains("old-key"))
            r.close()
        }
    }

    // MARK: LG

    private let lg: NetTV = {
        var tv = NetTV(kind: .webos, ip: "127.0.0.1", name: "LG", model: "")
        tv.uuid = "uuid:1"
        return tv
    }()

    private func hub(_ vault: KeyVault, tls: Int = 1, plain: Int = 1, _ body: (NetTVHub) async throws -> Void) async throws {
        let name = "fling.trust.\(UUID().uuidString)"
        let d = try #require(UserDefaults(suiteName: name))
        defer { d.removePersistentDomain(forName: name) }
        let h = NetTVHub(defaults: d, vault: vault, webosPorts: (tls, plain))
        h.media = MediaTVDriver(defaults: d, logins: MemoryKodiLogins(), locateADB: { nil })
        h.remember([lg])
        h.select(ip: lg.ip)
        try await body(h)
        h.select(ip: nil)
    }

    private func keep(_ vault: KeyVault, at ip: String, pin: String = "") {
        var tv = lg
        tv.ip = ip
        vault.setLGKey("old-key", tv, pin: pin)
    }

    @Test func anLGIsLearntAtHome() async throws {
        try await with { dir, vault in
            let one = try await TVCertificate.made(dir, "one")
            keep(vault, at: Self.home)
            let tv = try await FakeTLSTV(.lg, one)
            defer { tv.stop() }
            try await hub(vault, tls: tv.port) { h in
                h.connect()
                #expect(await until { h.ready })
            }
            #expect(tv.asked.get() == 0 && vault.lgKept(lg).pin == one.pin)
        }
    }

    @Test func anLGWithAnotherCertificate() async throws {
        try await with { dir, vault in
            let one = try await TVCertificate.made(dir, "one"), two = try await TVCertificate.made(dir, "two")
            keep(vault, at: Self.home, pin: one.pin)
            let tv = try await FakeTLSTV(.lg, two)
            defer { tv.stop() }
            // the volume's own connection: it never asks
            let volume = WebOSSession(tlsPort: tv.port, plainPort: 1, mayAsk: false, keys: { _ in vault.lgKept(lg) }, accepted: { _, _, _, _ in })
            volume.connect(host: Self.home, keyID: lg.uuid)
            #expect(await until { volume.state == .error })
            #expect(tv.heard.get().isEmpty)
            try await hub(vault, tls: tv.port) { h in
                h.connect()
                #expect(await until { h.ready })
            }
            #expect(!tv.heard.get().contains("old-key") && tv.asked.get() == 1)
            #expect(vault.lgKept(lg).key == "new-key" && vault.lgKept(lg).pin == two.pin)
        }
    }

    @Test func anLGAtANewAddress() async throws {
        try await with { dir, vault in
            let one = try await TVCertificate.made(dir, "one")
            keep(vault, at: Self.away, pin: one.pin)
            let tv = try await FakeTLSTV(.lg, one, allow: false)
            defer { tv.stop() }
            let volume = WebOSSession(tlsPort: tv.port, plainPort: 1, mayAsk: false, keys: { _ in vault.lgKept(lg) }, accepted: { _, _, _, _ in })
            volume.connect(host: Self.home, keyID: lg.uuid)
            #expect(volume.state == .error)
            try await hub(vault, tls: tv.port) { h in
                #expect(!h.asksNothing)
                var said: [String?] = []
                h.onMessage = { said.append($0) }
                h.connect()
                #expect(await until { said.last == TVKeyText.again })
                #expect(h.statusLine == TVKeyText.again)
            }
            #expect(!tv.heard.get().contains("old-key") && tv.asked.get() == 1)
            var there = lg
            there.ip = Self.away
            #expect(vault.lgKey(there) == "old-key")
        }
    }

    /// An old set has only ws://: it gets its key there. One that has shown a certificate never does.
    @Test func theOpenPortOfAnLG() async throws {
        try await with { dir, vault in
            let one = try await TVCertificate.made(dir, "one")
            keep(vault, at: Self.home)
            let old = try await FakeTLSTV(.lg, nil)
            defer { old.stop() }
            try await hub(vault, plain: old.port) { h in
                h.connect()
                #expect(await until { h.ready })
            }
            #expect(old.asked.get() == 0 && old.heard.get().contains("old-key"))
            keep(vault, at: Self.home, pin: one.pin)
            let trap = try await FakeTLSTV(.lg, nil)
            defer { trap.stop() }
            try await hub(vault, plain: trap.port) { h in
                h.connect()
                #expect(await until { h.state == .error })
            }
            #expect(trap.heard.get().isEmpty)
        }
    }

    // MARK: the records

    @Test func aSearchMovesTheRecordNotThePermission() async throws {
        try await with { _, vault in
            vault.setSamsungToken("old-key", mac: Self.mac, ip: Self.away, name: "")
            vault.samsungAccepted(mac: Self.mac, ip: "192.0.2.66", name: "", sent: false)
            let next = KeyVault(directory: vault.directory)        // the next start reads the moved address
            #expect(next.tvs.map(\.ip) == ["192.0.2.66"])
            #expect(next.samsungKept(mac: Self.mac, ip: "192.0.2.66") == KeptTVKey(known: true))
            #expect(next.samsungToken(mac: Self.mac, ip: Self.away) == "old-key")
        }
    }

    @Test func twoTVsOfOneModelSwapAddresses() {
        var b = VaultBook()
        let pin = String(repeating: "1", count: 64)
        let one = ["mac": "aa:bb:cc:00:00:01"], two = ["mac": "aa:bb:cc:00:00:02"]
        b.setSamsung("a", ids: one, host: "192.0.2.20", name: "", pin: pin)
        b.setSamsung("b", ids: two, host: "192.0.2.21", name: "", pin: pin)
        #expect(b.kept(.samsung, ids: two, host: "192.0.2.20").key == nil)
        #expect(b.kept(.samsung, ids: one, host: "192.0.2.21").key == nil)
        #expect(b.kept(.samsung, ids: one, host: "192.0.2.20").key == "a")
        #expect(b.kept(.samsung, ids: two, host: "192.0.2.21").key == "b")
    }

    @Test func homeAndTailnetSideBySide() {
        var b = VaultBook()
        let ids = ["mac": "aa:bb:cc:00:00:01"]
        for ip in ["192.0.2.20", "100.64.0.9", "192.0.2.30"] { b.setSamsung("k", ids: ids, host: ip, name: "") }
        #expect(["192.0.2.20", "100.64.0.9", "192.0.2.30"].map { b.kept(.samsung, ids: ids, host: $0).key } == [nil, "k", "k"])
    }

    @Test func anOldRecordKeepsItsLastAddressOnce() throws {
        let old = #"{"v":1,"migrated":true,"tvs":[{"id":"6B0E0F5E-0000-4000-8000-000000000001","ids":{"mac":"aa:bb:cc:00:00:01"},"name":"","ip":"192.0.2.20","samsung":"k"}]}"#
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("fling-trust-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: dir) }
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        try Data(old.utf8).write(to: dir.appendingPathComponent("vault.json"))
        let v = KeyVault(directory: dir)
        #expect(!v.unreadable && v.samsungToken(mac: Self.mac, ip: Self.away) == "k")
        v.samsungAccepted(mac: Self.mac, ip: "192.0.2.66", name: "", sent: false)
        let next = KeyVault(directory: dir)
        #expect(next.samsungToken(mac: Self.mac, ip: "192.0.2.66") == nil)
        #expect(next.samsungToken(mac: Self.mac, ip: Self.away) == "k")
    }

    @Test func anImportOpensTheTVWhereItWasButNoOtherOne() throws {
        let file = Data(#"{"tvs":[{"ids":{"mac":"aa:bb:cc:00:00:01"},"ip":"192.0.2.20","samsung":{"token":"k"}}]}"#.utf8)
        let tvs = try KeyBundle(json: file).tvs, ids = ["mac": "aa:bb:cc:00:00:01"]
        var b = VaultBook()
        b.merge(tvs, ownCert: nil, replace: false)
        #expect(b.kept(.samsung, ids: [:], host: "192.0.2.20").key == "k")
        b = VaultBook()
        b.setSamsung("mine", ids: ["mac": "aa:bb:cc:00:00:02"], host: "192.0.2.20", name: "")
        b.merge(tvs, ownCert: nil, replace: false)
        #expect(b.kept(.samsung, ids: ids, host: "192.0.2.20") == KeptTVKey(known: true))
        // the address the file names for the key counts, not the TV's last one; a key already here keeps its own
        let at = String(repeating: "a", count: 64)
        let moved = Data(#"{"tvs":[{"ids":{"mac":"aa:bb:cc:00:00:01"},"ip":"192.0.2.66","samsung":{"token":"k"},"at":{"samsung":[{"ip":"192.0.2.20","pin":"\#(at)"}]}}]}"#.utf8)
        b = VaultBook()
        b.merge(try KeyBundle(json: moved).tvs, ownCert: nil, replace: false)
        #expect(b.kept(.samsung, ids: ids, host: "192.0.2.66").key == nil && b.kept(.samsung, ids: ids, host: "192.0.2.20").pin == at)
        let back = try KeyBundle(json: KeyBundle(tvs: b.tvs).json())
        #expect(back.tvs.first?.home == b.tvs.first?.home)
        b.merge(tvs, ownCert: nil, replace: true)
        #expect(b.kept(.samsung, ids: ids, host: "192.0.2.20").pin == at)
    }

    @Test func aForgottenKeyLeavesNoAddress() {
        var tv = VaultTV()
        tv.samsung = "k"
        tv.good(.samsung, at: "192.0.2.20", pin: "")
        tv.samsung = nil
        tv.settleHome()
        #expect(tv.home == nil)
    }

    @Test func aFileWithNonsense() {
        let bad: [Any?] = [nil, 1, [Any](), ["samsung": 5], ["samsung": [5, ["ip": 1, "pin": ""], ["ip": "a", "pin": "<b>"], ["ip": "a", "pin": ""]] as [Any]]]
        for b in bad { #expect((KeyBundle.home(b) ?? [:]).values.allSatisfy { $0.isEmpty }) }
    }
}
