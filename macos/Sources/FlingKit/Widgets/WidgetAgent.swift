// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Combine
import Foundation

/// How Fling Agent on the TV is, for its card.
public struct AgentLook: Equatable, Sendable {
    public enum State: String, Sendable { case checking, noadb, missing, old, silent, ok }
    public var state: State
    public var code: Int?
    public var problems: [TVReport.Problem] = []
    /// nil: this agent can't dim.
    public var dim: Int?
    /// Plain numbers (bytes, °C, dBm); the page words them.
    public struct Facts: Equatable, Sendable {
        public var numbers: [String: Int] = [:]
        public var wired = false
        public init(numbers: [String: Int] = [:], wired: Bool = false) { self.numbers = numbers; self.wired = wired }
        var json: [String: Any] { numbers.mapValues { $0 as Any }.merging(wired ? ["wired": true] : [:]) { a, _ in a } }
    }
    public var facts = Facts()

    private static let rows = ["ram_free": "ramFree", "ram_total": "ramTotal", "disk_free": "diskFree", "disk_total": "diskTotal",
                               "temp_c": "temp", "wifi_rssi": "rssi"]
    /// From `health`'s rows; what isn't there, or isn't a number, is left out.
    static func facts(_ rows: [String: String]) -> Facts {
        var f = Facts(wired: rows["network"] == "ethernet")
        for (row, name) in Self.rows {
            if let n = rows[row].flatMap(Double.init), n.isFinite, abs(n) < 1e15 { f.numbers[name] = Int(n.rounded()) }
        }
        return f
    }
    public init(_ state: State, code: Int? = nil, problems: [TVReport.Problem] = [], dim: Int? = nil, facts: Facts = Facts()) {
        self.state = state; self.code = code; self.problems = problems; self.dim = dim; self.facts = facts
    }
}

/// "Free up memory": Android closes what it counts as background itself and trims the apps' caches.
public struct AgentClean: Equatable, Sendable {
    /// Bytes: freed, and free now.
    public var ram, disk, ramFree, diskFree: Int
    static let command = "grep MemAvailable /proc/meminfo; df -k /data | tail -1; am kill-all; pm trim-caches 999G; sleep 1; echo ---; "
        + "grep MemAvailable /proc/meminfo; df -k /data | tail -1; echo done"

    /// nil: it didn't get to the end, or the numbers aren't there.
    init?(_ out: String) {
        let lines = out.split(whereSeparator: \.isNewline).map { $0.trimmingCharacters(in: .whitespaces) }
        guard lines.last == "done", let mid = lines.firstIndex(of: "---") else { return nil }
        func read(_ part: ArraySlice<String>) -> (ram: Int, disk: Int)? {
            func kb(_ line: String?, _ i: Int) -> Int? {
                let f = line?.split(separator: " ") ?? []
                return f.count > i ? Int(f[i]) : nil
            }
            guard let ram = kb(part.first { $0.hasPrefix("MemAvailable:") }, 1),
                  let disk = kb(part.first { $0.hasSuffix("/data") || $0.contains("% /") }, 3) else { return nil }
            return (ram, disk)
        }
        guard let was = read(lines[..<mid]), let now = read(lines[mid...]) else { return nil }
        ram = max(0, now.ram - was.ram) * 1024
        disk = max(0, now.disk - was.disk) * 1024
        ramFree = now.ram * 1024
        diskFree = now.disk * 1024
    }
}

/// Port: `flingport.agent` for FlingPort's own "Fling Agent" card (WidgetBridge.ownAgentModule), one contract with the PC.
///   agent.get {}                → {"state", "code", "problems": [{"code", "detail"}], "dim", "busy", "online"} and, in ok
///                                 and old, "facts": {ramFree, ramTotal, diskFree, diskTotal, temp, rssi, wired}
///   agent.run {"action": name}  → true: connect (ADB isn't up), install (missing, old), start (silent), refresh (checks now);
///                                 {"ram", "disk"} bytes freed: clean (ok, old, silent)
///   agent.dim {"level": N}      → true: 0, 20 … 80
@MainActor
public final class AgentWidgetProvider: WidgetProvider {
    public static let module = "MMM-FlingPortAgent"
    /// Where the chosen TV is reached: nil where there can be no agent (no TV, a Samsung, LG, Roku…).
    public struct Place: Equatable, Sendable {
        public var ip: String, adb: Bool
        public init(ip: String, adb: Bool) { self.ip = ip; self.adb = adb }

        @MainActor public init?(state: AppState, adb: String?) {
            guard let ip = state.selectedDevice?.ip, !state.isSamsungSelected, !state.isNetTVSelected,
                  adb == ip || state.hasRemotePort[ip] != false else { return nil }
            self.init(ip: ip, adb: adb == ip)
        }
    }
    static let every: Duration = .seconds(60)

    private let place: () -> Place?
    private let read: (_ fresh: Bool) async -> AgentLook?
    private let connect: () -> Void
    private let bring: () async -> Void
    private let clean: () async -> AgentClean?
    private let setDim: (Int) async -> Int
    private var sink: AnyCancellable?
    private var at: Place?
    private var look: AgentLook
    private enum Busy: String { case no = "", install, clean }
    private var busy = Busy.no, reading = false
    private var watch: Task<Void, Never>?
    public var widgetEvent: ((Any) -> Void)?
    /// No agent can be on this TV: the card isn't shown.
    public var onEmpty: ((Bool) -> Void)? { didSet { onEmpty?(at == nil) } }

