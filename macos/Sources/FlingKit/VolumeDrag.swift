// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation

/// A hand on a volume slider, the same for every slider. The level shown may be old: somebody used the TV's own remote.
/// So the device is asked first, and only then something is sent. Quieter goes at once, louder at most 4 % every 90 ms
/// (VolumeRise), so a quick drag to the right never blasts the room. A device that doesn't say its level gets nothing.
@MainActor
public final class VolumeDrag: ObservableObject {
    private var target = 0
    private var device: String?          // whose level it is
    private var shown: Int?              // where the knob stood when the hand took it
    private var real: Int?               // the level the device had then
    private var sent: Int?
    private var silent = false
    private var reading: Task<Void, Never>?
    private var rise: Task<Void, Never>?
    private var whenDone: (() -> Void)?

    public init() {}

    /// What to send for `wanted`: to the left of where the knob stood is "quieter", never above what the device really has.
    public nonisolated static func safe(_ wanted: Int, shown: Int, real: Int) -> Int {
        wanted < shown ? min(wanted, real) : wanted
    }

    /// `device`: whose volume; another one begins anew. `shown`: the knob's level before this move. `read`: the device's level now, nil without an answer.
    public func go(to wanted: Int, of device: String? = nil, shown now: Int, max: Int, read: @escaping () async -> Int?, send: @escaping (Int) -> Void) {
        if device != self.device {
            self.device = device
            reading?.cancel(); rise?.cancel()
            (reading, rise) = (nil, nil)
            (shown, real, sent, silent) = (nil, nil, nil, false)
        }
        target = wanted
        whenDone = nil
        if shown == nil { shown = now }
        if real != nil { move(max, send); return }
        guard !silent, reading == nil else { return }
        reading = Task { [weak self] in
            let level = await read()
            guard let self, !Task.isCancelled else { return }
            self.reading = nil
            if let level {
                self.real = level
                self.sent = level
                self.move(max, send)
            } else { self.silent = true }
            if self.rise == nil { self.finish() }
        }
    }

    private var wanted: Int { Self.safe(target, shown: shown ?? target, real: real ?? target) }

    private func move(_ max: Int, _ send: @escaping (Int) -> Void) {
        guard let at = sent else { return }
        if wanted <= at {
            rise?.cancel(); rise = nil
            if wanted != at { sent = wanted; send(wanted) }
            return
        }
        guard rise == nil else { return }               // the running rise takes the new target
        rise = Task { [weak self] in
            while let self, !Task.isCancelled, let at = self.sent {
                let next = VolumeRise.next(sent: at, target: self.wanted, max: max)
                guard next > at else { break }
                self.sent = next
                send(next)
                guard next < self.wanted else { break }
                try? await Task.sleep(for: VolumeRise.interval)
            }
            guard let self, !Task.isCancelled else { return }
            self.rise = nil
            self.finish()
        }
    }

    /// The hand let go: `done` once the level is there (the knob stays on it until then).
    public func end(_ done: @escaping () -> Void) {
        whenDone = done
        if rise == nil, reading == nil { finish() }
    }

    private func finish() {
        guard let done = whenDone else { return }
        whenDone = nil
        (shown, real, sent, silent) = (nil, nil, nil, false)
        done()
    }
}
