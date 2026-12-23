// SPDX-License-Identifier: BSL-1.0
// Fling's Sources/FlingKit/RemoteKeyMap.swift (https://github.com/tatianathevisionary/fling) by
// Damion Rashford and Tatiana, Boost Software License 1.0 (macos/LICENSE-fling.txt),
// modified by orfixe and the Fling port contributors: unpaired keys are passed on, the panel
// answers them with "pair first".

/// Port: with macOS's keyboard navigation on, Tab walks the panel's controls; then Space presses the one in
/// focus, not the TV's OK, until another key drives the TV again.
public struct ControlWalk: Sendable {
    private var on = false
    public init() {}

    /// True: this Space is the control's.
    public mutating func takes(tab: Bool, space: Bool, navigation: Bool) -> Bool {
        if tab { on = navigation } else if !space { on = false }
        return space && on
    }
}

/// What a Mac key does while the panel holds the keyboard. Pure, so the rules
/// are tested; `KeyRemote` only turns key codes into `Key` and runs the result.
public enum RemoteKeyMap {
    public enum Key: Equatable, Sendable {
        case up, down, left, right, ok, back, home, volumeUp, volumeDown, space
    }

    public enum Action: Equatable, Sendable {
        case tvKey(Int32)
        case seek(forward: Bool)
        case playPause
        /// Consumed and dropped: a held key that must not repeat.
        case swallow
    }

    /// Held arrows and volume keys repeat on the TV. Everything else fires
    /// once, and seeking never repeats: each seek is a `catt` process.
    static let repeatsOnTV: Set<Key> = [.up, .down, .left, .right, .volumeUp, .volumeDown]

    public static func action(for key: Key, shift: Bool, isRepeat: Bool,
                              casting: Bool, paired: Bool) -> Action {
        if isRepeat && !repeatsOnTV.contains(key) { return .swallow }
        let horizontal = key == .left || key == .right
        // Not paired yet: the plain arrows drive the cast instead.
        if casting && horizontal && (shift || !paired) {
            return isRepeat ? .swallow : .seek(forward: key == .right)
        }
        switch key {
        case .up: return .tvKey(ATVKeyCode.dpadUp)
        case .down: return .tvKey(ATVKeyCode.dpadDown)
        case .left: return .tvKey(ATVKeyCode.dpadLeft)
        case .right: return .tvKey(ATVKeyCode.dpadRight)
        case .ok: return .tvKey(ATVKeyCode.dpadCenter)
        case .back: return .tvKey(ATVKeyCode.back)
        case .home: return .tvKey(ATVKeyCode.home)
        case .volumeUp: return .tvKey(ATVKeyCode.volumeUp)
        case .volumeDown: return .tvKey(ATVKeyCode.volumeDown)
        case .space: return casting ? .playPause : .tvKey(ATVKeyCode.dpadCenter)
        }
    }
}
