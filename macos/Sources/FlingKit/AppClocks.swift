// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Where an app is in its video, from its last report: the position and when that was. YouTube on a
/// box that has slept dates its reports by a clock of its own, hours behind the TV's: the time since
/// then ran past the end of every video. How far that clock is behind shows when a new report comes
/// while we are looking; until then the position isn't known (nil). As AppClocks in
/// desktop/fling_app.py. Milliseconds of the TV's elapsedRealtime; `seen` in ours.
public struct AppClocks: Sendable {
    /// A report is new if the look before it is no older.
    static let look = 15_000.0
    /// The length isn't known: longer than that is no video.
    static let long = 12 * 3_600_000.0

    private struct Last { var upd: Double; var seen: Double; var behind: Double? }
    private var by: [String: Last] = [:]

    public init() {}

    public mutating func position(ip: String, package: String, report r: ADBNowPlaying.Report,
                                  length: Double?, playing: Bool, seen: Double) -> Double? {
        let key = ip + "|" + package
        let was = by[key]
        let gap = r.uptime - r.updated
        var behind: Double? = was == nil ? 0 : was!.behind
        if let was, r.updated != was.upd {
            let since = seen - was.seen
            let fits = { (b: Double) in gap - b >= -2000 && gap - b <= since + 2000 }
            if !(behind.map(fits) ?? false) {                    // not what we knew
                behind = fits(0) ? 0 : since <= Self.look ? gap : nil
            }
        }
        var at: Double? = playing ? behind.map { r.position + max(0, gap - $0) * r.speed } : r.position
        let end = length.flatMap { $0 > 0 ? $0 + 2000 : nil } ?? Self.long
        if playing, let a = at, a > end { at = nil; behind = nil }
        by[key] = Last(upd: r.updated, seen: seen, behind: behind)
        return at
    }
}
