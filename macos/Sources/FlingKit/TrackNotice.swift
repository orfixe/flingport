// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port (as on the PC): what the "new video on the TV" notification says and shows.
/// Title: the video's name. Text: its channel and / or the app playing it. Picture: the
/// video's cover when it is known, else the icon of the app playing it (the one the TV
/// gives for its tiles), else none: macOS then shows FlingPort's own icon.
/// No other brand's logo is drawn in; only what the TV or the video page gives.
public struct TrackNotice: Equatable, Sendable {
    public enum Picture: Equatable, Sendable {
        case cover(URL)        // the video's thumbnail (https)
        case appIcon(URL)      // a file the TV helper read from the TV
    }

    public let title: String
    /// Channel · app; empty when neither is known (the caller then says "Now on TV").
    public let detail: String
    public let picture: Picture?

    public init(title: String, detail: String, picture: Picture?) {
        self.title = title; self.detail = detail; self.picture = picture
    }

    /// - Parameters:
    ///   - title: the new title the cast status reported.
    ///   - adb: what ADB reads playing on the TV; used only when its title is this one.
    ///   - app: the playing app's name (the TV's label), and its icon file.
    ///   - tab: the browser tab; its cover counts only when its title holds this one.
    public static func make(title: String, adb: ADBNowPlaying?, appName: String?, appIcon: URL?,
                            tab: TabRef?) -> TrackNotice {
        let same = adb.flatMap { np in np.title.map { Self.key($0) == Self.key(title) } } ?? false
        let channel = same ? adb?.artist?.trimmingCharacters(in: .whitespacesAndNewlines) : nil
        let tabHolds = tab.map { t in
            let k = Self.key(title)
            return k.count >= 4 && Self.key(t.title).contains(k)
        } ?? false
        var app = appName?.trimmingCharacters(in: .whitespacesAndNewlines)
        if app?.isEmpty ?? true, tabHolds, case .youtube? = tab?.kind { app = "YouTube" }   // a site's name, not a logo
        var parts: [String] = []
        for p in [channel, app] {
            guard let p, !p.isEmpty, !parts.contains(where: { $0.caseInsensitiveCompare(p) == .orderedSame }) else { continue }
            parts.append(p)
        }
        let picture: Picture?
        if same, let art = adb?.artwork { picture = .cover(art) }
        else if tabHolds, let thumb = tab?.thumbnailURL { picture = .cover(thumb) }
        else if let appIcon { picture = .appIcon(appIcon) }
        else { picture = nil }
        return TrackNotice(title: title, detail: parts.joined(separator: " · "), picture: picture)
    }

    private static func key(_ s: String) -> String {
        s.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
    }
}
