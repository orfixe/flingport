// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation

/// Port: what this Mac's own network says about a TV that doesn't answer (as on the PC: fling_nettv.py
/// why_silent). Read from the Mac's cards and routes; nothing is sent to anybody.
public enum TVSilence: CaseIterable, Equatable, Sendable {
    case noNetwork, otherNetwork
    /// A VPN has taken the home network in: the TV may be behind it or simply off (macOS doesn't tell which).
    case vpn
    /// macOS keeps FlingPort off the local network. Only a connection tells (`LocalNet.denied`).
    case notAllowed
    /// The same network, so it is up to the TV.
    case off

    /// nil: can't tell (a tailnet address, a TV added over Tailscale, a name).
    static func why(_ ip: String, cards: [LocalNet.Card]? = nil, tunnels: [String]? = nil,
                    route: (String) -> String = TVReachability.routeSource,
                    tailnet: (String) -> Bool = { Tailnet.isTailnetAddress($0) }) -> TVSilence? {
        guard let n = LocalNet.number(ip), n >> 24 != 127, !LocalNet.isFake(ip), !tailnet(ip) else { return nil }
        let list = cards ?? LocalNet.cards()
        guard let card = LocalNet.card(for: ip, among: list) else {
            // a VPN's own card (feth, ZeroTier) is no home network
            return list.contains { $0.name.hasPrefix("en") } ? .otherNetwork : .noNetwork
        }
        let from = route(ip)
        if let f = LocalNet.number(from) { return card.holds(f) ? .off : .vpn }
        // no way there with a card on it: a tunnel that lets nothing past itself
        return (tunnels ?? TVReachability.tunnelIPv4()).isEmpty ? .off : .vpn
    }

    /// What it is and what to do (English; the panel translates).
    public var text: String {
        switch self {
        case .noNetwork: return TVFindText.noNetwork
        case .otherNetwork: return "The TV seems to be on another network. Connect the computer and the TV to the same router."
        case .vpn: return "The TV is off or a VPN is in the way. Check the TV, then allow local network access in the VPN."
        case .notAllowed: return TVFindText.noPermission
        case .off: return "This computer's network is fine. The TV is probably off or has lost its connection."
        }
    }

    /// Waking the TV over the network can help.
    public var canWake: Bool { self == .off }
}

extension AppState {
    /// Why the TV at `ip` is silent; nil while it answers, or when the Mac can't tell.
    public func silence(of ip: String) -> TVSilence? { tvOnline[ip] == false ? silentWhy[ip] : nil }

    /// After each check of the chosen TV.
    func lookWhySilent() {
        guard let ip = selectedDevice?.ip, tvOnline[ip] == false else {
            if !silentWhy.isEmpty { silentWhy = [:] }
            return
        }
        var why = silenceOf(ip)
        if why == .off {
            if silentWhy[ip] == .notAllowed { why = .notAllowed }        // until it is asked again, just below
            askWhetherAllowed(ip)
        }
        tellWhySilent(ip, why)
    }

    private func tellWhySilent(_ ip: String, _ why: TVSilence?) {
        let now = why.map { [ip: $0] } ?? [:]
        if now != silentWhy { silentWhy = now }
        // said a moment ago, before it was known why
        if let e = lastError, case let said = plainer(e, ip: ip), said != e { lastError = said }
    }

    private func askWhetherAllowed(_ ip: String) {
        guard !askingAllowed else { return }
        askingAllowed = true
        let asks = networkDenied
        Task { [weak self] in
            let denied = await asks(ip)
            guard let self else { return }
            self.askingAllowed = false
            guard self.selectedDevice?.ip == ip, self.tvOnline[ip] == false,
                  self.silentWhy[ip] == .off || self.silentWhy[ip] == .notAllowed else { return }
            self.tellWhySilent(ip, denied ? .notAllowed : .off)
        }
    }

    /// "It's off or on another network" says which, once that is known.
    func plainer(_ line: String, ip: String) -> String {
        guard Self.vagueLines.contains(line) else { return line }
        if let why = silence(of: ip) { return why.text }
        // it answered when that was said, and doesn't now
        return line == NetTVText.remoteOffNote && tvOnline[ip] == false ? NetTVText.noAnswer : line
    }

    private static let vagueLines: Set<String> = Set([SamsungText.noAnswer, NetTVText.noAnswer, NetTVText.remoteOffNote, TVConnectionText.unreachable])
        .union(TVSilence.allCases.map(\.text))
}
