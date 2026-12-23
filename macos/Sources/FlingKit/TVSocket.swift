// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation
import Network

/// Port: the WebSocket of a TV's own remote (Samsung 8001/8002, LG webOS 3000/3001).
///
/// A TV on this Mac's home network is asked through the Mac's own card while a VPN is up
/// (`LocalNet.bindingCard`): a VPN that takes all traffic sends the home addresses into its tunnel,
/// where the TV was found (the search is bound already) but never connected. When that can't be done
/// - no such card, the card is gone, the connection through it doesn't open - the socket goes the
/// system's usual way, exactly as before, and nothing is reported in between. Without a VPN, and for
/// every address elsewhere (Tailscale, ZeroTier, a subnet router), only the usual way is used.
///
/// An open socket is pinged at once (so that `arrived` can soon tell) and then every 5 s. A TV that has answered a ping and then says nothing to three
/// more is gone (its Wi-Fi dropped: nothing is closed then, and keys went nowhere): the socket ends,
/// as if the TV had closed it. A TV that never answers a ping is left alone.
///
/// With a `pin` (TVPin.swift) the TV must show that certificate: another one ends the socket before anything is
/// sent, on either way, and the other way isn't tried (`otherCertificate`).
///
/// Used like URLSessionWebSocketTask: `resume`, `send`, one `receive` per message, `cancel`.
/// What is sent before the socket opens goes out once it is open.
final class TVSocket: @unchecked Sendable {
    enum Route: Equatable, Sendable { case card(String), system }
    struct Closed: Error {}
    /// An LG's list of apps is the longest message, some hundred kB.
    static let maxMessage = 4 << 20, maxWaiting = 2000

    /// Whether the TV at the other end is still there, told from pings and what it says.
    struct Pulse: Equatable, Sendable {
        static let limit = 3
        private(set) var unanswered: Int?           // pings since its last word; nil: it never answered one

        mutating func answered() { unanswered = 0 }
        mutating func spoke() { if unanswered != nil { unanswered = 0 } }
        /// Before each ping; false: the TV is gone.
        mutating func beat() -> Bool {
            guard let n = unanswered else { return true }
            guard n < Self.limit else { return false }
            unanswered = n + 1
            return true
        }
    }

    private let url: URL
    private let host: String
    private let card: NWInterface?
    private let cardWait: TimeInterval
    private let beatEvery: TimeInterval
    private let onOpen: (@Sendable () -> Void)?
    private let pin: String
    private let queue = DispatchQueue(label: "flingport.tvsocket")

    // on `queue`
    private var _seenPin = ""
    private var _otherCertificate = false
    private var bound: NWConnection?
    private var session: URLSession?
    private var task: URLSessionWebSocketTask?
    private var opened = false
    private var ended = false
    private var outbox: [(String, @Sendable (Error?) -> Void)] = []
    private var inbox: [String] = []
    private var waiting: (@Sendable (Result<String, Error>) -> Void)?
    private var went: Route?
    private var pulse = Pulse()
    private var asking: [Int: @Sendable (Bool?) -> Void] = [:]       // `arrived` under way
    private var asked = 0
    private var pongs = 0

    /// The way the socket opened by (nil until it has).
    var route: Route? { queue.sync { opened ? went : nil } }

    /// The certificate the TV showed; "": none (ws://, or not that far).
    var seenPin: String { queue.sync { _seenPin } }
    /// It wasn't the one asked for.
    var otherCertificate: Bool { queue.sync { _otherCertificate } }

    /// On `queue`: may the TV with this certificate be spoken to?
    private func trusts(_ trust: SecTrust) -> Bool {
        let first = (SecTrustCopyCertificateChain(trust) as? [SecCertificate])?.first
        _seenPin = first.map { TVPin.of(certificate: SecCertificateCopyData($0) as Data) } ?? TVPin.unreadable
        if !pin.isEmpty, _seenPin != pin { _otherCertificate = true }
        return !_otherCertificate
    }

    var pulseForTests: Pulse { queue.sync { pulse } }

    /// `card`: the interface to try first; by default the Mac's own card for `host`, when a VPN is up.
    /// `cardWait`: how long the card has to connect before the usual way takes over.
    init(url: URL, host: String, card: NWInterface? = nil, automatic: Bool = true,
         pin: String = "", cardWait: TimeInterval = 2.5, beatEvery: TimeInterval = 5, onOpen: (@Sendable () -> Void)? = nil) {
        self.url = url
        self.host = host
        self.pin = pin
        self.card = card ?? (automatic ? LocalNet.bindingInterface(for: host) : nil)
        self.cardWait = cardWait
        self.beatEvery = beatEvery
        self.onOpen = onOpen
    }

    func resume() {
        queue.async { [self] in
            guard !ended, bound == nil, task == nil else { return }
            if let card { startBound(card) } else { startSystem() }
        }
    }

    func send(_ text: String, completion: @escaping @Sendable (Error?) -> Void = { _ in }) {
        queue.async { [self] in
            if ended { completion(Closed()); return }
            if opened || task != nil { write(text, completion) } else { outbox.append((text, completion)) }
        }
    }

