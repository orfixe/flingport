// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Files only this user can read: made that way from the start, then moved into place.
enum OwnerOnly {
    static func makeDirectory(_ url: URL) throws {
        let mode: [FileAttributeKey: Any] = [.posixPermissions: 0o700]
        try FileManager.default.createDirectory(at: url, withIntermediateDirectories: true, attributes: mode)
        try FileManager.default.setAttributes(mode, ofItemAtPath: url.path)
    }

    static func write(_ data: Data, to url: URL) throws {
        let tmp = url.deletingLastPathComponent().appendingPathComponent(".\(UUID().uuidString).tmp")
        let mode: [FileAttributeKey: Any] = [.posixPermissions: 0o600]
        guard FileManager.default.createFile(atPath: tmp.path, contents: data, attributes: mode),
              rename(tmp.path, url.path) == 0 else {
            try? FileManager.default.removeItem(at: tmp)
            throw CocoaError(.fileWriteUnknown)
        }
    }
}

/// Port: the keys this Mac got from its TVs, in FlingPort's own folder: pair once, and neither a new
/// address nor a reinstall asks again. Which TV gets what: `VaultBook`.
///
/// `~/Library/Application Support/Fling Port/keys` (0700): `vault.json` (TVs, Samsung tokens, LG
/// keys, imported certificates), `atv-identity.p12` (this Mac's certificate), `adb/*.adb_key`; all 0600.
/// Not the Keychain: the app has no Apple team id, so macOS would ask "allow access?" again
/// after an update. The files are safe from other users of this Mac, and at rest by FileVault; not
/// from a program running as this user (as ~/.android/adbkey and ~/.ssh).
public final class KeyVault: @unchecked Sendable {
    /// Only inside the real app: test runs must not read or write the user's keys.
    public static let standard: KeyVault? = {
        guard Bundle.main.bundleURL.pathExtension == "app" else { return nil }
        let vault = KeyVault(directory: defaultDirectory)
        vault.migrate(from: LegacyKeys())
        return vault
    }()

    public static let defaultDirectory = FileManager.default
        .urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        .appendingPathComponent("Fling Port/keys", isDirectory: true)

    public let directory: URL
    private let lock = NSLock()
    private var book = VaultBook()
    private var _unreadable = false
    private var _saveFailed = false
    private var probedAt: [String: Date] = [:]
    /// Reads the ids of the TV at an address (tests put their own here).
    var probe: (@Sendable (String) async -> [String: String]?)?

    private var file: URL { directory.appendingPathComponent("vault.json") }
    public var adbDirectory: URL { directory.appendingPathComponent("adb", isDirectory: true) }

    public init(directory: URL) {
        self.directory = directory
        try? OwnerOnly.makeDirectory(directory)
        guard FileManager.default.fileExists(atPath: file.path) else { return }
        if let data = try? Data(contentsOf: file), let read = try? JSONDecoder().decode(VaultBook.self, from: data), read.v == 1 {
            book = read
            for i in book.tvs.indices { book.tvs[i].settleHome() }
        } else {
            _unreadable = true
            ATVLog.shared.log("keys", "vault.json can't be read; kept as it is")
        }
    }

    /// vault.json is there but can't be read. It is kept; what is learnt now lives until FlingPort quits.
    public var unreadable: Bool { locked { _unreadable } }
    /// The last change didn't reach the disk.
    public var saveFailed: Bool { locked { _saveFailed } }
    public var tvs: [VaultTV] { locked { book.tvs.filter(\.holdsSomething) } }

    private func locked<T>(_ body: () throws -> T) rethrows -> T {
        lock.lock()
        defer { lock.unlock() }
        return try body()
    }

    @discardableResult
    func change<T>(_ body: (inout VaultBook) -> T) -> T {
        locked {
            let before = book
            let result = body(&book)
            if book != before || _saveFailed { save() }
            return result
        }
    }

    /// Under the lock.
    private func save() {
        guard !_unreadable else { return }
        let enc = JSONEncoder()
        enc.outputFormatting = [.prettyPrinted, .sortedKeys]
        do {
            try OwnerOnly.makeDirectory(directory)
            try OwnerOnly.write(try enc.encode(book), to: file)
            _saveFailed = false
        } catch {
            _saveFailed = true
            ATVLog.shared.log("keys", "vault.json wasn't saved: \(error)")
        }
    }

    // MARK: - first run, repair

    func migrate(from old: LegacyKeys) {
        old.copyIdentity(to: directory)
        let due = locked { !_unreadable && !book.migrated }
        guard due else { return }
        let copied = old.tvs()
        change { b in
            b.merge(copied, ownCert: nil, replace: false)
            b.migrated = true
        }
        ATVLog.shared.log("keys", "copied the keys of \(copied.count) TVs into the vault")
    }

    /// The unreadable file is set aside (not deleted) and the vault starts from the keys kept before it.
    public func repair() { repair(from: LegacyKeys()) }

    func repair(from old: LegacyKeys) {
        let aside = locked { () -> Bool in
            guard _unreadable else { return false }
            let to = directory.appendingPathComponent("vault-unreadable-\(Int(Date().timeIntervalSince1970)).json")
            guard (try? FileManager.default.moveItem(at: file, to: to)) != nil else { return false }
            _unreadable = false
            return true
        }
        if aside { migrate(from: old) }
    }

