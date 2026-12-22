// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation
import Network

/// Port (desktop fling_gateway.py): this Mac as a gateway to the TVs at home, over Tailscale.
///
/// Tailscale on the TV is no longer needed: the Mac at home is on the tailnet and on the TV's
/// network, so FlingPort forwards the TV's ports from the Mac's tailnet address to the TV. A phone
/// or a laptop away from home adds the TV by the *Mac's* Tailscale address and gets the remote,
/// ADB and Cast as if it were the TV.
///
///   phone (tailnet) ──► 100.x.y.z:5555 (this Mac) ──► 192.0.2.20:5555 (the TV, home network)
///
/// Rules that keep it safe and fast, as on the PC:
///  * listens only on this Mac's Tailscale address, never on every interface, the home network
///    or the internet, and accepts only tailnet addresses as the other end;
///  * TCP_NODELAY on both legs: a key press is a few bytes and goes at once;
///  * every TV keeps its standard ports, so FlingPort elsewhere finds them by itself. Two TVs
///    that need the same port can't share one address: the second one's clashing ports are
///    reported, not taken.
public enum GatewayKind: String, Sendable, CaseIterable {
    case androidTV, samsung, webos, roku, philips, viera, fireTV
}

/// One port of a TV: the gateway listens on `listen` and passes to the TV's `tv`.
public struct GatewayPort: Equatable, Sendable {
    public let label: String
    public let listen: UInt16
    public let tv: UInt16
    public init(_ label: String, listen: UInt16, tv: UInt16) { self.label = label; self.listen = listen; self.tv = tv }
}

public struct GatewayTarget: Equatable, Sendable {
    public let ip: String
    public let name: String
    public let ports: [GatewayPort]
    public init(ip: String, name: String, ports: [GatewayPort]) { self.ip = ip; self.name = name; self.ports = ports }

    /// A TV of this kind on its standard ports (PC KIND_PORTS).
    public static func of(ip: String, name: String, kind: GatewayKind) -> GatewayTarget {
        GatewayTarget(ip: ip, name: name, ports: GatewayPorts.ports(kind))
    }
}

public enum GatewayPorts {
    public static func ports(_ kind: GatewayKind) -> [GatewayPort] {
        func p(_ label: String, _ port: UInt16) -> GatewayPort { GatewayPort(label, listen: port, tv: port) }
        switch kind {
        case .androidTV: return [p("ADB", 5555), p("Remote", 6466), p("Remote", 6467), p("Cast", 8009), p("Cast", 8008)]
        case .fireTV: return [p("ADB", 5555)]
        case .samsung: return [p("Remote", 8001), p("Remote", 8002), p("Volume", 9197)]
        case .webos: return [p("Remote", 3000), p("Remote", 3001)]
        case .roku: return [p("Remote", 8060)]
        case .philips: return [p("Remote", 1925)]
        case .viera: return [p("Remote", 55000)]
        }
    }
}

/// What the gateway does now, for the settings card.
public struct GatewaySnapshot: Equatable, Sendable {
    public struct Line: Equatable, Sendable {
        public let tvIP: String
        public let label: String
        public let port: UInt16
        public let tvPort: UInt16
        /// "" while it listens; else why it can't (the port is taken…).
        public let error: String
        public let open: Int
        public let total: Int
    }
    public struct Clash: Equatable, Sendable {
        public let tvIP: String
        public let port: UInt16
        public let other: String
    }
    /// The address it listens on, "" when it doesn't.
    public var host = ""
    public var lines: [Line] = []
    public var clashes: [Clash] = []
    public init() {}
}

public final class TailnetGateway: @unchecked Sendable {
    public static let connectTimeout: TimeInterval = 4

    private let queue = DispatchQueue(label: "flingport.gateway")
    private let allow: @Sendable (String) -> Bool
    private var host = ""
    private var forwards: [UInt16: Forward] = [:]
    private var clashes: [GatewaySnapshot.Clash] = []
    /// Called on the gateway's queue after a forward starts, fails or a connection comes or goes.
    public var onChange: (@Sendable () -> Void)?

