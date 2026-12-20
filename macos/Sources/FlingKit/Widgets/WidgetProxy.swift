// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Network

/// The way out of one widget's web view: a CONNECT proxy on 127.0.0.1 that the view's data store
/// sends everything through. It opens port 443 of the widget's approved hosts and nothing else,
/// and only when the name resolves to the internet — so a redirect, a preconnect, a WebSocket
/// or a DNS name that points at the router or a TV ends here even if WebKit let it through.
/// The traffic stays encrypted between the page and the server.
public final class WidgetProxy: @unchecked Sendable {
    public enum Request: Equatable, Sendable {
        case incomplete
        case bad
        case connect(host: String, port: Int, headLength: Int)
    }

    static let maxHead = 8 * 1024, maxTunnels = 32

    private let hosts: Set<String>
    private let resolve: @Sendable (String) -> [WidgetAddress]
    private let queue = DispatchQueue(label: "fling-widget-net")
    // below: only on `queue`
    private var listener: NWListener?
    private var tunnels: [ObjectIdentifier: Tunnel] = [:]
    private var open = true

    /// Called (on any thread) with a host that isn't approved: a redirect led there.
    public var onRefused: (@Sendable (String) -> Void)?

    public convenience init(hosts: [String]) {
        self.init(hosts: hosts) { WidgetAddress.usable(WidgetAddress.resolve($0), local: WidgetAddress.localNetworks()) }
    }

    init(hosts: [String], resolve: @escaping @Sendable (String) -> [WidgetAddress]) {
        self.hosts = Set(hosts)
        self.resolve = resolve
    }

    // MARK: - rules

    /// "CONNECT host:443 HTTP/1.1" and its headers; anything else is bad.
    public static func parse(_ data: Data) -> Request {
        guard let end = data.range(of: Data("\r\n\r\n".utf8)) else {
            return data.count > maxHead ? .bad : .incomplete
        }
        let length = end.upperBound - data.startIndex
        guard length <= maxHead else { return .bad }
        let head = String(decoding: data[data.startIndex..<end.lowerBound], as: UTF8.self)
        let line = head.components(separatedBy: "\r\n")[0].components(separatedBy: " ")
        guard line.count == 3, line[0] == "CONNECT", line[2].hasPrefix("HTTP/1.") else { return .bad }
        guard let colon = line[1].lastIndex(of: ":"), let port = Int(line[1][line[1].index(after: colon)...]) else { return .bad }
        return .connect(host: line[1][..<colon].lowercased(), port: port, headLength: length)
    }

    public static func allows(host: String, port: Int, hosts: Set<String>) -> Bool {
        port == 443 && hosts.contains(host) && WidgetHostName.checked(host) == host
    }

    // MARK: - server

    /// The port it listens on.
    public func start() async throws -> UInt16 {
        let params = NWParameters.tcp
        params.requiredLocalEndpoint = .hostPort(host: "127.0.0.1", port: .any)
        let l = try NWListener(using: params)
        return try await withCheckedThrowingContinuation { (done: CheckedContinuation<UInt16, Error>) in
            let answer = Answer(done)
            queue.async { [self] in
                l.newConnectionHandler = { [weak self] c in
                    if let self { self.accept(c) } else { c.cancel() }
                }
                l.stateUpdateHandler = { st in
                    switch st {
                    case .ready:
                        if let p = l.port?.rawValue, p != 0 { answer.give(.success(p)) }
                        else { answer.give(.failure(CancellationError())) }
                    case .failed(let e):
                        answer.give(.failure(e))
                    case .cancelled:
                        answer.give(.failure(CancellationError()))
                        l.stateUpdateHandler = nil
                    default: break
                    }
                }
                self.listener = l
                l.start(queue: self.queue)
            }
        }
    }

    /// The listener's first word, once. Only on the proxy's queue.
    private final class Answer: @unchecked Sendable {
        private var waiting: CheckedContinuation<UInt16, Error>?
        init(_ c: CheckedContinuation<UInt16, Error>) { waiting = c }
        func give(_ r: Result<UInt16, Error>) {
            waiting?.resume(with: r)
            waiting = nil
        }
    }

    private final class Flag: @unchecked Sendable { var on = false }

    /// The panel closed: the open connections end and new ones are refused until `resume`.
    public func pause() {
        queue.async {
            self.open = false
            self.dropAll()
        }
    }

    public func resume() { queue.async { self.open = true } }

    public func stop() {
        queue.async {
            self.open = false
            self.listener?.cancel()
            self.listener = nil
            self.dropAll()
        }
    }

