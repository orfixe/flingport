// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Darwin

/// Port: the network side shared by the LG / Roku / Philips / Viera remotes: plain HTTP
/// requests to the TV, SSDP, Wake-on-LAN.
public enum NetTVNet {

    /// The TV answered with an HTTP error: it is there and refused.
    public struct Refused: Error, Equatable { public let status: Int }

    /// One request; the answer's bytes. Throws Refused for a non-2xx answer.
    public static func http(_ method: String, _ url: String, body: String? = nil, type: String? = nil,
                            headers: [String: String] = [:], timeout: TimeInterval = 4, trustHost: String? = nil) async throws -> Data {
        guard let u = URL(string: url) else { throw URLError(.badURL) }
        var req = URLRequest(url: u, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: timeout)
        req.httpMethod = method
        for (k, v) in headers { req.setValue(v, forHTTPHeaderField: k) }
        if method != "GET" {
            req.httpBody = Data((body ?? "").utf8)
            if let type { req.setValue(type, forHTTPHeaderField: "Content-Type") }
        }
        let (data, resp): (Data, HTTPURLResponse)
        if let host = trustHost {
            let cfg = TVHTTP.configuration(timeout)
            let session = URLSession(configuration: cfg, delegate: TrustTV(host: host), delegateQueue: nil)
            defer { session.finishTasksAndInvalidate() }
            let pair = try await session.data(for: req)
            guard let http = pair.1 as? HTTPURLResponse else { throw URLError(.badServerResponse) }
            (data, resp) = (pair.0, http)
        } else {
            (data, resp) = try await TVHTTP.data(for: req, timeout: timeout)
        }
        guard (200..<300).contains(resp.statusCode) else { throw Refused(status: resp.statusCode) }
        return data
    }

    private final class TrustTV: NSObject, URLSessionTaskDelegate {
        let host: String
        init(host: String) { self.host = host }
        func urlSession(_ session: URLSession, didReceive challenge: URLAuthenticationChallenge,
                        completionHandler: @escaping (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
            if challenge.protectionSpace.authenticationMethod == NSURLAuthenticationMethodServerTrust,
               challenge.protectionSpace.host == host, let trust = challenge.protectionSpace.serverTrust {
                completionHandler(.useCredential, URLCredential(trust: trust))
            } else {
                completionHandler(.performDefaultHandling, nil)
            }
        }
    }

    /// SmartCast: HTTPS first (the TV's own certificate), then plain HTTP for tests.
    public static func vizioText(_ method: String, ip: String, port: Int, path: String,
                                 body: String? = nil, type: String? = nil, headers: [String: String] = [:],
                                 timeout: TimeInterval = 4) async throws -> String {
        var last: Error?
        for https in [true, false] {
            do {
                return try await text(method, NetTVProto.vizioURL(ip, port: port, path: path, https: https),
                                      body: body, type: type, headers: headers, timeout: timeout,
                                      trustHost: https ? ip : nil)
            } catch {
                last = error
            }
        }
        throw last ?? URLError(.cannotConnectToHost)
    }

    public static func vizioHTTP(_ method: String, ip: String, port: Int, path: String,
                                 body: String? = nil, type: String? = nil, headers: [String: String] = [:],
                                 timeout: TimeInterval = 4) async throws -> Data {
        var last: Error?
        for https in [true, false] {
            do {
                return try await http(method, NetTVProto.vizioURL(ip, port: port, path: path, https: https),
                                      body: body, type: type, headers: headers, timeout: timeout,
                                      trustHost: https ? ip : nil)
            } catch {
                last = error
            }
        }
        throw last ?? URLError(.cannotConnectToHost)
    }

    public static func text(_ method: String, _ url: String, body: String? = nil, type: String? = nil,
                            headers: [String: String] = [:], timeout: TimeInterval = 4, trustHost: String? = nil) async throws -> String {
        String(decoding: try await http(method, url, body: body, type: type, headers: headers, timeout: timeout, trustHost: trustHost),
               as: UTF8.self)
    }

