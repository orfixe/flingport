// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation

/// Port: what the Touch Bar shows while the panel is open (Fling/PanelTouchBar.swift draws it).
/// Only the choice of items is here, so that it is tested without a Touch Bar.
///
///  remote:   TV name | [Back] [Home] [⏯] | [−] volume [+] [Mute]            [Power]
///  casting:  TV name | [−30 s] [⏯] [+30 s] | time | volume
///  unpaired: TV name | [Pair]      no TV chosen: [Find devices]
/// A key the chosen TV doesn't have is left out, as in the panel (AppState.hasKey).
public enum TouchBarLayout {
    public enum Mode: String, Equatable, Sendable, CaseIterable { case remote, casting, unpaired, noTV }

    public enum Item: String, Equatable, Sendable, CaseIterable {
        case tv, back, home, play, mute, volDown, volUp, volume, power
        case rewind, forward, time, castVolume, pair
        case smallSpace, flexibleSpace

        public var isSpace: Bool { self == .smallSpace || self == .flexibleSpace }

        /// The remote's key behind the item; nil for what isn't a key of the TV's remote.
        public var key: Int32? {
            switch self {
            case .back: return ATVKeyCode.back
            case .home: return ATVKeyCode.home
            case .play: return ATVKeyCode.mediaPlayPause
            case .mute: return ATVKeyCode.volumeMute
            case .volDown: return ATVKeyCode.volumeDown
            case .volUp: return ATVKeyCode.volumeUp
            case .power: return ATVKeyCode.power
            default: return nil
            }
        }

        /// What the item is called in "Customize Touch Bar…" and to VoiceOver (English; the app translates it).
        public var label: String {
            switch self {
            case .tv: return "TV name"
            case .back: return "Back"
            case .home: return "Home"
            case .play: return "Play / Pause"
            case .mute: return "Mute"
            case .volDown: return "Volume down"
            case .volUp: return "Volume up"
            case .volume, .castVolume: return "Volume"
            case .power: return "Power"
            case .rewind: return "Rewind"
            case .forward: return "Fast-forward"
            case .time: return "Position"
            case .pair: return "Pair"
            case .smallSpace, .flexibleSpace: return ""
            }
        }
    }

    public static func mode(casting: Bool, paired: Bool, hasTV: Bool) -> Mode {
        if casting { return .casting }
        if !hasTV { return .noTV }
        return paired ? .remote : .unpaired
    }

    /// The bar from the left. `volumeSlider`: the TV says its level (else the − / + keys).
    /// `hasKey`: the chosen TV has this key of the remote.
    public static func items(_ mode: Mode, volumeSlider: Bool, hasKey: (Int32) -> Bool = { _ in true }) -> [Item] {
        func there(_ list: [Item]) -> [Item] { list.filter { $0.key.map(hasKey) ?? true } }
        let keys: [Item] = volumeSlider ? [.volume] : there([.volDown, .volUp])
        var out: [Item]
        switch mode {
        case .remote:
            let nav = there([.back, .home, .play])
            let sound = keys + there([.mute])
            out = [.tv] + nav + (nav.isEmpty || sound.isEmpty ? [] : [.smallSpace]) + sound + [.flexibleSpace] + there([.power])
        case .casting:
            out = [.tv, .rewind, .play, .forward, .smallSpace, .time] + (volumeSlider ? [.castVolume] : keys)
        case .unpaired:
            out = [.tv, .pair]
        case .noTV:
            out = [.pair]
        }
        return out
    }

    /// What "Customize Touch Bar…" may put on the bar in this mode: its own items, with or without
    /// the keys the chosen TV lacks left out the same way, and the flexible space.
    public static func allowed(_ mode: Mode, volumeSlider: Bool, hasKey: (Int32) -> Bool = { _ in true }) -> [Item] {
        var seen = Set<Item>()
        return (items(mode, volumeSlider: volumeSlider, hasKey: hasKey).filter { !$0.isSpace } + [.flexibleSpace])
            .filter { seen.insert($0).inserted }
    }
}
