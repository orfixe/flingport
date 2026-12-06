// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: where an Android TV / Google TV / Fire TV really sends its sound, as `dumpsys audio`
/// says over ADB (read-only): the output STREAM_MUSIC plays to (HDMI to the TV, a Bluetooth
/// speaker, HDMI ARC / eARC to a soundbar, optical, USB, line out), the Bluetooth speaker's
/// own name, the level of that output and whether its volume is fixed (set on the speaker or
/// soundbar itself). `AudioChain` names the main volume control by it.
public struct AudioOutput: Equatable, Sendable {
    public enum Port: String, Sendable {
        /// The set's own speakers.
        case speaker
        case headphones
        /// HDMI out (a box to its TV).
        case hdmi
        case hdmiARC, hdmiEARC
        case bluetooth
        case usb
        /// S/PDIF (optical or coaxial).
        case optical
        /// Analogue line out.
        case line
        case other
    }

    public var port: Port
    /// What Android calls it ("bt_a2dp", "hdmi_arc").
    public var device: String
    /// The speaker's own name (a Bluetooth speaker's, a USB DAC's), nil: none said.
    public var name: String?
    /// STREAM_MUSIC on this output, on its own scale (0…max); -1: not said.
    public var level = -1, max = -1
    public var muted = false
    /// The output's volume can't be changed from the device: it is set on the speaker / soundbar itself.
    public var fixed = false
    /// "Full volume": the device's level stays at its top and its volume keys go on to the
    /// receiver / soundbar (HDMI-CEC System Audio over ARC).
    public var full = false

    public init(port: Port, device: String, name: String? = nil) {
        self.port = port; self.device = device; self.name = name
    }

    /// The sound leaves the device straight for a speaker of its own (not over HDMI to a TV):
    /// the TV behind a box doesn't make it louder.
    public var external: Bool { [.bluetooth, .usb, .optical, .line, .headphones].contains(port) }
    public var arc: Bool { port == .hdmiARC || port == .hdmiEARC }
}

/// Port: reads `ADBClient.audioOutputCommand`'s answer (a filtered `dumpsys audio`) into an
/// `AudioOutput`. The format changed between Android 9 and 14 ("Devices: hdmi" →
/// "Devices: hdmi(400)", the fixed-volume mask → a list); both are read. Pure.
public enum AudioOutputParse {
    /// Android's audio device types (system/audio.h), for the fixed / full volume lists.
    static let types: [String: Int] = [
        "earpiece": 0x1, "speaker": 0x2, "headset": 0x4, "headphone": 0x8,
        "bt_sco": 0x10, "bt_sco_hs": 0x20, "bt_sco_carkit": 0x40,
        "bt_a2dp": 0x80, "bt_a2dp_hp": 0x100, "bt_a2dp_spk": 0x200,
        "hdmi": 0x400, "usb_accessory": 0x2000, "usb_device": 0x4000,
        "line": 0x20000, "hdmi_arc": 0x40000, "hdmi_earc": 0x40001, "spdif": 0x80000,
        "aux_line": 0x200000, "usb_headset": 0x4000000,
        "ble_headset": 0x20000000, "ble_speaker": 0x20000001, "ble_broadcast": 0x20000002,
    ]

    /// What an output named `device` is.
    public static func port(_ device: String) -> AudioOutput.Port {
        let d = device.lowercased()
        if d.hasPrefix("bt_") || d.hasPrefix("ble_") { return .bluetooth }
        switch d {
        case "hdmi": return .hdmi
        case "hdmi_arc": return .hdmiARC
        case "hdmi_earc": return .hdmiEARC
        case "spdif": return .optical
        case "line", "aux_line", "analog_dock": return .line
        case "usb_device", "usb_headset", "usb_accessory": return .usb
        case "headset", "headphone": return .headphones
        case "speaker", "speaker_safe", "earpiece": return .speaker
        default: return .other
        }
    }

    /// The output that counts when several play at once: a speaker of its own first.
    private static let rank: [AudioOutput.Port] = [.bluetooth, .usb, .hdmiEARC, .hdmiARC, .optical, .line,
                                                   .headphones, .hdmi, .speaker, .other]

