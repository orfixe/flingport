// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
//
// Port: the key vault on disk (Sources/FlingKit/Keys) — the copy of the old keys, repair, export and
// import, the remote. Temporary folders and UserDefaults suites only. The file format and the
// rules of who gets what: KeyFileTests.swift.
import Foundation
import Security
import Testing
@testable import FlingKit

// MARK: - helpers

private func temporaryFolder() -> URL {
    FileManager.default.temporaryDirectory
        .appendingPathComponent("fling-keys-tests-\(UUID().uuidString)", isDirectory: true)
}

private func withFolder(_ body: (URL) throws -> Void) throws {
    let dir = temporaryFolder()
    try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
    defer { try? FileManager.default.removeItem(at: dir) }
    try body(dir)
}

private func withDefaults(_ body: (UserDefaults) throws -> Void) throws {
    let name = "fling.keys.tests.\(UUID().uuidString)"
    let d = try #require(UserDefaults(suiteName: name))
    defer { d.removePersistentDomain(forName: name) }
    try body(d)
}

private func mode(_ url: URL) throws -> Int {
    let a = try FileManager.default.attributesOfItem(atPath: url.path)
    return (a[.posixPermissions] as? NSNumber)?.intValue ?? 0
}

private func pairedTV(_ ip: String, atv: String) -> VaultTV {
    var tv = VaultTV()
    tv.ids = ["atv": atv]
    tv.atv = VaultTV.Remote(paired: true)
    tv.setAddress(ip)
    return tv
}

private struct Silent: ProcessRunning {
    func run(_ executable: String, _ args: [String]) throws -> String { "" }
}

// MARK: - the vault on disk

@Suite struct KeyVaultTests {

    @Test func isKeptForThisUserOnly() throws {
        try withFolder { dir in
            let folder = dir.appendingPathComponent("keys", isDirectory: true)
            let vault = KeyVault(directory: folder)
            vault.setSamsungToken("t1", mac: "AA:BB:CC:00:00:01", ip: "192.0.2.10", name: "Bedroom")
            let folderMode = try mode(folder), fileMode = try mode(folder.appendingPathComponent("vault.json"))
            #expect(folderMode == 0o700)
            #expect(fileMode == 0o600)
            let again = KeyVault(directory: folder)
            #expect(again.samsungToken(mac: "aa-bb-cc-00-00-01", ip: "192.0.2.10") == "t1")
            #expect(again.samsungToken(mac: "aa-bb-cc-00-00-01", ip: "192.0.2.99") == nil, "it may be anybody with that MAC")
            #expect(again.samsungKept(mac: "aa-bb-cc-00-00-01", ip: "192.0.2.99").heldBack)
            #expect(again.samsungToken(mac: "aa:bb:cc:00:00:02", ip: "192.0.2.10") == nil)
        }
    }

    @Test func anUnreadableFileIsKeptAndCanBeRepaired() throws {
        try withFolder { dir in
            try withDefaults { d in
                d.set(["192.0.2.10": "old"], forKey: LegacyKeys.samsungTokens)
                let old = LegacyKeys(defaults: d, atvDirectory: dir.appendingPathComponent("old"))
                let file = dir.appendingPathComponent("vault.json")
                let broken = Data("{ broken".utf8)
                try broken.write(to: file)
                let vault = KeyVault(directory: dir)
                vault.migrate(from: old)
                #expect(vault.unreadable)
                vault.setSamsungToken("new", mac: "", ip: "192.0.2.20", name: "")
                let untouched = try Data(contentsOf: file)
                #expect(untouched == broken, "never written over")

                vault.repair(from: old)
                #expect(!vault.unreadable)
                let names = try FileManager.default.contentsOfDirectory(atPath: dir.path)
                let aside = try #require(names.first { $0.hasPrefix("vault-unreadable-") })
                let kept = try Data(contentsOf: dir.appendingPathComponent(aside))
                #expect(kept == broken)
                let again = KeyVault(directory: dir)
                #expect(again.samsungToken(mac: "", ip: "192.0.2.10") == "old")
                #expect(again.samsungToken(mac: "", ip: "192.0.2.20") == "new")
            }
        }
    }

