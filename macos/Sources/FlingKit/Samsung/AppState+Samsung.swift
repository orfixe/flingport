// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: what kind of TV a list entry is (the Windows build's 0.5.4 "sorted by
/// kind"): Android TV / Google TV, then Chromecast, then Samsung.
public enum DeviceKind: Int, Comparable, Sendable {
    case androidTV, chromecast, samsung, lg, roku, philips, panasonic, vizio, bravia, vidaa, fireTV, kodi, dlna

    public static func < (a: DeviceKind, b: DeviceKind) -> Bool { a.rawValue < b.rawValue }

    /// English; the panel passes it through tr().
    public var label: String {
        switch self {
        case .androidTV: return "Google TV / Android TV"
        case .chromecast: return "Chromecast"
        case .samsung: return "Samsung"
        case .lg: return "LG"
        case .roku: return "Roku"
        case .philips: return "Philips"
        case .panasonic: return "Panasonic"
        case .vizio: return "Vizio"
        case .bravia: return "Sony"
        case .vidaa: return "Hisense"
        case .fireTV: return "Fire TV"
        case .kodi: return "Kodi"
        case .dlna: return "DLNA"
        }
    }

    /// Port: the kind of a TV driven over its own network remote (NetTV/).
    static func of(_ kind: NetTVKind) -> DeviceKind {
        switch kind {
        case .webos: return .lg
        case .roku: return .roku
        case .philips: return .philips
        case .viera: return .panasonic
        case .vizio: return .vizio
        case .bravia: return .bravia
        case .vidaa: return .vidaa
        case .kodi: return .kodi
        case .dlna: return .dlna
        case .firetv: return .fireTV
        }
    }

    /// Cast devices whose model says it's a TV running Android / Google TV.
    static func castKind(model: String) -> DeviceKind {
        let m = model.lowercased()
        let tvWords = ["google tv", "android tv", "shield", "bravia", "mibox", "mi box", "tcl", "hisense",
                       "philips", "sony", "smart tv"]
        return tvWords.contains { m.contains($0) } ? .androidTV : .chromecast
    }
}

public extension AppState {

    /// Turns Samsung (Smart View) support on: discovery joins the TV search,
    /// the remote, apps and casting go to a selected Samsung TV.
    func enableSamsung(_ hub: SamsungHub? = nil) {
        let hub = hub ?? SamsungHub()
        samsung = hub
        hub.onChange = { [weak self] in self?.samsungRemoteChanged() }
        hub.onMessage = { [weak self] line in self?.samsungMessage(line) }
        if let tv = selectedSamsung { hub.resume(ip: tv.ip) }       // remembered from the last run: nobody selects it again
    }

    /// The selected TV when it's a Samsung.
    var selectedSamsung: SamsungTV? {
        guard let ip = selectedDevice?.ip else { return nil }
        return samsung?.tv(ip: ip)
    }

    var isSamsungSelected: Bool { selectedSamsung != nil }

    /// The Samsung status line for the panel, nil for other TVs.
    var samsungStatus: String? {
        guard let tv = selectedSamsung, let hub = samsung else { return nil }
        if hub.remote.state == .error, tvOnline[tv.ip] == true { return NetTVText.remoteOff("Samsung") }
        return hub.statusLine
    }

    /// The selected Samsung's own apps, as tiles to add.
    var samsungApps: [FavoriteApp] { isSamsungSelected ? samsung?.tvApps() ?? [] : [] }

    func kind(of device: DeviceInfo) -> DeviceKind {
        if samsung?.tv(ip: device.ip) != nil { return .samsung }
        if let tv = netTV?.tv(ip: device.ip) { return DeviceKind.of(tv.kind) }
        if atv?.hasPairing(host: device.ip) == true { return .androidTV }
        return DeviceKind.castKind(model: device.model)
    }

    /// The list as the chooser shows it: by kind, then the current TV, then by name.
    var devicesByKind: [DeviceInfo] {
        let current = selectedDevice?.ip
        return devices.sorted { a, b in
            let ka = kind(of: a), kb = kind(of: b)
            if ka != kb { return ka < kb }
            if (a.ip == current) != (b.ip == current) { return a.ip == current }
            return a.name.localizedCaseInsensitiveCompare(b.name) == .orderedAscending
        }
    }

    /// Chooser label: "Living room — Samsung".
    func chooserLabel(_ device: DeviceInfo, translate: (String) -> String = { $0 }) -> String {
        "\(device.name) — \(translate(kind(of: device).label))" + (hasNamesake(device) ? " · " + device.ip : "")
    }

    /// Another TV on the list reads the same: the address tells them apart.
    func hasNamesake(_ device: DeviceInfo) -> Bool {
        devices.contains { $0.ip != device.ip && $0.name == device.name && kind(of: $0) == kind(of: device) }
    }

    // MARK: - routing (called from AppState when a Samsung TV is selected)

    internal func samsungSelectionChanged() {
        samsung?.select(ip: selectedSamsung?.ip)
    }

    private func samsungRemoteChanged() {
        if let s = samsung, isSamsungSelected {
            tvPaired = s.ready
            tvIsOn = s.ready ? true : nil
        }
        objectWillChange.send()
    }

    private func samsungMessage(_ line: String?) {
        guard isSamsungSelected else { return }
        if var line {
            // the TV answers past the VPN, its remote's own connection (a WebSocket) can't: say which it is
            // (or, without one, that "Allow?" on its screen wasn't answered)
            if line == SamsungText.noAnswer, let ip = selectedDevice?.ip, tvOnline[ip] == true {
                line = vpnTakes(ip) ? TVFindText.vpnBlocks : NetTVText.remoteOffNote
            }
            if let ip = selectedDevice?.ip { line = plainer(line, ip: ip) }
            lastError = line
        } else if let e = lastError, Self.samsungLines.contains(e) {
            lastError = nil
        }
    }

    private static let samsungLines: Set<String> = Set([
        TVKeyText.again, SamsungText.pressAllow, SamsungText.denied, SamsungText.noAnswer, SamsungText.unknownApp,
        SamsungText.noMAC, SamsungText.powerOnHint, SamsungText.noDLNA, "Turning the TV on…", TVFindText.vpnBlocks,
        NetTVText.remoteOffNote,
    ]).union(TVSilence.allCases.map(\.text))

    internal func samsungKey(_ code: Int32) { samsung?.key(code) }
    internal func samsungText(_ text: String) { samsung?.text(text) }
    internal func samsungLaunch(_ app: TVApp) { samsung?.launch(app) }

    internal func samsungCast(_ url: String, kind: CastKind) async {
        guard let samsung else { return }
        lastError = await samsung.cast(url, kind: kind)
    }
}
