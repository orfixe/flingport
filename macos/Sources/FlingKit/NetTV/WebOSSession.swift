// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: one SSAP session to an LG webOS TV (desktop fling_nettv.py `_webos`, android WebOs).
/// wss://TV:3001 with the TV's self-signed certificate (accepted for its own address only, as
/// the Samsung remote does), ws://TV:3000 for older sets. The first time the TV asks on its
/// screen and then hands out a key, kept per TV; with the key it doesn't ask again. Remote keys go
/// over a second socket the TV names (getPointerInputSocket).
@MainActor
final class WebOSSession {
    enum State: Equatable { case off, connecting, waiting, ready, denied, error }

    private(set) var state: State = .off { didSet { if state != oldValue { onState?(state) } } }
    private(set) var host: String?
    var onState: ((State) -> Void)?
    var onVolume: ((Int, Bool) -> Void)?
    var onApps: (([NetTVApp]) -> Void)?
    /// MACs and model the TV told about itself (for Wake-on-LAN later).
    var onInfo: (([String], String) -> Void)?

    private let keys: (String) -> String?
    private let saveKey: (String, String) -> Void
    private var session: URLSession?
    private var task: URLSessionWebSocketTask?
    private var pointer: URLSessionWebSocketTask?
    private var generation = 0
    private var triedPlain = false
    private var seq = 0
    private var pendingButton: (String, Date)?
    /// Requests made while the link is down, in order: they go once it is up, or are dropped with it.
    private struct Pending {
        let uri: String
        let payload: [String: Any]?
        let at: Date
        let sent: ((Bool) -> Void)?
    }
    private var pending: [Pending] = []
    static let callWait: TimeInterval = 8, maxPending = 20
    /// "Off" from before the link came up: the TV is asked first whether it still is on.
    private var askedOff: Pending?
    private var pointerAsked = Date.distantPast
    private var timer: Task<Void, Never>?
    var pauseNext = true
    private var keyID = ""
    private let tlsPort: Int
    private let plainPort: Int

    /// `keys(tvID)` / `saveKey(tvID, key)`: the client keys, kept by the hub.
    /// The ports are the tests' to change.
    init(tlsPort: Int = 3001, plainPort: Int = 3000,
         keys: @escaping (String) -> String?, saveKey: @escaping (String, String) -> Void) {
        self.tlsPort = tlsPort
        self.plainPort = plainPort
        self.keys = keys
        self.saveKey = saveKey
    }

    func connect(host: String, keyID: String, plain: Bool = false) {
        shut()
        if self.host != host { dropPending() }               // what waits is for the TV before
        self.host = host
        self.keyID = keyID
        triedPlain = plain
        generation += 1
        let gen = generation
        let url = URL(string: plain ? "ws://\(host):\(plainPort)/" : "wss://\(host):\(tlsPort)/")!
        let delegate = TrustTV(host: host)
        let cfg = URLSessionConfiguration.ephemeral
        cfg.timeoutIntervalForRequest = 10
        cfg.connectionProxyDictionary = [:]
        let s = URLSession(configuration: cfg, delegate: delegate, delegateQueue: nil)
        let t = s.webSocketTask(with: url)
        session = s
        task = t
        state = .connecting
        t.resume()
        receive(t, gen: gen)
        t.send(.string(NetTVProto.webosRegister(id: "reg", clientKey: keys(keyID)))) { _ in }
        timer = Task { [weak self] in
            try? await Task.sleep(for: .seconds(8))          // nothing at all: not waiting for a person
            guard !Task.isCancelled, let self, gen == self.generation, self.state == .connecting else { return }
            self.failed()
        }
    }

    /// The TV isn't wanted any more: what waits for the link goes nowhere.
    func close() {
        shut()
        dropPending()
    }

    private func dropPending() {
        let left = pending
        pending = []
        pendingButton = nil
        left.forEach { $0.sent?(false) }
    }

    private func shut() {
        generation += 1
        timer?.cancel(); timer = nil
        task?.cancel(with: .normalClosure, reason: nil); task = nil
        pointer?.cancel(with: .normalClosure, reason: nil); pointer = nil
        session?.invalidateAndCancel(); session = nil
        pointerAsked = .distantPast
        if let off = askedOff { askedOff = nil; off.sent?(false) }
        if state != .denied { state = .off }
    }

    private func failed() {
        if state == .connecting, !triedPlain, let host {
            connect(host: host, keyID: keyID, plain: true)    // a set without TLS
            return
        }
        let s: State = state == .denied ? .denied : .error
        close()                                              // (nothing waits for a TV that isn't there)
        state = s
    }

    private func receive(_ t: URLSessionWebSocketTask, gen: Int) {
        t.receive { [weak self] result in
            Task { @MainActor in
                guard let self, gen == self.generation else { return }
                switch result {
                case .success(.string(let s)): self.message(s); self.receive(t, gen: gen)
                case .success(.data(let d)): self.message(String(decoding: d, as: UTF8.self)); self.receive(t, gen: gen)
                case .success: self.receive(t, gen: gen)
                case .failure:
                    if self.state == .connecting { self.failed() } else { self.close(); self.state = .error }
                }
            }
        }
    }

