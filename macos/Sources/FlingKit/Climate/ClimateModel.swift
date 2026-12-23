// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import CryptoKit
import Foundation

/// Port: room temperature and the thermostat (desktop/fling_climate.py). The widget sees an opaque
/// id and a code, never an address, a token, an entity or the name of a shortcut.
public struct ClimateError: Error, Equatable, Sendable, CustomStringConvertible {
    public enum Code: String, Sendable, CaseIterable {
        case address, insecure, unreachable, tls, redirect
        case notHA = "not_ha"
        case starting            // Home Assistant is there, but not up yet, or broken (5xx)
        case auth, blocked, busy, missing, unavailable, refused, invalid, locked
        case shortcut            // no shortcut of that name
        case output              // the shortcut ran and gave no temperature
    }
    public let code: Code
    public init(_ code: Code) { self.code = code }
    public var description: String { code.rawValue }
    /// Asking again after these only gets this Mac banned by Home Assistant.
    var halts: Bool { code == .auth || code == .blocked }
}

/// One thermostat or sensor, as flingport.climate gives it.
public struct ClimateSource: Equatable, Sendable {
    public enum Kind: String, Sendable { case thermostat, sensor }
    public var id: String
    public var name: String
    public var kind: Kind
    public var current: Double?
    public var target: Double?
    public var low: Double?
    public var high: Double?
    public var min: Double?
    public var max: Double?
    public var step: Double?
    public var unit = "C"
    public var humidity: Double?
    public var mode: String?
    public var modes: [String] = []
    public var canSet = false
    public var readAt: Int64?            // ms since 1970
    public var error: ClimateError.Code?

    public init(id: String, name: String, kind: Kind = .thermostat, error: ClimateError.Code? = nil) {
        self.id = id
        self.kind = kind
        self.name = name
        self.error = error
    }

    /// For JSONSerialization: every key is there, null when unknown.
    public var json: [String: Any] {
        func v(_ x: Any?) -> Any { x ?? NSNull() }
        var d: [String: Any] = ["id": id, "name": name, "kind": kind.rawValue, "unit": unit, "modes": modes, "canSet": canSet]
        d["current"] = v(current)
        d["target"] = v(target)
        d["low"] = v(low)
        d["high"] = v(high)
        d["min"] = v(min)
        d["max"] = v(max)
        d["step"] = v(step)
        d["humidity"] = v(humidity)
        d["mode"] = v(mode)
        d["readAt"] = v(readAt)
        d["error"] = v(error?.rawValue)
        return d
    }
}

public struct ClimateSnapshot: Equatable, Sendable {
    public var configured: Bool
    public var sources: [ClimateSource]
    public var json: [String: Any] { ["configured": configured, "sources": sources.map { $0.json }] }
}

public enum ClimateChange: Equatable, Sendable {
    case target(Double)
    case range(low: Double, high: Double)
    case mode(String)

    /// The widget's {target} | {low, high} | {mode}; anything else is `invalid`.
    public init(json: [String: Any]) throws {
        func number(_ key: String) throws -> Double {
            guard !(json[key] is String), let v = ClimateProto.num(json[key]) else { throw ClimateError(.invalid) }
            return v
        }
        let keys = json.keys.sorted()
        if keys == ["target"] {
            self = .target(try number("target"))
        } else if keys == ["high", "low"] {
            self = .range(low: try number("low"), high: try number("high"))
        } else if keys == ["mode"], let m = json["mode"] as? String {
            self = .mode(m)
        } else {
            throw ClimateError(.invalid)
        }
    }

    var isMode: Bool { if case .mode = self { return true } else { return false } }
}

/// Something that knows the temperature. ClimateHub makes one call at a time for reading and one
/// for changing, but the two may overlap.
public protocol ClimateProvider: Sendable {
    /// The chosen sources before anything was read.
    func blank() -> [ClimateSource]
    /// A problem with one source is its `error`; a problem with all of them is thrown (ClimateError).
    func read(now: Int64) async throws -> [ClimateSource]
    /// A change that ClimateProto.check has passed.
    func send(_ id: String, _ change: ClimateChange) async throws
}

/// The parts without a network: addresses, numbers, states.
public enum ClimateProto {
    static func matches(_ text: String, _ pattern: String) -> Bool {
        text.range(of: "^(?:\(pattern))\\z", options: .regularExpression) != nil
    }

    public static func isEntity(_ s: String) -> Bool { matches(s, "(climate|sensor)\\.[a-z0-9_]{1,200}") }

    // MARK: address and token

    /// The bytes of an IPv4 or IPv6 address (a mapped IPv4 one as IPv4), nil for a name.
    static func ipBytes(_ text: String) -> [UInt8]? {
        let t = String(text.prefix { $0 != "%" })
        var v4 = in_addr()
        if inet_pton(AF_INET, t, &v4) == 1 { return withUnsafeBytes(of: v4) { Array($0) } }
        var v6 = in6_addr()
        guard inet_pton(AF_INET6, t, &v6) == 1 else { return nil }
        let b: [UInt8] = withUnsafeBytes(of: v6) { Array($0) }
        let mapped = b[0..<10].allSatisfy { $0 == 0 } && b[10] == 0xff && b[11] == 0xff
        return mapped ? Array(b[12...]) : b
    }

