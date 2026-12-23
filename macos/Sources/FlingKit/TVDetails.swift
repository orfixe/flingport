// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation

/// Port (Android `MainActivity.showTvInfo`): the TV itself — model, Android, screen, memory and storage — as the
/// helper program (tv-icons.dex, "info") prints it, a "key TAB value" line each. What the TV didn't say is nil or
/// empty, never a guess. Only reads.
public struct TVDetails: Equatable, Sendable {
    /// Memory or storage, in bytes.
    public struct Room: Equatable, Sendable {
        public let free, total: Int64
        /// 0…1.
        public var used: Double { total <= 0 ? 0 : min(1, max(0, 1 - Double(free) / Double(total))) }
        /// Less than a tenth is free.
        public var low: Bool { used > 0.9 }
        public init(free: Int64, total: Int64) { self.free = free; self.total = total }
    }

    public var maker = "", model = "", android = "", patch = ""
    public var width: Int?, height: Int?, refresh: Int?
    public var memory: Room?, storage: Room?
    /// Seconds since the TV started.
    public var uptime: Int?
    public var apps: Int?

    public init() {}

    /// "Xiaomi MiTV-AXSO1", without the maker twice.
    public var name: String {
        if !maker.isEmpty, model.lowercased().contains(maker.lowercased()) { return model }
        return [maker, model].filter { !$0.isEmpty }.joined(separator: " ")
    }

    public static func parse(_ out: String) -> TVDetails {
        var v: [String: String] = [:]
        for line in out.split(whereSeparator: \.isNewline) {
            let f = line.split(separator: "\t", maxSplits: 1)
            guard f.count == 2 else { continue }
            let clean = String(String.UnicodeScalarView(f[1].unicodeScalars.filter { !CharacterSet.controlCharacters.contains($0) }))
                .trimmingCharacters(in: .whitespaces)
            if !clean.isEmpty { v[f[0].trimmingCharacters(in: .whitespaces)] = String(clean.prefix(60)) }
        }
        func number(_ s: String?) -> Int64? { s.flatMap { Int64($0) }.flatMap { $0 > 0 ? $0 : nil } }
        func small(_ s: String?) -> Int? { number(s).flatMap { Int(exactly: $0) } }
        func room(_ key: String) -> Room? {
            guard let total = number(v[key + "_total"]), let free = v[key + "_free"].flatMap({ Int64($0) }), (0...total).contains(free) else { return nil }
            return Room(free: free, total: total)
        }
        var d = TVDetails()
        d.maker = v["manufacturer"] ?? ""
        d.model = v["model"] ?? ""
        d.android = v["android"] ?? ""
        d.patch = v["security"] ?? ""
        let size = (v["screen"] ?? "").split(separator: "x").map { small(String($0)) }
        if size.count == 2, let w = size[0], let h = size[1] { d.width = w; d.height = h }
        d.refresh = small(v["refresh"])
        d.memory = room("ram")
        d.storage = room("disk")
        d.uptime = small(v["uptime"])
        d.apps = small(v["apps"])
        return d
    }

    /// Without the helper: what any TV says over ADB by itself.
    static let plain = [("manufacturer", "ro.product.manufacturer"), ("model", "ro.product.model"),
                        ("android", "ro.build.version.release"), ("security", "ro.build.version.security_patch")]
        .map { "printf '\($0.0)\\t%s\\n' \"$(getprop \($0.1))\"" }.joined(separator: "; ")

    /// `dex`: the helper program, nil when the person hasn't allowed it. Blocking: call off the main actor.
    static func read(ip: String, adb: ADBClient, dex: String?) throws -> TVDetails {
        let out: String, problem: String?
        if let dex {
            (out, problem) = try TVIcons.runHelper("info", ip: ip, adb: adb, dex: dex, timeout: 20)
        } else {
            let r = try adb.shell(ip, plain, timeout: 10)
            out = r.stdout
            problem = r.exitCode == 0 ? nil : ADBParse.lastLine(r.stderr + r.stdout) ?? "exit \(r.exitCode)"
        }
        let d = parse(out)
        if d == TVDetails() { throw TVAgentError(problem ?? ADBParse.lastLine(out) ?? "no answer") }
        return d
    }
}

/// The TV's details and how Fling Agent on it is.
public struct TVReport: Equatable, Sendable {
    public enum Agent: Equatable, Sendable {
        case missing, silent, fine
        /// What it found wrong: "disk_low" and "348 MB".
        case problems([Problem])
    }
    public struct Problem: Equatable, Sendable {
        public let code, detail: String
        public init(code: String, detail: String) { self.code = code; self.detail = detail }
    }

    public var details: TVDetails
    /// nil: the TV didn't say.
    public var agent: Agent?
    /// Fling Agent is there, but older than this FlingPort's.
    public var agentIsOld: Bool
    /// An app is on the screen that can be closed: not the home screen, not the system's.
    public var appInFront: Bool

    public init(details: TVDetails, agent: Agent?, agentIsOld: Bool, appInFront: Bool = false) {
        self.details = details; self.agent = agent; self.agentIsOld = agentIsOld; self.appInFront = appInFront
    }

    /// The problems a person can see to; the standby ones FlingPort looks after itself (as on Android).
    static func agent(_ h: TVAgent.Health) -> Agent {
        let own = ["net_standby_off", "vendor_suspend", "wifi_sleeps"]
        let left = h.problems.filter { !own.contains($0.code) }.map { Problem(code: $0.code, detail: $0.detail) }
        return left.isEmpty ? .fine : .problems(left)
    }
}