    /// `read`: blocking work off the main actor, nil when ADB went. `bring`: installs or updates, allows, starts.
    public init(changes: AnyPublisher<Void, Never>, place: @escaping () -> Place?, read: @escaping (_ fresh: Bool) async -> AgentLook?,
                connect: @escaping () -> Void, bring: @escaping () async -> Void, clean: @escaping () async -> AgentClean?, dim: @escaping (Int) async -> Int) {
        self.place = place; self.read = read; self.connect = connect; self.bring = bring; self.clean = clean; setDim = dim
        at = place()
        look = AgentLook(at?.adb == true ? .checking : .noadb)
        sink = changes.sink { [weak self] in self?.moved() }
    }

    private func moved() {
        let now = place()
        guard now != at else { return }
        let was = at
        at = now
        if (was == nil) != (now == nil) { onEmpty?(now == nil) }
        // the same TV asleep, or awake again: what was known last stays, and nothing can be asked of it meanwhile
        if let was, was.ip == now?.ip, ![.checking, .noadb].contains(look.state) { widgetEvent?(data) }
        else { show(AgentLook(now?.adb == true ? .checking : .noadb)) }
        if watch != nil { Task { await refresh() } }
    }

    private func show(_ new: AgentLook) {
        guard new != look else { return }
        look = new
        widgetEvent?(data)
    }

    func refresh(fresh: Bool = false, freed: AgentClean? = nil) async {
        // the answer to a press comes after a check of its own, not after the one already on its way
        while fresh, reading { try? await Task.sleep(for: .milliseconds(100)) }
        guard !reading, busy == .no, let asked = at, asked.adb else { return }
        reading = true
        let r = await read(fresh)
        reading = false
        guard at == asked else { await refresh(); return }           // another TV meanwhile
        guard var r, busy == .no else { return }
        // the agent looks again only every 5 s: right after a clean-up its numbers may be the old ones
        if let freed {
            r.facts.numbers["ramFree"] = freed.ramFree
            r.facts.numbers["diskFree"] = freed.diskFree
        }
        show(r)
    }

    private var data: [String: Any] {
        var d: [String: Any] = ["state": look.state.rawValue, "code": look.code.map { $0 as Any } ?? NSNull(), "dim": look.dim.map { $0 as Any } ?? NSNull(),
         "problems": look.problems.map { ["code": $0.code, "detail": $0.detail] }, "busy": busy.rawValue, "online": at?.adb == true]
        if [.ok, .old].contains(look.state), look.facts != .init() { d["facts"] = look.facts.json }
        return d
    }

    public func widgetCall(_ method: String, _ args: [String: Any]) async throws -> Any {
        moved()
        switch method {
        case "get":
            return data
        case "dim":
            guard args.count == 1, let n = args["level"] as? NSNumber, CFGetTypeID(n) != CFBooleanGetTypeID(),
                  let level = TVAgent.dimChoices.first(where: { Double($0) == n.doubleValue }) else { throw WidgetError(WidgetBridge.Refusal.args) }
            guard look.dim != nil, busy == .no, let asked = at, asked.adb else { throw WidgetError(ToolsWidgetProvider.notOffered) }
            let now = await setDim(level)
            guard at == asked else { return true }
            var l = look
            l.dim = now
            show(l)
            guard now == level else { throw WidgetError(WidgetBridge.Refusal.failed) }
            return true
        case "run":
            guard args.count == 1, let action = args["action"] as? String, ["connect", "install", "start", "refresh", "clean"].contains(action) else {
                throw WidgetError(WidgetBridge.Refusal.args)
            }
            guard at != nil else { throw WidgetError(ToolsWidgetProvider.notOffered) }
            guard busy == .no else { throw WidgetError(WidgetBridge.Refusal.busy) }
            switch (action, look.state) {
            case ("connect", _) where at?.adb == false:
                connect()
            case (_, _) where at?.adb == false:
                throw WidgetError(ToolsWidgetProvider.notOffered)
            case ("refresh", _):
                await refresh(fresh: true)
            case ("clean", .ok), ("clean", .old), ("clean", .silent):
                let asked = at
                busy = .clean
                widgetEvent?(data)
                let freed = await clean()
                busy = .no
                widgetEvent?(data)
                await refresh(fresh: true, freed: at == asked ? freed : nil)
                guard at == asked else { throw WidgetError(ToolsWidgetProvider.notOffered) }      // another TV's card by now
                guard let freed else { throw WidgetError(WidgetBridge.Refusal.failed) }
                return ["ram": freed.ram, "disk": freed.disk]
            case ("install", .missing), ("install", .old), ("start", .silent):
                let asked = at
                busy = .install
                widgetEvent?(data)
                await bring()
                busy = .no
                widgetEvent?(data)
                await refresh()
                guard at == asked else { return true }
                if [.missing, .old, .silent].contains(look.state) { throw WidgetError(WidgetBridge.Refusal.failed) }
            default:
                throw WidgetError(ToolsWidgetProvider.notOffered)
            }
            return true
        default:
            throw WidgetError(WidgetBridge.Refusal.method)
        }
    }

    public func widgetsActive(_ active: Bool) {
        watch?.cancel()
        watch = !active ? nil : Task { [weak self] in
            self?.moved()
            while !Task.isCancelled {
                await self?.refresh()
                try? await Task.sleep(for: Self.every)
            }
        }
    }
}
