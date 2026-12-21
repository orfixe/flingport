// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation

/// Port (as the PC's first run): welcome → find and choose the TV → pair the remote if it needs
/// it → a tour of the panel in three steps (the remote, the second window's button, Settings).
/// Every step can be skipped; after "Done" or "Skip" it never shows again by itself, and the
/// panel's ⋯ menu has "Take the tour again". Not for someone who already used a TV here
/// (an update from an older version): only a fresh install sees it.
public enum FirstRunStep: Equatable, Sendable {
    case welcome, chooseTV, pair
    case tour(Int)          // 0 the remote, 1 the second window's button, 2 Settings

    public static let tourSteps = 3
    public var isTour: Bool { if case .tour = self { return true }; return false }
}

public enum FirstRun {
    static let doneKey = "port.firstRunDone"
    private static let knownTVKeys = ["port.selectedDevice", "port.knownDevices"]

    /// Shown at launch: never finished or skipped, and no TV remembered from before.
    public static func needed(_ d: UserDefaults = .standard) -> Bool {
        !d.bool(forKey: doneKey) && !knownTVKeys.contains { d.object(forKey: $0) != nil }
    }

    public static func finish(_ d: UserDefaults = .standard) { d.set(true, forKey: doneKey) }

    /// The step after `step`. `chosen`: a TV is chosen; `needsPairing`: it has a remote to
    /// pair and isn't paired yet. Nil: done.
    public static func next(after step: FirstRunStep, chosen: Bool, needsPairing: Bool) -> FirstRunStep? {
        switch step {
        case .welcome: return .chooseTV
        case .chooseTV: return chosen && needsPairing ? .pair : .tour(0)
        case .pair: return .tour(0)
        case .tour(let i): return i + 1 < FirstRunStep.tourSteps ? .tour(i + 1) : nil
        }
    }
}