    /// A loopback, private, link-local or Tailscale address.
    public static func isHomeIP(_ text: String) -> Bool {
        guard let b = ipBytes(text) else { return false }
        if b.count == 4 {
            switch (b[0], b[1]) {
            case (10, _), (127, _), (192, 168), (169, 254): return true
            case (172, 16...31), (100, 64...127): return true
            default: return false
            }
        }
        let loopback = b.dropLast().allSatisfy { $0 == 0 } && b[15] == 1
        let unique = b[0] & 0xfe == 0xfc
        let link = b[0] == 0xfe && b[1] & 0xc0 == 0x80
        return loopback || unique || link
    }

    /// This Mac itself: "localhost", 127.x.x.x, ::1.
    public static func isThisMac(_ host: String) -> Bool {
        let h = host.lowercased().trimmingCharacters(in: CharacterSet(charactersIn: "[]"))
        if h == "localhost" { return true }
        guard let b = ipBytes(h) else { return false }
        return b.count == 4 ? b[0] == 127 : b.dropLast().allSatisfy { $0 == 0 } && b[15] == 1
    }

    /// A host that can only be meant for the home network. What it resolves to is checked again
    /// when connecting.
    public static func isHomeName(_ host: String) -> Bool {
        if ipBytes(host) != nil { return isHomeIP(host) }
        let ends = [".local", ".lan", ".home", ".home.arpa", ".internal"]
        return !host.isEmpty && (!host.contains(".") || ends.contains { host.hasSuffix($0) })
    }

    /// What the user typed → "scheme://host[:port]". A page's path is dropped. Without a scheme:
    /// http at home, https elsewhere.
    public static func cleanURL(_ typed: String) throws -> String {
        let text = typed.trimmingCharacters(in: .whitespacesAndNewlines)
        let bad = CharacterSet.whitespacesAndNewlines.union(.controlCharacters).union(CharacterSet(charactersIn: "\\"))
        guard !text.isEmpty, text.rangeOfCharacter(from: bad) == nil else { throw ClimateError(.address) }
        let bare = !text.contains("://")
        guard let u = URLComponents(string: bare ? "http://" + text : text) else { throw ClimateError(.address) }
        let typedScheme = (u.scheme ?? "").lowercased()
        guard typedScheme == "http" || typedScheme == "https", u.user == nil, u.password == nil else { throw ClimateError(.address) }
        var host = (u.encodedHost ?? "").lowercased().trimmingCharacters(in: CharacterSet(charactersIn: "[]"))
        while host.hasSuffix(".") { host.removeLast() }
        let v6 = host.contains(":")
        let fine = v6 ? ipBytes(host) != nil && !host.contains("%") : matches(host, "[a-z0-9._-]+")
        guard fine else { throw ClimateError(.address) }
        if let p = u.port, !(1...65535).contains(p) { throw ClimateError(.address) }
        let home = isHomeName(host)
        let scheme = bare ? (home ? "http" : "https") : typedScheme
        if scheme == "http" && !home { throw ClimateError(.insecure) }
        let shown = v6 ? "[\(host)]" : host
        let port = u.port.map { ":\($0)" } ?? ""
        return "\(scheme)://\(shown)\(port)"
    }

    /// Where a Home Assistant may be for what was typed. Without a port: at home on its usual one first, then as typed;
    /// over https (a proxy, an address on the internet) as typed first.
    public static func places(_ typed: String, usual: Int = 8123) throws -> [String] {
        let clean = try cleanURL(typed)
        guard var u = URLComponents(string: clean), u.port == nil, !hasPort(typed) else { return [clean] }
        u.port = usual
        guard let other = u.string else { return [clean] }
        return u.scheme == "https" ? [clean, other] : [other, clean]
    }

    /// ":80" typed by hand is meant, though URLs drop it.
    private static func hasPort(_ typed: String) -> Bool {
        let text = typed.trimmingCharacters(in: .whitespacesAndNewlines)
        return URLComponents(string: text.contains("://") ? text : "http://" + text)?.port != nil
    }

    public static func cleanToken(_ typed: String) throws -> String {
        let t = typed.trimmingCharacters(in: .whitespacesAndNewlines)
        guard matches(t, "[A-Za-z0-9._~+/=-]{8,4096}") else { throw ClimateError(.auth) }
        return t
    }

    // MARK: numbers and states

    static func rounded(_ v: Double, _ digits: Int) -> Double {
        let p = pow(10.0, Double(digits))
        let r = (v * p).rounded() / p
        return r.isFinite ? r : v          // 1e308: an infinity isn't JSON, and every card would lose its answer
    }

    /// A finite number (Home Assistant sends sensor values as text), else nil.
    static func num(_ v: Any?) -> Double? {
        var d: Double?
        if let s = v as? String {
            d = Double(s)
        } else if let n = v as? NSNumber {
            if CFGetTypeID(n) == CFBooleanGetTypeID() { return nil }
            d = n.doubleValue
        }
        guard let d, d.isFinite else { return nil }
        return rounded(d, 2)
    }