    @Test func theOldKeysAreCopiedOnceAndStay() throws {
        try withFolder { dir in
            try withDefaults { d in
                let oldDir = dir.appendingPathComponent("Fling"), keys = dir.appendingPathComponent("keys")
                try FileManager.default.createDirectory(at: oldDir, withIntermediateDirectories: true)
                let p12 = Data("p12".utf8), der = Data("der".utf8)
                try p12.write(to: oldDir.appendingPathComponent("atv-identity.p12"))
                try der.write(to: oldDir.appendingPathComponent("atv-client-cert.der"))
                let hosts = try JSONEncoder().encode(["192.0.2.10"])
                try hosts.write(to: oldDir.appendingPathComponent("atv-paired-hosts.json"))
                let box = DeviceInfo(ip: "192.0.2.10", name: "Demo Box", model: "")
                DeviceMemory(defaults: d).save(selected: nil, known: [box])

                let samsung = SamsungTV(ip: "192.0.2.20", name: "Bedroom", model: "", mac: "AA:BB:CC:00:00:01")
                d.set(try JSONEncoder().encode([samsung]), forKey: LegacyKeys.samsungTVs)
                d.set(["AA:BB:CC:00:00:01": "t1", "192.0.2.21": "t2"], forKey: LegacyKeys.samsungTokens)

                var lg = NetTV(kind: .webos, ip: "192.0.2.30", name: "Kitchen", model: "LG")
                lg.uuid = "uuid:1"
                var tookItsAddress = NetTV(kind: .webos, ip: "192.0.2.31", name: "Hall", model: "LG")
                tookItsAddress.uuid = "uuid:2"
                d.set(try JSONEncoder().encode([lg, tookItsAddress]), forKey: LegacyKeys.netTVs)
                d.set(["uuid:1": "k1", "192.0.2.30": "k1", "192.0.2.31": "k1"], forKey: LegacyKeys.webosKeys)

                let old = LegacyKeys(defaults: d, atvDirectory: oldDir)
                let vault = KeyVault(directory: keys)
                vault.migrate(from: old)

                // the very same certificate: the TVs know this Mac by it
                let newP12 = try Data(contentsOf: keys.appendingPathComponent("atv-identity.p12"))
                let newDER = try Data(contentsOf: keys.appendingPathComponent("atv-client-cert.der"))
                #expect(newP12 == p12)
                #expect(newDER == der)
                #expect(vault.pairedHosts() == ["192.0.2.10"])
                #expect(vault.tvs.first { $0.atv != nil }?.name == "Demo Box")
                #expect(vault.samsungToken(mac: samsung.mac, ip: samsung.ip) == "t1")
                #expect(vault.samsungToken(mac: samsung.mac, ip: "192.0.2.99") == nil)
                #expect(vault.samsungToken(mac: "", ip: "192.0.2.21") == "t2")
                #expect(vault.lgKey(lg) == "k1")
                #expect(vault.lgKey(tookItsAddress) == nil, "the first LG's key, left under an address")
                #expect(vault.tvs.count == 4)

                // nothing old is gone
                #expect(d.dictionary(forKey: LegacyKeys.samsungTokens)?.count == 2)
                #expect(d.dictionary(forKey: LegacyKeys.webosKeys)?.count == 3)
                let oldHosts = try Data(contentsOf: oldDir.appendingPathComponent("atv-paired-hosts.json"))
                #expect(oldHosts == hosts)

                // forgotten is forgotten, at the next start too
                let bedroom = try #require(vault.tvs.first { $0.samsung == "t1" })
                vault.forget(bedroom.id, old: old)
                let left = d.dictionary(forKey: LegacyKeys.samsungTokens) as? [String: String]
                #expect(left == ["192.0.2.21": "t2"])
                let next = KeyVault(directory: keys)
                next.migrate(from: old)
                #expect(next.tvs.count == 3)
                #expect(next.samsungToken(mac: samsung.mac, ip: samsung.ip) == nil)
            }
        }
    }

