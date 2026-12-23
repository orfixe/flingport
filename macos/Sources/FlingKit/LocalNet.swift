// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation
import Network

/// Port: talking to a TV on this Mac's own home network past a VPN and a system proxy. A TV on the
/// network of one of the Mac's own cards is reached through that card; every other address
/// (Tailscale, a subnet router) goes the system's usual way.
public enum LocalNet {
    public struct Card: Equatable, Sendable {
        public let name: String
        public let index: UInt32
        public let ip: UInt32          // host byte order
        public let mask: UInt32

        func holds(_ other: UInt32) -> Bool { mask != 0 && mask != .max && other & mask == ip & mask }
    }

    static func number(_ ip: String) -> UInt32? {
        var a = in_addr()
        guard inet_pton(AF_INET, ip, &a) == 1 else { return nil }
        return UInt32(bigEndian: a.s_addr)
    }

    static func text(_ n: UInt32) -> String {
        [n >> 24, n >> 16, n >> 8, n].map { String($0 & 255) }.joined(separator: ".")
    }

    /// 198.18.0.0/15: the made-up addresses VPN apps hand out ("fake-ip"), never a TV.
    public static func isFake(_ ip: String) -> Bool {
        number(ip).map { $0 & 0xFFFE_0000 == 0xC612_0000 } ?? false
    }

    /// The Mac's own networks: Wi-Fi, Ethernet, a shared connection; no loopback, no tunnels.
    public static func cards() -> [Card] {
        var head: UnsafeMutablePointer<ifaddrs>?
        guard getifaddrs(&head) == 0, let first = head else { return [] }
        defer { freeifaddrs(head) }
        var out: [Card] = []
        for p in sequence(first: first, next: { $0.pointee.ifa_next }) {
            let flags = Int32(bitPattern: p.pointee.ifa_flags)
            guard flags & IFF_UP != 0, flags & (IFF_LOOPBACK | IFF_POINTOPOINT) == 0,
                  let a = p.pointee.ifa_addr, a.pointee.sa_family == sa_family_t(AF_INET),
                  let m = p.pointee.ifa_netmask else { continue }
            func read(_ s: UnsafeMutablePointer<sockaddr>) -> UInt32 {
                s.withMemoryRebound(to: sockaddr_in.self, capacity: 1) { UInt32(bigEndian: $0.pointee.sin_addr.s_addr) }
            }
            let ip = read(a)
            if ip >> 16 == 0xA9FE || ip == 0 || isFake(text(ip)) { continue }      // 169.254: no network
            let name = String(cString: p.pointee.ifa_name)
            out.append(Card(name: name, index: if_nametoindex(name), ip: ip, mask: read(m)))
        }
        return out
    }

    /// The card whose own network `ip` is on; nil for an address elsewhere.
    public static func card(for ip: String, among list: [Card]? = nil) -> Card? {
        guard let n = number(ip) else { return nil }
        return (list ?? cards()).first { $0.holds(n) }
    }

    /// Connection settings for a TV at `host`: at home never into a tunnel, and with a VPN up
    /// through the Mac's own card on the TV's network (`bindingCard`).
    static func tcp(for host: String, tls: NWProtocolTLS.Options? = nil, bound: Bool = true) -> NWParameters {
        let p = tls.map { NWParameters(tls: $0) } ?? .tcp
        guard bound else { return p }
        let list = cards()
        // only for the Mac's real cards: a shared connection's bridge is "other" itself
        if let c = card(for: host, among: list), c.name.hasPrefix("en") { p.prohibitedInterfaceTypes = [.other] }
        if let c = bindingCard(for: host, cards: list), let i = interface(named: c.name) { p.requiredInterface = i }
        return p
    }

    /// The Mac's own card a connection to `host` is to be kept on, nil when it goes the system's
    /// usual way: an address that is on no network of this Mac's real cards (Tailscale, ZeroTier,
    /// NetBird, a subnet router, the internet, loopback), and any address while no tunnel is up -
    /// without a VPN nothing is changed.
    static func bindingCard(for host: String, cards list: [Card]? = nil, tunnels: [String]? = nil) -> Card? {
        guard let n = number(host), n >> 24 != 127,
              let c = (list ?? cards()).first(where: { $0.holds(n) }), c.name.hasPrefix("en") else { return nil }
        return (tunnels ?? TVReachability.tunnelIPv4()).isEmpty ? nil : c
    }

