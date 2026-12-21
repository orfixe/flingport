// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: the short film behind "?" beside the Keyboard switch (Fling/KeyboardHelp.swift): which key of the
/// Mac does what on the TV. Everything is counted from the time alone, so the panel, a still picture and
/// the README's GIF show the same. It ends as it began and starts over.
public enum KeyboardDemo {
    public enum Key: Sendable, CaseIterable {
        case up, down, left, right, ok, back, space, plus, minus
        /// The panel's own key: the film shows only what `RemoteKeyMap` really does.
        public var remote: RemoteKeyMap.Key {
            switch self {
            case .up: return .up
            case .down: return .down
            case .left: return .left
            case .right: return .right
            case .ok: return .ok
            case .back: return .back
            case .space: return .space
            case .plus: return .volumeUp
            case .minus: return .volumeDown
            }
        }
    }

    public enum Step: Int, CaseIterable, Sendable { case move, ok, pause, volume, back, off }

    /// Each step: how long it is and when in it the keys are pressed.
    static func plan(_ s: Step) -> (length: Double, presses: [(at: Double, key: Key)]) {
        switch s {
        case .move: return (4.0, [(0.5, .right), (1.3, .down), (2.1, .left), (2.9, .up)])
        case .ok: return (2.2, [(0.5, .ok)])
        case .pause: return (3.4, [(0.5, .space), (2.0, .space)])
        case .volume: return (3.6, [(0.5, .plus), (1.1, .plus), (1.9, .minus), (2.5, .minus)])
        case .back: return (2.2, [(0.5, .back)])
        case .off: return (3.0, [(0.8, .right), (1.7, .right)])
        }
    }
    public static let length = Step.allCases.reduce(0) { $0 + plan($1).length }
    public static func start(of s: Step) -> Double { Step.allCases.prefix(s.rawValue).reduce(0) { $0 + plan($1).length } }
    /// The moment that tells the step best, for a still picture (motion off).
    public static func still(of s: Step) -> Double { start(of: s) + plan(s).presses[0].at + (s == .off ? 0.1 : flight + settle) }

    /// From the key to the TV; what it does there; how long a key stays down.
    static let flight = 0.3, settle = 0.2, held = 0.25

    public struct Frame: Equatable, Sendable {
        public var step = Step.move
        public var pressed: Key?
        /// A press on its way to the TV, 0…1.
        public var flying: Key?, way = 0.0
        /// The choice among the TV's tiles, how far the chosen one is open, and what plays in it.
        public var column = 0.0, row = 0.0, open = 0.0, paused = false
        public var level = 0.4, showsLevel = false
        /// The switch: off, a key lights up and nothing goes to the TV.
        public var on = true
    }

    public static func frame(at time: Double) -> Frame {
        var f = Frame()
        let t = max(0, time.truncatingRemainder(dividingBy: length))
        for s in Step.allCases {
            let begin = start(of: s), plan = plan(s)
            guard t >= begin else { break }
            f.step = s
            f.on = s != .off
            f.showsLevel = s == .volume && t >= begin + plan.presses[0].at + flight
            for p in plan.presses {
                let ago = t - begin - p.at
                guard ago >= 0 else { break }
                f.pressed = ago < held ? p.key : nil
                guard f.on else { continue }
                f.flying = ago < flight ? p.key : nil
                f.way = ago < flight ? ago / flight : 0
                let x = min(1, max(0, (ago - flight) / settle)), done = x * x * (3 - 2 * x)
                switch p.key {
                case .right: f.column += done
                case .left: f.column -= done
                case .down: f.row += done
                case .up: f.row -= done
                case .ok: f.open += done
                case .back: f.open -= done
                case .space: if done > 0 { f.paused.toggle() }
                case .plus: f.level += 0.15 * done
                case .minus: f.level -= 0.15 * done
                }
            }
        }
        return f
    }
}