    private func message(_ text: String) {
        guard let m = NetTVProto.webosParse(text) else { return }
        switch m.type {
        case "registered":
            let k = NetTVProto.webosClientKey(m)
            if !k.isEmpty { saveKey(keyID, k) }
            timer?.cancel(); timer = nil
            pauseNext = true
            state = .ready
            askPointer()
            send(NetTVProto.webosSubscribe(id: "vol", uri: NetTVProto.uriVolume))
            send(NetTVProto.webosRequest(id: "apps", uri: NetTVProto.uriApps))
            send(NetTVProto.webosRequest(id: "net", uri: NetTVProto.uriNet))
            send(NetTVProto.webosRequest(id: "sys", uri: NetTVProto.uriSystem))
            sendPending()
        case "error":
            if m.id == "pwr" { answeredPower(sleeps: false); return }     // an older set: it doesn't say
            guard m.id == "reg" else { return }            // a request this TV doesn't know
            let denied = NetTVProto.webosDenied(m)
            close()
            state = denied ? .denied : .error
        case "response":
            switch m.id {
            case "reg":
                if NetTVProto.webosPrompting(m), state == .connecting {
                    timer?.cancel(); timer = nil
                    let gen = generation
                    Task { [weak self] in                     // a TV that knows the key answers "registered" right after
                        try? await Task.sleep(for: .milliseconds(700))
                        guard let self, gen == self.generation, self.state == .connecting else { return }
                        self.state = .waiting
                    }
                }
            case "pwr": answeredPower(sleeps: NetTVProto.webosSleeps(m))
            case "ptr": openPointer(NetTVProto.str(m.payload, "socketPath"))
            case "vol": if let v = NetTVProto.webosVolume(m) { onVolume?(v.0, v.1) }
            case "apps":
                let list = NetTVProto.webosLaunchPoints(m)
                if !list.isEmpty { onApps?(list) }
            case "net", "sys":
                let macs = NetTVProto.webosMACs(m)
                let model = m.id == "sys" ? NetTVProto.str(m.payload, "modelName") : ""
                if !macs.isEmpty || !model.isEmpty { onInfo?(macs, model) }
            default: break
            }
        default: break
        }
    }

    @discardableResult private func send(_ text: String) -> Bool {
        guard let task else { return false }
        task.send(.string(text)) { _ in }
        return true
    }

    private func askPointer() {
        guard Date().timeIntervalSince(pointerAsked) > 2 else { return }
        pointerAsked = Date()
        send(NetTVProto.webosRequest(id: "ptr", uri: NetTVProto.uriPointer))
    }

    /// The socket for keys, always on the TV's own address whatever host the TV names.
    private func openPointer(_ path: String) {
        guard let u = NetTVProto.webosSocket(path), let host, let session else { return }
        guard let url = URL(string: "\(u.tls ? "wss" : "ws")://\(host):\(u.port)\(u.path)") else { return }
        pointer?.cancel(with: .normalClosure, reason: nil)
        let p = session.webSocketTask(with: url)
        pointer = p
        p.resume()
        drain(p)
        if let pb = pendingButton, Date().timeIntervalSince(pb.1) < 4 { p.send(.string(NetTVProto.webosButton(pb.0))) { _ in } }
        pendingButton = nil
    }

    private func drain(_ p: URLSessionWebSocketTask) {
        p.receive { [weak self] result in
            Task { @MainActor in
                guard let self, self.pointer === p else { return }
                if case .failure = result { self.pointer = nil } else { self.drain(p) }
            }
        }
    }

    // MARK: - commands

    /// A request; before the session is up it waits for it (8 s). It connects nothing itself:
    /// that is the hub's (`NetTVHub.linkWebOS`). `sent`: whether it went out, told once.
    func call(_ uri: String, _ payload: [String: Any]? = nil, sent: ((Bool) -> Void)? = nil) {
        if state == .ready, task != nil {
            request(uri, payload)
            sent?(true)
            return
        }
        if uri == NetTVProto.uriSetVolume { pending.removeAll { $0.uri == uri } }     // the newest level only
        if pending.count >= Self.maxPending { pending.removeFirst().sent?(false) }
        pending.append(Pending(uri: uri, payload: payload, at: Date(), sent: sent))
    }

    private func request(_ uri: String, _ payload: [String: Any]?) {
        seq += 1
        send(NetTVProto.webosRequest(id: "c\(seq)", uri: uri, payload: payload))
    }

    private func sendPending() {
        let due = pending
        pending = []
        for p in due {
            guard Date().timeIntervalSince(p.at) < Self.callWait else { p.sent?(false); continue }
            if p.uri == NetTVProto.uriOff {
                // The TV may have gone to sleep while the link was down, and "off" can wake a
                // sleeping one: it says first whether it is on.
                askedOff?.sent?(false)
                askedOff = p
                send(NetTVProto.webosRequest(id: "pwr", uri: NetTVProto.uriPowerState))
            } else {
                request(p.uri, p.payload)
                p.sent?(true)
            }
        }
    }

    private func answeredPower(sleeps: Bool) {
        guard let off = askedOff else { return }
        askedOff = nil
        if !sleeps { request(off.uri, off.payload) }
        off.sent?(true)                                      // off either way
    }

    func button(_ name: String) {
        guard state == .ready else { pendingButton = (name, Date()); return }
        guard let p = pointer else { pendingButton = (name, Date()); askPointer(); return }
        p.send(.string(NetTVProto.webosButton(name))) { [weak self] err in
            guard err != nil else { return }
            Task { @MainActor in
                guard let self else { return }
                if self.pointer === p { self.pointer = nil }
                self.pendingButton = (name, Date())
                self.askPointer()
            }
        }
    }

    /// Accepts the TV's self-signed certificate for its own address only.
    private final class TrustTV: NSObject, URLSessionWebSocketDelegate {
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
}