    /// Something answers on one of these TCP ports.
    public static func answers(_ host: String, ports: [Int], timeout: TimeInterval = 1.0) async -> Bool {
        await TVReachability.isReachable(host: host, ports: ports.compactMap { UInt16(exactly: $0) }, timeout: timeout)
    }

    /// Blocking: M-SEARCHes for `targets` (to the group, or to `only`), the raw answers by sender IP.
    public static func ssdp(targets: [String], timeout: TimeInterval, only: String? = nil) -> [(ip: String, text: String)] {
        search(targets.map(SamsungProtocol.mSearch), to: only ?? "239.255.255.250", timeout: timeout)
            .map { (only ?? $0.ip, $0.text) }
    }

    /// The same search off the caller's thread, answer by answer; it stops when nobody listens.
    static func answers(to messages: [String], at host: String = "239.255.255.250", port: UInt16 = 1900,
                        timeout: TimeInterval) -> AsyncStream<(ip: String, text: String)> {
        AsyncStream { feed in
            let work = Task.detached(priority: .userInitiated) {
                _ = search(messages, to: host, port: port, timeout: timeout) { feed.yield((ip: $0, text: $1)) }
                feed.finish()
            }
            feed.onTermination = { _ in work.cancel() }
        }
    }

    /// An address the search may leave by: not loopback, not link-local.
    static func usableSource(_ ip: String) -> Bool {
        !ip.isEmpty && ip != "0.0.0.0" && !ip.hasPrefix("127.") && !ip.hasPrefix("169.254.")
    }

    /// 224.0.0.0 – 239.255.255.255.
    static func isGroup(_ host: String) -> Bool {
        guard let first = host.split(separator: ".").first.flatMap({ Int($0) }) else { return false }
        return (224...239).contains(first)
    }

    /// This Mac's own IPv4 addresses on the interfaces that are up and take multicast.
    public static func localIPv4() -> [String] {
        var list: UnsafeMutablePointer<ifaddrs>?
        guard getifaddrs(&list) == 0 else { return [] }
        defer { freeifaddrs(list) }
        var out: [String] = []
        var next = list
        while let i = next {
            next = i.pointee.ifa_next
            let flags = Int32(i.pointee.ifa_flags)
            guard flags & IFF_UP != 0, flags & IFF_LOOPBACK == 0, flags & IFF_MULTICAST != 0,
                  let sa = i.pointee.ifa_addr, sa.pointee.sa_family == sa_family_t(AF_INET) else { continue }
            var addr = sa.withMemoryRebound(to: sockaddr_in.self, capacity: 1) { $0.pointee.sin_addr }
            var text = [CChar](repeating: 0, count: Int(INET_ADDRSTRLEN))
            inet_ntop(AF_INET, &addr, &text, socklen_t(INET_ADDRSTRLEN))
            let ip = String(cString: text)
            if usableSource(ip), !out.contains(ip) { out.append(ip) }
        }
        return out
    }

