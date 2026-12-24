// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import CoreGraphics

// Port (desktop fling_layout.py STYLES / SHAPES, fling_app.py KeyButton.colors / key_path,
// the now-playing card and the pairing offer of the PC panel): the decisions behind the
// remote's look, kept apart from SwiftUI so they can be tested.

/// Settings → Panel layout → "Keys": how a remote key is filled.
public enum KeyStyle: String, CaseIterable, Codable, Sendable {
    case tonal, filled, outline, ghost, soft, glass, contrast
    public var title: String {
        switch self {
        case .tonal: return "Tonal"
        case .filled: return "Filled"
        case .outline: return "Outline"
        case .ghost: return "No fill"
        case .soft: return "Raised"
        case .glass: return "Glass"
        case .contrast: return "High contrast"
        }
    }
}

/// Settings → Panel layout → "Shape": a remote key's outline.
public enum KeyShape: String, CaseIterable, Codable, Sendable {
    case round, squircle, square
    public var title: String {
        switch self {
        case .round: return "Round"
        case .squircle: return "Rounded"
        case .square: return "Square"
        }
    }
}

/// The keys' look; the first case of each is the default (stored only when it differs).
public struct KeyLook: Equatable, Sendable {
    public var style: KeyStyle
    public var shape: KeyShape

    public init(style: KeyStyle = .tonal, shape: KeyShape = .round) {
        self.style = style; self.shape = shape
    }

    public static let standard = KeyLook()
    static let styleKey = "keysStyle", shapeKey = "keysShape"

    /// Unknown stored values → the default.
    public static func load(_ d: UserDefaults = .standard) -> KeyLook {
        KeyLook(style: d.string(forKey: styleKey).flatMap(KeyStyle.init(rawValue:)) ?? .tonal,
                shape: d.string(forKey: shapeKey).flatMap(KeyShape.init(rawValue:)) ?? .round)
    }

    public func save(_ d: UserDefaults = .standard) {
        if style == .tonal { d.removeObject(forKey: Self.styleKey) } else { d.set(style.rawValue, forKey: Self.styleKey) }
        if shape == .round { d.removeObject(forKey: Self.shapeKey) } else { d.set(shape.rawValue, forKey: Self.shapeKey) }
    }

    /// Colour roles; the view turns them into colours of the current theme.
    /// `raised`: a shade above the window (Raised). `glass` / `accentGlass`: see-through (Glass).
    /// `window`: the window's own colour, `ink`: the text colour as a fill (High contrast).
    public enum Fill: Equatable, Sendable { case clear, tonal, accentSoft, accent, raised, glass, accentGlass, window, ink }
    /// `window`: the window's colour as text, on an `ink` fill.
    public enum Ink: Equatable, Sendable { case normal, accent, onAccent, window }
    /// `glass` / `accentGlass`: a hairline edge (Glass). `firm`: the text colour, 2 pt (High contrast).
    public enum Line: Equatable, Sendable { case none, subtle, accent, glass, accentGlass, firm }
    /// `lift`: the fill a little toward the text (Raised); `glassLight`: lighter glass;
    /// `contrast`: the window a little toward the text; `inkSoft`: the text a little toward the window.
    public enum Hover: Equatable, Sendable { case faint, tonal, accentSoft, accentLight, lift, glassLight, contrast, inkSoft }
    /// What a style adds to the body: Raised stands on a soft shadow with a lit top edge,
    /// Glass has light on its top half.
    public enum Effect: Equatable, Sendable { case flat, raised, glass }

    public struct Paint: Equatable, Sendable {
        public let fill: Fill
        public let ink: Ink
        public let line: Line
        public let hover: Hover
        public let effect: Effect

        public init(fill: Fill, ink: Ink, line: Line, hover: Hover, effect: Effect = .flat) {
            self.fill = fill; self.ink = ink; self.line = line; self.hover = hover; self.effect = effect
        }

        /// The outline's width: High contrast's firm 2 pt, an accented key's 2, else 1.25.
        public func lineWidth(accented: Bool) -> CGFloat { line == .firm || accented ? 2 : 1.25 }
    }

