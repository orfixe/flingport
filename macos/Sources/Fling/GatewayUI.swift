// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import AppKit
import SwiftUI
import FlingKit

/// Port (desktop fling_gateway.py): this Mac as a gateway to the TVs at home over Tailscale —
/// the switch, which TVs, and what it does. The forwarding is TailnetGateway (FlingKit).
@MainActor
final class GatewayController: ObservableObject {
    static let shared = GatewayController()
    static let onKey = "gatewayOn", tvsKey = "gatewayTVs", knownKey = "gatewayTVsKnown"
    static let recheck: TimeInterval = 30          // the Mac's tailnet address is looked up again

    @Published var on: Bool { didSet { UserDefaults.standard.set(on, forKey: Self.onKey); apply() } }
    @Published var tvs: [String] { didSet { UserDefaults.standard.set(tvs, forKey: Self.tvsKey); apply() } }
    /// Which TV each ticked address is (GatewayChoice): the tick follows the TV to a new address.
    private var known: [String: GatewayChoice]
    @Published private(set) var now = GatewaySnapshot()
    @Published private(set) var host = ""

    private let gateway = TailnetGateway()
    private weak var state: AppState?
    private var timer: Timer?
    /// While it forwards, the Mac doesn't fall asleep by itself (closing the lid still sleeps it).
    private var awake: NSObjectProtocol?

    private init() {
        on = UserDefaults.standard.bool(forKey: Self.onKey)
        tvs = UserDefaults.standard.stringArray(forKey: Self.tvsKey) ?? []
        known = UserDefaults.standard.data(forKey: Self.knownKey)
            .flatMap { try? JSONDecoder().decode([String: GatewayChoice].self, from: $0) } ?? [:]
        gateway.onChange = { [weak self] in
            Task { @MainActor in self?.refreshSnapshot() }
        }
    }

    /// At launch (AppDelegate).
    func start(state: AppState) {
        self.state = state
        timer = Timer.scheduledTimer(withTimeInterval: Self.recheck, repeats: true) { [weak self] _ in
            Task { @MainActor in self?.apply() }
        }
        apply()
    }

    /// The TVs at home the gateway can lead to (not those reached over Tailscale themselves).
    var homeTVs: [DeviceInfo] { (state?.devices ?? []).filter { !$0.isTailnet && kind(of: $0.ip) != nil } }

    func toggle(_ ip: String, _ want: Bool) {
        if want { if !tvs.contains(ip) { tvs.append(ip) } } else { tvs.removeAll { $0 == ip } }
    }

    /// The ticks go with their TVs to new addresses; true: `tvs` changed (and `apply` ran again).
    private func follow() -> Bool {
        guard state != nil else { return false }                // before launch finished: no list yet
        let next = GatewayChoice.follow(ticked: tvs, known: known, present: homeTVs.map(\.ip),
                                        mac: { TVMACBook.shared.mac(for: $0) },
                                        castID: { CastIDBook.shared.id(for: $0) })
        if next.known != known {
            known = next.known
            UserDefaults.standard.set(try? JSONEncoder().encode(known), forKey: Self.knownKey)
        }
        guard next.ticked != tvs else { return false }
        tvs = next.ticked                                       // its didSet applies
        return true
    }

    func apply() {
        if follow() { return }
        host = TVReachability.tunnelIPv4().first { Tailnet.isTailnetIP($0) } ?? ""   // a tunnel's, not a carrier's NAT on en0
        let targets: [GatewayTarget] = on ? homeTVs.filter { tvs.contains($0.ip) }.compactMap { d in
            kind(of: d.ip).map { GatewayTarget.of(ip: d.ip, name: d.name, kind: $0) }
        } : []
        gateway.apply(host: on ? host : "", targets: targets)
        let forwarding = !targets.isEmpty && !host.isEmpty
        if forwarding, awake == nil {
            awake = ProcessInfo.processInfo.beginActivity(options: [.idleSystemSleepDisabled],
                                                          reason: "FlingPort gateway to the TV")
        } else if !forwarding, let a = awake {
            ProcessInfo.processInfo.endActivity(a); awake = nil
        }
        refreshSnapshot()
    }

