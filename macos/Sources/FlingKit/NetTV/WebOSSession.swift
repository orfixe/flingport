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

    private let keys: (String) -> KeptTVKey
    private let accepted: (_ id: String, _ key: String, _ pin: String, _ sent: Bool) -> Void
    private let mayAsk: Bool
    /// A key is kept for this TV, but not sent to where it is now: why it asks again (`TVKeyText.again`).
    private(set) var heldBack = false
    private var sentKey = false
    private var quiet = false
    private var asked: Set<String> = []
    private var task: TVSocket?
    private var pointer: TVSocket?
    private var generation = 0
    private var triedPlain = false
    private var seq = 0
    /// One button given: `on` is the socket it went to (nil while it waits for one); `over`: it goes nowhere any more.
    @MainActor final class Press {
        let name: String
        let at = Date()
        fileprivate(set) var on: TVSocket?
        fileprivate(set) var over = false
        init(_ name: String) { self.name = name }
    }
    private var pendingButton: Press?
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

    /// `keys(tvID)`: the client key as it may be sent to the TV, kept by the hub. `accepted`: the TV let this Mac in
    /// and gave `key` ("": none), showed the certificate `pin`; `sent`: it was sent the key kept for it.
    /// `mayAsk` false: a TV that would ask "Allow?" isn't spoken to.
    /// The ports are the tests' to change.
    init(tlsPort: Int = 3001, plainPort: Int = 3000,
         mayAsk: Bool = true, keys: @escaping (String) -> KeptTVKey,
         accepted: @escaping (_ id: String, _ key: String, _ pin: String, _ sent: Bool) -> Void) {
        self.mayAsk = mayAsk
        self.tlsPort = tlsPort
        self.plainPort = plainPort
        self.keys = keys
        self.accepted = accepted
    }

    /// `quiet`: the app connects by itself; a TV with another certificate than before is made to ask once only.
    /// `ask`: without the key kept for this TV, so that the TV itself asks.
    func connect(host: String, keyID: String, plain: Bool = false, quiet: Bool = false, ask: Bool = false) {
        shut()
        let kept = keys(keyID)
        let key = ask ? nil : kept.key.flatMap { $0.isEmpty ? nil : $0 }
        self.quiet = quiet
        heldBack = ask || kept.heldBack
        sentKey = key != nil
        if self.host != host { dropPending() }               // what waits is for the TV before
        self.host = host
        self.keyID = keyID
        triedPlain = plain
        generation += 1
        let gen = generation
        let url = URL(string: plain ? "ws://\(host):\(plainPort)/" : "wss://\(host):\(tlsPort)/")!
        // port: through the Mac's own card when a VPN is up, else as before (TVSocket.swift)
        guard key != nil || mayAsk else { state = .error; return }
        let t = TVSocket(url: url, host: host, pin: key == nil ? "" : kept.pin)
        task = t
        state = .connecting
        t.resume()
        receive(t, gen: gen)
        t.send(NetTVProto.webosRegister(id: "reg", clientKey: key))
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
        pendingButton?.over = true
        pendingButton = nil
        left.forEach { $0.sent?(false) }
    }

    private func shut() {
        generation += 1
        timer?.cancel(); timer = nil
        task?.cancel(); task = nil
        pointer?.cancel(); pointer = nil
        pointerAsked = .distantPast
        if let off = askedOff { askedOff = nil; off.sent?(false) }
        if state != .denied { state = .off }
    }

    private func failed() {
        if state == .connecting, let host, let task, task.otherCertificate {
            // a new certificate, or somebody else at the TV's address: the key stays here
            ATVLog.shared.log("webos", "\(host) shows another certificate: the key wasn't sent")
            if mayAsk, !quiet || !asked.contains(host) {
                asked.insert(host)
                connect(host: host, keyID: keyID, quiet: quiet, ask: true)
                return
            }
        } else if state == .connecting, !triedPlain, let host, !keys(keyID).pinned {
            connect(host: host, keyID: keyID, plain: true, quiet: quiet)    // a set without TLS
            return
        }
        let s: State = state == .denied ? .denied : .error
        close()                                              // (nothing waits for a TV that isn't there)
        state = s
    }

    private func receive(_ t: TVSocket, gen: Int) {
        t.receive { [weak self] result in
            Task { @MainActor in
                guard let self, gen == self.generation else { return }
                switch result {
                case .success(let s): self.message(s); self.receive(t, gen: gen)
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
            if let host { asked.remove(host) }
            accepted(keyID, k, task?.seenPin ?? "", sentKey)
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
        task.send(text)
        return true
    }

    private func askPointer() {
        guard Date().timeIntervalSince(pointerAsked) > 2 else { return }
        pointerAsked = Date()
        send(NetTVProto.webosRequest(id: "ptr", uri: NetTVProto.uriPointer))
    }

    /// The socket for keys, always on the TV's own address whatever host the TV names.
    private func openPointer(_ path: String) {
        guard let u = NetTVProto.webosSocket(path), let host, task != nil else { return }
        guard let url = URL(string: "\(u.tls ? "wss" : "ws")://\(host):\(u.port)\(u.path)") else { return }
        guard pointer == nil else { return }                 // asked twice: the first one may be carrying a button
        let p = TVSocket(url: url, host: host)
        pointer = p
        p.resume()
        drain(p)
        if let press = pendingButton {
            pendingButton = nil
            if Date().timeIntervalSince(press.at) < 4 { put(press, on: p) } else { press.over = true }
        }
    }

    private func drain(_ p: TVSocket) {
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

    @discardableResult func button(_ name: String) -> Press {
        let press = Press(name)
        if state == .ready, let p = pointer { put(press, on: p) } else {
            hold(press)
            if state == .ready { askPointer() }
        }
        return press
    }

    /// Only the newest button waits for the link.
    private func hold(_ press: Press) {
        pendingButton?.over = true
        press.on = nil
        pendingButton = press
    }

    private func put(_ press: Press, on p: TVSocket) {
        press.on = p
        p.send(NetTVProto.webosButton(press.name)) { [weak self] err in
            guard err != nil else { return }
            Task { @MainActor in
                guard let self else { return }
                if self.pointer === p { self.pointer = nil }
                guard !press.over, press.on === p else { return }
                self.hold(press)                             // as old as it was: it still goes within its 4 s only
                self.askPointer()
            }
        }
    }

    /// Has the TV read this button? Waits until `end` for the link and for the TV's answer; one that
    /// hasn't gone by then is dropped: it must not come after "not sent".
    func arrived(_ press: Press, until end: ContinuousClock.Instant) async -> Bool {
        let asked = host
        defer {
            press.over = true
            if pendingButton === press { pendingButton = nil }
        }
        while host == asked, !press.over, [.connecting, .waiting, .ready].contains(state) {
            let went = press.on
            if let s = went, s.route != nil, await s.arrived(within: KeyWent.seconds(to: end)) ?? true { return true }
            if state == .ready, pendingButton === press, pointer == nil { askPointer() }
            guard ContinuousClock.now < end, !Task.isCancelled else { return false }
            let answered = went?.route != nil
            try? await Task.sleep(for: .milliseconds(30))
            // it went out and the socket closed on it: it may have arrived, so it isn't sent twice
            if answered, press.on === went { return false }
        }
        return false
    }

    /// The same for the request `uri` given at `since`.
    func arrived(uri: String, since: Date, until end: ContinuousClock.Instant) async -> Bool {
        let asked = host
        while true {
            if state == .ready, let s = task, s.route != nil {
                if await s.arrived(within: KeyWent.seconds(to: end)) ?? true { return true }
                break
            }
            guard host == asked, [.connecting, .waiting, .ready].contains(state), ContinuousClock.now < end, !Task.isCancelled else { break }
            try? await Task.sleep(for: .milliseconds(30))
        }
        // its own one only: the same key may have been pressed in the panel since
        if let i = pending.firstIndex(where: { $0.uri == uri && $0.at >= since }) { pending.remove(at: i).sent?(false) }
        return false
    }
}
