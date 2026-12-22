// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: what a network TV can do over its remote, so the panel shows only what works
/// (a DLNA renderer has no arrows, Philips takes no text, Kodi has no TV apps…).
public struct NetTVCapabilities: OptionSet, Sendable, Hashable {
    public let rawValue: Int
    public init(rawValue: Int) { self.rawValue = rawValue }

    /// Arrows, OK, Back, Home.
    public static let dpad = NetTVCapabilities(rawValue: 1 << 0)
    /// Typing into the TV's text field.
    public static let text = NetTVCapabilities(rawValue: 1 << 1)
    /// Opening the panel's favourite apps.
    public static let apps = NetTVCapabilities(rawValue: 1 << 2)
    /// The volume as a level (a slider).
    public static let volumeLevel = NetTVCapabilities(rawValue: 1 << 3)
    /// Volume up / down / mute keys.
    public static let volumeKeys = NetTVCapabilities(rawValue: 1 << 4)
    /// Play / pause / stop.
    public static let transport = NetTVCapabilities(rawValue: 1 << 5)
    /// Seek back / forward.
    public static let seek = NetTVCapabilities(rawValue: 1 << 6)
    /// Links and files.
    public static let cast = NetTVCapabilities(rawValue: 1 << 7)
    /// Turn off (and on) over the network.
    public static let power = NetTVCapabilities(rawValue: 1 << 8)
    /// Says what plays (title, time).
    public static let nowPlaying = NetTVCapabilities(rawValue: 1 << 9)

    /// Does the panel show a block of Settings → Panel ("tv", "modes", "volume", "apps",
    /// "keyboard") for a TV with these capabilities? Unknown blocks stay.
    public func shows(block: String) -> Bool {
        switch block {
        case "modes": return contains(.dpad)
        case "apps": return contains(.apps)
        case "keyboard": return contains(.text)
        case "volume": return !isDisjoint(with: [.volumeLevel, .volumeKeys])
        default: return true
        }
    }
}

public extension NetTVKind {
    /// What this kind of TV can do; a DLNA renderer without RenderingControl loses the volume
    /// (MediaTVDriver.capabilities).
    var capabilities: NetTVCapabilities {
        switch self {
        case .webos: return [.dpad, .text, .apps, .volumeLevel, .volumeKeys, .transport, .seek, .cast, .power]
        case .roku: return [.dpad, .text, .apps, .volumeKeys, .transport, .seek, .cast, .power]
        case .philips: return [.dpad, .volumeLevel, .volumeKeys, .transport, .seek, .power]
        case .viera: return [.dpad, .volumeLevel, .volumeKeys, .transport, .seek, .cast, .power]
        case .kodi: return [.dpad, .text, .volumeLevel, .volumeKeys, .transport, .seek, .cast, .nowPlaying]
        case .dlna: return [.volumeLevel, .volumeKeys, .transport, .seek, .cast, .nowPlaying]
        case .firetv: return [.dpad, .text, .apps, .volumeKeys, .transport, .seek, .cast, .power]
        case .vizio: return [.dpad, .volumeKeys, .transport, .seek, .power]
        case .bravia: return [.dpad, .volumeKeys, .transport, .seek, .power]
        case .vidaa: return [.dpad, .volumeKeys, .transport, .seek, .power]
        }
    }

    /// Text sent to this TV becomes its whole field instead of being added to it: Kodi's
    /// Kodi's Input.SendText. Live typing sends such a TV the whole field each time
    /// (`AppState.liveTypingSetsWholeField`); a Fire TV gets `input text` (added) and Dels.
    var textSetsWholeField: Bool { self == .kodi }
}
