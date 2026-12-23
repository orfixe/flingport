// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// The rules of the vault, without files: who is who, and whose secret may go where.
/// A TV is found by its ids; its last address is only a fallback, and never when the ids say that
/// another TV is there now.
struct VaultBook: Codable, Equatable, Sendable {
    var v = 1
    /// The keys kept before the vault have been copied in (once: a forgotten TV doesn't come back).
    var migrated = false
    var tvs: [VaultTV] = []

    /// The record holding `secret` for the TV with these ids at this address.
    func find(_ secret: VaultTV.Secret, ids: [String: String], host: String?) -> Int? {
        if let i = tvs.firstIndex(where: { $0.has(secret) && TVIDs.compare($0.ids, ids) == .same }) { return i }
        guard let host, !host.isEmpty else { return nil }
        return tvs.firstIndex {
            $0.has(secret) && $0.addresses.contains(host) && TVIDs.compare($0.ids, ids) != .different
        }
    }

    /// What is kept for this TV, with the key only if it may go to `host` (TVPin.swift).
    func kept(_ secret: VaultTV.Secret, ids: [String: String], host: String) -> KeptTVKey {
        guard let i = find(secret, ids: ids, host: host) else { return KeptTVKey() }
        let homes = tvs[i].homes(secret)
        var out = KeptTVKey(known: true, pinned: homes.contains { !$0.pin.isEmpty })
        if !host.isEmpty, let here = homes.first(where: { $0.ip == host }) {
            out.key = secret == .samsung ? tvs[i].samsung : tvs[i].lg
            out.pin = here.pin
        }
        return out
    }

    /// A record to write `secret` into: the one that has it, else the same TV's, else a new one.
    private mutating func slot(_ secret: VaultTV.Secret, ids: [String: String], host: String?) -> Int {
        if let i = find(secret, ids: ids, host: host) { return i }
        if let i = tvs.firstIndex(where: { TVIDs.compare($0.ids, ids) == .same }) { return i }
        tvs.append(VaultTV())
        return tvs.count - 1
    }

    /// `tvs[i]` is at `host` now: a different TV, or an older record of the same kind, loses the address.
    private mutating func place(_ i: Int, at host: String) {
        guard !host.isEmpty else { return }
        for j in rivals(of: i, at: host) { tvs[j].dropAddress(host) }
        tvs[i].setAddress(host)
    }

    /// Records that can't share `host` with `tvs[i]`: another TV, or the same kind of secret twice.
    private func rivals(of i: Int, at host: String) -> [Int] {
        tvs.indices.filter { j in
            guard j != i, tvs[j].addresses.contains(host) else { return false }
            if TVIDs.compare(tvs[j].ids, tvs[i].ids) == .different { return true }
            return VaultTV.Secret.allCases.contains { tvs[i].has($0) && tvs[j].has($0) }
        }
    }

    // MARK: - Samsung, LG

    mutating func setSamsung(_ token: String, ids: [String: String], host: String, name: String, pin: String = "") {
        let i = slot(.samsung, ids: ids, host: host)
        tvs[i].samsung = token
        tvs[i].good(.samsung, at: host, pin: pin)
        settle(i, ids: ids, host: host, name: name)
    }

    mutating func setLG(_ key: String, ids: [String: String], host: String, name: String, pin: String = "") {
        let i = slot(.lg, ids: ids.filter { $0.key == "upnp" }, host: host)
        tvs[i].lg = key
        tvs[i].good(.lg, at: host, pin: pin)
        settle(i, ids: ids, host: host, name: name)
    }

    /// The TV whose secret was found by `asked` is here, and these are its ids.
    mutating func learn(_ secret: VaultTV.Secret, asked: [String: String], ids: [String: String],
                        host: String, name: String) {
        guard let i = find(secret, ids: asked, host: host) else { return }
        settle(i, ids: ids, host: host, name: name)
    }

    /// The TV at `host` took the key it had been sent there.
    mutating func took(_ secret: VaultTV.Secret, asked: [String: String], host: String, pin: String) {
        guard let i = find(secret, ids: asked, host: host) else { return }
        tvs[i].good(secret, at: host, pin: pin)
    }

    private mutating func settle(_ i: Int, ids: [String: String], host: String, name: String) {
        tvs[i].learn(ids)
        if !name.isEmpty { tvs[i].name = name }
        place(i, at: host)
    }

    // MARK: - the Android TV remote

    var pairedHosts: [String] { tvs.filter { $0.atv?.paired == true }.flatMap(\.addresses) }

    /// Paired once, not marked so any more (`setPaired(host, false)`, `doubt`).
    func hasDroppedMark(_ host: String) -> Bool {
        tvs.contains { $0.atv?.paired == false && $0.addresses.contains(host) }
    }

    /// The certificate this TV was paired with elsewhere, nil = this Mac's own.
    func importedRemote(_ host: String) -> (cert: Data, pkcs8: Data)? {
        guard let a = tvs.first(where: { $0.atv != nil && $0.addresses.contains(host) })?.atv,
              let cert = a.cert, let key = a.pkcs8 else { return nil }
        return (cert, key)
    }

    mutating func setPaired(_ host: String, _ paired: Bool) {
        if let i = tvs.firstIndex(where: { $0.atv != nil && $0.addresses.contains(host) }) {
            tvs[i].atv?.paired = paired
        } else if paired {
            var tv = VaultTV()
            tv.atv = VaultTV.Remote(paired: true)
            tv.setAddress(host)
            tvs.append(tv)
        }
    }

    /// The TV search saw the paired TV at `old` under `new`: the whole record goes along, its
    /// certificate and ids too. A wrong guess shows at the next connect (`sawRemote`).
    mutating func move(from old: String, to new: String) {
        guard old != new,
              let i = tvs.firstIndex(where: { $0.atv != nil && $0.addresses.contains(old) }) else { return }
        tvs[i].dropAddress(old)
        place(i, at: new)
    }