    /// `allow`: may this address connect? Only the tailnet, but for the tests.
    public init(allow: @escaping @Sendable (String) -> Bool = { Tailnet.isTailnetIP($0) }) {
        self.allow = allow
    }

    /// Listens on `host` for these TVs ("" or no TVs: stops). Forwards that stay the same are kept,
    /// with their open connections.
    public func apply(host newHost: String, targets: [GatewayTarget]) {
        queue.sync {
            if newHost != host {
                for f in forwards.values { f.stop() }
                forwards = [:]
                host = newHost
            }
            var wanted: [UInt16: (GatewayTarget, GatewayPort)] = [:]
            var clash: [GatewaySnapshot.Clash] = []
            if !host.isEmpty {
                for t in targets {
                    for p in t.ports {
                        if let (other, _) = wanted[p.listen] {
                            if other.ip != t.ip { clash.append(.init(tvIP: t.ip, port: p.listen, other: other.name)) }
                            continue
                        }
                        wanted[p.listen] = (t, p)
                    }
                }
            }
            clashes = clash
            // a forward whose listener failed (the port was busy, the tunnel went down and came back)
            // is made anew: it would stay dead until the switch was turned off and on
            for (port, f) in forwards where !f.error.isEmpty
                || (wanted[port].map({ $0.0.ip != f.tvIP || $0.1.tv != f.tvPort }) ?? true) {
                f.stop()
                forwards[port] = nil
            }
            for (port, (t, p)) in wanted where forwards[port] == nil {
                let f = Forward(host: host, port: port, tvIP: t.ip, tvPort: p.tv, label: p.label,
                                queue: queue, allow: allow) { [weak self] in self?.onChange?() }
                forwards[port] = f
                f.start()
            }
        }
        onChange?()
    }

    public func stop() { apply(host: "", targets: []) }

    public func snapshot() -> GatewaySnapshot {
        queue.sync {
            var s = GatewaySnapshot()
            s.host = forwards.isEmpty ? "" : host
            s.lines = forwards.values.sorted { ($0.tvIP, $0.port) < ($1.tvIP, $1.port) }.map {
                .init(tvIP: $0.tvIP, label: $0.label, port: $0.port, tvPort: $0.tvPort,
                      error: $0.error, open: $0.open, total: $0.total)
            }
            s.clashes = clashes
            return s
        }
    }

    /// The address a connection came from, as text ("100.101.102.103").
    static func address(_ endpoint: NWEndpoint) -> String? {
        guard case .hostPort(let h, _) = endpoint else { return nil }
        switch h {
        case .ipv4(let a): return a.debugDescription
        case .ipv6(let a):
            let s = a.debugDescription
            return s.split(separator: "%").first.map(String.init)
        case .name(let n, _): return n
        @unknown default: return nil
        }
    }

    /// `tv`: the TV at home this side of the gateway connects to - through the Mac's own card when
    /// another VPN is up next to the tailnet (LocalNet.bindingInterface), else the system's way.
    static func tcp(tv: String? = nil) -> NWParameters {
        let o = NWProtocolTCP.Options()
        o.noDelay = true
        o.enableKeepalive = true
        o.connectionTimeout = Int(connectTimeout)
        let p = NWParameters(tls: nil, tcp: o)
        if let tv, let card = LocalNet.bindingInterface(for: tv) { p.requiredInterface = card }
        return p
    }

    /// One listening port on the tailnet address → one port on one TV. Only on the gateway's queue.
    final class Forward: @unchecked Sendable {
        let host: String, port: UInt16, tvIP: String, tvPort: UInt16, label: String
        private let queue: DispatchQueue
        private let allow: @Sendable (String) -> Bool
        private let changed: @Sendable () -> Void
        private var listener: NWListener?
        private var pairs: [ObjectIdentifier: (NWConnection, NWConnection)] = [:]
        var error = ""
        var open: Int { pairs.count }
        var total = 0

