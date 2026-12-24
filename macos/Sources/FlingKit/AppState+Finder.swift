// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation

/// Port: the search for TVs and the list it fills. Known TVs are on the list from the start, new
/// ones are added below as they answer, and one that doesn't answer stays, shown offline.
public extension AppState {

    /// "Search again", the list opened: joins a search under way.
    func startFinding() { willFind(); finder.start() }

    /// The same, until its end.
    func findTVs() async { willFind(); await finder.start().value }

    private func willFind() {
        guard !finder.running else { return }
        addedByFind = []
        rememberIdentities()
    }

    /// The panel's foot with no TV chosen.
    var noTVLine: String {
        !devices.isEmpty ? "Choose TV" : tvSearch == .searching ? TVFindText.searching : "No device found"
    }

    /// The list was closed.
    func cancelFinding() { finder.cancel() }

    /// Called now and then while the panel is open, and at launch: a search when there is a reason.
    func autoFind(now: Date = Date()) {
        guard !finder.running else { return }
        guard let last = finder.startedAt else { startFinding(); return }
        let away = selectedDevice.map { tvOnline[$0.ip] == false && !$0.isTailnet } ?? true
        let wait: TimeInterval = finder.phase != .done || !devices.contains { !$0.isTailnet } ? 30 : away ? 60 : .infinity
        if abs(now.timeIntervalSince(last)) > wait { startFinding() }
    }

    internal func makeFinder() -> TVFinder {
        let f = TVFinder { [weak self] in self?.findSources() ?? [] }
        f.onPhase = { [weak self] in self?.tvSearch = $0 }
        f.onFound = { [weak self] in self?.listFound($0) }
        f.onEnd = { [weak self] in await self?.finishFind($0) }
        return f
    }

    private func findSources() -> [TVFindSource] {
        var out = [TVFindSource { await CastBrowse.run(report: $0) }]
        if let samsung { out.append(TVFindSource { report in await samsung.find(report: report); return .finished }) }
        if let netTV { out.append(TVFindSource { report in await netTV.find(report: report); return .finished }) }
        return out
    }

    /// A TV as listed: a Samsung or an LG seen over Cast goes by its own name.
    private func listed(_ f: TVFound) -> DeviceInfo {
        netTV?.tv(ip: f.device.ip)?.device ?? samsung?.tv(ip: f.device.ip)?.device ?? f.device
    }

    /// Answers of a search under way: only additions and new names. Whether the chosen TV moved, or
    /// another one has its address now, is decided at the end, when all are seen.
    internal func listFound(_ batch: [TVFound]) {
        var list = devices
        for f in batch {
            let d = listed(f)
            if let i = list.firstIndex(where: { $0.ip == d.ip }) {
                if d.ip == selectedDevice?.ip, list[i].name != d.name { continue }
                list[i] = DeviceMemory.fresher(d, over: list[i])
            } else {
                if listedElsewhere(identity(ip: d.ip, cast: f.castID), ip: d.ip) == nil { list.append(d); addedByFind.insert(d.ip) }
            }
        }
        if list != devices { devices = list }
    }

    /// Everything a finished search saw (nothing: it failed or there is none; the list stays).
    internal func finishFind(_ all: [TVFound]) async {
        let ids = Dictionary(all.compactMap { f in f.castID.map { (f.device.ip, $0) } }, uniquingKeysWith: { $1 })
        let old = selectedDevice
        // every name an address answered with, and whether it still says the Cast id it said before
        let names = all.flatMap { f in [f.device] + f.alsoNamed.map { DeviceInfo(ip: f.device.ip, name: $0, model: f.device.model) } }
        let before = Dictionary(ids.keys.compactMap { ip in CastIDBook.shared.id(for: ip).map { (ip, $0) } }, uniquingKeysWith: { $1 })
        func stillThere(_ ip: String) -> Bool {
            guard let a = CastIDBrowse.normalized(before[ip]), let b = CastIDBrowse.normalized(ids[ip]) else { return false }
            return a == b
        }
        let isNow = Dictionary(Set(all.map(\.device.ip)).map { ($0, identity(ip: $0, cast: ids[$0])) }, uniquingKeysWith: { a, _ in a })
        func merged() -> (devices: [DeviceInfo], selected: DeviceInfo?) {
            DeviceMemory.merge(found: all.map(listed), known: devices, selected: old, alsoSeen: names,
                               mac: { TVMACBook.shared.mac(for: $0) },
                               castID: { ids[$0] ?? CastIDBook.shared.id(for: $0) }, stillThere: stillThere,
                               listedBefore: Set(devices.map(\.ip)).subtracting(addedByFind), chooses: !choiceRemoved,
                               was: { self.knownIdentity(ip: $0) }, now: { isNow[$0] ?? self.identity(ip: $0) })
        }
        var next = merged()
        // The router gave the chosen TV a new address: its pairing goes along (upstream PR #16).
        // A tailnet address stays the TV's own. The user may choose another TV meanwhile: then the
        // list is all this search still says.
        if let old, let new = next.selected, old.ip != new.ip, !old.isTailnet {
            // its ADB port too: the TV trusts this Mac's key at any address, so ADB comes back by itself
            await carryLinks(from: old.ip, to: new.ip)
        } else if let old, next.selected == nil {
            await atv?.doubtPairing(host: old.ip)               // the TV there now may be another
        }
        let still = selectedDevice == old
        next = merged()
        // the card book is by address: another TV there now, and the old one's card isn't its own
        for (ip, id) in isNow where identities[ip]?.same(id) == false { TVMACBook.shared.move(from: ip, to: next.devices.first {
            $0.ip != ip && isNow[$0.ip].map { identities[ip]?.same($0) == true } == true }?.ip) }
        CastIDBook.shared.learn(ids)                            // after: the old address's id found the TV
        identities = identities.merging(isNow.filter { $0.value.isKnown }) { $1 }
        let list = TailnetTVStore.shared.merged(into: next.devices)
        if list != devices { devices = list }
        guard still else { saveDeviceMemory(); return }
        guard !devices.isEmpty else { return }
        // away from home (nothing found, nothing chosen) a saved TV — e.g. on the tailnet — is picked
        let chosen = next.selected ?? (old == nil && !choiceRemoved ? devices.first : nil)
        let changed = old?.ip != chosen?.ip
        if changed { interactionGeneration += 1 }               // a status read under way is the old TV's
        if changed, old != nil { leaveTV() }
        // Before the choice is dropped: a watcher of it may have more to say (the sleep timer).
        if let old, chosen == nil { lastError = TVConnectionText.addressTaken(old.name) }
        if chosen != old { selectedDevice = chosen }
        if changed { samsungSelectionChanged(); netTVSelectionChanged(); waitForCastVolume() }
        saveDeviceMemory()
        refreshTVPairedState()
        Task { await self.checkOnline(force: true) }
        guard changed else { return }
        if old != nil {
            if chosen == nil { apply(tab: tab, status: .empty) }  // what plays there is the other TV's
            await closeLeftSession()
        }
        guard selectedDevice == chosen else { return }
        Task { await self.refreshStatus() }
    }

