// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation

/// The break of the card "Sleep and screen": the rules of the mini app Break (desktop/mm/modules/MMM-FlingPortBreak/break-model.js).
/// Only a clock on this Mac; nothing goes to the TV. It goes by the time of day, so a closed window or a sleeping Mac doesn't stop it.
public struct BreakTimer: Codable, Equatable, Sendable {
    public enum Phase: String, Codable, Sendable { case idle, running, paused, done }
    public static let choices = [5, 10, 15]
    public static let minutes = 1...180

    public private(set) var phase = Phase.idle
    public private(set) var endsAt: Date?
    private var remaining: TimeInterval = 0

    public init() {}

    public static func clamp(_ m: Int) -> Int { min(minutes.upperBound, max(minutes.lowerBound, m)) }

    public mutating func start(minutes m: Int, now: Date = Date()) {
        (phase, endsAt, remaining) = (.running, now.addingTimeInterval(Double(Self.clamp(m)) * 60), 0)
    }

    public mutating func pause(now: Date = Date()) {
        tick(now: now)
        guard phase == .running else { return }
        (phase, endsAt, remaining) = (.paused, nil, left(now: now))
    }

    public mutating func resume(now: Date = Date()) {
        guard phase == .paused else { return }
        (phase, endsAt, remaining) = (.running, now.addingTimeInterval(remaining), 0)
    }

    public mutating func stop() { self = BreakTimer() }

    /// Running → done when the time is up.
    public mutating func tick(now: Date = Date()) {
        if phase == .running, left(now: now) <= 0 { (phase, endsAt, remaining) = (.done, nil, 0) }
    }

    public func left(now: Date = Date()) -> TimeInterval {
        switch phase {
        case .running: return max(0, endsAt?.timeIntervalSince(now) ?? 0)
        case .paused: return max(0, remaining)
        case .idle, .done: return 0
        }
    }

    /// "9:59"; a started second counts whole.
    public static func face(_ t: TimeInterval) -> String {
        let s = max(0, Int(t.rounded(.up)))
        return "\(s / 60):" + String(format: "%02d", s % 60)
    }
}