    // MARK: - Samsung, LG

    /// The token, if it may be sent to the TV at `ip` (TVPin.swift).
    public func samsungToken(mac: String, ip: String) -> String? { samsungKept(mac: mac, ip: ip).key }

    func samsungKept(mac: String, ip: String) -> KeptTVKey {
        locked { book.kept(.samsung, ids: TVIDs.of(mac: mac), host: ip) }
    }

    /// `pin`: the certificate the TV showed (`TVPin`), "" when there was none.
    public func setSamsungToken(_ token: String, mac: String, ip: String, name: String, pin: String = "") {
        change { $0.setSamsung(token, ids: TVIDs.of(mac: mac), host: ip, name: name, pin: pin) }
    }

    /// The TV let this Mac in; `sent`: with the token kept for it.
    public func samsungAccepted(mac: String, ip: String, name: String, pin: String = "", sent: Bool = true) {
        let ids = TVIDs.of(mac: mac)
        change {
            if sent { $0.took(.samsung, asked: ids, host: ip, pin: pin) }
            $0.learn(.samsung, asked: ids, ids: ids, host: ip, name: name)
        }
    }

    /// An LG is asked for by its UPnP id and address only: its MAC is what the TV says about itself
    /// (see `NetTVProto.webosKeyIDs`).
    func lgKey(_ tv: NetTV) -> String? { lgKept(tv).key }

    func lgKept(_ tv: NetTV) -> KeptTVKey { locked { book.kept(.lg, ids: TVIDs.of(upnp: tv.uuid), host: tv.ip) } }

    func setLGKey(_ key: String, _ tv: NetTV, pin: String = "") {
        change { $0.setLG(key, ids: TVIDs.of(mac: tv.mac, upnp: tv.uuid), host: tv.ip, name: tv.name, pin: pin) }
    }

    /// The LG took the key it was sent.
    func lgTook(_ tv: NetTV, pin: String) {
        change { $0.took(.lg, asked: TVIDs.of(upnp: tv.uuid), host: tv.ip, pin: pin) }
    }

    /// A search, or the TV itself, told more about an LG.
    func learnLG(_ tv: NetTV) {
        let asked = TVIDs.of(upnp: tv.uuid)
        change { $0.learn(.lg, asked: asked, ids: TVIDs.of(mac: tv.mac, upnp: tv.uuid), host: tv.ip, name: tv.name) }
    }

    /// The LG keys as `BehindBox` takes them: each TV's under the ids it is looked up by, only of the TVs that would
    /// let this Mac in without asking.
    func webosKeys(_ known: [NetTV]) -> [String: String] {
        var out: [String: String] = [:]
        for tv in known where tv.kind == .webos {
            guard let key = lgKey(tv) else { continue }
            for id in NetTVProto.webosKeyIDs(tv) { out[id] = key }
        }
        return out
    }

    // MARK: - the Android TV remote (through ATVCertificateStore)

    func pairedHosts() -> [String] { locked { book.pairedHosts } }
    func hasDroppedMark(_ host: String) -> Bool { locked { book.hasDroppedMark(host) } }
    func importedRemote(_ host: String) -> (cert: Data, pkcs8: Data)? { locked { book.importedRemote(host) } }
    func setPaired(_ host: String, _ paired: Bool) { change { $0.setPaired(host, paired) } }
    func move(from old: String, to new: String) { change { $0.move(from: old, to: new) } }
    func doubt(_ host: String) { change { $0.doubt(host) } }
    func pairedHere(_ host: String) { change { $0.pairedHere(host) } }

    func sawRemote(_ host: String, ids: [String: String], accepted: Bool) {
        change { $0.sawRemote(host, ids: ids, accepted: accepted) }
    }

    /// Worth asking the TV at this new address who it is: a paired TV that can be recognised is
    /// known, and this address wasn't asked in the last minute.
    func mayProbe(_ host: String, now: Date = Date()) -> Bool {
        locked {
            guard book.tvs.contains(where: { $0.atv?.paired == true && !$0.ids.isEmpty }) else { return false }
            if let at = probedAt[host], now.timeIntervalSince(at) < 60 { return false }
            probedAt[host] = now
            return true
        }
    }

    // MARK: - the list

    /// Names for TVs kept by address alone.
    func fillNames(_ devices: [DeviceInfo]) {
        change { b in
            for i in b.tvs.indices where b.tvs[i].name.isEmpty {
                let at = b.tvs[i].addresses
                if let d = devices.first(where: { at.contains($0.ip) }) { b.tvs[i].name = d.name }
            }
        }
    }

    /// Forgets one TV, in the places its keys were copied from too.
    public func forget(_ id: UUID) { forget(id, old: LegacyKeys()) }

    func forget(_ id: UUID, old: LegacyKeys) {
        guard let tv = locked({ book.tvs.first { $0.id == id } }) else { return }
        change { b in b.tvs.removeAll { $0.id == id } }
        old.forget(tv)
    }
}