    /// `bindingCard` as Network.framework knows it; nil also when the system no longer lists the card.
    static func bindingInterface(for host: String) -> NWInterface? {
        bindingCard(for: host).flatMap { interface(named: $0.name) }
    }

    /// The system's interface of that name (Network.framework gives them out only through a path).
    static func interface(named name: String) -> NWInterface? {
        Interfaces.shared.all().first { $0.name == name }
    }

    /// The interfaces of the current path, kept up to date; the first asking waits for them briefly.
    private final class Interfaces: @unchecked Sendable {
        static let shared = Interfaces()
        private let lock = NSLock()
        private var list: [NWInterface] = []
        private let first = DispatchSemaphore(value: 0)
        private var got = false
        private let monitor = NWPathMonitor()

        private init() {
            monitor.pathUpdateHandler = { [weak self] path in
                guard let self else { return }
                let was = self.lock.withLock { () -> Bool in
                    defer { self.got = true }
                    self.list = path.availableInterfaces
                    return self.got
                }
                if !was { self.first.signal() }
            }
            monitor.start(queue: DispatchQueue(label: "flingport.interfaces"))
        }

        func all() -> [NWInterface] {
            if !lock.withLock({ got }), first.wait(timeout: .now() + 0.5) == .success { first.signal() }
            return lock.withLock { list }
        }
    }

    /// Runs `body`; at `timeout` the connection it works with is cancelled and the answer is `late`.
    private final class Answer<T: Sendable>: @unchecked Sendable {
        private let lock = NSLock()
        private var cont: CheckedContinuation<T, Never>?
        init(_ c: CheckedContinuation<T, Never>) { cont = c }
        func give(_ v: T) -> Bool {
            let c = lock.withLock { () -> CheckedContinuation<T, Never>? in defer { cont = nil }; return cont }
            c?.resume(returning: v)
            return c != nil
        }
    }

    /// The certificate a TLS port shows (Cast 8009, the Android TV remote 6466); nil when none
    /// comes in time. An open port alone proves nothing: a VPN opens every one itself.
    static func certificate(_ host: String, port: UInt16, timeout: TimeInterval) async -> Data? {
        guard let p = NWEndpoint.Port(rawValue: port) else { return nil }
        let queue = DispatchQueue(label: "flingport.cert")
        return await withCheckedContinuation { (cont: CheckedContinuation<Data?, Never>) in
            let answer = Answer(cont)
            let tls = NWProtocolTLS.Options()
            let holder = Holder()
            sec_protocol_options_set_verify_block(tls.securityProtocolOptions, { _, trust, done in
                let t = sec_trust_copy_ref(trust).takeRetainedValue()
                let leaf = (SecTrustCopyCertificateChain(t) as? [SecCertificate])?.first
                done(false)                                      // seen: no session is wanted
                if answer.give(leaf.map { SecCertificateCopyData($0) as Data }) { holder.stop() }
            }, queue)
            let c = NWConnection(host: NWEndpoint.Host(host), port: p, using: tcp(for: host, tls: tls))
            holder.connection = c
            c.stateUpdateHandler = { st in
                switch st {
                case .failed, .waiting, .cancelled: if answer.give(nil) { holder.stop() }
                default: break
                }
            }
            c.start(queue: queue)
            queue.asyncAfter(deadline: .now() + timeout) { if answer.give(nil) { holder.stop() } }
        }
    }

    /// Used on its connection's queue only.
    private final class Holder: @unchecked Sendable {
        var connection: NWConnection?
        func stop() { connection?.stateUpdateHandler = nil; connection?.cancel(); connection = nil }
    }

