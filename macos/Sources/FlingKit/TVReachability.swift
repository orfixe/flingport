// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Network

/// Port: is a TV answering right now — one TCP knock on the Cast and remote
/// ports, all at once, about a second for a TV that's gone (as on Windows / Linux).
public enum TVReachability {
    /// Cast (8009, 8008), Android TV remote (6466), ADB (5555).
    public static let ports: [UInt16] = [8009, 8008, 6466, 5555]

    /// The usual ports plus the ADB port that last worked for this TV (wireless debugging has its own).
    public static func portsWith(adb: Int?) -> [UInt16] {
        guard let adb, let p = UInt16(exactly: adb), p > 0, !ports.contains(p) else { return ports }
        return ports + [p]
    }

    public static func isReachable(host: String, ports: [UInt16] = ports,
                                   timeout: TimeInterval = 1.0) async -> Bool {
        // a VPN in TUN mode accepts any connection itself: only the TV's own answer counts there
        let tun = tunnelled(host)
        return await withTaskGroup(of: Bool.self) { group in
            for port in ports {
                group.addTask {
                    tun ? await answersItself(host: host, port: port, timeout: timeout + talkWait)
                        : await knock(host: host, port: port, timeout: timeout)
                }
            }
            for await open in group where open {
                group.cancelAll()
                return true
            }
            return false
        }
    }

    private final class Once: @unchecked Sendable {
        private let lock = NSLock()
        private var done = false
        func claim() -> Bool {
            lock.lock(); defer { lock.unlock() }
            if done { return false }
            done = true
            return true
        }
    }

    private static let queue = DispatchQueue(label: "fling.port.reachability")

    // MARK: behind a VPN's TUN (PC c0989c2)

    /// How long a tunnelled TV has to say something back.
    public static let talkWait: TimeInterval = 2.0

    /// The TV is on this Mac's own home network, but the system sends to it from another address:
    /// a VPN in TUN mode (Happ, Clash, sing-box) has taken that traffic in. Such a tunnel accepts
    /// every TCP connection itself at once, whether anything answers behind it or not, so an off
    /// TV looked online; then only an answer from the TV itself counts (`talksBack`).
    public static func tunnelled(_ ip: String, route: (String) -> String = routeSource,
                                 mine: () -> [String] = localIPv4) -> Bool {
        let parts = ip.split(separator: ".", omittingEmptySubsequences: false)
        guard parts.count == 4, parts.allSatisfy({ UInt8($0) != nil }) else { return false }
        let net = parts.dropLast().joined(separator: ".") + "."
        let src = route(ip)
        guard !src.isEmpty, !src.hasPrefix(net) else { return false }
        return mine().contains { $0.hasPrefix(net) }
    }

