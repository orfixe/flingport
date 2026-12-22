// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Where the remote's tokens live: in the app the key vault (Keys/KeyVault.swift), elsewhere
/// UserDefaults. Not the keychain (like the rest of the port: no keychain prompt per build).
public protocol SamsungTokenStore: AnyObject {
    func token(for key: String) -> String?
    func setToken(_ token: String, for key: String)
    /// Port: with everything known about the TV (the key vault finds it by MAC or address).
    func token(for tv: SamsungTV) -> String?
    /// Port: the TV let this Mac in; `token` when it handed one out.
    func accepted(_ tv: SamsungTV, token: String?)
}

public extension SamsungTokenStore {
    func token(for tv: SamsungTV) -> String? { token(for: tv.tokenKey) }
    func accepted(_ tv: SamsungTV, token: String?) { if let token { setToken(token, for: tv.tokenKey) } }
}

public final class DefaultsSamsungTokens: SamsungTokenStore {
    private let defaults: UserDefaults
    private let key = "samsungTokens"
    public init(defaults: UserDefaults = .standard) { self.defaults = defaults }
    public func token(for k: String) -> String? { (defaults.dictionary(forKey: key) as? [String: String])?[k] }
    public func setToken(_ token: String, for k: String) {
        var all = (defaults.dictionary(forKey: key) as? [String: String]) ?? [:]
        all[k] = token
        defaults.set(all, forKey: key)
    }
}

public final class MemorySamsungTokens: SamsungTokenStore {
    public var tokens: [String: String] = [:]
    public init() {}
    public func token(for key: String) -> String? { tokens[key] }
    public func setToken(_ token: String, for key: String) { tokens[key] = token }
}

/// Port: one WebSocket to a Samsung TV's remote-control channel (TVSocket).
/// The TV speaks first: `ms.channel.connect` (in, with a token the first time)
/// or `ms.channel.unauthorized` (Deny). While it shows "Allow?" the socket is
/// open but silent — that's `.waiting`. wss://TV:8002 first; a 2016 set without
/// TLS gets ws://TV:8001.
@MainActor
public final class SamsungRemote {
    public enum State: Equatable, Sendable { case off, connecting, waiting, ready, denied, error }

    public private(set) var state: State = .off { didSet { if state != oldValue { onState?(state) } } }
    public private(set) var tv: SamsungTV?
    public private(set) var apps: [SamsungApp] = []
    public var onState: ((State) -> Void)?

    /// The current TV already let FlingPort in: connecting asks nothing on its screen.
    public var hasToken: Bool { tv.flatMap { tokens.token(for: $0) }.map { !$0.isEmpty } ?? false }
    public var onApps: (() -> Void)?

    private let tokens: SamsungTokenStore
    private let tlsPort: Int
    private let plainPort: Int
    private let waitAfterOpen: Duration
    private let waitForAllow: Duration
    private var task: TVSocket?
    private var generation = 0
    private var opened = false
    private var triedPlain = false
    private var timer: Task<Void, Never>?
    private var textOpen = false

    public init(tokens: SamsungTokenStore = SamsungTokens.standard,
                tlsPort: Int = SamsungProtocol.tlsPort, plainPort: Int = SamsungProtocol.plainPort,
                waitAfterOpen: Duration = .seconds(4), waitForAllow: Duration = .seconds(30)) {
        self.tokens = tokens
        self.tlsPort = tlsPort
        self.plainPort = plainPort
        self.waitAfterOpen = waitAfterOpen
        self.waitForAllow = waitForAllow
    }

    public func connect(_ tv: SamsungTV, plain: Bool = false) {
        teardown()
        if self.tv?.tokenKey != tv.tokenKey { apps = [] }
        self.tv = tv
        triedPlain = plain
        generation += 1
        let gen = generation
        guard let url = SamsungProtocol.remoteURL(host: tv.ip, token: tokens.token(for: tv),
                                                  plain: plain, tlsPort: tlsPort, plainPort: plainPort)
        else { state = .error; return }
        // port: through the Mac's own card when a VPN is up, else as before (TVSocket.swift)
        let task = TVSocket(url: url, host: tv.ip, onOpen: { [weak self] in
            Task { @MainActor in self?.handle(.opened, gen: gen) }
        })
        self.task = task
        opened = false
        state = .connecting
        task.resume()
        receive(task, gen: gen)
        let wait = waitAfterOpen
        timer = Task { [weak self] in
            try? await Task.sleep(for: wait)
            guard !Task.isCancelled else { return }
            self?.waited(gen: gen)
        }
    }

