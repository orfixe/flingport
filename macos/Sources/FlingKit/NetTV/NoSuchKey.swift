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
        }
    }
}

extension AppState {
    /// True, and said in the panel, when the chosen Samsung or network TV has no such key.
    /// A key it has takes the line away again.
    func lacksKey(_ code: Int32) -> Bool {
        guard !NoSuchKey.typing.contains(code) else { return false }
        let has: Bool
        if isSamsungSelected {
            has = code == ATVKeyCode.power || code == TVKey.wakeUp || SamsungProtocol.androidKeys[code] != nil
        } else if let tv = selectedNetTV {
            has = tv.kind.has(key: code)
        } else { return false }
        if !has { lastError = NoSuchKey.line } else if lastError == NoSuchKey.line { lastError = nil }
        return !has
    }
}