    /// The local address the system would send to `ip` from ("" without a route): a UDP socket
    /// connected to it, nothing sent.
    public static func routeSource(_ ip: String) -> String {
        var dst = sockaddr_in()
        dst.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
        dst.sin_family = sa_family_t(AF_INET)
        dst.sin_port = in_port_t(9).bigEndian
        guard inet_pton(AF_INET, ip, &dst.sin_addr) == 1 else { return "" }
        let fd = socket(AF_INET, SOCK_DGRAM, 0)
        guard fd >= 0 else { return "" }
        defer { close(fd) }
        let ok = withUnsafePointer(to: &dst) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
                connect(fd, $0, socklen_t(MemoryLayout<sockaddr_in>.size)) == 0
            }
        }
        guard ok else { return "" }
        var me = sockaddr_in()
        var len = socklen_t(MemoryLayout<sockaddr_in>.size)
        let got = withUnsafeMutablePointer(to: &me) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { getsockname(fd, $0, &len) == 0 }
        }
        guard got else { return "" }
        var buf = [CChar](repeating: 0, count: Int(INET_ADDRSTRLEN))
        guard inet_ntop(AF_INET, &me.sin_addr, &buf, socklen_t(buf.count)) != nil else { return "" }
        return String(cString: buf)
    }

    /// This Mac's IPv4 addresses, every interface that is up.
    /// The IPv4 addresses of this Mac's tunnels only (point-to-point interfaces: utun, where
    /// Tailscale lives). 100.64.0.0/10 is also what a carrier's NAT hands out — Starlink in bypass,
    /// an LTE modem — and such an address on en0 is not a tailnet: the gateway must not sit on it.
    public static func tunnelIPv4() -> [String] {
        var head: UnsafeMutablePointer<ifaddrs>?
        guard getifaddrs(&head) == 0, let first = head else { return [] }
        defer { freeifaddrs(head) }
        var out: [String] = []
        for p in sequence(first: first, next: { $0.pointee.ifa_next }) {
            guard let a = p.pointee.ifa_addr, a.pointee.sa_family == sa_family_t(AF_INET),
                  p.pointee.ifa_flags & UInt32(IFF_UP) != 0,
                  p.pointee.ifa_flags & UInt32(IFF_POINTOPOINT) != 0 else { continue }
            var buf = [CChar](repeating: 0, count: Int(INET_ADDRSTRLEN))
            a.withMemoryRebound(to: sockaddr_in.self, capacity: 1) { sin in
                var addr = sin.pointee.sin_addr
                _ = inet_ntop(AF_INET, &addr, &buf, socklen_t(buf.count))
            }
            out.append(String(cString: buf))
        }
        return out
    }

    public static func localIPv4() -> [String] {
        var head: UnsafeMutablePointer<ifaddrs>?
        guard getifaddrs(&head) == 0, let first = head else { return [] }
        defer { freeifaddrs(head) }
        var out: [String] = []
        for p in sequence(first: first, next: { $0.pointee.ifa_next }) {
            guard let a = p.pointee.ifa_addr, a.pointee.sa_family == sa_family_t(AF_INET),
                  p.pointee.ifa_flags & UInt32(IFF_UP) != 0 else { continue }
            var buf = [CChar](repeating: 0, count: Int(INET_ADDRSTRLEN))
            a.withMemoryRebound(to: sockaddr_in.self, capacity: 1) { sin in
                var addr = sin.pointee.sin_addr
                _ = inet_ntop(AF_INET, &addr, &buf, socklen_t(buf.count))
            }
            out.append(String(cString: buf))
        }
        return out
    }

    /// Ports that speak TLS: Cast, the Android TV remote, Samsung's and LG's.
    static let tlsPorts: Set<UInt16> = [8009, 6466, 6467, 8002, 3001]

    /// The TV itself, not a VPN's tunnel, answers on this port: past the tunnel through the Mac's
    /// own card, or through it (some VPNs pass the home network on and let no one past them).
    static func answersItself(host: String, port: UInt16, timeout: TimeInterval) async -> Bool {
        await withTaskGroup(of: Bool.self) { group in
            group.addTask { await talksBack(host: host, port: port, timeout: timeout) }
            group.addTask { await talksBack(host: host, port: port, timeout: timeout, bound: false) }
            if tlsPorts.contains(port) {
                group.addTask { await LocalNet.certificate(host, port: port, timeout: timeout) != nil }
            }
            for await yes in group where yes { group.cancelAll(); return true }
            return false
        }
    }

    /// True when the TV says something back on `port` to a small HTTP request: an HTTP port
    /// answers it, a TLS one sends an alert. A tunnel alone only closes the connection.
    static func talksBack(host: String, port: UInt16, timeout: TimeInterval, bound: Bool = true) async -> Bool {
        guard let nwPort = NWEndpoint.Port(rawValue: port) else { return false }
        let connection = NWConnection(host: NWEndpoint.Host(host), port: nwPort, using: LocalNet.tcp(for: host, bound: bound))
        let hello = port == 5555 ? ADBClient.hello : Data("GET / HTTP/1.0\r\n\r\n".utf8)
        let once = Once()
        return await withCheckedContinuation { (cont: CheckedContinuation<Bool, Never>) in
            let finish: @Sendable (Bool) -> Void = { heard in
                guard once.claim() else { return }
                connection.stateUpdateHandler = nil
                connection.cancel()
                cont.resume(returning: heard)
            }
            connection.stateUpdateHandler = { state in
                switch state {
                case .ready:
                    connection.send(content: hello, completion: .contentProcessed { _ in })
                    connection.receive(minimumIncompleteLength: 1, maximumLength: 1) { data, _, _, _ in
                        finish((data?.isEmpty == false))
                    }
                case .failed, .waiting, .cancelled: finish(false)
                default: break
                }
            }
            connection.start(queue: queue)
            queue.asyncAfter(deadline: .now() + timeout) { finish(false) }
        }
    }

    /// What a TCP port says: open, refused (the device is there and hasn't got it), or nothing in time.
    enum PortAnswer: Equatable, Sendable { case open, refused, silent }

    static func knock(host: String, port: UInt16, timeout: TimeInterval) async -> Bool {
        await ask(host: host, port: port, timeout: timeout) == .open
    }

    static func ask(host: String, port: UInt16, timeout: TimeInterval) async -> PortAnswer {
        guard let nwPort = NWEndpoint.Port(rawValue: port) else { return .refused }
        let connection = NWConnection(host: NWEndpoint.Host(host), port: nwPort, using: LocalNet.tcp(for: host))
        let once = Once()
        return await withCheckedContinuation { (cont: CheckedContinuation<PortAnswer, Never>) in
            let finish: @Sendable (PortAnswer) -> Void = { answer in
                guard once.claim() else { return }
                connection.stateUpdateHandler = nil
                connection.cancel()
                cont.resume(returning: answer)
            }
            connection.stateUpdateHandler = { state in
                switch state {
                case .ready: finish(.open)
                case .failed(let e), .waiting(let e):                // refused, unreachable
                    if case .posix(.ECONNREFUSED) = e { finish(.refused) } else { finish(.silent) }
                case .cancelled: finish(.silent)
                default: break
                }
            }
            connection.start(queue: queue)
            queue.asyncAfter(deadline: .now() + timeout) { finish(.silent) }
        }
    }
}

/// Port: the TV in use stopped answering (two checks in a row) while another
/// known TV answers — offer that one, one click (0.5.4 on Windows / Linux).
public struct SwitchAdvisor {
    private var away = 0
    private var awayHost: String?

    public init() {}

    /// `preferred`: TVs to offer first (paired Android TVs can do the most).
    public mutating func suggestion(current: DeviceInfo?, devices: [DeviceInfo],
                                    online: [String: Bool],
                                    preferred: Set<String> = []) -> DeviceInfo? {
        guard let current else { reset(); return nil }
        if awayHost != current.ip { away = 0; awayHost = current.ip }
        away = online[current.ip] == false ? away + 1 : 0
        guard away >= 2 else { return nil }
        let alternatives = devices.filter { $0.ip != current.ip && online[$0.ip] == true }
        return alternatives.min { a, b in
            let pa = preferred.contains(a.ip), pb = preferred.contains(b.ip)
            if pa != pb { return pa }
            return a.name.lowercased() < b.name.lowercased()
        }
    }

    public mutating func reset() { away = 0; awayHost = nil }
}
