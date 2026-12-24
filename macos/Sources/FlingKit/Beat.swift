// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: the app's one clock for what it asks again and again (the TV, what plays, ADB, the gateway), instead of a
/// timer for each. A job says how often it is wanted now, nil: not at all; with no job wanted there is no timer.
/// Jobs due about the same time run at one waking. What changed a job's pace calls `look()`.
@MainActor
public final class Beat {
    public static let shared = Beat()

    /// A job may run this part of its pace early or late.
    public static let slack = 0.1

    private struct Job {
        let every: @MainActor () -> TimeInterval?
        let run: @MainActor () -> Void
        /// When it last ran, or was wanted again.
        var since: TimeInterval
        var wanted = false
    }
    private var jobs: [String: Job] = [:]
    private var timer: Timer?
    private var looking = false
    private let now: @MainActor () -> TimeInterval
    /// Uptime of the next waking, nil: none.
    public private(set) var next: TimeInterval?

    /// `now`: uptime, which stands while the Mac sleeps, as timers do, and is never set back.
    public init(now: @escaping @MainActor () -> TimeInterval = { ProcessInfo.processInfo.systemUptime }) { self.now = now }

    /// The first run comes one pace from now.
    public func add(_ name: String, every: @escaping @MainActor () -> TimeInterval?, run: @escaping @MainActor () -> Void) {
        jobs[name] = Job(every: every, run: run, since: now())
        look()
    }

    public func remove(_ name: String) {
        jobs[name] = nil
        look()
    }

    /// Something changed: the paces are asked again. Cheap, for a call on every change of the app's state.
    public func look() {
        guard !looking else { return }
        var soonest: (at: TimeInterval, slack: TimeInterval)?
        for (name, job) in jobs {
            guard let every = job.every() else { jobs[name]?.wanted = false; continue }
            if !job.wanted { jobs[name]?.wanted = true; jobs[name]?.since = now() }
            let at = (jobs[name]?.since ?? now()) + every
            if soonest.map({ at < $0.at }) ?? true { soonest = (at, every * Self.slack) }
        }
        guard soonest?.at != next || (next == nil) != (timer == nil) else { return }
        timer?.invalidate()
        timer = nil
        next = soonest?.at
        guard let soonest else { return }
        let t = Timer(timeInterval: max(soonest.at - now(), 0.01), repeats: false) { [weak self] _ in
            MainActor.assumeIsolated { self?.fire() }
        }
        t.tolerance = soonest.slack
        RunLoop.main.add(t, forMode: .default)
        timer = t
    }

    /// Runs what is due, and what would be due a moment later.
    func fire() {
        timer?.invalidate()
        timer = nil
        next = nil
        looking = true
        let t = now()
        for (name, job) in jobs {
            guard job.wanted, let every = job.every(), job.since + every * (1 - Self.slack) <= t else { continue }
            jobs[name]?.since = t
            job.run()
        }
        looking = false
        look()
    }
}

/// How often the TV is asked, by what is on (StatusItemController, PortServices).
public enum Pace {
    /// The chosen TV with the panel closed, for the icon and the notifications (as on the PC). Open, `refresh` asks it.
    public static func online(panelOpen: Bool) -> TimeInterval? { panelOpen ? nil : 26 }

    /// What plays. Closed and nothing cast: not at all; a queue needs the end of its video at once.
    public static func status(panelOpen: Bool, casting: Bool, queue: Bool) -> TimeInterval? {
        if panelOpen { return 2 }
        guard casting else { return nil }
        return queue ? 2 : 10
    }

    /// What plays, with the panel open: `catt status` is a program of its own, 0.14 s of processor each time. What is
    /// done here is asked about at once; this is for what others do on the TV.
    public static func cast(playing: Bool) -> TimeInterval { playing ? 4 : 8 }
    /// So long after a command to the TV every poll asks.
    public static let afterCommand: TimeInterval = 20

    /// A cast begun outside the panel, until it is seen.
    public static func outside(panelOpen: Bool, casting: Bool, awaited: Bool) -> TimeInterval? {
        awaited && !panelOpen && !casting ? 3 : nil
    }

    /// ADB; `works`: it did for this TV (one that never allowed this Mac isn't asked).
    public static func adb(works: Bool, panelOpen: Bool, live: Bool) -> TimeInterval? {
        guard works else { return nil }
        return panelOpen ? 3 : live ? 10 : 60
    }
}
