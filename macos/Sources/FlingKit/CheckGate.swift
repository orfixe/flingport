// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: does a TV that didn't answer a check count as not answering? Not while the Mac goes to
/// sleep, wakes up (its Wi-Fi comes back seconds later) or has no network itself: "TV is not
/// responding" was said after every sleep. An answer always counts.
/// The clock is the Mac's uptime, which stands still while it sleeps.
struct CheckGate: Sendable {
    /// After waking, or the network coming back.
    static let settle: TimeInterval = 10
    /// After "going to sleep": waking ends it; this is for a sleep that never came.
    static let sleepLimit: TimeInterval = 60

    private(set) var networkUp = true
    /// Changes with every sleep, waking and change of network: a check begun before is void.
    private(set) var epoch = 0
    private var quietUntil: TimeInterval = 0

    static var uptime: TimeInterval { ProcessInfo.processInfo.systemUptime }

    mutating func sleeps(now: TimeInterval = CheckGate.uptime) {
        epoch += 1
        quietUntil = now + Self.sleepLimit
    }

    mutating func wakes(now: TimeInterval = CheckGate.uptime) {
        epoch += 1
        quietUntil = now + Self.settle
    }

    /// True when this is a change.
    mutating func network(up: Bool, now: TimeInterval = CheckGate.uptime) -> Bool {
        guard up != networkUp else { return false }
        networkUp = up
        epoch += 1
        if up { quietUntil = max(quietUntil, now + Self.settle) }
        return true
    }

    func missesCount(now: TimeInterval = CheckGate.uptime) -> Bool { networkUp && now >= quietUntil }
}

/// Port: does the device have the Android TV remote (port 6466)? A yes is final. "Refused" is a no,
/// asked again once a minute (a TV starting up opens the port late). Silence is a lost packet or a
/// TV waking up: a no only after `silences` of them in a row while the TV answers otherwise.
struct RemotePortGuess: Sendable {
    static let silences = 3
    static let askAgain: TimeInterval = 60

    private(set) var has: Bool?
    private var silent = 0
    private var saidNoAt: TimeInterval = 0

    func wantsKnock(now: TimeInterval = CheckGate.uptime) -> Bool {
        switch has {
        case nil: return true
        case true?: return false
        case false?: return now - saidNoAt >= Self.askAgain
        }
    }

    mutating func heard(_ answer: TVReachability.PortAnswer, tvAnswers: Bool, now: TimeInterval = CheckGate.uptime) {
        switch answer {
        case .open: has = true
        case .refused: has = false; saidNoAt = now
        case .silent:
            guard tvAnswers else { silent = 0; return }      // off: it says nothing about what it has
            silent += 1
            if silent >= Self.silences { has = false; saidNoAt = now }
        }
    }
}
