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

    public enum Step: Int, CaseIterable, Sendable { case move, ok, pause, volume, back }

    /// Each step: how long it is and when in it the keys are pressed.
    static func plan(_ s: Step) -> (length: Double, presses: [(at: Double, key: Key)]) {
        switch s {
        case .move: return (5.2, [(0.5, .right), (1.6, .down), (2.7, .left), (3.8, .up)])
        case .ok: return (2.6, [(0.5, .ok)])
        case .pause: return (4.4, [(0.5, .space), (2.4, .space)])
        case .volume: return (5.0, [(0.5, .plus), (1.4, .plus), (2.5, .minus), (3.4, .minus)])
        case .back: return (2.4, [(0.5, .back)])
        }
    }
    public static let length = Step.allCases.reduce(0) { $0 + plan($1).length }
    public static func start(of s: Step) -> Double { Step.allCases.prefix(s.rawValue).reduce(0) { $0 + plan($1).length } }
    /// The moment that tells the step best, for a still picture (motion off).
    public static func still(of s: Step) -> Double { start(of: s) + plan(s).presses[0].at + flight + settle }

    /// The key's way to the TV; how long what it does there takes.
    static let flight = 0.55, settle = 0.35

    public struct Frame: Equatable, Sendable {
        public var step = Step.move
        /// The key that goes down, and how far, 0…1.
        public var pressed: Key?, down = 0.0
        /// The same key on its way up to the TV, 0…1.
        public var flying: Key?, way = 0.0
        /// The choice among the TV's tiles, how far the chosen one is open, and how far it is paused.
        public var column = 0.0, row = 0.0, open = 0.0, paused = 0.0
        public var level = 0.4, showsLevel = 0.0
    }

    /// 0 before `a`, 1 after `b`, soft at both ends.
    static func soft(_ t: Double, _ a: Double, _ b: Double) -> Double {
        let x = min(1, max(0, (t - a) / (b - a)))
        return x * x * (3 - 2 * x)
    }

    public static func frame(at time: Double) -> Frame {
        var f = Frame()
        let t = max(0, time.truncatingRemainder(dividingBy: length))
        for s in Step.allCases {
            let begin = start(of: s), plan = plan(s)
            guard t >= begin else { break }
            f.step = s
            if s == .volume {
                let first = begin + plan.presses[0].at + flight, end = begin + plan.length
                f.showsLevel = min(soft(t, first - 0.1, first + 0.15), 1 - soft(t, end - 0.35, end))
            }
            for p in plan.presses {
                let ago = t - begin - p.at
                guard ago >= 0 else { break }
                f.down = min(soft(ago, 0, 0.12), 1 - soft(ago, 0.3, 0.55))
                f.pressed = f.down > 0 ? p.key : nil
                f.way = ago < flight ? soft(ago, 0, flight) : 0
                f.flying = f.way > 0 ? p.key : nil
                let done = soft(ago, flight, flight + settle)
                switch p.key {
                case .right: f.column += done
                case .left: f.column -= done
                case .down: f.row += done
                case .up: f.row -= done
                case .ok: f.open += done
                case .back: f.open -= done
                case .space: f.paused += (f.paused < 0.5 ? 1 : -1) * done
                case .plus: f.level += 0.15 * done
                case .minus: f.level -= 0.15 * done
                }
            }
        }
        return f
    }
}
