// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
//
// Port: the *.flingkeys file (with the vector shared by all platforms) and the rules of the key
// vault: which TV gets which secret, and what an import may replace. No files, no network.
import Foundation
import Testing
@testable import FlingKit

// MARK: - the file

/// One at a time: PBKDF2 keeps a core busy, and other suites' tests run against the clock.
@Suite(.serialized) struct KeyFileTests {
    private let plain = Data(#"{"tvs":[]}"#.utf8)
    private let passphrase = "long enough"

    private func sealed() throws -> Data { try KeyFile.seal(plain, passphrase: passphrase, iterations: 100_000) }

    private func fields(_ file: Data) throws -> [String: Any] {
        let o = try JSONSerialization.jsonObject(with: file) as? [String: Any]
        return try #require(o)
    }

    /// A sealed file with one field of its JSON changed.
    private func changed(_ key: String, _ value: Any) throws -> Data {
        var o = try fields(try sealed())
        o[key] = value
        return try JSONSerialization.data(withJSONObject: o)
    }

    /// How opening `file` fails, nil when it opens.
    private func failure(_ file: Data, _ passphrase: String? = nil) -> KeyFile.Failure? {
        do {
            _ = try KeyFile.open(file, passphrase: passphrase ?? self.passphrase)
            return nil
        } catch {
            return error as? KeyFile.Failure ?? .crypto
        }
    }

    @Test func opensTheSharedVector() throws {
        let opened = try KeyVault.read(Data(KeyVector.file.utf8), passphrase: KeyVector.passphrase)
        let a = try opened.json(), b = try KeyBundle(json: Data(KeyVector.plain.utf8)).json()
        #expect(a == b)
        #expect(opened.adb.count == 1)
        try #require(opened.tvs.count == 3)
        let box = opened.tvs[0]
        #expect(box.ids == ["mac": "02:00:00:00:00:01", "cast": "demo-cast-0001", "mdns": "demo-box.local", "serial": "DEMO0001"])
        #expect(box.ip == "192.0.2.10")
        #expect(box.atv?.paired == true)
        #expect(opened.tvs[1].samsung == "12345678")
        #expect(opened.tvs[1].name == "Гостиная")
        #expect(opened.tvs[2].lg == "0123456789abcdef0123456789abcdef")
    }

    @Test func goesThereAndBack() throws {
        let one = try sealed(), two = try sealed()
        let opened = try KeyFile.open(one, passphrase: passphrase)
        #expect(opened == plain)
        #expect(one != two, "a new salt and nonce every time")
        let o = try fields(one)
        #expect(o["format"] as? String == "flingport-keys")
        #expect(o["v"] as? Int == 1)
        #expect(KeyFile.iterations == 600_000)
    }

    @Test func theSameLettersTypedAnotherWayOpenIt() throws {
        let file = try KeyFile.seal(plain, passphrase: "caf\u{E9} noir", iterations: 100_000)
        #expect(failure(file, "cafe\u{301} noir") == nil)
    }

    @Test func aWrongPassphraseIsRefused() throws {
        let file = try sealed()
        #expect(failure(file, "long enough?") == .wrongPassphraseOrChanged)
        #expect(failure(file, "") == .wrongPassphraseOrChanged)
    }

    @Test func aChangedFileIsRefused() throws {
        let o = try fields(try sealed())
        for index in [0, -1] {                              // the ciphertext, the tag
            var data = try #require(Data(base64Encoded: o["data"] as? String ?? ""))
            let i = index < 0 ? data.count - 1 : index
            data[i] ^= 1
            var t = o
            t["data"] = data.base64EncodedString()
            let file = try JSONSerialization.data(withJSONObject: t)
            #expect(failure(file) == .wrongPassphraseOrChanged)
        }
        var t = o
        t["iter"] = 100_001
        let file = try JSONSerialization.data(withJSONObject: t)
        #expect(failure(file) == .wrongPassphraseOrChanged)
    }

    @Test func whatIsntAKeyFileIsSaidSo() throws {
        #expect(throws: KeyFile.Failure.shortPassphrase) { try KeyFile.seal(plain, passphrase: "1234567") }
        #expect(failure(Data("hello".utf8)) == .notAKeyFile)
        #expect(failure(Data(count: KeyFile.maxFile + 1)) == .tooBig)
        let broken: [(String, Any)] = [("format", "x"), ("iter", 99_999), ("iter", 5_000_001), ("salt", "AAAA")]
        for (key, value) in broken {
            let file = try changed(key, value)
            #expect(failure(file) == .notAKeyFile)
        }
        let newer = try changed("v", 2), extra = try changed("later", true)
        #expect(failure(newer) == .newerVersion)
        #expect(failure(extra) == nil, "a field this version doesn't know")
    }

    @Test func aBrokenRecordIsLeftOutTheOthersStay() throws {
        let json = #"""
        {"new":1,"adb":[{"pkcs8":"AAAA"},7],
         "tvs":[5,{"ids":{"mac":"nonsense"},"samsung":{"token":"t"}},
                {"ip":"192.0.2.9","atv":{"cert":"AAAA","pkcs8":"AAAA","paired":true}},
                {"ids":{"mac":"AA-BB-CC-00-00-01","other":"x"},"samsung":{"token":"t2"}}]}
        """#
        let b = try KeyBundle(json: Data(json.utf8))
        #expect(b.adb.isEmpty)
        #expect(b.tvs.count == 1)
        #expect(b.tvs.first?.ids == ["mac": "aa:bb:cc:00:00:01"])
        #expect(b.tvs.first?.samsung == "t2")
        #expect(throws: KeyFile.Failure.notAKeyFile) { try KeyBundle(json: Data("[]".utf8)) }
    }

    @Test func keysChangeShapeWithoutChanging() throws {
        let b = try KeyBundle(json: Data(KeyVector.plain.utf8))
        let key = try #require(b.adb.first)
        let inner = try #require(RSAKeyDER.pkcs1(fromPKCS8: key))
        #expect(RSAKeyDER.pkcs8(fromPKCS1: inner) == key)
        #expect(RSAKeyDER.pkcs8(fromPEM: RSAKeyDER.pem(key, label: "PRIVATE KEY")) == key)
        #expect(RSAKeyDER.pkcs8(fromPEM: RSAKeyDER.pem(inner, label: "RSA PRIVATE KEY")) == key)
        #expect(RSAKeyDER.pkcs8(fromPEM: "nothing") == nil)
        #expect(RSAKeyDER.pkcs1(fromPKCS8: Data(key.prefix(40))) == nil)
        #expect(RSAKeyDER.pkcs1(fromPKCS8: Data()) == nil)
        let remote = try #require(b.tvs.first?.atv)
        let cert = try #require(remote.cert), own = try #require(remote.pkcs8)
        #expect(RSAKeyDER.match(certificate: cert, pkcs8: own))
        #expect(!RSAKeyDER.match(certificate: cert, pkcs8: key), "another key")
    }
}

// MARK: - who gets which secret

@Suite struct VaultBookTests {
    private let a = ["mac": "aa:bb:cc:00:00:01"]
    private let b = ["mac": "aa:bb:cc:00:00:02"]

    private func remoteTV(_ ip: String, ids: [String: String], name: String = "", cert: Data? = nil) -> VaultTV {
        var tv = VaultTV()
        tv.ids = ids
        tv.name = name
        tv.atv = VaultTV.Remote(cert: cert, pkcs8: cert, paired: true)
        tv.setAddress(ip)
        return tv
    }

    @Test func idsDecideStrongestFirst() {
        #expect(TVIDs.compare(a, a) == .same)
        #expect(TVIDs.compare(a, b) == .different)
        #expect(TVIDs.compare(a, [:]) == .unknown)
        #expect(TVIDs.compare(a, ["serial": "1"]) == .unknown)
        #expect(TVIDs.compare(["atv": "x", "mac": "1"], ["atv": "x", "mac": "2"]) == .same)
        #expect(TVIDs.clean("mac", "AA-BB-CC-00-00-01") == "aa:bb:cc:00:00:01")
        #expect(TVIDs.clean("mac", "02:00:00:00:00:00") == nil)
        #expect(TVIDs.clean("mac", "") == nil)
    }

    @Test func aSamsungIsFoundAtANewAddress() {
        var book = VaultBook()
        book.setSamsung("t1", ids: a, host: "192.0.2.10", name: "Bedroom")
        #expect(book.find(.samsung, ids: a, host: "192.0.2.77") == 0)
        book.learn(.samsung, asked: a, ids: a, host: "192.0.2.77", name: "Bedroom")
        #expect(book.tvs.map(\.ip) == ["192.0.2.77"])
    }

    @Test func anotherTVOnTheOldAddressGetsNothing() {
        var book = VaultBook()
        book.setSamsung("t1", ids: a, host: "192.0.2.10", name: "")
        #expect(book.find(.samsung, ids: b, host: "192.0.2.10") == nil)
        #expect(book.find(.lg, ids: [:], host: "192.0.2.10") == nil, "another maker's TV")
        book.setSamsung("t2", ids: b, host: "192.0.2.10", name: "")
        #expect(book.tvs.map(\.samsung) == ["t1", "t2"])
        #expect(book.tvs.map(\.ip) == [nil, "192.0.2.10"])

        book.setLG("k1", ids: ["upnp": "uuid:1"], host: "192.0.2.30", name: "")
        #expect(book.find(.lg, ids: ["upnp": "uuid:2"], host: "192.0.2.30") == nil)
    }

    @Test func theAddressIsAFallbackWhileNoIdIsKnown() {
        var book = VaultBook()
        book.setSamsung("t1", ids: [:], host: "192.0.2.10", name: "")
        #expect(book.find(.samsung, ids: a, host: "192.0.2.10") == 0)
        #expect(book.find(.samsung, ids: a, host: "192.0.2.11") == nil)
        book.learn(.samsung, asked: a, ids: a, host: "192.0.2.10", name: "")
        #expect(book.find(.samsung, ids: a, host: "192.0.2.11") == 0)
        #expect(book.find(.samsung, ids: b, host: "192.0.2.10") == nil)
    }

    @Test func aPairedAndroidTVIsRecognisedByItsCertificate() {
        var book = VaultBook()
        book.setPaired("192.0.2.10", true)
        book.sawRemote("192.0.2.10", ids: ["atv": "one"], accepted: true)
        #expect(book.tvs.map(\.ids) == [["atv": "one"]])
        // the router moved it
        book.sawRemote("192.0.2.77", ids: ["atv": "one"], accepted: false)
        #expect(book.pairedHosts == ["192.0.2.77"])
        // its address over Tailscale is one more, not a move
        book.setPaired("100.64.0.5", true)
        book.sawRemote("100.64.0.5", ids: ["atv": "one"], accepted: true)
        #expect(book.tvs.count == 1)
        #expect(book.pairedHosts == ["192.0.2.77", "100.64.0.5"])
    }

    @Test func anotherAndroidTVOnTheOldAddressIsNotPaired() {
        var book = VaultBook()
        book.tvs = [remoteTV("192.0.2.10", ids: ["atv": "one"])]
        book.sawRemote("192.0.2.10", ids: ["atv": "two"], accepted: false)
        #expect(book.pairedHosts.isEmpty)
        #expect(book.tvs.first?.atv?.paired == true, "kept for where it went")
        book.sawRemote("192.0.2.20", ids: ["atv": "one"], accepted: false)
        #expect(book.pairedHosts == ["192.0.2.20"])
    }

    @Test func aRefusalTeachesNothing() {
        var book = VaultBook()
        book.setPaired("192.0.2.10", true)
        book.sawRemote("192.0.2.10", ids: ["atv": "any"], accepted: false)
        #expect(book.tvs.map(\.ids) == [[:]])
        #expect(book.pairedHosts == ["192.0.2.10"])
    }

    @Test func twoPairedTVsThatChangedPlaces() {
        var book = VaultBook()
        book.tvs = [remoteTV("192.0.2.10", ids: ["atv": "one"]), remoteTV("192.0.2.20", ids: ["atv": "two"])]
        book.sawRemote("192.0.2.10", ids: ["atv": "two"], accepted: true)
        #expect(book.tvs.map(\.ip) == [nil, "192.0.2.10"])
        book.sawRemote("192.0.2.20", ids: ["atv": "one"], accepted: true)
        #expect(book.tvs.map(\.ip) == ["192.0.2.20", "192.0.2.10"])
    }

    @Test func aMoveTakesTheImportedCertificateAlong() {
        var book = VaultBook()
        book.tvs = [remoteTV("192.0.2.10", ids: a, cert: Data([1]))]
        book.move(from: "192.0.2.10", to: "192.0.2.77")
        #expect(book.importedRemote("192.0.2.77")?.cert == Data([1]))
        #expect(book.importedRemote("192.0.2.10")?.cert == nil)
        #expect(book.pairedHosts == ["192.0.2.77"])
        // known elsewhere by another of its MACs, but it took the certificate kept for it alone
        book.sawRemote("192.0.2.77", ids: ["atv": "x", "mac": "aa:bb:cc:00:00:09"], accepted: true)
        #expect(book.tvs.count == 1)
        #expect(book.tvs.first?.ids["atv"] == "x")
        // paired with a code from here: this Mac's own certificate from now on
        book.pairedHere("192.0.2.77")
        #expect(book.importedRemote("192.0.2.77")?.cert == nil)
        #expect(book.pairedHosts == ["192.0.2.77"])
    }

    @Test func aDoubtedAddressDoesntUnpairAKnownTV() {
        var book = VaultBook()
        book.tvs = [remoteTV("192.0.2.10", ids: ["atv": "one"]), remoteTV("192.0.2.20", ids: [:])]
        book.doubt("192.0.2.10")
        book.doubt("192.0.2.20")
        #expect(book.pairedHosts.isEmpty)
        book.sawRemote("192.0.2.77", ids: ["atv": "one"], accepted: false)
        #expect(book.pairedHosts == ["192.0.2.77"], "recognised at its new address")
        book.sawRemote("192.0.2.20", ids: ["atv": "two"], accepted: true)
        #expect(book.pairedHosts == ["192.0.2.77", "192.0.2.20"], "it took this Mac after all")
    }

    // MARK: import

    @Test func anImportAsksBeforeReplacing() {
        var file = VaultTV()
        file.ids = a
        file.samsung = "theirs"
        var book = VaultBook()
        book.setSamsung("mine", ids: a, host: "192.0.2.10", name: "Bedroom")
        let question = [VaultBook.Conflict(tv: "Bedroom", secret: .samsung)]

        let kept = book.merge([file], ownCert: nil, replace: false)
        #expect(kept == question)
        #expect(book.tvs.map(\.samsung) == ["mine"])
        book.merge([file], ownCert: nil, replace: true)
        #expect(book.tvs.map(\.samsung) == ["theirs"])
        #expect(book.tvs.map(\.ip) == ["192.0.2.10"])
        let again = book.merge([file], ownCert: nil, replace: false)
        #expect(again.isEmpty, "the same secret is no question")
    }

    @Test func anImportedRemoteAsksOverAPairingFromHere() {
        let file = remoteTV("192.0.2.10", ids: a, cert: Data([1]))
        var book = VaultBook()
        book.tvs = [remoteTV("192.0.2.10", ids: a, name: "Box")]
        let asked = book.merge([file], ownCert: Data([9]), replace: false)
        #expect(asked == [VaultBook.Conflict(tv: "Box", secret: .remote)])
        #expect(book.importedRemote("192.0.2.10")?.cert == nil)
        book.merge([file], ownCert: Data([9]), replace: true)
        #expect(book.importedRemote("192.0.2.10")?.cert == Data([1]))
    }

    @Test func aFileFromThisMacBringsNoSecondCertificate() {
        var book = VaultBook()
        let asked = book.merge([remoteTV("192.0.2.10", ids: a, cert: Data([1]))], ownCert: Data([1]), replace: false)
        #expect(asked.isEmpty)
        #expect(book.pairedHosts == ["192.0.2.10"])
        #expect(book.importedRemote("192.0.2.10")?.cert == nil)
    }

    @Test func anOldFileDoesntTakeAnotherTVsAddress() {
        var book = VaultBook()
        book.tvs = [remoteTV("192.0.2.10", ids: b)]
        let asked = book.merge([remoteTV("192.0.2.10", ids: a, cert: Data([1]))], ownCert: nil, replace: false)
        #expect(asked.isEmpty)
        #expect(book.tvs.map(\.ip) == ["192.0.2.10", nil])
    }
}