    /// A key at rest. `accented`: OK and the like. `ringArrow`: an arrow of the ring, which the
    /// ring itself already marks — "Filled" keeps the arrows tonal, Raised and High contrast flat
    /// on it, so that OK stands out (as on the PC, fling_app.key_colors).
    public func paint(accented: Bool, ringArrow: Bool = false) -> Paint {
        switch style {
        case .soft:
            if accented { return Paint(fill: .accentSoft, ink: .accent, line: .none, hover: .lift, effect: .raised) }
            if ringArrow { return Paint(fill: .clear, ink: .normal, line: .none, hover: .faint) }
            return Paint(fill: .raised, ink: .normal, line: .none, hover: .lift, effect: .raised)
        case .glass:
            return accented ? Paint(fill: .accentGlass, ink: .normal, line: .accentGlass, hover: .glassLight, effect: .glass)
                            : Paint(fill: .glass, ink: .normal, line: .glass, hover: .glassLight, effect: .glass)
        case .contrast:
            if accented { return Paint(fill: .ink, ink: .window, line: .none, hover: .inkSoft) }
            return ringArrow ? Paint(fill: .clear, ink: .normal, line: .none, hover: .contrast)
                             : Paint(fill: .window, ink: .normal, line: .firm, hover: .contrast)
        case .filled where accented || !ringArrow:
            return Paint(fill: .accent, ink: .onAccent, line: .none, hover: .accentLight)
        case .ghost where accented:
            return Paint(fill: .tonal, ink: .accent, line: .none, hover: .accentSoft)
        case .outline, .ghost:
            return Paint(fill: .clear, ink: accented ? .accent : .normal,
                         line: style == .outline ? (accented ? .accent : .subtle) : .none,
                         hover: style == .outline ? .faint : .tonal)
        default:
            return Paint(fill: accented ? .accentSoft : .tonal, ink: accented ? .accent : .normal,
                         line: .none, hover: .accentSoft)
        }
    }

    /// While pressed (or flashed by the Mac keyboard) every style is the accent itself.
    public static let pressed = Paint(fill: .accent, ink: .onAccent, line: .none, hover: .accentLight)

    /// The pressed key in this look: the accent, but High contrast's keys turn into the text
    /// colour with the window's as text (its OK still the accent).
    public func pressedPaint(accented: Bool) -> Paint {
        style == .contrast && !accented ? Paint(fill: .ink, ink: .window, line: .none, hover: .inkSoft) : Self.pressed
    }

    /// The D-pad's disc under the arrows, as the PC's DPadRing paints it: none for "No fill",
    /// an outline for Outline / High contrast, see-through for Glass, one raised piece for Raised.
    public struct RingPaint: Equatable, Sendable {
        public let fill: Fill
        public let line: Line
        public let lineWidth: CGFloat
        public let effect: Effect
    }

    public var ring: RingPaint? {
        switch style {
        case .ghost: return nil
        case .outline: return RingPaint(fill: .clear, line: .subtle, lineWidth: 1.25, effect: .flat)
        case .contrast: return RingPaint(fill: .clear, line: .firm, lineWidth: 2, effect: .flat)
        case .glass: return RingPaint(fill: .glass, line: .glass, lineWidth: 1, effect: .glass)
        case .soft: return RingPaint(fill: .raised, line: .none, lineWidth: 0, effect: .raised)
        case .tonal, .filled: return RingPaint(fill: .tonal, line: .none, lineWidth: 0, effect: .flat)
        }
    }

    /// The corner radius for a key `width` × `height`: round is a circle (a capsule when
    /// wide), rounded a squircle-like rounded square, square nearly square corners.
    public func cornerRadius(width: CGFloat, height: CGFloat) -> CGFloat {
        let m = min(width, height)
        switch shape {
        case .round: return m / 2
        case .squircle: return m * 0.34
        case .square: return m * 0.14
        }
    }

    /// A pressed key shrinks this much, unless the system asks for less motion.
    public static func pressScale(pressed: Bool, reduceMotion: Bool) -> CGFloat {
        pressed && !reduceMotion ? 0.94 : 1
    }
}

/// "Pair with TV", "Turn TV on" and "Not needed" for the TV in use (desktop fling_app.py
/// `r_setup` visibility).
public struct PairOffer: Equatable, Sendable {
    public let showsOffer: Bool
    public let showsWake: Bool
    public let showsNotNeeded: Bool
    /// The "Pair with TV" button itself; off while it isn't known that the device has the remote.
    public var showsPair = true

    init(showsOffer: Bool, showsWake: Bool, showsNotNeeded: Bool, showsPair: Bool = true) {
        self.showsOffer = showsOffer; self.showsWake = showsWake
        self.showsNotNeeded = showsNotNeeded; self.showsPair = showsPair
    }