    @MainActor @Test func anLGKeepsItsKeyInTheVault() throws {
        let dir = temporaryFolder()
        defer { try? FileManager.default.removeItem(at: dir) }
        let name = "fling.keys.tests.\(UUID().uuidString)"
        let d = try #require(UserDefaults(suiteName: name))
        defer { d.removePersistentDomain(forName: name) }
        let vault = KeyVault(directory: dir)
        let hub = NetTVHub(defaults: d, vault: vault)
        let byIP = NetTV(kind: .webos, ip: "192.0.2.30", name: "LG", model: "LG")
        vault.setLGKey("k1", byIP)
        var found = byIP
        found.uuid = "uuid:1"
        hub.remember([found])                               // a search told its id
        var moved = found
        moved.ip = "192.0.2.77"
        #expect(vault.webosKeys([found]) == ["uuid:1": "k1", "192.0.2.30": "k1"])
        #expect(vault.lgKey(moved) == nil && vault.lgKept(moved).heldBack, "it asks once more there")
        hub.remember([moved])                               // a search moves the record, not the permission
        #expect(vault.tvs.first?.ip == "192.0.2.77")
        #expect(vault.lgKey(moved) == nil && vault.webosKeys([moved]).isEmpty)
        vault.setLGKey("k2", moved)
        #expect(vault.webosKeys([moved]) == ["uuid:1": "k2", "192.0.2.77": "k2"])
        #expect(vault.tvs.count == 1)
        var other = moved                                   // another LG at that address
        other.uuid = "uuid:2"
        #expect(vault.lgKey(other) == nil)
    }

    @Test func theSamsungRemoteReadsTheVault() throws {
        try withFolder { dir in
            let tokens = VaultSamsungTokens(KeyVault(directory: dir))
            var tv = SamsungTV(ip: "192.0.2.20", name: "Bedroom", model: "", mac: "")
            tokens.accepted(tv, token: "t1")
            #expect(tokens.token(for: "192.0.2.20") == "t1")
            tv.mac = "AA:BB:CC:00:00:01"                    // it told its MAC since
            #expect(tokens.token(for: tv) == "t1")
            tokens.accepted(tv, token: nil)
            #expect(tokens.token(for: tv.tokenKey) == nil, "a MAC alone doesn't say where it would go")
            tv.ip = "192.0.2.77"
            #expect(tokens.token(for: tv) == nil)
            #expect(tokens.kept(for: tv).heldBack)
        }
    }

    // MARK: ADB

    @Test func theADBKeyIsCopiedAndOffered() throws {
        try withFolder { dir in
            let bundle = try KeyBundle(json: Data(KeyVector.plain.utf8))
            let key = try #require(bundle.adb.first)
            let source = dir.appendingPathComponent("adbkey")
            let text = Data(RSAKeyDER.pem(key, label: "PRIVATE KEY").utf8)
            try text.write(to: source)
            let vault = KeyVault(directory: dir.appendingPathComponent("keys"))
            vault.copyADBKey(from: dir.appendingPathComponent("missing"))
            #expect(vault.adbKeys().isEmpty)
            vault.copyADBKey(from: source)
            vault.copyADBKey(from: source)
            #expect(vault.adbKeys() == [key])
            let after = try Data(contentsOf: source)
            #expect(after == text)
            let files = try FileManager.default.contentsOfDirectory(at: vault.adbDirectory, includingPropertiesForKeys: nil)
            #expect(files.count == 1)
            for f in files {
                let m = try mode(f)
                #expect(m == 0o600)
            }
            #expect(KeyVault.vendorKeys(nil, adding: "/k") == "/k")
            #expect(KeyVault.vendorKeys("/mine:/k", adding: "/k") == "/mine:/k")
            #expect(KeyVault.vendorKeys("/mine", adding: "/k") == "/mine:/k")
        }
    }

    /// `offerADBKeys` relies on it: a program started later gets what `setenv` set.
    @Test func startedProgramsInheritTheEnvironment() throws {
        let name = "FLING_KEYS_TEST_\(UUID().uuidString.prefix(8))"
        setenv(name, "seen", 1)
        defer { unsetenv(name) }
        let r = try SystemProcessRunner().run("/bin/sh", ["-c", "printf %s \"$\(name)\""], timeout: 10)
        #expect(r.stdout == "seen")
    }
}

// MARK: - this Mac's certificate (the real openssl and Security)

@Suite(.serialized) struct KeyVaultIdentityTests {
    private func certificate(_ identity: SecIdentity) throws -> Data {
        var found: SecCertificate?
        let status = SecIdentityCopyCertificate(identity, &found)
        #expect(status == errSecSuccess)
        let cert = try #require(found)
        return SecCertificateCopyData(cert) as Data
    }