    /// The TV chosen before the last quit: connected when it let this Mac in, else only kept in mind (no
    /// "Allow?" on its screen by itself), so that "Pair" has somebody to ask.
    func resume(_ tv: SamsungTV) {
        guard self.tv == nil else { return }
        self.tv = tv
        if hasToken { connect(tv) }
    }

    public func close() {
        teardown()
        state = .off
    }

    private func teardown() {
        generation += 1
        timer?.cancel(); timer = nil
        task?.cancel(); task = nil
        opened = false
        textOpen = false
    }

    // MARK: - commands (false when the remote isn't ready)

    @discardableResult public func key(_ code: String, cmd: String = "Click") -> Bool {
        if code == "KEY_ENTER", textOpen {      // typed text first lands, then Enter runs it
            textOpen = false
            send(SamsungProtocol.inputEndMessage)
        }
        return send(SamsungProtocol.keyMessage(code, cmd: cmd))
    }

    @discardableResult public func text(_ s: String) -> Bool {
        guard send(SamsungProtocol.textMessage(s)) else { return false }
        textOpen = true
        return true
    }

    @discardableResult public func launch(appId: String, type: Int = 2, meta: String = "") -> Bool {
        send(SamsungProtocol.launchMessage(appId: appId, appType: type, meta: meta))
    }

    @discardableResult public func requestApps() -> Bool {
        send(SamsungProtocol.installedAppsMessage)
    }

    @discardableResult private func send(_ text: String) -> Bool {
        guard state == .ready, let task else { return false }
        task.send(text)
        return true
    }

    // MARK: - plumbing

    private func receive(_ task: TVSocket, gen: Int) {
        task.receive { [weak self] result in
            Task { @MainActor in
                guard let self, gen == self.generation else { return }
                switch result {
                case .success(let s):
                    self.message(s)
                    self.receive(task, gen: gen)
                case .failure:
                    self.dropped()
                }
            }
        }
    }

    private enum SocketEvent { case opened, closed }

    private func handle(_ event: SocketEvent, gen: Int) {
        guard gen == generation else { return }
        switch event {
        case .opened: opened = true
        case .closed: dropped()
        }
    }

    private func message(_ text: String) {
        switch SamsungProtocol.parse(text) {
        case .connected(let token):
            timer?.cancel(); timer = nil
            if let tv { tokens.accepted(tv, token: token) }      // port: key vault
            state = .ready
            send(SamsungProtocol.installedAppsMessage)
        case .unauthorized:
            timer?.cancel(); timer = nil
            state = .denied
            teardownKeepingState()
        case .timeOut:
            state = .error
            teardownKeepingState()
        case .installedApps(let list):
            if !list.isEmpty { apps = list; onApps?() }
        case .other:
            break
        }
    }

    private func teardownKeepingState() {
        let s = state
        teardown()
        state = s
    }

    /// The socket failed or closed: before the TV let us in, try ws://8001 once.
    private func dropped() {
        switch state {
        case .connecting:
            fallbackOrError()
        case .waiting:
            teardownKeepingState(); state = .error
        case .ready:
            teardown(); state = .off
        default:
            break
        }
    }

    private func fallbackOrError() {
        if !triedPlain, let tv {
            connect(tv, plain: true)
        } else {
            teardown(); state = .error
        }
    }

    private func waited(gen: Int) {
        guard gen == generation else { return }
        switch state {
        case .connecting:
            if opened {
                state = .waiting                    // the TV is showing "Allow?"
                let wait = waitForAllow
                timer = Task { [weak self] in
                    try? await Task.sleep(for: wait)
                    guard !Task.isCancelled, let self, gen == self.generation, self.state == .waiting else { return }
                    self.teardown(); self.state = .error
                }
            } else {
                fallbackOrError()
            }
        default:
            break
        }
    }
}