    /// - `device`: the IP of the TV in use, nil when none is chosen: nothing to pair with or wake.
    /// - `declined`: the TVs whose offer "Not needed" hid. A TV that forgot this Mac shows the
    ///   offer anyway (the error line tells the person to pair) and without "Not needed".
    /// - `hasRemote`: the device has the Android TV remote (port 6466); false for a Chromecast or
    ///   a speaker, which have nothing to pair with (as on the PC). nil while not known yet.
    public static func decide(device: String?, paired: Bool, declined: Set<String>, forgot: Bool,
                              hasRemote: Bool? = true) -> PairOffer {
        guard let device, !paired, hasRemote != false || forgot else {
            return PairOffer(showsOffer: false, showsWake: false, showsNotNeeded: false)
        }
        // not known yet (the TV is off, or the knock is under way): "Turn TV On" only
        if hasRemote == nil, !forgot {
            let shown = !declined.contains(device)
            return PairOffer(showsOffer: shown, showsWake: shown, showsNotNeeded: false, showsPair: false)
        }
        if forgot { return PairOffer(showsOffer: true, showsWake: false, showsNotNeeded: false) }
        let shown = !declined.contains(device)
        return PairOffer(showsOffer: shown, showsWake: shown, showsNotNeeded: shown)
    }

    static let declinedKey = "pairNotNeeded"

    public static func declined(_ d: UserDefaults = .standard) -> Set<String> {
        Set(d.stringArray(forKey: declinedKey) ?? [])
    }

    /// "Not needed": this TV's offer stays off the panel.
    public static func decline(_ ip: String, _ d: UserDefaults = .standard) {
        var all = declined(d)
        all.insert(ip)
        d.set(all.sorted(), forKey: declinedKey)
    }

    /// Paired (from the footer's menu): a later "the TV forgot this Mac" offers pairing again.
    public static func undecline(_ ip: String, _ d: UserDefaults = .standard) {
        var all = declined(d)
        guard all.remove(ip) != nil else { return }
        if all.isEmpty { d.removeObject(forKey: declinedKey) } else { d.set(all.sorted(), forKey: declinedKey) }
    }
}

/// The now-playing card: a 16:9 cover, shown whole when it is square or upright (an album,
/// a poster), and a progress bar that glides between the TV's status reports.
public enum NowPlayingCard {
    public static let aspect: CGFloat = 16.0 / 9.0

    /// The cover's height in a card `width` wide.
    public static func coverHeight(width: CGFloat) -> CGFloat { (width / aspect).rounded() }

    /// Fill the 16:9 box (crop a little) or fit the whole picture in it.
    public enum Fit: Equatable, Sendable { case fill, fit }

    /// Wide pictures fill the card (YouTube's 4:3 hqdefault too: cropped to 16:9 it is exactly
    /// the video without its black bars); square, upright or unknown-size ones are shown whole.
    public static func fit(imageWidth: CGFloat, imageHeight: CGFloat) -> Fit {
        guard imageWidth > 0, imageHeight > 0 else { return .fit }
        return imageWidth / imageHeight >= 1.25 ? .fill : .fit
    }

    /// How often the bar and its times are drawn anew: when the bar has moved half a point, at least once a second for the
    /// times. 30 pictures a second, the same one but for a clip of seconds, were the open panel's main load while casting.
    public static func step(duration: TimeInterval?, moving: Bool) -> TimeInterval {
        guard moving, let d = duration, d.isFinite, d > 0 else { return 1 }
        return min(1, max(1.0 / 30, d / 700))
    }

    /// Where the bar is now (0…1): the last reported position, moved on by the time since the
    /// report while it plays, never past the end nor more than `maxAhead` seconds ahead (a
    /// stalled stream must not run away from what the TV said).
    public static func progress(elapsed: TimeInterval?, duration: TimeInterval?, playing: Bool,
                                reportedAt: Date, now: Date, maxAhead: TimeInterval = 10) -> Double {
        guard let at = position(elapsed: elapsed, duration: duration, playing: playing,
                                reportedAt: reportedAt, now: now, maxAhead: maxAhead),
              let duration, duration > 0 else { return 0 }
        return min(1, max(0, at / duration))
    }

    /// The position in seconds behind `progress` (nil without a reported position).
    public static func position(elapsed: TimeInterval?, duration: TimeInterval?, playing: Bool,
                                reportedAt: Date, now: Date, maxAhead: TimeInterval = 10) -> TimeInterval? {
        guard let elapsed, elapsed.isFinite else { return nil }
        let ahead = playing ? min(max(0, now.timeIntervalSince(reportedAt)), maxAhead) : 0
        var t = max(0, elapsed + ahead)
        if let duration, duration > 0 { t = min(t, duration) }
        return t
    }
}
