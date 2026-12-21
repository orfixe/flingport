// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

public extension AppState {

    /// Turns on LG / Roku / Philips / Panasonic support: discovery joins the TV search, and the
    /// remote, apps, casting and the TV volume go to a selected TV of these makers.
    func enableNetTV(_ hub: NetTVHub? = nil) {
        let hub = hub ?? NetTVHub()
        netTV = hub
        hub.onChange = { [weak self] in self?.netTVChanged() }
        hub.onMessage = { [weak self] line in self?.netTVMessage(line) }
    }

    /// The selected TV when it is one of these.
    var selectedNetTV: NetTV? {
        guard let ip = selectedDevice?.ip else { return nil }
        return netTV?.tv(ip: ip)
    }

    var isNetTVSelected: Bool { selectedNetTV != nil }

    /// The selected TV is Kodi: live typing sends it the whole field (LiveTyping).
    var netTVTypingSetsWholeField: Bool { selectedNetTV?.kind.textSetsWholeField ?? false }

    /// The status line for the panel, nil for other TVs. A TV that answers on the network while
    /// its remote didn't connect is not "doesn't answer": its remote is off (desktop f0575dd).
    var netTVStatus: String? {
        guard let tv = selectedNetTV, let hub = netTV else { return nil }
        if hub.state == .error, tvOnline[tv.ip] == true { return NetTVText.remoteOff(tv.kind.maker) }
        return hub.statusLine
    }

    /// Where to allow the remote on this brand of TV, while it refused or its remote is off.
    var netTVHint: String? {
        guard let tv = selectedNetTV, let hub = netTV else { return nil }
        switch hub.state {
        case .denied: return tv.kind.remoteHint
        case .error where tvOnline[tv.ip] == true: return tv.kind.remoteHint
        default: return nil
        }
    }

    /// The TV's own apps (LG, Roku), as its home screen lists them.
    var netTVApps: [NetTVApp] {
        guard let ip = selectedNetTV?.ip else { return [] }
        return netTV?.apps(ip: ip) ?? []
    }

    func launchNetTVApp(_ app: NetTVApp) { netTV?.launch(appID: app.id) }

    /// Port: a Samsung, LG or Roku names its apps itself — its list as tiles ([] until it
    /// answers); nil for other TVs (FavoriteApps.catalogTiles).
    var tvOwnApps: [FavoriteApp]? {
        if isSamsungSelected { return samsungApps }
        guard let kind = selectedNetTV?.kind, kind == .webos || kind == .roku else { return nil }
        return netTVApps.map { FavoriteApp(name: $0.name, link: $0.id, package: "") }
    }

    /// The usual ids of the catalog apps on the selected TV's own list (catalog name → id).
    var tvOwnKnownIDs: [String: String] {
        if isSamsungSelected { return SamsungProtocol.knownApps }
        switch selectedNetTV?.kind {
        case .webos?: return NetTVProto.webosKnownIDs
        case .roku?: return NetTVProto.rokuKnownIDs
        default: return [:]
        }
    }

    /// A TV added by address: is an LG / Roku / Philips / Panasonic answering there?
    func addNetTV(ip: String) async -> Bool {
        guard let tv = await netTV?.add(ip: ip) else { return false }
        devices.removeAll { $0.ip == tv.ip }
        devices.append(tv.device)
        await select(device: tv.device)
        return true
    }

    /// "Add TV by IP…" (desktop `add_device_ip`): a Samsung, or an LG / Roku / Philips / Panasonic /
    /// Kodi / Fire TV / DLNA renderer answering at this address, is added and selected. nil when added, else the line to show.
    func addTV(ip raw: String) async -> String? {
        let parsed = Self.parseTVAddress(raw, own: TVReachability.localIPv4())
        guard let ip = parsed.ip else { return parsed.why }
        if let tv = await samsung?.add(ip: ip) {
            devices.removeAll { $0.ip == tv.ip }
            devices.append(tv.device)
            await select(device: tv.device)
            return nil
        }
        if await addNetTV(ip: ip) { return nil }
        return NetTVText.nothingAt(ip)
    }