    private func refreshSnapshot() {
        let s = gateway.snapshot()
        if s != now { now = s }
    }

    /// Which ports a TV needs; nil for a player with none to lead to (Kodi, DLNA).
    func kind(of ip: String) -> GatewayKind? {
        guard let state else { return nil }
        if state.samsung?.tv(ip: ip) != nil { return .samsung }
        if let n = state.netTV?.tv(ip: ip) {
            switch n.kind {
            case .webos: return .webos
            case .roku: return .roku
            case .philips: return .philips
            case .viera: return .viera
            case .firetv: return .fireTV
            default: return nil
            }
        }
        return .androidTV
    }
}

/// The card in Remote access (Tailscale).
struct GatewayBlock: View {
    @ObservedObject var app: AppState
    @ObservedObject private var gw = GatewayController.shared
    @State private var copied = false

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Toggle(tr("Let my devices on the tailnet reach the TV through this Mac"), isOn: $gw.on)
                .font(.system(size: 12.5, weight: .semibold))
            note("Tailscale on the TV isn't needed then: away from home, a phone or a laptop adds the TV by this Mac's Tailscale address and gets the remote, ADB and Cast.")
            if gw.on {
                let tvs = gw.homeTVs
                if tvs.isEmpty { note("No TV at home on the list yet: find or add it first.") }
                ForEach(tvs, id: \.ip) { d in
                    Toggle(isOn: Binding(get: { gw.tvs.contains(d.ip) }, set: { gw.toggle(d.ip, $0) })) {
                        Text(verbatim: "\(d.name) · \(d.ip)").font(.system(size: 12))
                    }
                    .toggleStyle(.checkbox)
                }
                status
            }
            note("Only this Mac's Tailscale address listens, and only devices on your tailnet may connect. While it leads to a TV, the Mac doesn't fall asleep by itself; with the lid closed or the Mac off, the gateway is off too.")
        }
    }

    @ViewBuilder private var status: some View {
        if gw.host.isEmpty {
            note("Tailscale isn't on on this Mac: the gateway waits for its address.")
        } else if !gw.now.lines.isEmpty {
            HStack(spacing: 6) {
                Text(tr("Away from home, add the TV by this address:")).font(.system(size: 11.5))
                Text(verbatim: gw.host).font(.system(size: 11.5, design: .monospaced)).textSelection(.enabled)
                Button(copied ? tr("Copied") : tr("Copy")) {
                    NSPasteboard.general.clearContents()
                    NSPasteboard.general.setString(gw.host, forType: .string)
                    copied = true
                }
                .buttonStyle(LookLinkStyle()).font(.system(size: 11.5))
            }
            ForEach(gw.now.lines.filter { !$0.error.isEmpty }, id: \.port) { l in
                Text(verbatim: "\(l.label) \(l.port): " + tr(l.error))
                    .font(.system(size: 11)).foregroundStyle(.orange)
            }
            ForEach(gw.now.clashes, id: \.port) { c in
                Text(verbatim: "\(c.tvIP):\(c.port) — " + tr("taken by another TV here:") + " \(c.other)")
                    .font(.system(size: 11)).foregroundStyle(.secondary)
            }
            let open = gw.now.lines.reduce(0) { $0 + $1.open }
            if open > 0 {
                Text(verbatim: tr("Connections now:") + " \(open)").font(.system(size: 11)).foregroundStyle(.secondary)
            }
        }
    }

    private func note(_ s: String) -> some View {
        Text(tr(s)).font(.system(size: 11.5)).foregroundStyle(.secondary)
            .fixedSize(horizontal: false, vertical: true)
    }
}