    /// nil: no STREAM_MUSIC output in the answer (no ADB answer, another format).
    public static func parse(_ text: String) -> AudioOutput? {
        let lines = text.split(whereSeparator: \.isNewline).map(String.init)
        var inMusic = false
        var devices: [String] = []
        var current: [String: Int] = [:]
        var level = -1, max = -1
        var muted = false
        var fixedList: [Int] = [], fullList: [Int] = []
        var allFixed = false
        var btName: String?
        var named: [Int: String] = [:]
        for line in lines {
            let t = line.trimmingCharacters(in: .whitespaces)
            if t.hasPrefix("- STREAM_") { inMusic = t.hasPrefix("- STREAM_MUSIC"); continue }
            if inMusic {
                if t.hasPrefix("Devices:") {
                    devices = t.dropFirst("Devices:".count).split(separator: ",").compactMap { d in
                        let n = d.trimmingCharacters(in: .whitespaces)
                        let bare = n.split(separator: "(").first.map(String.init) ?? n
                        return bare.isEmpty ? nil : bare
                    }
                    continue
                }
                if t.hasPrefix("Max:") { max = Int(t.dropFirst(4).trimmingCharacters(in: .whitespaces)) ?? max; continue }
                if t.hasPrefix("Muted:") { muted = t.lowercased().contains("true"); continue }
                if t.hasPrefix("streamVolume:") { level = Int(t.dropFirst(13).trimmingCharacters(in: .whitespaces)) ?? level; continue }
                if t.hasPrefix("Current:") { current = currentLevels(t); continue }
            }
            if let r = t.range(of: "mFixedVolumeDevices=") { fixedList = hexes(String(t[r.upperBound...])); continue }
            if let r = t.range(of: "mFullVolumeDevices=") { fullList = hexes(String(t[r.upperBound...])); continue }
            if t.hasPrefix("mUseFixedVolume=") { allFixed = t.hasSuffix("true"); continue }
            if let r = t.range(of: "mBluetoothName=") {
                let n = clean(String(t[r.upperBound...]))
                if !n.isEmpty, n != "null" { btName = n }
                continue
            }
            if t.contains("type:0x"), let (type, n) = deviceInfo(t) { named[type] = n }
        }
        let known = devices.filter { $0 != "default" && $0 != "remote_submix" }
        guard let device = known.min(by: { (rank.firstIndex(of: port($0)) ?? 99) < (rank.firstIndex(of: port($1)) ?? 99) })
        else { return nil }
        var out = AudioOutput(port: port(device), device: device)
        let type = types[device]
        if out.port == .bluetooth { out.name = btName ?? type.flatMap { named[$0] } }
        else if out.port == .usb { out.name = type.flatMap { named[$0] }.map(usbName) }
        out.max = max
        out.level = current[device] ?? level
        if max > 0, out.level > max { out.level = max }
        out.muted = muted
        if let type {
            out.fixed = allFixed || listed(type, in: fixedList)
            out.full = listed(type, in: fullList)
        } else {
            out.fixed = allFixed
        }
        return out
    }

    /// "Current: 2 (speaker): 9, 80 (bt_a2dp): 7" → ["speaker": 9, "bt_a2dp": 7].
    static func currentLevels(_ line: String) -> [String: Int] {
        guard let re = try? NSRegularExpression(pattern: #"[0-9a-fA-F]+ \(([a-z0-9_]+)\): (\d+)"#) else { return [:] }
        var out: [String: Int] = [:]
        for m in re.matches(in: line, range: NSRange(line.startIndex..., in: line)) {
            guard let a = Range(m.range(at: 1), in: line), let b = Range(m.range(at: 2), in: line) else { continue }
            out[String(line[a])] = Int(line[b])
        }
        return out
    }

    /// "0x400,0x40000" / "0x40400" / "[0x400, 0x80000]" → the numbers.
    static func hexes(_ s: String) -> [Int] {
        guard let re = try? NSRegularExpression(pattern: #"0x([0-9a-fA-F]+)"#) else { return [] }
        return re.matches(in: s, range: NSRange(s.startIndex..., in: s)).compactMap { m in
            Range(m.range(at: 1), in: s).flatMap { Int(s[$0], radix: 16) }
        }
    }

    /// The type is in the list: as itself (Android 11+), or a bit of an old mask (Android 9–10).
    static func listed(_ type: Int, in list: [Int]) -> Bool {
        let known = Set(types.values)
        let singleBit = type & (type - 1) == 0
        return list.contains { v in v == type || (singleBit && !known.contains(v) && v & type == type) }
    }

    /// "DeviceInfo: type:0x80 (bt_a2dp) name:Demo Speaker addr:…" → (0x80, "Demo Speaker").
    static func deviceInfo(_ line: String) -> (Int, String)? {
        guard let re = try? NSRegularExpression(pattern: #"type:0x([0-9a-fA-F]+).*?name:\s*(.*?)\s+(?:addr|address):"#),
              let m = re.firstMatch(in: line, range: NSRange(line.startIndex..., in: line)),
              let a = Range(m.range(at: 1), in: line), let b = Range(m.range(at: 2), in: line),
              let type = Int(line[a], radix: 16) else { return nil }
        let n = clean(String(line[b]))
        return n.isEmpty || n == "null" ? nil : (type, n)
    }

    /// "USB-Audio - Demo DAC" → "Demo DAC".
    static func usbName(_ s: String) -> String {
        guard let r = s.range(of: #"^USB-Audio\s*-\s*"#, options: .regularExpression) else { return s }
        let rest = String(s[r.upperBound...])
        return rest.isEmpty ? s : rest
    }

    /// A name fit to show: letters, digits and a few signs, at most 40 characters.
    static func clean(_ s: String) -> String {
        let allowed = CharacterSet.alphanumerics.union(CharacterSet(charactersIn: " .+()-_'&"))
        let kept = String(String.UnicodeScalarView(s.unicodeScalars.filter { allowed.contains($0) }))
            .trimmingCharacters(in: .whitespaces)
        return String(kept.prefix(40))
    }
}