    /// The next message, once; a closed or failed socket answers with a failure.
    func receive(_ handler: @escaping @Sendable (Result<String, Error>) -> Void) {
        queue.async { [self] in
            if !inbox.isEmpty { handler(.success(inbox.removeFirst())); return }
            if ended { handler(.failure(Closed())); return }
            waiting = handler
        }
    }

    func cancel() {
        queue.async { [self] in finish() }
    }

    /// Has the TV read what was sent so far? Messages arrive in order, so its answer to a ping sent
    /// after them says yes. False: the socket is closed, or this TV, which does answer pings, didn't
    /// in `limit`. nil: it can't be told; at once, when it has answered none yet, or after `limit`, when an answer
    /// came but not this one: Network.framework gives each to the oldest ping, so one the TV skipped puts them out of step.
    func arrived(within limit: TimeInterval) async -> Bool? {
        await withCheckedContinuation { (c: CheckedContinuation<Bool?, Never>) in
            queue.async { [self] in
                guard opened, !ended else { c.resume(returning: false); return }
                guard pulse.unanswered != nil else { c.resume(returning: nil); return }
                asked += 1
                let n = asked
                asking[n] = { c.resume(returning: $0) }
                let before = pongs
                ping { [weak self] in self?.tell(n, true) }
                queue.asyncAfter(deadline: .now() + limit) { [weak self] in
                    guard let self else { return }
                    self.tell(n, self.pongs == before ? false : nil)
                }
            }
        }
    }

    /// The answer to one `arrived`, once: the pong, the time limit and the end of the socket all come here.
    private func tell(_ n: Int, _ yes: Bool?) { asking.removeValue(forKey: n)?(yes) }

    // MARK: - through the Mac's own card (Network.framework)

    private func startBound(_ card: NWInterface) {
        let tcp = NWProtocolTCP.Options()
        tcp.connectionTimeout = max(1, Int(cardWait.rounded(.up)))
        var tls: NWProtocolTLS.Options?
        if url.scheme == "wss" {
            let o = NWProtocolTLS.Options()
            // the TV's self-signed certificate, at its own address (the connection is to nothing else)
            sec_protocol_options_set_verify_block(o.securityProtocolOptions, { [weak self] _, trust, done in
                done(self?.trusts(sec_trust_copy_ref(trust).takeRetainedValue()) ?? false)
            }, queue)
            // a resumed session shows no certificate
            sec_protocol_options_set_tls_resumption_enabled(o.securityProtocolOptions, false)
            tls = o
        }
        let params = NWParameters(tls: tls, tcp: tcp)
        let ws = NWProtocolWebSocket.Options()
        ws.autoReplyPing = true
        ws.maximumMessageSize = Self.maxMessage
        params.defaultProtocolStack.applicationProtocols.insert(ws, at: 0)
        params.requiredInterface = card
        params.preferNoProxies = true
        let c = NWConnection(to: .url(url), using: params)
        bound = c
        went = .card(card.name)
        c.stateUpdateHandler = { [weak self, weak c] st in
            guard let self, let c, self.bound === c else { return }
            switch st {
            case .ready:
                self.didOpen()
                self.readBound(c)
            case .failed, .waiting, .cancelled:
                if self.opened { self.finish() } else { self.giveUpCard() }
            default: break
            }
        }
        c.start(queue: queue)
        queue.asyncAfter(deadline: .now() + cardWait) { [weak self, weak c] in
            guard let self, let c, self.bound === c, !self.opened else { return }
            self.giveUpCard()
        }
    }

    /// The card didn't get there: the usual way, as if the card had never been tried.
    private func giveUpCard() {
        guard !ended, !opened, let c = bound else { return }
        if _otherCertificate { finish(); return }
        bound = nil
        c.stateUpdateHandler = nil
        c.cancel()
        startSystem()
    }

    private func readBound(_ c: NWConnection) {
        c.receiveMessage { [weak self, weak c] data, context, _, error in
            guard let self, let c, self.bound === c else { return }
            let meta = context?.protocolMetadata(definition: NWProtocolWebSocket.definition) as? NWProtocolWebSocket.Metadata
            if let meta, meta.opcode == .close { self.finish(); return }
            if let data, let meta, meta.opcode == .text || meta.opcode == .binary {
                self.deliver(String(decoding: data, as: UTF8.self))
            }
            if error != nil || (data == nil && context == nil) { self.finish(); return }
            self.readBound(c)
        }
    }

    // MARK: - the system's usual way (URLSession, as before)

    private func startSystem() {
        let delegate = Delegate(host: host, trusts: { [weak self] trust in
            guard let self else { return false }
            return self.queue.sync { self.trusts(trust) }
        }) { [weak self] event in
            guard let self else { return }
            self.queue.async {
                switch event {
                case .opened: self.didOpen()
                case .closed: self.finish()
                }
            }
        }
        let cfg = URLSessionConfiguration.ephemeral
        cfg.timeoutIntervalForRequest = 10
        cfg.connectionProxyDictionary = [:]
        let s = URLSession(configuration: cfg, delegate: delegate, delegateQueue: nil)
        let t = s.webSocketTask(with: url)
        t.maximumMessageSize = Self.maxMessage
        session = s
        task = t
        went = .system
        t.resume()
        readSystem(t)
        // URLSession keeps what is sent before the handshake itself
        let out = outbox
        outbox = []
        out.forEach { write($0.0, $0.1) }
    }