    @Test func exportsToAnotherMacAndBack() throws {
        try withFolder { dir in
            let vault = KeyVault(directory: dir.appendingPathComponent("a"))
            let store = ATVCertificateStore(directory: vault.directory, vault: vault)
            let mine = try certificate(try store.loadIdentity())
            store.recordPairedHost("192.0.2.10")
            vault.sawRemote("192.0.2.10", ids: ["atv": "one"], accepted: true)
            vault.setSamsungToken("t1", mac: "aa:bb:cc:00:00:01", ip: "192.0.2.20", name: "Bedroom")
            let file = try vault.export(passphrase: "long enough", store: store, iterations: 100_000)

            let other = KeyVault(directory: dir.appendingPathComponent("b"))
            let otherStore = ATVCertificateStore(directory: other.directory, vault: other)
            let bundle = try KeyVault.read(file, passphrase: "long enough")
            #expect(other.differing(bundle, store: otherStore).isEmpty)
            #expect(other.tvs.isEmpty, "asking changes nothing")
            let taken = try other.take(bundle, replace: false, store: otherStore)
            #expect(taken.tvs == 2)
            // the TV is spoken to with the certificate it knows, without one of this Mac's own
            #expect(otherStore.hasIdentity(for: "192.0.2.10"))
            #expect(!otherStore.identityExists)
            let used = try certificate(try otherStore.loadIdentity(for: "192.0.2.10"))
            #expect(used == mine)
            #expect(other.samsungToken(mac: "aa:bb:cc:00:00:01", ip: "192.0.2.20") == "t1")
            #expect(other.samsungToken(mac: "aa:bb:cc:00:00:01", ip: "") == nil)
            // a TV that isn't from the file gets that Mac's own
            let own = try certificate(try otherStore.loadIdentity(for: "192.0.2.99"))
            #expect(own != mine)

            // and home again: nothing differs, nothing is stored twice
            let back = try vault.take(bundle, replace: false, store: store)
            #expect(back.differing.isEmpty)
            #expect(vault.importedRemote("192.0.2.10")?.cert == nil)
            #expect(vault.tvs.count == 2)
        }
    }

    @Test func aLostCertificateCopyIsNotANewIdentity() throws {
        try withFolder { dir in
            _ = try ATVCertificateStore(directory: dir).loadIdentity()
            let der = dir.appendingPathComponent("atv-client-cert.der")
            let p12 = dir.appendingPathComponent("atv-identity.p12")
            let cert = try Data(contentsOf: der), key = try Data(contentsOf: p12)
            try FileManager.default.removeItem(at: der)
            _ = try ATVCertificateStore(directory: dir).loadIdentity()
            let certAfter = try Data(contentsOf: der), keyAfter = try Data(contentsOf: p12)
            #expect(certAfter == cert)
            #expect(keyAfter == key)
        }
    }

    @Test func anUnreadableIdentityIsKeptAside() throws {
        try withFolder { dir in
            let oldDir = dir.appendingPathComponent("old"), now = dir.appendingPathComponent("now")
            _ = try ATVCertificateStore(directory: oldDir).loadIdentity()
            let good = try Data(contentsOf: oldDir.appendingPathComponent("atv-identity.p12"))
            let store = ATVCertificateStore(directory: now, vault: KeyVault(directory: now))
            let file = now.appendingPathComponent("atv-identity.p12"), broken = Data("broken".utf8)
            try broken.write(to: file)
            try broken.write(to: now.appendingPathComponent("atv-client-cert.der"))
            #expect(store.identityUnreadable)
            let untouched = try Data(contentsOf: file)
            #expect(untouched == broken, "reading never replaces it")
            try withDefaults { d in store.repairIdentity(from: LegacyKeys(defaults: d, atvDirectory: oldDir)) }
            let restored = try Data(contentsOf: file)
            #expect(restored == good)
            #expect(!store.identityUnreadable)
            let names = try FileManager.default.contentsOfDirectory(atPath: now.path)
            #expect(names.filter { $0.hasPrefix("unreadable-") }.count == 2)
        }
    }

    @Test func aTVsCertificateTellsWhoItIs() throws {
        let bundle = try KeyBundle(json: Data(KeyVector.plain.utf8))
        let cert = try #require(bundle.tvs.first?.atv?.cert)
        #expect(ATVCertificateStore.ids(ofTV: cert)["atv"]?.count == 64)
        #expect(ATVCertificateStore.ids(ofTV: Data([1, 2])).isEmpty)
        let name = "atvremote/demo/demo/Demo Box/"
        #expect(ATVCertificateStore.macInName(name + "AA:BB:CC:00:00:01") == "aa:bb:cc:00:00:01")
        #expect(ATVCertificateStore.macInName(name + "02:00:00:00:00:00") == nil)
        #expect(ATVCertificateStore.macInName("Demo Box") == nil)
    }
}

