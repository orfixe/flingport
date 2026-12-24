// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: a key the chosen network TV doesn't have is said, not swallowed (as on the PC and Android).
public enum NoSuchKey {
    public static let line = "This TV has no such key"
    /// Typing's own keys (Enter, Delete, Esc): nothing is said about them.
    static let typing: Set<Int32> = [66, 67, 111]
}

extension NetTVKind {
    /// Does this TV have the panel's key? The same tables `NetTVHub.key` and `MediaTVDriver.key` send from.
    public func has(key code: Int32) -> Bool {
        if code == ATVKeyCode.power || code == TVKey.wakeUp { return true }          // power goes its own way
        switch self {
        case .webos: return [66, 67, 85].contains(code) || NetTVProto.webosButton(for: code) != nil
        case .roku: return NetTVProto.rokuKey(code) != nil
        case .philips: return NetTVProto.philipsKey(code) != nil
        case .viera: return NetTVProto.vieraKey(code) != nil
        case .kodi: return KodiProto.playPause(code) != nil || KodiProto.key(code) != nil
        case .dlna: return [24, 25, 164, 89, 90].contains(code) || DLNAProto.action(code) != nil
        case .firetv: return FireTVProto.keyCommand(code) != nil
        case .vizio: return NetTVProto.vizioKey(code) != nil
        case .bravia: return NetTVProto.braviaKey(code) != nil
        case .vidaa: return NetTVProto.vidaaKey(code) != nil
        }
    }
}

/// Port: the keys of the remote's pages, to leave out a page that would be empty on the chosen TV.
public extension RemoteMode {
    /// The keys only this page has. Arrows and the touchpad are every TV's.
    var ownKeys: [Int32] {
        switch self {
        case .dpad, .touch: return []
        case .num: return (0...9).map(TVKey.digit) + [TVKey.channelUp, TVKey.channelDown, TVKey.input, TVKey.guide, TVKey.info, TVKey.settings]
        case .media: return [TVKey.previous, TVKey.rewind, ATVKeyCode.mediaPlayPause, TVKey.fastForward, TVKey.next, TVKey.stop,
                             TVKey.captions, TVKey.audioTrack] + RemoteMode.colours
        }
    }
    static let colours: [Int32] = [TVKey.red, TVKey.green, TVKey.yellow, TVKey.blue]
}

public extension AppState {
    /// Does the chosen TV have this key? An Android TV says nothing about its keys: all of them are shown, but a box
    /// has no inputs (TVProfile.swift).
    /// The panel leaves out the keys a TV doesn't have (as its volume block leaves out a slider).
    func hasKey(_ code: Int32) -> Bool {
        if code == ATVKeyCode.power || code == TVKey.wakeUp { return true }
        if isSamsungSelected { return SamsungProtocol.androidKeys[code] != nil }
        if let tv = selectedNetTV { return tv.kind.has(key: code) }
        return code != TVKey.input || selectedIsBox != true
    }

    func hasAny(_ codes: [Int32]) -> Bool { codes.contains(where: hasKey) }

    /// The remote's pages the chosen TV has keys for.
    var remotePages: [RemoteMode] { RemoteMode.allCases.filter { $0.ownKeys.isEmpty || hasAny($0.ownKeys) } }

    /// Text typed here reaches the chosen TV (a Philips and a Panasonic take none over the network).
    var takesText: Bool {
        guard let tv = selectedNetTV else { return true }
        return tv.kind != .philips && tv.kind != .viera && tv.kind != .vizio && tv.kind != .bravia && tv.kind != .vidaa
    }

    /// The Mac's microphone can go to the TV's voice search: the Android TV remote only.
    var hasVoiceSearch: Bool { !isSamsungSelected && !isNetTVSelected }
}

extension AppState {
    /// True, and said in the panel, when the chosen Samsung or network TV has no such key.
    /// A key it has takes the line away again.
    func lacksKey(_ code: Int32) -> Bool {
        guard !NoSuchKey.typing.contains(code) else { return false }
        guard isSamsungSelected || isNetTVSelected else { return false }
        let has = hasKey(code)
        if !has { lastError = NoSuchKey.line } else if lastError == NoSuchKey.line { lastError = nil }
        return !has
    }
}