        init(host: String, port: UInt16, tvIP: String, tvPort: UInt16, label: String,
             queue: DispatchQueue, allow: @escaping @Sendable (String) -> Bool, changed: @escaping @Sendable () -> Void) {
            self.host = host; self.port = port; self.tvIP = tvIP; self.tvPort = tvPort; self.label = label
            self.queue = queue; self.allow = allow; self.changed = changed
        }

        func start() {
            let params = TailnetGateway.tcp()
            guard let p = NWEndpoint.Port(rawValue: port) else { error = "bad port"; return }
            params.requiredLocalEndpoint = .hostPort(host: NWEndpoint.Host(host), port: p)
            params.allowLocalEndpointReuse = false
            do {
                let l = try NWListener(using: params)
                l.newConnectionHandler = { [weak self] c in self?.accept(c) }
                l.stateUpdateHandler = { [weak self] st in
                    guard let self else { return }
                    switch st {
                    case .failed(let e): self.error = Self.say(e); self.changed()
                    case .waiting(let e): self.error = Self.say(e); self.changed()   // not listening: not shown as working
                    case .ready: self.error = ""; self.changed()
                    default: break
                    }
                }
                listener = l
                l.start(queue: queue)
            } catch {
                self.error = Self.say(error)
            }
        }

        func stop() {
            listener?.cancel(); listener = nil
            for (a, b) in pairs.values { a.cancel(); b.cancel() }
            pairs = [:]
        }

        static func say(_ e: Error) -> String {
            if case NWError.posix(let code) = e, code == .EADDRINUSE { return "the port is taken by another program" }
            if case NWError.posix(let code) = e, code == .EADDRNOTAVAIL { return "this address isn't on the Mac now" }
            return "\(e)"
        }

        private func accept(_ c: NWConnection) {
            guard let from = TailnetGateway.address(c.endpoint), allow(from),
                  let p = NWEndpoint.Port(rawValue: tvPort) else { c.cancel(); return }
            let tv = NWConnection(host: NWEndpoint.Host(tvIP), port: p, using: TailnetGateway.tcp(tv: tvIP))
            let key = ObjectIdentifier(c)
            pairs[key] = (c, tv)
            total += 1
            changed()
            let once = Once()
            let close: @Sendable () -> Void = { [weak self] in
                guard let self, once.first() else { return }
                c.cancel(); tv.cancel()
                self.pairs[key] = nil
                self.changed()
            }
            tv.stateUpdateHandler = { st in
                switch st {
                case .ready:
                    Self.pipe(c, tv, close); Self.pipe(tv, c, close)
                case .failed, .cancelled: close()
                case .waiting: close()                       // the TV refused or isn't there
                default: break
                }
            }
            c.stateUpdateHandler = { st in
                switch st {
                case .failed, .cancelled: close()
                default: break
                }
            }
            c.start(queue: queue)
            tv.start(queue: queue)
        }

        /// True the first time only. Only on the gateway's queue.
        private final class Once: @unchecked Sendable {
            private var done = false
            func first() -> Bool { defer { done = true }; return !done }
        }

        /// Bytes from `a` to `b` until either end closes.
        private static func pipe(_ a: NWConnection, _ b: NWConnection, _ close: @escaping @Sendable () -> Void) {
            a.receive(minimumIncompleteLength: 1, maximumLength: 256 * 1024) { data, _, done, err in
                if let data, !data.isEmpty {
                    b.send(content: data, completion: .contentProcessed { e in
                        if e != nil { close() } else if done { close() } else { pipe(a, b, close) }
                    })
                } else if done || err != nil {
                    close()
                } else {
                    pipe(a, b, close)
                }
            }
        }
    }
}
