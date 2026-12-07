// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// The provider behind flingport.climate, with the rules of the PC and Android builds: a reading
/// when the panel opens and every 60 s while it is open, at most one change a second, and no more
/// requests after a refused token until reload(). `changed` is called after every new reading, on
/// no particular thread; ask snapshot() for the data.
public actor ClimateHub {
    public struct Times: Sendable {
        public var refresh = 60.0        // s between readings while the panel is open
        public var retry = 5.0           // s before a failed reading may be tried again
        public var gap = 1.0             // s between two changes
        public var expect = 20.0         // s a new target is shown while the thermostat reports the old one
        public init() {}
    }

    private let load: @Sendable () throws -> ClimateProvider?
    private let changed: @Sendable () -> Void
    private let times: Times

    private var generation = 0                       // settings version
    private var writes = 0                           // changes sent: a reading that began before one is old
    private var loaded = false
    private var provider: ClimateProvider?
    private var broken: ClimateError.Code?           // why there is no provider although it is set up
    private var sources: [ClimateSource] = []
    private var tried: TimeInterval?                 // when the last reading ended
    private var failed = false
    private var halted = false
    private var expected: [String: (until: TimeInterval, change: ClimateChange)] = [:]
    private var sending = false
    private var nextSend: TimeInterval = 0
    private var turns: [String: Int] = [:]
    private var reading: Task<Void, Never>?
    private var polling: Task<Void, Never>?

    public init(times: Times = Times(), changed: @escaping @Sendable () -> Void = {},
                load: @escaping @Sendable () throws -> ClimateProvider?) {
        self.times = times
        self.changed = changed
        self.load = load
    }

    private var clock: TimeInterval { ProcessInfo.processInfo.systemUptime }

    private static func pause(_ seconds: TimeInterval) async throws {
        try await Task.sleep(nanoseconds: UInt64(max(0, seconds) * 1_000_000_000))
    }

    // MARK: the panel

    /// The panel is on the screen: read now and every minute until closed().
    public func opened() {
        guard polling == nil else { return }
        let every = times.refresh
        polling = Task { [weak self] in
            while !Task.isCancelled {
                await self?.poll()
                do { try await Self.pause(every) } catch { return }
            }
        }
    }

    private func poll() async { await refresh(olderThan: times.retry) }

    public func closed() {
        polling?.cancel()
        polling = nil
    }

    /// The settings have changed: forget the readings and, with the panel open, read again.
    public func reload() {
        generation += 1
        loaded = false
        failed = false
        halted = false
        provider = nil
        broken = nil
        tried = nil
        sources = []
        expected = [:]
        if polling != nil {
            Task { await self.refresh(olderThan: 0) }
        } else {
            changed()
        }
    }

    // MARK: the widget API

    /// flingport.climate.get(). Reads only when the panel is open and the last reading is old.
    /// `allowSet`: the widget has the climate.set permission (otherwise canSet is false).
    public func get(allowSet: Bool = false) async -> ClimateSnapshot {
        if polling != nil { await refresh(olderThan: failed ? times.retry : times.refresh) }
        return snapshot(allowSet: allowSet)
    }

    /// The same without touching the network.
    public func snapshot(allowSet: Bool = false) -> ClimateSnapshot {
        loadOnce()
        let all = sources.map { shown($0, allowSet) }
        return ClimateSnapshot(configured: provider != nil || broken != nil, sources: all)
    }

    /// flingport.climate.set(); the caller has checked the climate.set permission. Throws
    /// ClimateError. A change overtaken by a newer one of the same kind is not sent and returns the
    /// source as it is.
    public func set(_ id: String, _ change: ClimateChange) async throws -> ClimateSource {
        loadOnce()
        let gen = generation
        guard let provider, let first = find(id) else { throw ClimateError(broken ?? .missing) }
        if first.readAt == nil { await refresh(olderThan: times.retry) }
        _ = try ClimateProto.check(try current(id, gen), change)      // wrong ones don't wait for a turn
        let kind = id + (change.isMode ? "|mode" : "|temp")
        let turn = (turns[kind] ?? 0) + 1
        turns[kind] = turn
        while sending || clock < nextSend {
            do { try await Self.pause(0.02) } catch { throw ClimateError(.refused) }
            let now = try current(id, gen)
            if turns[kind] != turn { return shown(now, true) }
        }
        let src = try current(id, gen)
        if halted { throw ClimateError(src.error ?? .auth) }
        let want = try ClimateProto.check(src, change)                // the thermostat may have changed meanwhile
        sending = true
        do {
            try await provider.send(id, want)
        } catch {
            sent()
            let e = error as? ClimateError ?? ClimateError(.refused)
            if e.halts {
                fail(gen, e.code)
                changed()
            }
            throw e
        }
        sent()
        writes += 1
        if !want.isMode && gen == generation { expected[id] = (clock + times.expect, want) }
        await refresh(olderThan: 0)
        if case .mode(let m) = want, let now = find(id), now.mode != m {   // some report a new mode a moment later
            try? await Self.pause(times.gap)
            await refresh(olderThan: 0)
        }
        return shown(try current(id, gen), true)
    }

    // MARK: inside

    private func sent() {
        sending = false
        nextSend = clock + times.gap
    }

    private func find(_ id: String) -> ClimateSource? { sources.first { $0.id == id } }

    private func current(_ id: String, _ gen: Int) throws -> ClimateSource {
        guard gen == generation, let s = find(id) else { throw ClimateError(.missing) }
        return s
    }

    private func loadOnce() {
        if loaded { return }
        loaded = true
        do {
            provider = try load()
            sources = provider?.blank() ?? []
        } catch {
            let code = (error as? ClimateError)?.code ?? .locked
            broken = code
            sources = [ClimateSource(id: "c0", name: "", error: code)]
        }
    }

    /// As the widget sees it: a target just sent shows before the thermostat reports it.
    private func shown(_ source: ClimateSource, _ allowSet: Bool) -> ClimateSource {
        var s = source
        if let e = expected[s.id] {
            var over = s
            var fits = false                              // stays false when the mode has changed since
            switch e.change {
            case .target(let v):
                fits = s.target != nil
                over.target = v
            case .range(let low, let high):
                fits = s.low != nil && s.high != nil
                over.low = low
                over.high = high
            case .mode:
                break
            }
            if clock > e.until || over == s {
                expected[s.id] = nil
            } else if fits {
                s = over
            }
        }
        s.canSet = allowSet && s.canSet && s.error == nil
        return s
    }

    /// Read unless the last reading is younger than that, or the token was refused. One at a time.
    private func refresh(olderThan: TimeInterval) async {
        while let r = reading { await r.value }
        loadOnce()
        guard let provider, !halted else { return }
        if olderThan > 0, let tried, clock - tried < olderThan { return }
        let gen = generation, before = writes
        let t = Task { await self.readNow(provider, gen, before) }
        reading = t
        await t.value
    }

    private func readNow(_ provider: ClimateProvider, _ gen: Int, _ before: Int) async {
        defer { reading = nil }
        do {
            let new = try await provider.read(now: Int64(Date().timeIntervalSince1970 * 1000))
            guard gen == generation, before == writes else { return }
            sources = new.map { merged($0) }
            tried = clock
            failed = new.contains { $0.error != nil }
        } catch {
            fail(gen, (error as? ClimateError)?.code ?? .notHA)
        }
        changed()
    }

    /// A thermostat that dropped off keeps its last values, with their old readAt.
    private func merged(_ new: ClimateSource) -> ClimateSource {
        guard new.error == .unavailable, var old = find(new.id), old.readAt != nil else { return new }
        old.error = .unavailable
        return old
    }

    private func fail(_ gen: Int, _ code: ClimateError.Code) {
        guard gen == generation else { return }
        tried = clock
        failed = true
        halted = ClimateError(code).halts
        for i in sources.indices { sources[i].error = code }
    }
}
