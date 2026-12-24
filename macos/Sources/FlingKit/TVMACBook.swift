// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: the network card (MAC) of each TV, learnt from this Mac's ARP table while the TV
/// answers, so that "Wake" can send Wake-on-LAN later, when it doesn't. Any kind of TV.
public final class TVMACBook: @unchecked Sendable {
    public static let shared = TVMACBook()
    private let defaults: UserDefaults
    private let key = "tv_macs"
    private let lock = NSLock()
    private var askedARP: Set<String> = []

    public init(defaults: UserDefaults = .standard) { self.defaults = defaults }

    public func mac(for ip: String) -> String? {
        lock.withLock { (defaults.dictionary(forKey: key) as? [String: String])?[ip] }
    }

    public func set(_ mac: String, for ip: String) {
        lock.withLock {
            var all = (defaults.dictionary(forKey: key) as? [String: String]) ?? [:]
            guard all[ip] != mac else { return }
            all[ip] = mac
            defaults.set(all, forKey: key)
        }
    }

    /// Another TV answers at `old`: the card leaves that address, for the TV's new one when that is known.
    func move(from old: String, to new: String?) {
        lock.withLock {
            var all = (defaults.dictionary(forKey: key) as? [String: String]) ?? [:]
            guard let mac = all.removeValue(forKey: old) else { return }
            if let new, all[new] == nil { all[new] = mac }
            defaults.set(all, forKey: key)
        }
    }

    /// Reads `arp -n <ip>` (filled by the reachability check that just reached the TV).
    public func learn(ip: String) {
        // once per address per run: on macOS 27 the app gets "no entry" every time
        let first = lock.withLock { askedARP.insert(ip).inserted }
        guard first else { return }
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/usr/sbin/arp")
        p.arguments = ["-n", ip]
        let out = Pipe()
        p.standardOutput = out
        p.standardError = FileHandle.nullDevice
        guard (try? p.run()) != nil else { return }
        p.waitUntilExit()
        let text = String(decoding: out.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
        if let mac = Self.parseARP(text) { set(mac, for: ip) }
    }

    /// An Android TV over ADB: its own cards (`/sys/class/net/<if>/address`). Used where macOS
    /// keeps the ARP table from the app (it does on macOS 27 without a word).
    public func learn(ip: String, adb client: ADBClient) {
        guard let out = try? client.shell(ip, Self.cardsCommand(), timeout: 6).stdout,
              let mac = Self.firstMAC(out) else { return }
        set(mac, for: ip)
        ATVLog.shared.log("app", "\(ip): MAC for Wake-on-LAN from ADB")
    }

    /// The card in use first: a box on the cable has a Wi-Fi card too, and Wake-on-LAN to that one wakes nothing.
    static func cardsCommand(_ net: String = "/sys/class/net") -> String {
        #"for i in eth0 wlan0; do [ "$(cat \#(net)/$i/operstate 2>/dev/null)" = up ] && cat \#(net)/$i/address; done; "#
            + "cat \(net)/wlan0/address \(net)/eth0/address 2>/dev/null"
    }

    /// The first real MAC in `text`, one per line (not the all-zero / random placeholder ones).
    public static func firstMAC(_ text: String) -> String? {
        text.split(whereSeparator: \.isNewline).lazy
            .map { $0.trimmingCharacters(in: .whitespaces).lowercased() }
            .first { m in
                let p = m.split(separator: ":")
                return p.count == 6 && p.allSatisfy { $0.count == 2 && $0.allSatisfy(\.isHexDigit) }
                    && m != "00:00:00:00:00:00" && m != "02:00:00:00:00:00" && m != "ff:ff:ff:ff:ff:ff"
            }
    }

    /// "? (192.168.1.5) at a4:83:e7:1:2:3 on en0 …" → "a4:83:e7:01:02:03"; nil for "(incomplete)".
    public static func parseARP(_ text: String) -> String? {
        guard let r = text.range(of: " at ") else { return nil }
        let word = text[r.upperBound...].prefix { !$0.isWhitespace }
        let parts = word.split(separator: ":")
        guard parts.count == 6, parts.allSatisfy({ $0.count <= 2 && $0.allSatisfy(\.isHexDigit) }) else { return nil }
        let mac = parts.map { $0.count == 1 ? "0" + $0 : String($0) }.joined(separator: ":").lowercased()
        return mac == "ff:ff:ff:ff:ff:ff" || mac == "00:00:00:00:00:00" ? nil : mac
    }
}