    static func unitOf(_ v: Any?) -> String? {
        guard let s = v as? String else { return nil }
        switch s {
        case "°C", "C", "\u{2103}": return "C"
        case "°F", "F", "\u{2109}": return "F"
        default: return nil
        }
    }

    static func convert(_ v: Double, _ from: String, _ to: String) -> Double {
        if from == to { return v }
        return to == "F" ? rounded(v * 9 / 5 + 32, 1) : rounded((v - 32) * 5 / 9, 1)
    }

    /// Home Assistant gives the step in the thermostat's own unit and rounds °F to whole degrees.
    static func stepOf(_ raw: Any?, _ unit: String) -> Double {
        let least = unit == "F" ? 1.0 : 0.5
        guard let s = num(raw), s > 0 else { return least }
        return max(s, least)
    }

    /// On the step's grid and inside lo…hi (halves go up, the same on every platform).
    static func clamp(_ v: Double, _ lo: Double, _ hi: Double, _ step: Double) -> Double {
        let onGrid = (v / step + 0.5).rounded(.down) * step
        return rounded(min(max(onGrid, lo), hi), 2)
    }

    static func limits(_ lo: Double?, _ hi: Double?, _ unit: String) -> (Double, Double) {
        if let lo, let hi, lo < hi { return (lo, hi) }
        return unit == "F" ? (45, 95) : (7, 35)          // Home Assistant's own defaults
    }

    static func sourceID(_ key: String, kind: String = "ha") -> String {
        let hash = SHA256.hash(data: Data("\(kind)|\(key)".utf8))
        let hex = hash.map { String(format: "%02x", $0) }.joined()
        return "c" + String(hex.prefix(12))
    }

    /// A climate.* state → the widget's source.
    static func thermostat(_ state: [String: Any], unit fallback: String, now: Int64, name: String = "") -> ClimateSource {
        let entity = state["entity_id"] as? String ?? ""
        let a = state["attributes"] as? [String: Any] ?? [:]
        var title = a["friendly_name"] as? String ?? ""
        if title.isEmpty { title = name.isEmpty ? entity : name }
        var s = ClimateSource(id: sourceID(entity), name: title)
        guard let mode = state["state"] as? String, mode != "unavailable", mode != "unknown" else {
            s.error = .unavailable
            return s
        }
        let u = unitOf(a["temperature_unit"]) ?? fallback
        let feats = num(a["supported_features"]).flatMap { Int(exactly: $0) } ?? 0
        let (lo, hi) = limits(num(a["min_temp"]), num(a["max_temp"]), u)
        let low = num(a["target_temp_low"]), high = num(a["target_temp_high"])
        let keepsRange = mode == "heat_cool" || mode == "auto"
        let ranged = feats & 2 != 0 && keepsRange && low != nil && high != nil
        s.current = num(a["current_temperature"])
        s.humidity = num(a["current_humidity"])
        s.unit = u
        s.min = lo
        s.max = hi
        s.step = stepOf(a["target_temp_step"], u)
        s.mode = mode
        s.modes = (a["hvac_modes"] as? [Any] ?? []).compactMap { $0 as? String }
        if ranged {
            s.low = low
            s.high = high
        } else if feats & 1 != 0 {
            s.target = num(a["temperature"])
        }
        s.readAt = now
        s.canSet = feats & 3 != 0 || s.modes.count > 1
        return s
    }

    /// A sensor.* state → its number (a temperature in `unit`), or nil.
    static func sensorValue(_ state: [String: Any], unit: String, humidity: Bool) -> Double? {
        guard let v = num(state["state"]) else { return nil }
        if humidity { return v }
        let raw = (state["attributes"] as? [String: Any])?["unit_of_measurement"] as? String
        if raw == "K" { return convert(rounded(v - 273.15, 1), "C", unit) }
        return convert(v, unitOf(raw) ?? unit, unit)
    }

    /// `change` checked against the thermostat and clamped.
    static func check(_ s: ClimateSource, _ change: ClimateChange) throws -> ClimateChange {
        if !s.canSet || s.error == .unavailable || s.error == .missing { throw ClimateError(s.error ?? .invalid) }
        if case .mode(let m) = change {
            guard s.modes.contains(m) else { throw ClimateError(.invalid) }
            return change
        }
        guard let lo = s.min, let hi = s.max, let step = s.step else { throw ClimateError(.invalid) }
        switch change {
        case .target(let v):
            guard s.target != nil, v.isFinite else { throw ClimateError(.invalid) }
            return .target(clamp(v, lo, hi, step))
        case .range(let a, let b):
            guard s.low != nil, s.high != nil, a.isFinite, b.isFinite else { throw ClimateError(.invalid) }
            let low = clamp(a, lo, hi, step), high = clamp(b, lo, hi, step)
            guard low <= high else { throw ClimateError(.invalid) }
            return .range(low: low, high: high)
        case .mode:
            return change
        }
    }
}
