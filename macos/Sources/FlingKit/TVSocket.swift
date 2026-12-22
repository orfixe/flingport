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
/// Used like URLSessionWebSocketTask: `resume`, `send`, one `receive` per message, `cancel`.
/// What is sent before the socket opens goes out once it is open.
final class TVSocket: @unchecked Sendable {
    enum Route: Equatable, Sendable { case card(String), system }
    struct Closed: Error {}

    private let url: URL
    private let host: String
    private let card: NWInterface?
    private let cardWait: TimeInterval
    private let onOpen: (@Sendable () -> Void)?
    private let queue = DispatchQueue(label: "flingport.tvsocket")

    // on `queue`
    private var bound: NWConnection?
    private var session: URLSession?
    private var task: URLSessionWebSocketTask?
    private var opened = false
    private var ended = false
    private var outbox: [(String, @Sendable (Error?) -> Void)] = []
    private var inbox: [String] = []
    private var waiting: (@Sendable (Result<String, Error>) -> Void)?
    private var went: Route?

    /// The way the socket opened by (nil until it has).
    var route: Route? { queue.sync { opened ? went : nil } }

    /// `card`: the interface to try first; by default the Mac's own card for `host`, when a VPN is up.
    /// `cardWait`: how long the card has to connect before the usual way takes over.
    init(url: URL, host: String, card: NWInterface? = nil, automatic: Bool = true,
         cardWait: TimeInterval = 2.5, onOpen: (@Sendable () -> Void)? = nil) {
        self.url = url
        self.host = host
        self.card = card ?? (automatic ? LocalNet.bindingInterface(for: host) : nil)
        self.cardWait = cardWait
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

    // MARK: - through the Mac's own card (Network.framework)

    private func startBound(_ card: NWInterface) {
        let tcp = NWProtocolTCP.Options()
        tcp.connectionTimeout = max(1, Int(cardWait.rounded(.up)))
        var tls: NWProtocolTLS.Options?
        if url.scheme == "wss" {
            let o = NWProtocolTLS.Options()
            // the TV's self-signed certificate, at its own address (the connection is to nothing else)
            sec_protocol_options_set_verify_block(o.securityProtocolOptions, { _, _, done in done(true) }, queue)
            tls = o
        }
        let params = NWParameters(tls: tls, tcp: tcp)
        let ws = NWProtocolWebSocket.Options()
        ws.autoReplyPing = true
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
        let delegate = Delegate(host: host) { [weak self] event in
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
        opened = true
        let out = outbox
        outbox = []
        out.forEach { write($0.0, $0.1) }
        onOpen?()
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
        if let w = waiting { waiting = nil; w(.success(text)) } else { inbox.append(text) }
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
        if let w = waiting { waiting = nil; w(.failure(Closed())) }
    }

    /// Accepts the TV's self-signed certificate - for its own address only - and reports open / closed.
    private final class Delegate: NSObject, URLSessionWebSocketDelegate {
        enum Event { case opened, closed }
        let host: String
        let report: (Event) -> Void
        init(host: String, report: @escaping (Event) -> Void) { self.host = host; self.report = report }

        func urlSession(_ session: URLSession, didReceive challenge: URLAuthenticationChallenge,
                        completionHandler: @escaping (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
            if challenge.protectionSpace.authenticationMethod == NSURLAuthenticationMethodServerTrust,
               challenge.protectionSpace.host == host, let trust = challenge.protectionSpace.serverTrust {
                completionHandler(.useCredential, URLCredential(trust: trust))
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
