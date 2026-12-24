// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port (as on Android / PC 0.10.8): the fix an error offers in place, as a button in the
/// error line. Chosen from the error's kind, never "go to Settings".
public enum TVFix: String, CaseIterable, Sendable {
    case chooseTV = "Choose TV"
    case retry = "Retry"
    case reconnect = "Reconnect"
    case pairAgain = "Pair again"

    /// The button's words (English key; the app translates it).
    /// The button's words: "Select" (as on the PC) — the TV is understood.
    public var title: String { self == .chooseTV ? "Select" : rawValue }
}

extension TVConnectionText {
    /// AppState's own words when no TV is chosen (shown in plainer English as `noTV`).
    public static let noDevice = "No device selected"

    /// The chosen TV's address answers as another TV; nothing is chosen until the user picks.
    public static func addressTaken(_ name: String) -> String {
        addressTakenStart + name + "”. Choose your TV."
    }
    static let addressTakenStart = "Another TV now answers at the address of “"

    /// Errors about the link to the TV: "Reconnect" / "Retry" repairs them, and a link
    /// that is up again clears them.
    public static func isLinkError(_ message: String?) -> Bool {
        guard let message else { return false }
        return [unreachable, dropped, timeout, reconnecting, SamsungText.noAnswer, NetTVText.noAnswer]
            .contains(message) || TVSilence.allCases.contains { $0.text == message }
    }

    /// The fix for an error line, nil when there is nothing to press (a hint, a note).
    /// `hasDevice`: a TV is chosen (without one only "Choose TV" makes sense).
    public static func fix(for message: String?, hasDevice: Bool) -> TVFix? {
        guard let message else { return nil }
        if message == noDevice || message == noTV { return .chooseTV }
        if message.hasPrefix(addressTakenStart) { return .chooseTV }
        guard hasDevice else { return nil }
        switch message {
        case forgotten, notPaired, certificate, pinRejected:
            return .pairAgain
        case dropped, reconnecting:
            return .reconnect
        case unreachable, timeout, generic, SamsungText.noMAC, SamsungText.noAnswer, SamsungText.denied,
             NetTVText.noAnswer, NetTVText.remoteOffNote, NetTVText.denied, TVFindText.vpnBlocks:
            return .retry
        default:
            return TVSilence.allCases.contains { $0.text == message } ? .retry : nil
        }
    }
}

/// Port: one state of the link to the chosen TV, so the footer dot, the remote's title
/// and the error line say the same thing (as on Android: up, connecting, offline).
public enum TVLinkState: Equatable, Sendable {
    /// No TV chosen, or not checked yet.
    case unknown
    case up
    case connecting
    /// The TV answers, its remote doesn't (`TVLinkPhase.stalled`): still tried, with "Retry".
    case stalled
    case offline

    /// How long "Connecting…" shows before the "Reconnect" button joins it.
    public static let reconnectOfferAfter: TimeInterval = 5

    /// `remoteSession`: the chosen TV is a paired Android TV, whose remote session is the link
    /// (not only a reachable port). `online`: the last reachability check, nil before one.
    public static func resolve(hasTV: Bool, remoteSession: Bool, phase: TVLinkPhase, online: Bool?) -> TVLinkState {
        guard hasTV else { return .unknown }
        if remoteSession {
            switch phase {
            case .up:
                return .up
            case .connecting:
                return online == false ? .offline : .connecting
            case .stalled:
                return online == false ? .offline : .stalled
            case .idle:
                break
            }
        }
        switch online {
        case true?: return .up
        case false?: return .offline
        case nil: return .unknown
        }
    }

    /// "Reconnect" beside "Connecting…" once it has gone on for `reconnectOfferAfter`.
    public static func offersReconnect(phase: TVLinkPhase, now: Date = Date()) -> Bool {
        guard case .connecting(let since) = phase else { return false }
        return now.timeIntervalSince(since) >= reconnectOfferAfter
    }

    /// The remote's title while the link isn't up; nil: the usual title (what plays, TV off).
    public var title: String? {
        switch self {
        case .connecting: return TVLinkState.connectingText
        case .stalled, .offline: return TVLinkState.offlineText
        case .up, .unknown: return nil
        }
    }

    /// The footer dot's words (its tooltip).
    public var dotHelp: String {
        switch self {
        case .up: return "Online"
        case .connecting: return TVLinkState.connectingText
        case .stalled: return TVConnectionText.timeout
        case .offline: return "Offline — FlingPort can't reach this TV"
        case .unknown: return "Checking…"
        }
    }

    public static let connectingText = "Connecting to the TV…"
    public static let offlineText = "The TV isn't answering"
}
