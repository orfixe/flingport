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
    public init(_ state: State, code: Int? = nil, problems: [TVReport.Problem] = [], dim: Int? = nil) {
        self.state = state; self.code = code; self.problems = problems; self.dim = dim
    }
}

/// Port: `flingport.agent` for FlingPort's own "Fling Agent" card (WidgetBridge.ownAgentModule), one contract with the PC.
///   agent.get {}                → {"state", "code", "problems": [{"code", "detail"}], "dim", "busy", "online"}
///   agent.run {"action": name}  → true: connect (ADB isn't up), install (missing, old), start (silent), refresh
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
    private let read: () async -> AgentLook?
    private let connect: () -> Void
    private let bring: () async -> Void
    private let setDim: (Int) async -> Int
    private var sink: AnyCancellable?
    private var at: Place?
    private var look: AgentLook
    private var busy = false, reading = false
    private var watch: Task<Void, Never>?
    public var widgetEvent: ((Any) -> Void)?
    /// No agent can be on this TV: the card isn't shown.
    public var onEmpty: ((Bool) -> Void)? { didSet { onEmpty?(at == nil) } }

    /// `read`: blocking work off the main actor, nil when ADB went. `bring`: installs or updates, allows, starts.
    public init(changes: AnyPublisher<Void, Never>, place: @escaping () -> Place?, read: @escaping () async -> AgentLook?,
                connect: @escaping () -> Void, bring: @escaping () async -> Void, dim: @escaping (Int) async -> Int) {
        self.place = place; self.read = read; self.connect = connect; self.bring = bring; setDim = dim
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

    func refresh() async {
        guard !reading, !busy, let asked = at, asked.adb else { return }
        reading = true
        let r = await read()
        reading = false
        guard at == asked else { await refresh(); return }           // another TV meanwhile
        if let r, !busy { show(r) }
    }

    private var data: [String: Any] {
        ["state": look.state.rawValue, "code": look.code.map { $0 as Any } ?? NSNull(), "dim": look.dim.map { $0 as Any } ?? NSNull(),
         "problems": look.problems.map { ["code": $0.code, "detail": $0.detail] }, "busy": busy ? "install" : "", "online": at?.adb == true]
    }

    public func widgetCall(_ method: String, _ args: [String: Any]) async throws -> Any {
        moved()
        switch method {
        case "get":
            return data
        case "dim":
            guard args.count == 1, let n = args["level"] as? NSNumber, CFGetTypeID(n) != CFBooleanGetTypeID(),
                  let level = TVAgent.dimChoices.first(where: { Double($0) == n.doubleValue }) else { throw WidgetError(WidgetBridge.Refusal.args) }
            guard look.dim != nil, !busy, let asked = at, asked.adb else { throw WidgetError(ToolsWidgetProvider.notOffered) }
            let now = await setDim(level)
            guard at == asked else { return true }
            var l = look
            l.dim = now
            show(l)
            guard now == level else { throw WidgetError(WidgetBridge.Refusal.failed) }
            return true
        case "run":
            guard args.count == 1, let action = args["action"] as? String, ["connect", "install", "start", "refresh"].contains(action) else {
                throw WidgetError(WidgetBridge.Refusal.args)
            }
            guard at != nil else { throw WidgetError(ToolsWidgetProvider.notOffered) }
            guard !busy else { throw WidgetError(WidgetBridge.Refusal.busy) }
            switch (action, look.state) {
            case ("connect", _) where at?.adb == false:
                connect()
            case (_, _) where at?.adb == false:
                throw WidgetError(ToolsWidgetProvider.notOffered)
            case ("refresh", _):
                await refresh()
            case ("install", .missing), ("install", .old), ("start", .silent):
                let asked = at
                busy = true
                widgetEvent?(data)
                await bring()
                busy = false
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
