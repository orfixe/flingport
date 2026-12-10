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

    /// Reads `arp -n <ip>` (filled by the reachability check that just reached the TV).
    public func learn(ip: String) {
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