    private func dropAll() {
        let all = Array(tunnels.values)
        tunnels = [:]
        all.forEach { $0.close() }
    }

    private func accept(_ c: NWConnection) {
        guard open, tunnels.count < Self.maxTunnels else { c.cancel(); return }
        let t = Tunnel(c, queue: queue)
        let id = ObjectIdentifier(t)
        tunnels[id] = t
        t.onClose = { [weak self] in self?.tunnels[id] = nil }
        c.start(queue: queue)
        head(t, Data())
        queue.asyncAfter(deadline: .now() + 30) { [weak t] in
            if let t, !t.established { t.close() }      // no request, or nobody answered
        }
    }

    private func head(_ t: Tunnel, _ got: Data) {
        t.client.receive(minimumIncompleteLength: 1, maximumLength: Self.maxHead) { [weak self] data, _, done, error in
            guard let self, !t.closed else { return }
            let buffer = got + (data ?? Data())
            switch Self.parse(buffer) {
            case .incomplete:
                if done || error != nil { t.close() } else { self.head(t, buffer) }
            case .bad:
                t.refuse()
            case .connect(let host, let port, let length):
                guard Self.allows(host: host, port: port, hosts: self.hosts) else {
                    if port == 443, !self.hosts.contains(host) { self.onRefused?(host) }
                    t.refuse()
                    return
                }
                let early = Data(buffer.dropFirst(length))
                let resolve = self.resolve, queue = self.queue
                DispatchQueue.global(qos: .userInitiated).async {
                    let found = resolve(host)
                    queue.async { t.connect(to: found, early: early) }
                }
            }
        }
    }

    /// One connection of the page and its counterpart on the internet. Only on the proxy's queue.
    private final class Tunnel: @unchecked Sendable {
        let client: NWConnection
        private var server: NWConnection?
        private let queue: DispatchQueue
        private(set) var closed = false
        private(set) var established = false
        private var finished = 0
        var onClose: (() -> Void)?

        init(_ c: NWConnection, queue: DispatchQueue) {
            client = c
            self.queue = queue
        }

        func close() {
            guard !closed else { return }
            closed = true
            client.cancel()
            server?.stateUpdateHandler = nil
            server?.cancel()
            onClose?()
            onClose = nil
        }

        func refuse() {
            let answer = Data("HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".utf8)
            client.send(content: answer, completion: .contentProcessed { [self] _ in close() })
        }

        /// The checked addresses in turn; the name isn't looked up again.
        func connect(to addresses: [WidgetAddress], early: Data) {
            guard !closed else { return }
            guard let a = addresses.first else { refuse(); return }
            let params = NWParameters.tcp
            params.preferNoProxies = true
            params.prohibitedInterfaceTypes = [.loopback]
            let s = NWConnection(host: NWEndpoint.Host(a.text), port: 443, using: params)
            server = s
            let settled = Flag()                         // only on `queue`
            let next: @Sendable () -> Void = { [self] in
                guard !settled.on else { return }
                settled.on = true
                s.stateUpdateHandler = nil
                s.cancel()
                connect(to: Array(addresses.dropFirst()), early: early)
            }
            s.stateUpdateHandler = { [self] st in
                switch st {
                case .ready:
                    guard !settled.on, !closed else { return }
                    settled.on = true
                    ready(s, early)
                case .failed, .waiting:
                    if settled.on { close() } else { next() }
                default: break
                }
            }
            s.start(queue: queue)
            queue.asyncAfter(deadline: .now() + 8, execute: next)
        }

        private func ready(_ s: NWConnection, _ early: Data) {
            established = true
            let ok = Data("HTTP/1.1 200 Connection Established\r\n\r\n".utf8)
            client.send(content: ok, completion: .contentProcessed { [self] error in
                if error != nil { close() }
            })
            if !early.isEmpty { s.send(content: early, completion: .contentProcessed { _ in }) }
            pump(client, s)
            pump(s, client)
        }

        private func pump(_ from: NWConnection, _ to: NWConnection) {
            from.receive(minimumIncompleteLength: 1, maximumLength: 64 * 1024) { [self] data, _, done, error in
                guard !closed else { return }
                if error != nil { close(); return }
                to.send(content: data, contentContext: done ? .finalMessage : .defaultMessage, isComplete: done,
                        completion: .contentProcessed { [self] error in
                    if error != nil { close(); return }
                    guard done else { pump(from, to); return }
                    finished += 1
                    if finished == 2 { close() }
                })
            }
        }
    }
}
