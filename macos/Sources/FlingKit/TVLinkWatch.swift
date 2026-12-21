// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE

/// Port: whether the chosen TV answers, for the menu-bar icon and the "reachable" / "not
/// responding" notifications. One reachability check is fed at a time (AppState.checkOnline).
/// "Not responding" only after two failed checks in a row, so one lost packet says nothing.
/// The first answer after the start, or after choosing another TV, is taken silently.
public struct TVLinkWatch: Sendable {
    public enum Link: Equatable, Sendable { case unknown, up, down }
    public enum Event: Equatable, Sendable { case reachable, lost }

    public private(set) var link: Link = .unknown
    private var host: String?
    private var fails = 0

    public init() {}

    /// `online`: this check's result for `host` (nil: not checked / no TV chosen).
    public mutating func observe(host: String?, online: Bool?) -> Event? {
        if host != self.host { self.host = host; link = .unknown; fails = 0 }
        guard host != nil else { return nil }
        // not checked, or the check says nothing (the Mac slept): "two in a row" starts over
        guard let online else { fails = 0; return nil }
        if online {
            fails = 0
            defer { link = .up }
            return link == .down ? .reachable : nil
        }
        fails += 1
        guard fails >= 2, link != .down else { return nil }
        defer { link = .down }
        return link == .up ? .lost : nil
    }
}
