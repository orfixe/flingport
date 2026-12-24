// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Extra calls for widgets from another part of FlingPort: "climate.get", "climate.set" and
/// "climate.setup" go to the provider registered for "climate" (WidgetCenter.register). The
/// bridge has already checked the widget's permission when it calls the provider.
@MainActor
public protocol WidgetProvider: AnyObject {
    /// `method` without the namespace ("get", "set", "setup"); `args` as the page sent them:
    /// {} or, for "set", {"id": …, "target": …} / {"id": …, "low": …, "high": …} / {"id": …, "mode": …}.
    /// The result is JSON-like (String, Int, Double, Bool, NSNull, arrays, dictionaries).
    /// Throw WidgetError to reject the page's promise with its message. The provider itself
    /// limits values and how often it sends them on.
    /// `canSet` of a source: what the thermostat allows; the bridge turns it off for a widget without climate.set.
    func widgetCall(_ method: String, _ args: [String: Any]) async throws -> Any
    /// Set at registration. Call it with a new value (the same shape as "get") for
    /// `flingport.on("climate", …)`; only widgets with the read permission get it.
    var widgetEvent: ((Any) -> Void)? { get set }
    /// True while the panel is open and a running widget has the read permission: refresh now and
    /// every 60 s until false.
    func widgetsActive(_ active: Bool)
}

/// At most `limit` calls in any `window` seconds.
public struct WidgetRate: Sendable {
    let limit: Int
    let window: TimeInterval
    private var times: [TimeInterval] = []

    public init(_ limit: Int, per window: TimeInterval = 1) { self.limit = limit; self.window = window }

    public mutating func allow(at now: TimeInterval) -> Bool {
        times.removeAll { now - $0 >= window }
        guard times.count < limit else { return false }
        times.append(now)
        return true
    }
}

/// The native side of `__flingportCall(method, jsonArgs)` for one widget. Which widget it is comes
/// from the object, never from the message; every call is checked here, whatever the page's
/// script did before sending it.
@MainActor
public final class WidgetBridge {
    public enum Reply: Equatable, Sendable { case json(String), error(String) }

    public enum Refusal {
        static let method = "unknown method", args = "wrong arguments", permission = "permission not granted"
        static let busy = "too many calls", paused = "the panel is closed", size = "too big"
        static let failed = "that didn't work", notSetUp = "not set up"
        /// The page was told of another TV than the one chosen now; the cards know this word (e.code).
        public static let switched = "switched"
    }

    /// What each method needs; a method that isn't here doesn't exist.
    private enum Need { case nothing, permission(WidgetPermission) }
    private static let methods: [String: Need] = [
        "boot": .nothing, "resize": .nothing, "blocked": .nothing, "store.get": .nothing, "store.set": .nothing,
        "state": .permission(.state), "key": .permission(.keys), "volume": .permission(.volume),
        "launch": .permission(.launch), "climate.get": .permission(.climate),
        "climate.setup": .permission(.climate), "climate.set": .permission(.climateSet),
        "wifi.networks": .permission(.wifi), "wifi.card": .permission(.wifi), "wifi.forget": .permission(.wifi),
        "sleep.get": .permission(.sleep), "sleep.set": .permission(.sleep),
        "tools.get": .permission(.tools), "tools.run": .permission(.tools),
        "agent.get": .permission(.agent), "agent.run": .permission(.agent), "agent.dim": .permission(.agent),
    ]

    /// Port: is this installed widget FlingPort's own Wi-Fi module, file for file as bundled? Set by
    /// the app (WidgetGlue); without it no widget reaches "wifi", whatever it was allowed.
    public static var ownWiFiModule: @MainActor (InstalledWidget) -> Bool = { _ in false }

    /// The same for FlingPort's own "TV tools" and "Fling Agent".
    public static var ownToolsModule: @MainActor (InstalledWidget) -> Bool = { _ in false }
    public static var ownAgentModule: @MainActor (InstalledWidget) -> Bool = { _ in false }
    public static var ownDimModule: @MainActor (InstalledWidget) -> Bool = { _ in false }
    static func owns(_ w: InstalledWidget, _ p: WidgetPermission) -> Bool {
        p == .tools ? ownToolsModule(w) : p == .agent ? ownAgentModule(w) : p == .dim ? ownDimModule(w) : true
    }
    /// What lets a widget hear of a provider's news. Dimming is Fling Agent's work, on a card of its own.
    static func readers(_ namespace: String) -> [WidgetPermission] {
        namespace == "agent" ? [.agent, .dim] : WidgetPermission(rawValue: namespace).map { [$0] } ?? []
    }
    /// Has the permission, and is FlingPort's own where that is asked for.
    static func hears(_ w: InstalledWidget, _ namespace: String) -> Bool {
        readers(namespace).contains { w.permissions.contains($0) && owns(w, $0) }
    }
    /// "dim": the state, the five levels, and what is missing before they work: ADB, the helper there and running.
    private func dimmingMay(_ method: String, _ a: Args) -> Bool {
        has(.dim) && (method != "agent.run" || ["connect", "install", "start"].contains(a.string("action") ?? ""))
    }

