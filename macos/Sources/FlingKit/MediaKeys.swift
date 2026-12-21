// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: Settings → Shortcuts → "The Mac's media and volume keys control the TV" (off out of
/// the box). The keys arrive as system-defined events (NSEvent subtype 8, "aux control
/// buttons"); MediaKeyTap (Fling/MediaKeyTap.swift) takes them from the Mac while a TV is
/// chosen and sends the action here named to the bridge, as Settings → Shortcuts does.
public enum MediaKey: Equatable, Sendable, CaseIterable {
    case volumeUp, volumeDown, mute, playPause, next, previous

    /// From IOKit's NX_KEYTYPE_* (hidsystem/ev_keymap.h). Brightness, illumination and
    /// eject are not ours and stay with the Mac.
    public init?(keyType: Int) {
        switch keyType {
        case 0: self = .volumeUp            // NX_KEYTYPE_SOUND_UP
        case 1: self = .volumeDown          // NX_KEYTYPE_SOUND_DOWN
        case 7: self = .mute                // NX_KEYTYPE_MUTE
        case 16: self = .playPause          // NX_KEYTYPE_PLAY
        case 17, 19: self = .next           // NX_KEYTYPE_NEXT, NX_KEYTYPE_FAST (what F9 sends)
        case 18, 20: self = .previous       // NX_KEYTYPE_PREVIOUS, NX_KEYTYPE_REWIND (F7)
        default: return nil
        }
    }

    /// The bridge action (BridgeActions.all) the key runs on the TV.
    public var action: String {
        switch self {
        case .volumeUp: "vol_up"
        case .volumeDown: "vol_down"
        case .mute: "mute"
        case .playPause: "play_pause"
        case .next: "next"
        case .previous: "prev"
        }
    }

    /// Can the chosen TV do it now? Volume and play / pause go over Cast too; mute is a key of the
    /// remote only (catt has none); next / previous step the file queue, else are the remote's keys.
    /// A key nothing would happen for stays the Mac's.
    public func works(remote: Bool, queue: Bool) -> Bool {
        switch self {
        case .volumeUp, .volumeDown, .playPause: return true
        case .mute: return remote
        case .next, .previous: return remote || queue
        }
    }

    /// Volume follows the key held down; one press of the others is one press on the TV.
    public var repeats: Bool { self == .volumeUp || self == .volumeDown }
}

/// One system-defined key event, read from NSEvent's `data1` (subtype 8):
/// bits 16…31 the key type, bits 8…15 the state (0x0A down, 0x0B up), bit 0 a repeat.
public struct MediaKeyEvent: Equatable, Sendable {
    public let key: MediaKey
    public let down: Bool
    public let isRepeat: Bool

    public init(key: MediaKey, down: Bool, isRepeat: Bool) {
        self.key = key; self.down = down; self.isRepeat = isRepeat
    }

    /// Nil for anything that is not one of our keys.
    public init?(subtype: Int, data1: Int) {
        guard subtype == 8, let key = MediaKey(keyType: (data1 & 0xFFFF_0000) >> 16) else { return nil }
        let state = (data1 & 0xFF00) >> 8
        guard state == 0x0A || state == 0x0B else { return nil }
        self.init(key: key, down: state == 0x0A, isRepeat: data1 & 0x1 != 0)
    }
}

/// What the tap does with a key: leave it to the Mac, or take it and run `action` on the TV
/// (nil: taken, nothing to send — the release, or a repeat too soon after the last one).
public enum MediaKeyDecision: Equatable, Sendable {
    case passThrough
    case take(action: String?)
}

/// Decides each key. Pure, so the rules are tested without a keyboard.
public struct MediaKeyRouter: Sendable {
    /// Held volume goes on at most this often: macOS repeats about every 80 ms, a TV keeps
    /// up with the panel's 120 ms (HotkeyCenter).
    public static let repeatGap: TimeInterval = 0.12

    private var lastSent: [MediaKey: TimeInterval] = [:]
    private var taken: Set<MediaKey> = []

    public init() {}

    /// `enabled`: the setting. `tvChosen`: a TV is chosen and not known to be offline — without
    /// one the keys stay the Mac's. `works`: the TV can do this key now (`MediaKey.works`). `modifiers`: ⌘ ⌥ ⌃ or ⇧ held — then too (macOS's own ⌥⇧
    /// fine volume steps and ⌥-to-Sound-settings keep working).
    public mutating func decide(_ e: MediaKeyEvent, enabled: Bool, tvChosen: Bool, works: Bool = true, modifiers: Bool,
                                now: TimeInterval) -> MediaKeyDecision {
        if !e.down {
            // a release goes where its press went, so the Mac never sees half a key
            return taken.remove(e.key) != nil ? .take(action: nil) : .passThrough
        }
        guard enabled, tvChosen, works, !modifiers else {
            taken.remove(e.key)
            return .passThrough
        }
        if e.isRepeat {
            guard taken.contains(e.key) else { return .passThrough }
            guard e.key.repeats, now - (lastSent[e.key] ?? -.infinity) >= Self.repeatGap else { return .take(action: nil) }
        }
        taken.insert(e.key)
        lastSent[e.key] = now
        return .take(action: e.key.action)
    }
}

/// The setting, in UserDefaults beside the shortcuts (HotkeyBindings). Off out of the box.
public enum MediaKeySetting {
    public static let defaultsKey = "mediaKeysToTV"

    public static func load(_ d: UserDefaults = .standard) -> Bool { d.bool(forKey: defaultsKey) }
    public static func save(_ on: Bool, _ d: UserDefaults = .standard) { d.set(on, forKey: defaultsKey) }
}
