// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation

/// Port: "Check the connection": step by step, where the way to the chosen TV ends. It only knocks on ports and reads
/// what FlingPort knows: no key, no power, no wake-up call, ADB isn't switched on or connected, and nothing appears on the TV.
public struct ConnectionCheck: Equatable, Sendable {
    public enum Step: String, CaseIterable, Sendable { case network, tv, port, pairing, adb }
    public enum Result: String, Sendable {
        case ok, failed
        /// Works after the person allows it (pairing, "Allow").
        case ask
        /// This TV has no such thing (a Chromecast's remote), or it isn't switched on (ADB): nothing is wrong.
        case none
        /// Not looked at: a step before it failed.
        case skipped
    }
    public struct Line: Equatable, Sendable {
        public let step: Step, result: Result
        /// English; the panel translates.
        public let text: String
    }

    /// The TV it was about: another one may be chosen by the time it ends.
    public let ip: String
    public private(set) var lines: [Line] = []

    public subscript(_ s: Step) -> Result { lines.first { $0.step == s }?.result ?? .skipped }
    /// The first thing to do something about, nil when all is well.
    public var trouble: Line? { lines.first { $0.result == .failed } ?? lines.first { $0.result == .ask } }
}

/// The PC's words where it has them (fling_linkcheck.py).
public enum ConnectionCheckText {
    public static let title = "Check connection"
    public static func caption(_ s: ConnectionCheck.Step) -> String {
        switch s {
        case .network: return "Network"
        case .tv: return "TV on the network"
        case .port: return "Remote"
        case .pairing: return "Pairing"
        case .adb: return "ADB"
        }
    }
    public static let connected = "Connected"
    public static let answers = "Answers"
    public static let silent = SamsungText.noAnswer
    public static let noPort = "The TV is on the network, but its remote doesn't answer yet."
    public static let noRemote = "This TV has none"
    public static let notPaired = "Connect FlingPort to the TV: a code comes up on its screen."
    public static let notAllowed = "The TV has to allow it"
    public static let adb = "Works over ADB"
    public static let adbAway = "Not available now"
    public static let adbOff = "Not connected"
    public static let skipped = "Not checked"
}

public extension AppState {
    /// nil: no TV is chosen.
    func checkConnection() async -> ConnectionCheck? {
        guard let tv = selectedDevice else { return nil }
        let ip = tv.ip, adb = adbTo(), adbPort = adbPorts.port(for: ip).flatMap { UInt16(exactly: $0) }
        let net = selectedNetTV, own = isSamsungSelected || net != nil
        let remotePorts: [UInt16] = isSamsungSelected ? [8002, 8001] : net.map { $0.kind.ports.compactMap { UInt16(exactly: $0) } } ?? [6466]
        let anyPorts = Array(Set(reachabilityPorts(ip) + remotePorts)).sorted()
        // read now: about this TV, whichever is chosen when the knocks come back
        let hasRemote = net.map { !NetTVHub.unfinished.contains($0.kind) } ?? true
        let allowed = isSamsungSelected ? samsung?.remote.hasToken == true : net != nil ? netTV?.asksNothing == true
            : tvPaired || atv?.hasPairing(host: ip) == true
        let onNetwork = checkNetwork(), vpn = vpnTakes(ip), reach = self.reach
        typealias T = ConnectionCheckText
        var out = ConnectionCheck(ip: ip)
        func say(_ s: ConnectionCheck.Step, _ r: ConnectionCheck.Result, _ t: String) { out.add(s, r, t) }

        guard onNetwork else { say(.network, .failed, TVFindText.noNetwork); out.skipRest(); return out }
        say(.network, .ok, T.connected)
        guard await reach(ip, anyPorts) else {
            say(.tv, .failed, vpn ? TVFindText.vpnBlocks : T.silent)
            out.skipRest()
            return out
        }
        say(.tv, .ok, T.answers)
        if !hasRemote { say(.port, .none, T.noRemote); say(.pairing, .none, T.noRemote) }
        else if await reach(ip, remotePorts) {
            say(.port, .ok, T.answers)
            say(.pairing, allowed ? .ok : .ask, allowed ? T.connected : own ? T.notAllowed : T.notPaired)
        } else if own || allowed {
            say(.port, .failed, T.noPort)
            say(.pairing, allowed ? .ok : .skipped, allowed ? T.connected : T.skipped)
        } else { say(.port, .none, T.noRemote); say(.pairing, .none, T.noRemote) }           // a Chromecast
        if adb == ip { say(.adb, .ok, T.adb) }
        else if let adbPort { let there = await reach(ip, [adbPort]); say(.adb, there ? .none : .failed, there ? T.answers : T.adbAway) }
        else { say(.adb, .none, T.adbOff) }
        return out
    }
}

extension ConnectionCheck {
    init(ip: String) { self.ip = ip }
    mutating func add(_ s: Step, _ r: Result, _ t: String) { lines.append(Line(step: s, result: r, text: t)) }
    mutating func skipRest() { for s in Step.allCases.dropFirst(lines.count) { add(s, .skipped, ConnectionCheckText.skipped) } }
}