    /// The TV the page was told of last; its presses are for that one.
    private var told: String?
    private func tell(_ value: Any) -> Any {
        told = tv?.widgetState().tvID
        guard let told, var d = value as? [String: Any] else { return value }
        d["tvId"] = told
        return d
    }
    private func sameTV() throws {
        guard let told, let now = tv?.widgetState().tvID, now != told else { return }
        throw WidgetError(Refusal.switched)
    }
    /// What the panel shows by itself (WidgetGlue sets it): "Quick keys" leaves out the keys that only repeat it.
    public static var panel: () -> PanelNow? = { nil }
    /// The state as this widget may see it: keys, levels and links only where it may use them.
    func page(_ s: WidgetState) -> [String: Any] { seen(s).object }
    func seen(_ s: WidgetState) -> WidgetState {
        told = s.tvID
        var s = s
        if let c = s.can {
            s.can = WidgetCan(keys: has(.keys) ? c.keys : [], volume: c.volume && has(.volume), launch: has(.launch) ? c.launch : .no)
            if let now = Self.panel() { s.can = s.can.map { PanelCards.trimmed($0, for: widget, now) } }
        }
        return s
    }

    func stored(_ key: String) -> Any? { store.get(key).flatMap(WidgetJSON.parse) }

    static let maxMessage = 192 * 1024

    /// The widget as approved. A change of config, hosts or height arrives through `update`; the page then loads again.
    public private(set) var widget: InstalledWidget
    private let store: WidgetKV
    private weak var tv: WidgetTV?
    private let provider: (String) -> WidgetProvider?
    private let clock: () -> TimeInterval
    private var all = WidgetRate(100), keys = WidgetRate(20), volumes = WidgetRate(10)
    private var launches = WidgetRate(2, per: 2), writes = WidgetRate(20), sets = WidgetRate(10)

    /// The page is on screen. Closed panel: every call is refused, except a tap that was still on its way (`closing`).
    public var active = false { didSet { if active { lastTaps = nil } } }
    private var lastTaps: TimeInterval?
    /// The panel closes: for a moment the page may still send the thermostat what was tapped just before.
    func closing() {
        if active { lastTaps = clock() + 1 }
        active = false
    }
    var onResize: ((Int) -> Void)?
    /// A host the page tried to reach and may not.
    var onBlocked: ((String) -> Void)?

    public init(widget: InstalledWidget, store: WidgetKV, tv: WidgetTV?,
                provider: @escaping (String) -> WidgetProvider? = { _ in nil },
                clock: @escaping () -> TimeInterval = { ProcessInfo.processInfo.systemUptime }) {
        self.widget = widget
        self.store = store
        self.tv = tv
        self.provider = provider
        self.clock = clock
    }

    /// Changed settings of the same widget: the limits above keep counting.
    func update(_ w: InstalledWidget) { if w.id == widget.id { widget = w } }

    public func has(_ p: WidgetPermission) -> Bool { widget.permissions.contains(p) }

    /// `args`: JSON text.
    public func call(_ method: String, _ args: String) async -> Reply {
        guard active || (method == "climate.set" && lastTaps.map { clock() < $0 } == true) else { return .error(Refusal.paused) }
        guard all.allow(at: clock()) else { return .error(Refusal.busy) }
        guard let need = Self.methods[method] else { return .error(Refusal.method) }
        guard args.utf8.count <= Self.maxMessage else { return .error(Refusal.size) }
        let a = Args(args)
        if case .permission(let p) = need, !has(p), !(p == .agent && dimmingMay(method, a)) { return .error(Refusal.permission) }
        do {
            let value = try await run(method, a)
            guard let text = WidgetJSON.text(value) else { return .error(Refusal.failed) }
            return .json(text)
        } catch let e as WidgetError {
            return .error(WidgetScrub.text(e.message))
        } catch {
            return .error(Refusal.failed)           // a system error's text can hold an address
        }
    }