    /// macOS keeps FlingPort off the local network (System Settings → Privacy → Local Network).
    static func denied(_ host: String, timeout: TimeInterval = 1) async -> Bool {
        let queue = DispatchQueue(label: "flingport.denied")
        return await withCheckedContinuation { (cont: CheckedContinuation<Bool, Never>) in
            let answer = Answer(cont)
            let holder = Holder()
            let c = NWConnection(host: NWEndpoint.Host(host), port: 8009, using: .tcp)
            holder.connection = c
            c.stateUpdateHandler = { [weak c] st in
                let no = c?.currentPath?.unsatisfiedReason == .localNetworkDenied
                switch st {
                case .ready, .failed, .waiting, .cancelled: if answer.give(no) { holder.stop() }
                default: break
                }
            }
            c.start(queue: queue)
            queue.asyncAfter(deadline: .now() + timeout) { if answer.give(false) { holder.stop() } }
        }
    }

    /// Is a VPN between this Mac and its home network? Asked only when a search heard nothing: a
    /// VPN that is merely on is no reason. The sign: the system sends the home network's own
    /// addresses into a tunnel, or, with a tunnel up, refuses to send there at all.
    static func vpnBlocks(cards list: [Card]? = nil, route: (String) -> String = TVReachability.routeSource,
                          tunnels: [String]? = nil) -> Bool {
        guard !(tunnels ?? TVReachability.tunnelIPv4()).isEmpty else { return false }
        return (list ?? cards()).filter { $0.name.hasPrefix("en") && $0.mask != 0 && $0.mask < 0xFFFF_FFFC }.contains { c in
            let base = c.ip & c.mask
            let other = text(base + (c.ip == base + 1 ? 2 : 1))
            let from = route(other)
            guard let n = number(from) else { return true }          // no way there with a card on it
            return !c.holds(n)
        }
    }
}

/// Plain HTTP to a TV: never through the system's proxy, no redirects, no cache; a home address the
/// VPN has taken is asked through the Mac's own card first.
public enum TVHTTP {
    /// For the calls that take a session of their own.
    public static let session = URLSession(configuration: configuration(8))

    /// The longest real ones, lists of apps, are far below a megabyte.
    static let maxAnswer = 8 << 20

    /// Reads one answer piece by piece and hangs up once it is too long: `session.data(for:)` would take all that comes.
    /// No redirects. One for each session, one request in it. (An answer that doesn't say its kind the system holds back
    /// while it guesses; that one ends with the time limit.)
    class Taker: NSObject, URLSessionDataDelegate, @unchecked Sendable {
        private let lock = NSLock()
        private var cont: CheckedContinuation<(Data, URLResponse), Error>?
        private var got = Data()
        private var tooLong = false
        private var early: Error?

        func take(_ req: URLRequest, _ session: URLSession) async throws -> (Data, URLResponse) {
            let task = session.dataTask(with: req)
            return try await withTaskCancellationHandler {
                try await withCheckedThrowingContinuation { c in
                    // given up before it was asked: its end may have come already, and comes once
                    if let e = lock.withLock({ () -> Error? in if early == nil { cont = c }; return early }) { c.resume(throwing: e); return }
                    task.resume()
                }
            } onCancel: { task.cancel() }
        }

