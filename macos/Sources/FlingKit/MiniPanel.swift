// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: the panel's mini view (the PC's layout "B"): what plays or the browser's tab, one row of
/// keys, the volume in one line, and a foot with the TV, LIVE, the menu and the way back to the
/// whole panel. What is in it and in which order is decided here; MiniPanelView draws it.
public enum MiniPanel {
    public static let width: CGFloat = 282
    /// UserDefaults: the panel is in its mini view.
    public static let defaultsKey = "panelMini"

    public enum Key: Equatable, Sendable { case back, home, rewind, playPause, forward, stop, next, power }

    /// While something plays: three groups in one row. The side groups have as many keys as each
    /// other, so play / pause is at the panel's very centre. With a queue the right group has
    /// "next" and "stop" goes to the menu, with "previous".
    public static func playingKeys(queue: Bool) -> [[Key]] {
        [[.back, .home], [.rewind, .playPause, .forward], [queue ? .next : .stop, .power]]
    }

    /// Nothing plays: three keys as wide as each other.
    public static let idleKeys: [Key] = [.back, .home, .power]

    /// What the menu takes over from the keys' row.
    public static func menuHasStop(playing: Bool, queue: Bool) -> Bool { playing && queue }

    /// The mini view shows only a panel that is set up: the first run, the setup card and macOS's
    /// permissions need the whole one.
    public static func shown(wanted: Bool, setupNeeded: Bool, firstRun: Bool, grantsMissing: Bool) -> Bool {
        wanted && !setupNeeded && !firstRun && !grantsMissing
    }

    /// "−8:00": what is left; nil when the length isn't known or is behind.
    public static func left(position: TimeInterval?, duration: TimeInterval?) -> String? {
        guard let duration, duration.isFinite, duration > 0 else { return nil }
        let at = max(0, position ?? 0)
        guard at.isFinite, duration >= at else { return nil }
        let total = Int((duration - at).rounded(.down))
        let h = total / 3600, m = (total % 3600) / 60, s = total % 60
        return "−" + (h > 0 ? String(format: "%d:%02d:%02d", h, m, s) : String(format: "%d:%02d", m, s))
    }

    /// 0…1 for the bar; nil: no bar (the length isn't known).
    public static func progress(position: TimeInterval?, duration: TimeInterval?) -> Double? {
        guard let duration, duration.isFinite, duration > 0, let position, position.isFinite else { return nil }
        return min(1, max(0, position / duration))
    }

    /// The line under the keys when the remote can't be used as it is; nil: nothing to say.
    public enum Trouble: Equatable, Sendable { case noTV, notPaired }
    public static func trouble(hasTV: Bool, paired: Bool, casting: Bool, pairs: Bool) -> Trouble? {
        if !hasTV { return .noTV }
        if !paired, pairs, !casting { return .notPaired }
        return nil
    }
}