    private func run(_ method: String, _ a: Args) async throws -> Any {
        switch method {
        case "boot":
            return boot
        case "resize":
            guard let h = a.number("height") else { throw WidgetError(Refusal.args) }
            onResize?(Int(min(10_000, max(0, h.rounded(.up)))))
            return NSNull()
        case "blocked":                     // the page's word: only shown, and only a name that could be approved
            if let host = a.string("host").flatMap(WidgetHostName.checked), !widget.hosts.contains(host) { onBlocked?(host) }
            return NSNull()
        case "state":
            return page(tv?.widgetState() ?? WidgetState())
        case "key":
            guard let name = a.string("key"), let code = WidgetKeys.code(name) else { throw WidgetError(Refusal.args) }
            try sameTV()
            try limit(&keys)
            try await reach().widgetKey(code)
            return true
        case "volume":
            guard let v = a.number("level") else { throw WidgetError(Refusal.args) }
            try sameTV()
            try limit(&volumes)
            try await reach().widgetVolume(Int(min(100, max(0, v)).rounded()))
            return true
        case "launch":
            guard let text = a.string("url"), let url = WidgetLaunch.checked(text) else { throw WidgetError(Refusal.args) }
            try sameTV()
            try limit(&launches)
            try await reach().widgetLaunch(url)
            return true
        case "store.get":
            guard let k = a.string("key") else { throw WidgetError(Refusal.args) }
            return store.get(k).flatMap(WidgetJSON.parse) ?? NSNull()
        case "store.set":
            guard let k = a.string("key") else { throw WidgetError(Refusal.args) }
            try limit(&writes)
            let value = a.named["value"] ?? NSNull()
            guard store.set(k, value is NSNull ? nil : WidgetJSON.text(value)) else { throw WidgetError(Refusal.size) }
            return true
        default:
            return try await provided(method, a)
        }
    }

    private func provided(_ method: String, _ a: Args) async throws -> Any {
        let parts = method.split(separator: ".").map(String.init)
        guard parts.count == 2 else { throw WidgetError(Refusal.method) }
        guard let p = provider(parts[0]) else {
            if method == "climate.get" { return ["configured": false, "sources": [Any]()] as [String: Any] }
            throw WidgetError(Refusal.notSetUp)
        }
        if parts[0] == "wifi" {
            // the password itself is the answer: never scrubbed (an address-like password would
            // break the code), and only for the bundled module
            guard Self.ownWiFiModule(widget) else { throw WidgetError(Refusal.permission) }
            try limit(&sets)
            return try await p.widgetCall(parts[1], a.named)
        }
        let ofTV = parts[0] == "tools" || parts[0] == "agent"
        if ofTV {
            guard Self.hears(widget, parts[0]) else { throw WidgetError(Refusal.permission) }
            if parts[1] != "get" { try sameTV() }
            if parts[1] == "run" { try limit(&launches) }
        }
        if method == "sleep.set", a.number("minutes") != 0 { try sameTV() }        // a timer can be cancelled whatever is chosen
        if parts[1] != "get" { try limit(&sets) }
        let value = allowed(WidgetScrub.value(try await p.widgetCall(parts[1], a.named)))
        return ofTV && parts[1] == "get" ? tell(value) : value
    }

    /// A provider's news for this page.
    func news(_ namespace: String, _ value: Any) -> Any {
        ["tools", "agent"].contains(namespace) ? tell(value) : allowed(value)
    }

    /// {"configured", "sources"} as this widget may see it: nothing to change without climate.set.
    func allowed(_ value: Any) -> Any {
        guard !has(.climateSet), var d = value as? [String: Any], let sources = d["sources"] as? [[String: Any]] else { return value }
        d["sources"] = sources.map { source -> [String: Any] in
            var s = source
            s["canSet"] = false
            return s
        }
        return d
    }

    private func limit(_ r: inout WidgetRate) throws {
        guard r.allow(at: clock()) else { throw WidgetError(Refusal.busy) }
    }

    private func reach() throws -> WidgetTV {
        guard let tv else { throw WidgetError(Refusal.failed) }
        return tv
    }

    /// The module's own settings and the panel's look; nothing about the TV.
    private var boot: [String: Any] {
        let look = tv?.widgetState().look ?? WidgetLook()
        return ["module": widget.module, "config": WidgetJSON.object(widget.config) ?? [:],
                "lang": look.lang, "theme": look.theme, "motion": look.motion, "height": widget.height]
    }

    /// The arguments of a call, a JSON object: {"key": "HOME"}.
    struct Args {
        let named: [String: Any]
        init(_ text: String) { named = WidgetJSON.object(text) ?? [:] }

        func string(_ name: String) -> String? { named[name] as? String }

        /// Not true / false, which Foundation would turn into 1 / 0.
        func number(_ name: String) -> Double? {
            guard let n = named[name] as? NSNumber, CFGetTypeID(n) != CFBooleanGetTypeID(), n.doubleValue.isFinite else { return nil }
            return n.doubleValue
        }
    }
}