    /// Another TV seems to be at `host`. A TV whose certificate is known only loses the address: it
    /// stays paired and is recognised wherever it is, here too. Without one only the mark goes.
    mutating func doubt(_ host: String) {
        guard let i = tvs.firstIndex(where: { $0.atv != nil && $0.addresses.contains(host) }) else { return }
        if tvs[i].ids["atv"] != nil { tvs[i].dropAddress(host) } else { tvs[i].atv?.paired = false }
    }

    /// Paired from this Mac with a code just now: its own certificate from here on.
    mutating func pairedHere(_ host: String) {
        setPaired(host, true)
        guard let i = tvs.firstIndex(where: { $0.atv != nil && $0.addresses.contains(host) }) else { return }
        tvs[i].atv = VaultTV.Remote(paired: true)
    }

    /// The TV at `host` showed its certificate (`ids`), and took this Mac's (`accepted`) or not.
    mutating func sawRemote(_ host: String, ids: [String: String], accepted: Bool) {
        guard !ids.isEmpty else { return }
        let here = tvs.firstIndex { $0.atv != nil && $0.addresses.contains(host) }
        let known = tvs.firstIndex { $0.atv != nil && TVIDs.compare($0.ids, ids) == .same }
        if let here {
            // It let in the certificate kept for this one TV alone: it is that TV, even if the
            // other FlingPort knew it by another of its MACs.
            if accepted, tvs[here].atv?.cert != nil, known == nil || known == here {
                if TVIDs.compare(tvs[here].ids, ids) == .different { tvs[here].ids = ids } else { tvs[here].learn(ids) }
                tvs[here].atv?.paired = true
                return
            }
            if known == here {
                tvs[here].learn(ids)
                if accepted { tvs[here].atv?.paired = true }
                return
            }
            let match = TVIDs.compare(tvs[here].ids, ids)
            if match == .unknown, known == nil {
                guard accepted else { return }               // refused: it may be any TV
                tvs[here].learn(ids)
                tvs[here].atv?.paired = true
                return
            }
            tvs[here].dropAddress(host)                      // another TV took this address
        }
        if let known {
            tvs[known].setAddress(host)
            if accepted { tvs[known].atv?.paired = true }
        } else if accepted {
            var tv = VaultTV()
            tv.ids = ids
            tv.atv = VaultTV.Remote(paired: true)
            tv.setAddress(host)
            tvs.append(tv)
        }
        // an address-only mark that turned out to be a TV known already
        tvs.removeAll { $0.ids.isEmpty && $0.addresses.isEmpty && $0.atv?.cert == nil && $0.samsung == nil && $0.lg == nil }
    }

    // MARK: - import

    /// A secret the file would replace with a different one.
    struct Conflict: Equatable, Sendable { var tv: String; var secret: VaultTV.Secret }

    /// Takes the file's TVs in. A different secret already here stays unless `replace`; returned
    /// are the ones that differ. `ownCert`: this Mac's certificate (a TV exported from here).
    @discardableResult
    mutating func merge(_ incoming: [VaultTV], ownCert: Data?, replace: Bool) -> [Conflict] {
        var conflicts: [Conflict] = []
        for var new in incoming {
            new.settleHome()
            let i = mergeTarget(new)
            let name = [tvs[i].name, new.name, new.addresses.first ?? ""].first { !$0.isEmpty } ?? ""
            if var remote = new.atv {
                if let ownCert, remote.cert == ownCert { remote.cert = nil; remote.pkcs8 = nil }
                let old = tvs[i].atv
                if let old, old.cert == remote.cert {
                    tvs[i].atv?.paired = old.paired || remote.paired
                } else if old == nil || replace || (old?.cert == nil && old?.paired == false) {
                    tvs[i].atv = remote
                }
                if let old, old.cert != remote.cert, old.cert != nil || old.paired {
                    conflicts.append(Conflict(tv: name, secret: .remote))
                }
            }
            var from: [VaultTV.Secret] = []                  // the kinds whose key is the file's now
            if let token = new.samsung {
                if let old = tvs[i].samsung, old != token { conflicts.append(Conflict(tv: name, secret: .samsung)) }
                if tvs[i].samsung == nil || (replace && tvs[i].samsung != token) { tvs[i].samsung = token; from.append(.samsung) }
            }
            if let key = new.lg {
                if let old = tvs[i].lg, old != key { conflicts.append(Conflict(tv: name, secret: .lg)) }
                if tvs[i].lg == nil || (replace && tvs[i].lg != key) { tvs[i].lg = key; from.append(.lg) }
            }
            tvs[i].learn(new.ids)
            if tvs[i].name.isEmpty { tvs[i].name = new.name }
            // the file may be old: an address this Mac knows as another TV's stays that TV's
            for host in new.addresses where tvs[i].addresses.isEmpty {
                if rivals(of: i, at: host).isEmpty { tvs[i].setAddress(host) }
            }
            for s in from {
                let homes = new.homes(s).filter { rivals(of: i, at: $0.ip).isEmpty }
                tvs[i].home = (tvs[i].home ?? [:]).merging([s.rawValue: homes]) { $1 }
            }
        }
        return conflicts
    }

    private mutating func mergeTarget(_ new: VaultTV) -> Int {
        if let i = tvs.firstIndex(where: { TVIDs.compare($0.ids, new.ids) == .same }) { return i }
        for secret in new.secrets {
            for host in new.addresses {
                if let i = find(secret, ids: new.ids, host: host) { return i }
            }
        }
        tvs.append(VaultTV())
        return tvs.count - 1
    }
}
