// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: the temperature from the user's own shortcut, e.g. one that asks Apple Home. One shortcut
/// ends with the temperature as text or JSON; an optional second one takes the new target as its
/// input. The value goes to it in a file, never through a shell.
///
/// Text: "21.5", "21,5 °C", "71 °F, 34 %". JSON: {"name", "current", "humidity", "target", "min",
/// "max", "step", "unit", "mode"}, where numbers may be text with their unit; only "current" is
/// needed. Not tried with a real Apple Home.
public final class ShortcutsClimate: ClimateProvider, @unchecked Sendable {
    static let tool = "/usr/bin/shortcuts"
    static let timeout: TimeInterval = 30

    private let readName: String
    private let setName: String
    private let unit: String
    private let runner: ProcessRunning

    /// `unit` counts when the shortcut doesn't say one.
    public init(read: String, set: String = "", unit: String = ShortcutsClimate.systemUnit,
                runner: ProcessRunning = SystemProcessRunner()) throws {
        readName = try Self.cleanName(read)
        setName = set.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ? "" : try Self.cleanName(set)
        self.unit = unit
        self.runner = runner
    }

    /// The Mac's own temperature unit (System Settings → General → Language & Region → Temperature), which
    /// a person can set apart from the region's measures; without it, the region's.
    public static var systemUnit: String { unit(chosen: UserDefaults.standard.string(forKey: "AppleTemperatureUnit"),
                                                usMeasures: Locale.current.measurementSystem == .us) }

    static func unit(chosen: String?, usMeasures: Bool) -> String {
        switch chosen?.lowercased() {
        case "celsius": return "C"
        case "fahrenheit": return "F"
        default: return usMeasures ? "F" : "C"
        }
    }

    /// A name is one argument of `shortcuts run`; one that begins with "-" would be taken as an option.
    static func cleanName(_ typed: String) throws -> String {
        let n = typed.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !n.isEmpty, n.count <= 200, !n.hasPrefix("-"),
              n.rangeOfCharacter(from: .controlCharacters) == nil else { throw ClimateError(.shortcut) }
        return n
    }

    private var id: String { ClimateProto.sourceID(readName, kind: "shortcut") }

    public func blank() -> [ClimateSource] { [ClimateSource(id: id, name: "", kind: setName.isEmpty ? .sensor : .thermostat)] }

    public func read(now: Int64) async throws -> [ClimateSource] {
        let r = try await run(["run", readName])
        if !r.succeeded { throw await failure(readName, r, else: .unavailable) }
        return [try Self.parse(r.stdout, id: id, unit: unit, canSet: !setName.isEmpty, now: now)]
    }