        func urlSession(_ session: URLSession, dataTask: URLSessionDataTask, didReceive data: Data) {
            lock.withLock {
                if got.count + data.count > TVHTTP.maxAnswer { tooLong = true; got = Data() }
                if tooLong { dataTask.cancel() } else { got.append(data) }
            }
        }
        func urlSession(_ session: URLSession, task: URLSessionTask, didCompleteWithError error: Error?) {
            lock.withLock {
                defer { cont = nil }
                if cont == nil { early = error ?? URLError(.cancelled) }
                if tooLong { cont?.resume(throwing: URLError(.dataLengthExceedsMaximum)) }
                else if let error { cont?.resume(throwing: error) }
                else if let r = task.response { cont?.resume(returning: (got, r)) }
                else { cont?.resume(throwing: URLError(.badServerResponse)) }
            }
        }
        func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse,
                        newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void) {
            completionHandler(nil)
        }
    }

    static func configuration(_ timeout: TimeInterval) -> URLSessionConfiguration {
        let cfg = URLSessionConfiguration.ephemeral
        cfg.timeoutIntervalForRequest = timeout
        cfg.timeoutIntervalForResource = timeout + 2
        cfg.connectionProxyDictionary = [:]
        return cfg
    }

    static func data(for req: URLRequest, timeout: TimeInterval) async throws -> (Data, HTTPURLResponse) {
        if let url = req.url, url.scheme == "http", let host = url.host, TVReachability.tunnelled(host) {
            do { return try await direct(req, host: host, timeout: timeout) } catch is NotConnected {}   // nothing was sent
        }
        let taker = Taker()
        let session = URLSession(configuration: configuration(timeout), delegate: taker, delegateQueue: nil)
        defer { session.finishTasksAndInvalidate() }
        let (data, resp) = try await taker.take(req, session)
        guard let http = resp as? HTTPURLResponse else { throw URLError(.badServerResponse) }
        return (data, http)
    }

    /// HTTPS to a TV that shows its own (self-signed) certificate, such as Vizio SmartCast. The
    /// certificate is taken without a check only from `host` itself and only while `host` is on
    /// the network of one of this Mac's own cards; anywhere else the usual check applies and such a
    /// TV is refused. A home address the VPN has taken is asked through the Mac's own card first.
    static func data(for req: URLRequest, timeout: TimeInterval, trusting host: String) async throws -> (Data, HTTPURLResponse) {
        guard req.url?.scheme == "https", req.url?.host == host, LocalNet.card(for: host) != nil else {
            return try await data(for: req, timeout: timeout)
        }
        if TVReachability.tunnelled(host) {
            do { return try await direct(req, host: host, timeout: timeout, ownCertificate: true) } catch is NotConnected {}
        }
        let taker = TrustTV(host: host)
        let session = URLSession(configuration: configuration(timeout), delegate: taker, delegateQueue: nil)
        defer { session.finishTasksAndInvalidate() }
        let (data, resp) = try await taker.take(req, session)
        guard let http = resp as? HTTPURLResponse else { throw URLError(.badServerResponse) }
        return (data, http)
    }

    /// Takes the TV's own certificate for its own address only; no redirects.
    private final class TrustTV: Taker, @unchecked Sendable {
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

    private struct NotConnected: Error {}


    /// One HTTP/1.1 exchange over a connection kept on the Mac's own card.
    /// `ownCertificate`: TLS with the TV's self-signed certificate taken as it is (see `data(for:timeout:trusting:)`).
    static func direct(_ req: URLRequest, host: String, timeout: TimeInterval, ownCertificate: Bool = false) async throws -> (Data, HTTPURLResponse) {
        let usual: Int = ownCertificate ? 443 : 80
        guard let url = req.url, let port = NWEndpoint.Port(rawValue: UInt16(exactly: url.port ?? usual) ?? UInt16(usual)) else { throw URLError(.badURL) }
        var tls: NWProtocolTLS.Options?
        if ownCertificate {
            let o = NWProtocolTLS.Options()
            sec_protocol_options_set_verify_block(o.securityProtocolOptions, { _, _, done in done(true) }, DispatchQueue.global())
            tls = o
        }
        let c = NWConnection(host: NWEndpoint.Host(host), port: port, using: LocalNet.tcp(for: host, tls: tls))
        let raw: Data = try await withTaskCancellationHandler {
            try await withCheckedThrowingContinuation { cont in Exchange(c, request(req, url: url, host: host), cont).start(timeout) }
        } onCancel: { c.cancel() }
        guard let (status, headers, body) = parse(raw, whole: true),
              let resp = HTTPURLResponse(url: url, statusCode: status, httpVersion: "HTTP/1.1", headerFields: headers)
        else { throw URLError(.badServerResponse) }
        return (body, resp)
    }

    static func request(_ req: URLRequest, url: URL, host: String) -> Data {
        var path = url.path(percentEncoded: true)
        if path.isEmpty { path = "/" }
        if let q = url.query(percentEncoded: true) { path += "?" + q }
        var head = "\(req.httpMethod ?? "GET") \(path) HTTP/1.1\r\nHost: \(host):\(url.port ?? (url.scheme == "https" ? 443 : 80))\r\nConnection: close\r\nAccept: */*\r\n"
        for (k, v) in req.allHTTPHeaderFields ?? [:] where k.lowercased() != "content-length" { head += "\(k): \(v)\r\n" }
        if req.httpBody != nil || req.httpMethod != "GET" { head += "Content-Length: \(req.httpBody?.count ?? 0)\r\n" }
        return Data((head + "\r\n").utf8) + (req.httpBody ?? Data())
    }

    /// An answer as read so far: nil until it is complete (`whole`: the TV closed, what is there is all).
    static func parse(_ raw: Data, whole: Bool) -> (Int, [String: String], Data)? {
        guard let end = raw.range(of: Data("\r\n\r\n".utf8)) else { return nil }
        let lines = String(decoding: raw[raw.startIndex..<end.lowerBound], as: UTF8.self).components(separatedBy: "\r\n")
        let first = lines[0].split(separator: " ")
        guard first.count >= 2, first[0].hasPrefix("HTTP/"), let status = Int(first[1]) else { return nil }
        var headers: [String: String] = [:]
        for l in lines.dropFirst() {
            guard let colon = l.firstIndex(of: ":") else { continue }
            headers[String(l[..<colon])] = l[l.index(after: colon)...].trimmingCharacters(in: .whitespaces)
        }
        func header(_ n: String) -> String? { headers.first { $0.key.lowercased() == n }?.value }
        let body = Data(raw[end.upperBound...])
        if header("transfer-encoding")?.lowercased().contains("chunked") == true {
            var out = Data(), at = body.startIndex
            while let eol = body.range(of: Data("\r\n".utf8), in: at..<body.endIndex) {
                let size = String(decoding: body[at..<eol.lowerBound], as: UTF8.self).split(separator: ";").first
                guard let n = size.flatMap({ Int($0.trimmingCharacters(in: .whitespaces), radix: 16) }), (0...maxAnswer).contains(n) else { return nil }
                if n == 0 { return (status, headers, out) }
                guard body.distance(from: eol.upperBound, to: body.endIndex) >= n + 2 else { break }
                let stop = eol.upperBound + n
                out += body[eol.upperBound..<stop]
                at = stop + 2
            }
            return whole ? (status, headers, out) : nil
        }
        if let n = header("content-length").flatMap({ Int($0) }), n >= 0 {
            if body.count >= n { return (status, headers, body.prefix(n)) }
            return whole ? (status, headers, body) : nil
        }
        if status == 204 || status == 304 { return (status, headers, Data()) }
        return whole ? (status, headers, body) : nil
    }

    private final class Exchange: @unchecked Sendable {
        private let c: NWConnection
        private let out: Data
        private var cont: CheckedContinuation<Data, Error>?
        private var got = Data()
        private var sent = false
        private let queue = DispatchQueue(label: "flingport.http")
        init(_ c: NWConnection, _ out: Data, _ cont: CheckedContinuation<Data, Error>) { self.c = c; self.out = out; self.cont = cont }

        func start(_ timeout: TimeInterval) {
            c.stateUpdateHandler = { [self] st in
                switch st {
                case .ready:
                    sent = true
                    c.send(content: out, completion: .contentProcessed { _ in })
                    read()
                case .failed, .waiting, .cancelled: end(.failure(sent ? URLError(.networkConnectionLost) : NotConnected()))
                default: break
                }
            }
            c.start(queue: queue)
            // half the time to connect, so that the usual way still has its turn
            queue.asyncAfter(deadline: .now() + timeout / 2) { [self] in if !sent { end(.failure(NotConnected())) } }
            queue.asyncAfter(deadline: .now() + timeout) { [self] in end(.failure(URLError(.timedOut))) }
        }

        private func read() {
            c.receive(minimumIncompleteLength: 1, maximumLength: 65_536) { [self] data, _, done, error in
                if let data { got += data }
                if TVHTTP.parse(got, whole: false) != nil || done { end(.success(got)); return }
                if error != nil || got.count > TVHTTP.maxAnswer { end(.failure(URLError(.networkConnectionLost))); return }
                read()
            }
        }

        private func end(_ r: Result<Data, Error>) {
            guard let cont else { return }
            self.cont = nil
            c.stateUpdateHandler = nil
            c.cancel()
            cont.resume(with: r)
        }
    }
}