    /// "Forget this device": off the list, with what FlingPort kept about it. One still on the network
    /// comes back with the next search.
    func forgetTV(ip: String) async {
        if TailnetTVStore.shared.entry(ip: ip) != nil { removeTailnetTV(ip: ip); return }
        samsung?.forget(ip: ip)
        await forgetNetTV(ip: ip)
    }

    // MARK: - a TV by its address

    /// "Add TV by IP…": every kind of TV is asked at once and accepted by its own answer, never by
    /// an open port. nil when added and chosen, else the line to show.
    func addTV(ip raw: String) async -> String? {
        let parsed = Self.parseTVAddress(raw, own: TVReachability.localIPv4())
        guard let ip = parsed.ip else { return parsed.why }
        rememberIdentities()                                    // the hubs and the books are about to learn the new address
        let start = ContinuousClock.now
        let deadline = start + addLimit
        let samsung = self.samsung, netTV = self.netTV, google = self.googleAt
        let asSamsung = Task { await samsung?.look(at: ip) }
        let asGoogle = Task { await google(ip) }
        let asNet = Task { await netTV?.look(at: ip) }
        // a Fire TV is told by ADB, which may still have to start
        let adb = Task { netTV == nil ? false : await NetTVNet.answers(ip, ports: [5555], timeout: 1) }
        defer { asSamsung.cancel(); asGoogle.cancel(); asNet.cancel(); adb.cancel() }

        if let tv = await value(of: asSamsung, by: deadline) ?? nil {
            samsung?.keep(tv)
            await addFound(tv.device)
            return nil
        }
        let hit = await value(of: asGoogle, by: deadline) ?? nil
        if let hit, hit.remote { await addGoogle(hit.tv); return nil }
        let patience = await value(of: adb, by: deadline) == true ? start + addLimit * 2 : deadline
        if let tv = await value(of: asNet, by: patience) ?? nil {
            netTV?.remember([tv])
            await addFound(tv.device)
            return nil
        }
        if let hit { await addGoogle(hit.tv); return nil }
        if LocalNet.card(for: ip) != nil {
            if await LocalNet.denied(ip) { return TVFindText.noPermission }
            if TVReachability.tunnelled(ip) { return TVFindText.vpnBlocks }
        }
        return NetTVText.nothingAt(ip)
    }

    private func addGoogle(_ f: TVFound) async {
        let who = identity(ip: f.device.ip, cast: f.castID)          // before the book learns it: another TV was there
        if let id = f.castID { CastIDBook.shared.learn([f.device.ip: id]) }
        await addFound(f.device, who)
    }

    private func addFound(_ d: DeviceInfo, _ who: TVIdentity? = nil) async {
        let id = who ?? identity(ip: d.ip)
        // known at the address it had before: one TV, one card, and what it trusted comes along
        if let was = listedElsewhere(id, ip: d.ip) {
            await carryLinks(from: was.ip, to: d.ip)
            devices.removeAll { $0.ip == d.ip }
            if let i = devices.firstIndex(where: { $0.ip == was.ip }) { devices[i] = d } else { devices.append(d) }
        } else if let i = devices.firstIndex(where: { $0.ip == d.ip }) { devices[i] = d } else { devices.append(d) }
        if id.isKnown { identities[d.ip] = id }
        await select(device: d)
    }
}

/// The search's lines, in one place for L10n. "Devices": boxes, speakers and media players are
/// found too, not only TVs.
public enum TVFindText {
    public static let searching = "Looking for devices…"
    public static let empty = "No devices found"
    /// The same with known TVs on the list.
    public static let nobodyAnswered = "Not found"
    public static let noNetwork = "This Mac isn't connected to a network."
    public static let noPermission = "macOS doesn't let FlingPort onto the local network. Allow it in System Settings → Privacy & Security → Local Network."
    public static let vpnBlocks = "The VPN on this Mac keeps FlingPort out of your home network. Turn it off, or allow local network access in its settings."

    /// Why a search has nothing to show, nil when it does.
    public static func line(_ p: TVFindPhase) -> String? {
        switch p {
        case .idle, .done: return nil
        case .searching: return searching
        case .empty: return empty
        case .noNetwork: return noNetwork
        case .noPermission: return noPermission
        case .vpnBlocks: return vpnBlocks
        }
    }
}
