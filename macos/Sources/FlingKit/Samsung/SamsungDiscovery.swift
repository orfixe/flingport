// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Darwin

/// Port: finding Samsung TVs (SSDP, then the TV's /api/v2/) and waking them
/// (Wake-on-LAN), as desktop/fling_samsung.py does.
///
/// SSDP uses a plain UDP socket rather than Network.framework: an M-SEARCH is
/// answered by unicast to the port it was sent from, and NWConnectionGroup
/// sends from the group port (1900, often shared with other apps) — a socket on
/// an ephemeral port gets every answer and needs no multicast entitlement.
public enum SamsungDiscovery {

    public struct Found: Sendable {
        public var tvs: [SamsungTV]
        /// The DLNA description URL each renderer gave in its SSDP answer, by IP.
        public var dlna: [String: String]
    }

    /// SSDP for Samsung remotes and DLNA renderers, then /api/v2/ on each answer.
    /// `onTV`: each TV as soon as it answered. `target` defaults to the SSDP multicast group (tests point it at a simulator).
    public static func discover(timeout: TimeInterval = 3,
                                target: (host: String, port: UInt16) = ("239.255.255.250", 1900),
                                apiPort: Int = SamsungProtocol.plainPort,
                                onTV: (@Sendable (SamsungTV) -> Void)? = nil) async -> Found {
        var dlna: [String: String] = [:]
        var asked = Set<String>()
        var tvs: [SamsungTV] = []
        await withTaskGroup(of: SamsungTV?.self) { group in
            for await a in NetTVNet.answers(to: SamsungProtocol.searchTargets.map(SamsungProtocol.mSearch),
                                            at: target.host, port: target.port, timeout: timeout) {
                guard let s = SamsungProtocol.parseSSDP(a.text) else { continue }
                if s.isRenderer, let loc = s.location { dlna[a.ip] = loc }
                guard s.maybeSamsung, asked.insert(a.ip).inserted else { continue }
                group.addTask {
                    let tv = await info(ip: a.ip, port: apiPort)
                    if let tv { onTV?(tv) }
                    return tv
                }
            }
            for await tv in group { if let tv { tvs.append(tv) } }
        }
        return Found(tvs: tvs.sorted { $0.name < $1.name }, dlna: dlna)
    }

    /// The TV's own description, nil when nothing Tizen answers at `ip`.
    public static func info(ip: String, port: Int = SamsungProtocol.plainPort,
                            timeout: TimeInterval = 2.5) async -> SamsungTV? {
        guard let url = URL(string: "http://\(ip):\(port)/api/v2/") else { return nil }
        guard let (data, resp) = try? await TVHTTP.data(for: URLRequest(url: url, timeoutInterval: timeout), timeout: timeout),
              resp.statusCode == 200 else { return nil }
        return SamsungProtocol.deviceInfo(json: data, ip: ip)
    }

    /// Wake-on-LAN to the broadcast address and the TV's /24, ports 9 and 7.
    /// Needs "Power On with Mobile" on the TV. False when `mac` isn't a MAC.
    @discardableResult
    public static func wake(mac: String, ip: String?) -> Bool {
        guard let packet = SamsungProtocol.magicPacket(mac: mac) else { return false }
        var targets = ["255.255.255.255"]
        if let ip, ip.split(separator: ".").count == 4 {
            targets.append(ip.split(separator: ".").prefix(3).joined(separator: ".") + ".255")
        }
        // the system's own choice of network, and each of the Mac's own cards by itself: a VPN that
        // takes all traffic would carry the broadcast into its tunnel, where no TV hears it
        var fds: [Int32] = []
        defer { fds.forEach { close($0) } }
        for card in [nil] + LocalNet.cards().filter({ $0.name.hasPrefix("en") }).map(Optional.init) {
            let fd = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP)
            guard fd >= 0 else { continue }
            var on: Int32 = 1
            setsockopt(fd, SOL_SOCKET, SO_BROADCAST, &on, socklen_t(MemoryLayout<Int32>.size))
            if let card {
                var index = Int32(bitPattern: card.index)
                // a card that can't be named (gone meanwhile): this socket is left out, the first one still sends
                guard setsockopt(fd, IPPROTO_IP, IP_BOUND_IF, &index, socklen_t(MemoryLayout<Int32>.size)) == 0 else { close(fd); continue }
            }
            fds.append(fd)
        }
        guard !fds.isEmpty else { return false }
        let bytes = [UInt8](packet)
        for _ in 0..<3 {
            for t in targets {
                for port: UInt16 in [9, 7] {
                    var dest = sockaddr_in()
                    dest.sin_family = sa_family_t(AF_INET)
                    dest.sin_port = port.bigEndian
                    inet_pton(AF_INET, t, &dest.sin_addr)
                    for fd in fds {
                        withUnsafePointer(to: &dest) { p in
                            p.withMemoryRebound(to: sockaddr.self, capacity: 1) {
                                _ = sendto(fd, bytes, bytes.count, 0, $0, socklen_t(MemoryLayout<sockaddr_in>.size))
                            }
                        }
                    }
                }
            }
        }
        return true
    }
}