    private func readSystem(_ t: URLSessionWebSocketTask) {
        t.receive { [weak self, weak t] result in
            guard let self, let t else { return }
            self.queue.async {
                guard self.task === t else { return }
                switch result {
                case .success(.string(let s)): self.deliver(s); self.readSystem(t)
                case .success(.data(let d)): self.deliver(String(decoding: d, as: UTF8.self)); self.readSystem(t)
                case .success: self.readSystem(t)
                case .failure: self.finish()
                }
            }
        }
    }

    // MARK: - both

    private func didOpen() {
        guard !ended, !opened else { return }
        if !pin.isEmpty, _seenPin != pin {                 // no certificate was shown at all
            _otherCertificate = true
            finish()
            return
        }
        opened = true
        let out = outbox
        outbox = []
        out.forEach { write($0.0, $0.1) }
        onOpen?()
        ping()
        beatLater()
    }

    private func beatLater() {
        queue.asyncAfter(deadline: .now() + beatEvery) { [weak self] in
            guard let self, !self.ended else { return }
            guard self.pulse.beat() else { self.finish(); return }
            self.ping()
            self.beatLater()
        }
    }

    private func pong() {
        pongs += 1
        pulse.answered()
    }

    private func ping(_ then: (@Sendable () -> Void)? = nil) {
        if let t = task {
            t.sendPing { [weak self] error in
                guard let self, error == nil else { return }
                self.queue.async { self.pong(); then?() }
            }
        } else if let c = bound {
            let meta = NWProtocolWebSocket.Metadata(opcode: .ping)
            meta.setPongHandler(queue) { [weak self] error in
                guard let self, error == nil else { return }
                self.pong()
                then?()
            }
            let context = NWConnection.ContentContext(identifier: "ping", metadata: [meta])
            c.send(content: Data("ping".utf8), contentContext: context, isComplete: true, completion: .idempotent)
        }
    }

    private func write(_ text: String, _ completion: @escaping @Sendable (Error?) -> Void) {
        if let t = task {
            t.send(.string(text), completionHandler: completion)
        } else if let c = bound {
            let meta = NWProtocolWebSocket.Metadata(opcode: .text)
            let context = NWConnection.ContentContext(identifier: "text", metadata: [meta])
            c.send(content: Data(text.utf8), contentContext: context, isComplete: true,
                   completion: .contentProcessed { completion($0) })
        } else {
            completion(Closed())
        }
    }

    private func deliver(_ text: String) {
        pulse.spoke()
        if let w = waiting { waiting = nil; w(.success(text)); return }
        // read slower than the TV talks: a real one never gets this far ahead
        guard inbox.count < Self.maxWaiting else { finish(); return }
        inbox.append(text)
    }

    private func finish() {
        guard !ended else { return }
        ended = true
        if let c = bound { bound = nil; c.stateUpdateHandler = nil; c.cancel() }
        if let t = task { task = nil; t.cancel(with: .normalClosure, reason: nil) }
        session?.invalidateAndCancel(); session = nil
        let out = outbox
        outbox = []
        out.forEach { $0.1(Closed()) }
        let open = asking
        asking = [:]
        open.values.forEach { $0(false) }
        if let w = waiting { waiting = nil; w(.failure(Closed())) }
    }

    /// Accepts the TV's self-signed certificate - for its own address only - and reports open / closed.
    private final class Delegate: NSObject, URLSessionWebSocketDelegate {
        enum Event { case opened, closed }
        let host: String
        let trusts: (SecTrust) -> Bool
        let report: (Event) -> Void
        init(host: String, trusts: @escaping (SecTrust) -> Bool, report: @escaping (Event) -> Void) {
            self.host = host; self.trusts = trusts; self.report = report
        }

        func urlSession(_ session: URLSession, didReceive challenge: URLAuthenticationChallenge,
                        completionHandler: @escaping (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
            if challenge.protectionSpace.authenticationMethod == NSURLAuthenticationMethodServerTrust,
               challenge.protectionSpace.host == host, let trust = challenge.protectionSpace.serverTrust {
                if trusts(trust) { completionHandler(.useCredential, URLCredential(trust: trust)) }
                else { completionHandler(.cancelAuthenticationChallenge, nil) }
            } else {
                completionHandler(.performDefaultHandling, nil)
            }
        }

        func urlSession(_ session: URLSession, webSocketTask: URLSessionWebSocketTask,
                        didOpenWithProtocol protocol: String?) { report(.opened) }

        func urlSession(_ session: URLSession, webSocketTask: URLSessionWebSocketTask,
                        didCloseWith closeCode: URLSessionWebSocketTask.CloseCode, reason: Data?) { report(.closed) }

        func urlSession(_ session: URLSession, task: URLSessionTask, didCompleteWithError error: Error?) {
            if error != nil { report(.closed) }
        }
    }
}