    /// Blocking: sends every message (twice) to `host` and collects the answers until `timeout`.
    /// A search to the multicast group leaves by the system's own choice of network and by every
    /// address this Mac has: with a VPN, a virtual adapter or Ethernet next to Wi-Fi the system's
    /// choice can be a network the TV is not on, and then no TV was ever found.
    /// Ends early when its task is cancelled. `onAnswer`: each one as it comes.
    public static func search(_ messages: [String], to host: String, port: UInt16 = 1900,
                              timeout: TimeInterval, limit: Int = 512,
                              onAnswer: ((String, String) -> Void)? = nil) -> [(ip: String, text: String)] {
        var dest = sockaddr_in()
        dest.sin_family = sa_family_t(AF_INET)
        dest.sin_port = port.bigEndian
        guard inet_pton(AF_INET, host, &dest.sin_addr) == 1 else { return [] }
        let size = socklen_t(MemoryLayout<sockaddr_in>.size)
        var fds: [Int32] = []
        defer { fds.forEach { close($0) } }
        let cards = LocalNet.cards()
        let own = LocalNet.card(for: host, among: cards).map { [LocalNet.text($0.ip)] } ?? []
        let sources: [String?] = [nil] + (isGroup(host) ? localIPv4() : own).map { Optional($0) }
        for src in sources {
            let fd = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP)
            guard fd >= 0 else { continue }
            var ttl: UInt8 = 2
            setsockopt(fd, IPPROTO_IP, IP_MULTICAST_TTL, &ttl, socklen_t(MemoryLayout<UInt8>.size))
            var ok = true
            if let src {
                // the card itself, not only its address: a VPN's routes don't apply then
                if let card = cards.first(where: { LocalNet.text($0.ip) == src }) {
                    var index = Int32(bitPattern: card.index)
                    setsockopt(fd, IPPROTO_IP, IP_BOUND_IF, &index, socklen_t(MemoryLayout<Int32>.size))
                }
                var from = sockaddr_in()
                from.sin_family = sa_family_t(AF_INET)
                inet_pton(AF_INET, src, &from.sin_addr)
                let bound = withUnsafePointer(to: &from) { p in
                    p.withMemoryRebound(to: sockaddr.self, capacity: 1) { bind(fd, $0, size) }
                }
                var card = from.sin_addr
                ok = bound == 0
                    && setsockopt(fd, IPPROTO_IP, IP_MULTICAST_IF, &card, socklen_t(MemoryLayout<in_addr>.size)) == 0
            }
            var sent = 0
            if ok {
                for m in messages {
                    let msg = Array(m.utf8)
                    for _ in 0..<2 {
                        let n = withUnsafePointer(to: &dest) { p in
                            p.withMemoryRebound(to: sockaddr.self, capacity: 1) { sendto(fd, msg, msg.count, 0, $0, size) }
                        }
                        if n > 0 { sent += 1 }
                    }
                }
            }
            if sent > 0 { fds.append(fd) } else { close(fd) }
        }
        var out: [(ip: String, text: String)] = []
        var buf = [UInt8](repeating: 0, count: 65_535)
        let end = Date().addingTimeInterval(timeout)
        while !fds.isEmpty, out.count < limit, !Task.isCancelled {
            let left = end.timeIntervalSinceNow
            if left <= 0 { break }
            var polls = fds.map { pollfd(fd: $0, events: Int16(POLLIN), revents: 0) }
            let ready = poll(&polls, nfds_t(polls.count), Int32(min(left, 0.3) * 1000) + 1)
            if ready < 0 { if errno == EINTR { continue }; break }
            for p in polls where p.revents != 0 && out.count < limit {
                var from = sockaddr_in()
                var len = size
                let n = withUnsafeMutablePointer(to: &from) { q in
                    q.withMemoryRebound(to: sockaddr.self, capacity: 1) { recvfrom(p.fd, &buf, buf.count, MSG_DONTWAIT, $0, &len) }
                }
                guard n > 0 else { continue }                // a socket error is read away by this too
                var addr = [CChar](repeating: 0, count: Int(INET_ADDRSTRLEN))
                inet_ntop(AF_INET, &from.sin_addr, &addr, socklen_t(INET_ADDRSTRLEN))
                let ip = String(cString: addr)
                if LocalNet.isFake(ip) { continue }
                out.append((ip, String(decoding: buf[0..<n], as: UTF8.self)))
                onAnswer?(out[out.count - 1].ip, out[out.count - 1].text)
            }
        }
        return out
    }

    /// Wake-on-LAN to every known card of the TV; false when none is known.
    @discardableResult
    public static func wake(_ tv: NetTV) -> Bool {
        let a = SamsungDiscovery.wake(mac: tv.mac, ip: tv.ip)
        let b = SamsungDiscovery.wake(mac: tv.mac2, ip: tv.ip)
        return a || b
    }
}
