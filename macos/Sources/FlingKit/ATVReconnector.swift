// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: where the Android TV remote session stands, for the panel.
public enum TVLinkPhase: Equatable, Sendable {
    /// No session wanted (no paired Android TV chosen) or none tried yet.
    case idle
    /// The session dropped and FlingPort is connecting again since this moment.
    case connecting(since: Date)
    /// So for `ATVReconnector.stallsAfter`: still trying, but the panel no longer says "Connecting…".
    case stalled
    case up
}

/// Port (as on Android `Atv.again`): the waits between attempts after the TV dropped the
/// remote session: 1, 2, 4 … 30 s, and 30 s from then on; back to 1 s once it is up again.
public struct ReconnectBackoff: Equatable, Sendable {
    public static let first: TimeInterval = 1
    public static let cap: TimeInterval = 30
    public private(set) var next: TimeInterval = ReconnectBackoff.first

    public init() {}

    /// The wait before the next attempt; the one after it doubles.
    public mutating func take() -> TimeInterval {
        let wait = next
        next = min(Self.cap, next * 2)
        return wait
    }

    public mutating func reset() { next = Self.first }
}

/// Port: connects the Android TV remote again by itself after the TV dropped the session
/// (it slept, its remote service restarted), with `ReconnectBackoff` between attempts.
/// Stops for good when the TV no longer accepts this Mac (pairing is the fix then) or
/// when another TV is chosen.
@MainActor
public final class ATVReconnector {
    public private(set) var phase: TVLinkPhase = .idle {
        didSet {
            guard phase != oldValue else { return }
            watchStall()
            onPhase?(phase)
        }
    }
    /// "Connecting…" at most this long.
    public static let stallsAfter: TimeInterval = 30
    private var stall: Task<Void, Never>?
    private let limit: @Sendable () async throws -> Void
    /// Told every change of `phase` (AppState publishes it).
    public var onPhase: ((TVLinkPhase) -> Void)?
    public private(set) var host: String?
    private var backoff = ReconnectBackoff()
    /// Sessions in a row that ended soon after they came up: each makes the first wait longer.
    private var brief = 0
    private var upAt: Date?
    private var task: Task<Void, Never>?
    private var run = 0
    private let sleep: @Sendable (TimeInterval) async throws -> Void
    private let now: () -> Date

    public typealias Connect = @MainActor () async throws -> Void

    public init(sleep: @escaping @Sendable (TimeInterval) async throws -> Void = { try await Task.sleep(nanoseconds: UInt64($0 * 1_000_000_000)) },
                limit: @escaping @Sendable () async throws -> Void = { try await Task.sleep(for: .seconds(ATVReconnector.stallsAfter)) },
                now: @escaping () -> Date = Date.init) {
        self.sleep = sleep
        self.limit = limit
        self.now = now
    }

    /// True while attempts are scheduled.
    public var isRunning: Bool { task != nil }

    /// The session to `host` is up (any connect, not only this one's).
    public func connected(host: String) {
        endRun()
        self.host = host
        backoff.reset()
        if phase != .up { upAt = now() }
        phase = .up
    }

    /// The TV dropped the session, or a command found it down: try again after the next wait.
    /// A second call while attempts are scheduled changes nothing.
    public func dropped(host: String, connect: @escaping Connect) {
        if self.host != host { endRun(); backoff.reset(); brief = 0; upAt = nil }
        if phase == .up, let at = upAt {
            brief = abs(now().timeIntervalSince(at)) < ReconnectBackoff.cap ? brief + 1 : 0
            for _ in 1..<max(brief, 1) { _ = backoff.take() }
        }
        self.host = host
        switch phase {
        case .connecting, .stalled: break
        case .idle, .up: phase = .connecting(since: now())
        }
        guard task == nil else { return }
        start(host: host, immediately: false, connect: connect)
    }

    /// "Reconnect": an attempt now, the waits from 1 s again.
    public func reconnectNow(host: String, connect: @escaping Connect) {
        endRun()
        brief = 0
        self.host = host
        backoff.reset()
        phase = .connecting(since: now())
        start(host: host, immediately: true, connect: connect)
    }

    /// Another TV chosen, pairing started, the app closing: no more attempts.
    public func stop() {
        endRun()
        host = nil
        backoff.reset()
        phase = .idle
    }

    /// Errors after which trying again cannot help: the TV no longer accepts this Mac
    /// (the panel offers "Pair with TV"), or the attempt was stopped on purpose.
    nonisolated public static func givesUp(after error: Error) -> Bool {
        switch error {
        case ATVError.notPaired, ATVError.tlsHandshakeFailed, ATVError.certificateFailure,
             ATVError.noHostConfigured, ATVError.superseded, is CancellationError:
            return true
        default:
            return false
        }
    }

    private func watchStall() {
        stall?.cancel()
        stall = nil
        guard case .connecting = phase else { return }
        let limit = self.limit
        stall = Task { [weak self] in
            do { try await limit() } catch { return }
            guard !Task.isCancelled, let self, case .connecting = self.phase else { return }
            self.phase = .stalled
        }
    }

    private func endRun() {
        task?.cancel()
        task = nil
        run += 1
    }

    private func start(host: String, immediately: Bool, connect: @escaping Connect) {
        run += 1
        let id = run
        let sleep = self.sleep
        // `self` is held only during an attempt, not across a wait: a dropped AppState
        // (tests, the app closing) ends the attempts.
        task = Task { [weak self] in
            var first = immediately
            while true {
                if !first {
                    guard let wait = self?.nextWait(run: id) else { return }
                    ATVLog.shared.log("remote", "\(host) dropped; connecting again in \(wait) s")
                    do { try await sleep(wait) } catch { return }
                }
                first = false
                guard let me = self, me.run == id, !Task.isCancelled else { return }
                do {
                    try await connect()
                    guard me.run == id else { return }
                    me.connected(host: host)
                    return
                } catch {
                    guard me.run == id, !Task.isCancelled else { return }
                    if Self.givesUp(after: error) {
                        ATVLog.shared.log("remote", "\(host): no more attempts (\(error))")
                        me.stop()
                        return
                    }
                }
            }
        }
    }

    private func nextWait(run id: Int) -> TimeInterval? {
        guard run == id else { return nil }
        return backoff.take()
    }
}