    /// A TV's address as typed by hand (PC parse_ip): spaces go, a comma (a Russian keyboard's
    /// number pad) counts as a dot, leading zeros go ("192.168.001.010" is .10). 0.x, 127.x,
    /// multicast, .0 / .255 and this Mac's own address are refused with the reason.
    nonisolated static func parseTVAddress(_ raw: String, own: [String] = []) -> (ip: String?, why: String?) {
        let t = raw.trimmingCharacters(in: .whitespacesAndNewlines)
            .replacingOccurrences(of: ",", with: ".").replacingOccurrences(of: " ", with: "")
        guard isIPv4(t) else { return (nil, NetTVText.notAnIP) }
        let n = t.split(separator: ".").map { Int($0)! }
        if n[0] == 0 || n[0] == 127 || n[0] >= 224 || n[3] == 0 || n[3] == 255 { return (nil, NetTVText.noSuchTVAddress) }
        let ip = n.map(String.init).joined(separator: ".")
        if own.contains(ip) { return (nil, NetTVText.ownAddress) }
        return (ip, nil)
    }

    /// Four numbers 0–255 with dots (IPv4 only, as on the PC).
    nonisolated static func isIPv4(_ s: String) -> Bool {
        let parts = s.split(separator: ".", omittingEmptySubsequences: false)
        guard parts.count == 4 else { return false }
        return parts.allSatisfy { p in
            !p.isEmpty && p.count <= 3 && p.allSatisfy { $0.isASCII && $0.isNumber } && (Int(p) ?? 999) <= 255
        }
    }

    /// The LG / Roku / Philips / Panasonic TVs Flingport keeps (found or added by IP).
    var forgettableNetTVs: [DeviceInfo] { devices.filter { netTV?.tv(ip: $0.ip) != nil } }

    /// "Forget this TV": Flingport drops its address, key and app list. A TV still on the
    /// network comes back with the next search.
    func forgetNetTV(ip: String) async {
        netTV?.forget(ip: ip)
        devices.removeAll { $0.ip == ip }
        deviceMemory?.forget(ip: ip)                    // the chosen one too: no TV may be left to choose
        if selectedDevice?.ip == ip, let next = devices.first {
            await select(device: next)
        } else {
            if selectedDevice?.ip == ip { selectedDevice = nil; refreshTVPairedState() }
            saveDeviceMemory()
        }
    }

    // MARK: - routing (called from AppState)

    internal func netTVScan() async -> [NetTV] {
        guard let netTV else { return [] }
        return await netTV.scan()
    }

    /// Cast devices and Samsungs, plus these TVs; one seen over Cast too is listed once, as itself.
    internal func mergeNetTVs(_ list: [DeviceInfo], net: [NetTV]) -> [DeviceInfo] {
        let ips = Set(net.map(\.ip))
        return list.filter { !ips.contains($0.ip) } + net.map(\.device)
    }

    internal func netTVSelectionChanged() {
        netTV?.select(ip: selectedNetTV?.ip)
        if isNetTVSelected { tvVolume = netTV?.volume }
    }

    /// The ports the online dot knocks on for this address.
    internal func reachabilityPorts(_ host: String) -> [UInt16] {
        if let tv = netTV?.tv(ip: host) { return tv.kind.ports.compactMap { UInt16(exactly: $0) } }
        let own = TVReachability.portsWith(adb: adbPorts.port(for: host))
        if samsung?.tv(ip: host) != nil { return [8001, 8002] + own }
        return own
    }

    private func netTVChanged() {
        if let hub = netTV, isNetTVSelected {
            tvPaired = hub.ready
            tvIsOn = hub.ready ? true : nil
            tvVolume = hub.volume
        }
        objectWillChange.send()
    }

    private func netTVMessage(_ line: String?) {
        guard isNetTVSelected else { return }
        if var line {
            // it answers on the network: not "off or on another network" (desktop f0575dd)
            if line == NetTVText.noAnswer, let ip = selectedDevice?.ip, tvOnline[ip] == true { line = NetTVText.remoteOffNote }
            lastError = line
        } else if let e = lastError, Self.netTVLines.contains(e) {
            lastError = nil
        }
    }

    private static let netTVLines: Set<String> = Set([
        NetTVText.pressAllow, NetTVText.denied, NetTVText.noAnswer, NetTVText.remoteOffNote, NetTVText.refused, NetTVText.noText,
        NetTVText.noApp, NetTVText.noApps, NetTVText.noLinks, NetTVText.noWake, NetTVText.noMAC, "Turning the TV on…",
    ]).union(MediaTVText.all)                             // port: Kodi, DLNA, Fire TV
}