// MARK: - the remote

/// A TV that shows `certificate` and refuses this Mac.
private final class RefusingTV: ATVTransporting, @unchecked Sendable {
    let serverCertificateDER: Data?
    init(_ certificate: Data) { serverCertificateDER = certificate }
    func start() async throws { throw ATVError.tlsHandshakeFailed("-9825") }
    func send(_ message: Data) async throws {}
    func receiveMessage() async throws -> Data { throw ATVError.connectionClosed }
    func cancel() {}
}

@Suite struct KeyVaultRemoteTests {
    private func pairedStore(_ dir: URL, _ tv: VaultTV) throws -> (KeyVault, ATVCertificateStore) {
        let vault = KeyVault(directory: dir)
        vault.change { $0.tvs = [tv] }
        // only their being there counts: no TLS in these tests
        try Data().write(to: dir.appendingPathComponent("atv-identity.p12"))
        try Data().write(to: dir.appendingPathComponent("atv-client-cert.der"))
        return (vault, ATVCertificateStore(directory: dir, vault: vault))
    }

    @Test func anotherTVAtTheAddressEndsThePairingThereAtOnce() async throws {
        let dir = temporaryFolder()
        defer { try? FileManager.default.removeItem(at: dir) }
        let (vault, store) = try pairedStore(dir, pairedTV("192.0.2.10", atv: "one"))
        let bundle = try KeyBundle(json: Data(KeyVector.plain.utf8))
        let cert = try #require(bundle.tvs.first?.atv?.cert)
        let client = ATVRemoteClient(store: store, transportFactory: { _, _ in RefusingTV(cert) })
        let atv = AndroidTVRemote(store: store, remote: client, retryWaits: [30], refusalMemory: 60)
        await #expect(throws: ATVError.notPaired) { try await atv.connect(host: "192.0.2.10") }
        #expect(!atv.hasPairing(host: "192.0.2.10"))
        #expect(vault.tvs.first?.atv?.paired == true, "kept for where the TV went")
    }

    /// The TV search saw the chosen TV at a new address: an imported certificate goes along.
    @Test func aMovedPairingKeepsItsCertificate() async throws {
        let dir = temporaryFolder()
        defer { try? FileManager.default.removeItem(at: dir) }
        var tv = pairedTV("192.0.2.10", atv: "one")
        tv.atv = VaultTV.Remote(cert: Data([1]), pkcs8: Data([2]), paired: true)
        let (vault, store) = try pairedStore(dir, tv)
        let atv = AndroidTVRemote(store: store)
        await atv.movePairing(from: "192.0.2.10", to: "192.0.2.77")
        #expect(vault.importedRemote("192.0.2.77")?.cert == Data([1]))
        #expect(atv.hasPairing(host: "192.0.2.77"))
        #expect(!atv.hasPairing(host: "192.0.2.10"))
        await atv.doubtPairing(host: "192.0.2.77")
        #expect(!atv.hasPairing(host: "192.0.2.77"))
        #expect(vault.tvs.first?.atv?.paired == true)
    }

    @MainActor @Test func aMovedTVIsFollowed() async throws {
        let dir = temporaryFolder()
        defer { try? FileManager.default.removeItem(at: dir) }
        let (vault, store) = try pairedStore(dir, pairedTV("192.0.2.10", atv: "one"))
        vault.probe = { host in ["atv": host == "192.0.2.77" ? "one" : "two"] }
        let state = AppState(catt: nil, browsers: BrowserReader(runner: Silent()), atv: AndroidTVRemote(store: store))

        state.selectedDevice = DeviceInfo(ip: "192.0.2.88", name: "Another", model: "")
        state.keysChanged()
        try await Task.sleep(for: .milliseconds(200))
        #expect(!state.tvPaired)
        #expect(vault.pairedHosts() == ["192.0.2.10"])
        #expect(!vault.mayProbe("192.0.2.88"), "asked less than a minute ago")

        state.selectedDevice = DeviceInfo(ip: "192.0.2.77", name: "Demo Box", model: "")
        state.keysChanged()
        for _ in 0..<100 where !state.tvPaired { try await Task.sleep(for: .milliseconds(20)) }
        #expect(state.tvPaired)
        #expect(vault.pairedHosts() == ["192.0.2.77"])
    }
}