    public func send(_ id: String, _ change: ClimateChange) async throws {
        guard id == self.id, !setName.isEmpty, case .target(let v) = change else { throw ClimateError(.invalid) }
        let fm = FileManager.default
        let dir = fm.temporaryDirectory.appendingPathComponent("flingport-climate-" + UUID().uuidString)
        defer { try? fm.removeItem(at: dir) }
        let file = dir.appendingPathComponent("target.txt")
        do {
            try fm.createDirectory(at: dir, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
            try Data(Self.text(v).utf8).write(to: file)
        } catch {
            throw ClimateError(.refused)
        }
        let r = try await run(["run", setName, "--input-path", file.path])
        if !r.succeeded { throw await failure(setName, r, else: .refused) }
    }

    /// "22" or "22.5", with a point in every language.
    static func text(_ v: Double) -> String {
        v == v.rounded() ? String(Int(v)) : String(v)
    }

    private func run(_ args: [String]) async throws -> ProcessResult {
        nonisolated(unsafe) let runner = self.runner      // only run on this one queue
        return try await withCheckedThrowingContinuation { (cont: CheckedContinuation<ProcessResult, Error>) in
            DispatchQueue.global().async {
                do {
                    let r: ProcessResult = try runner.run(Self.tool, args, timeout: Self.timeout)
                    cont.resume(returning: r)
                } catch {
                    cont.resume(throwing: ClimateError(.unavailable))
                }
            }
        }
    }

    /// Why a shortcut failed: there may be none of that name any more.
    private func failure(_ name: String, _ r: ProcessResult, else code: ClimateError.Code) async -> ClimateError {
        if !r.timedOut, let all = try? await names(), !all.contains(name) { return ClimateError(.shortcut) }
        return ClimateError(code)
    }

    private func names() async throws -> [String] {
        let r = try await run(["list"])
        guard r.succeeded else { throw ClimateError(.unavailable) }
        let lines = r.stdout.components(separatedBy: .newlines)
        return lines.map { $0.trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty }
    }

    /// The user's shortcuts, for the settings form.
    public static func available(runner: ProcessRunning = SystemProcessRunner()) async throws -> [String] {
        try await ShortcutsClimate(read: "list", runner: runner).names()
    }

    // MARK: what the shortcut said

    struct Reading: Equatable {
        var value: Double
        var unit: String          // "C", "F", "%" or ""
        var isDegrees: Bool { unit == "C" || unit == "F" }
    }

    /// The numbers in a text, each with the unit written after it.
    static func numbers(_ text: String) -> [Reading] {
        // a minus sign, the narrow spaces before a unit, the one-character "℃" and "℉", and a Cyrillic "С"
        // typed for the Latin one after a degree sign
        let plain = text.replacingOccurrences(of: "\u{2212}", with: "-")
            .replacingOccurrences(of: "\u{00A0}", with: " ").replacingOccurrences(of: "\u{202F}", with: " ")
            .replacingOccurrences(of: "\u{2009}", with: " ")
            .replacingOccurrences(of: "\u{2103}", with: "°C").replacingOccurrences(of: "\u{2109}", with: "°F")
            .replacingOccurrences(of: "°\u{0421}", with: "°C").replacingOccurrences(of: "° \u{0421}", with: "°C")
        let pattern = "(-?[0-9]+(?:[.,][0-9]+)?)\\s*(?:°?\\s*([CF])(?![A-Za-z])|(%))?"
        guard let rx = try? NSRegularExpression(pattern: pattern) else { return [] }
        let ns = plain as NSString
        var out: [Reading] = []
        for m in rx.matches(in: plain, range: NSRange(location: 0, length: ns.length)) {
            func group(_ i: Int) -> String {
                m.range(at: i).location == NSNotFound ? "" : ns.substring(with: m.range(at: i))
            }
            guard let v = Double(group(1).replacingOccurrences(of: ",", with: ".")), v.isFinite else { continue }
            out.append(Reading(value: ClimateProto.rounded(v, 2), unit: group(2) + group(3)))
        }
        return out
    }

    static func parse(_ output: String, id: String, unit fallback: String, canSet: Bool, now: Int64) throws -> ClimateSource {
        let text = output.trimmingCharacters(in: .whitespacesAndNewlines)
        guard text.utf8.count <= 65_536 else { throw ClimateError(.output) }
        var s = ClimateSource(id: id, name: "", kind: .sensor)
        s.readAt = now
        if !text.hasPrefix("{") {
            let all = numbers(text)
            guard let t = all.first(where: { $0.isDegrees }) ?? all.first(where: { $0.unit.isEmpty }) else { throw ClimateError(.output) }
            s.current = t.value
            s.unit = t.isDegrees ? t.unit : fallback
            s.humidity = all.first(where: { $0.unit == "%" })?.value
            return s
        }
        guard let d = (try? SafeJSON.object(with: Data(text.utf8))) as? [String: Any] else { throw ClimateError(.output) }
        func number(_ key: String) -> Reading? {
            if let t = d[key] as? String { return numbers(t).first }
            return ClimateProto.num(d[key]).map { Reading(value: $0, unit: "") }
        }
        guard let current = number("current") else { throw ClimateError(.output) }
        let unit = ClimateProto.unitOf(d["unit"]) ?? (current.isDegrees ? current.unit : fallback)
        func degrees(_ key: String) -> Double? {
            guard let r = number(key) else { return nil }
            return ClimateProto.convert(r.value, r.isDegrees ? r.unit : unit, unit)
        }
        s.unit = unit
        s.name = String((d["name"] as? String ?? "").prefix(100))
        s.current = degrees("current")
        s.humidity = number("humidity")?.value
        s.target = degrees("target")
        if s.target != nil { s.kind = .thermostat }
        let mode = (d["mode"] as? String ?? "").lowercased()
        s.mode = mode.isEmpty ? nil : String(mode.prefix(40))
        let (lo, hi) = ClimateProto.limits(degrees("min"), degrees("max"), unit)
        s.min = lo
        s.max = hi
        s.step = ClimateProto.stepOf(d["step"], unit)
        s.canSet = canSet && s.target != nil
        return s
    }
}
