// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port (1.1.1, the same rule as the PC): "stay on the network asleep" (TVKeepAwake) changes settings of the person's
/// TV, so FlingPort asks first: once for each TV, the first time ADB is up for one that has no answer yet, in a line of
/// the panel. Nothing is written to that TV until the answer, and nothing after a "no". The switch in Settings ("Wake
/// the TV over the network") stays the master: off, nobody is asked and nothing is written.
public enum TVKeepAsk {
    public enum Step: Equatable, Sendable { case write, ask, leave }

    public static func step(master: Bool, answer: Bool?) -> Step {
        guard master else { return .leave }
        switch answer {
        case true?: return .write
        case false?: return .leave
        case nil: return .ask
        }
    }

    public static let title = "Keep this TV reachable while it sleeps?"
    public static let text = "FlingPort can turn off the TV's network sleep, so that it can be turned on from here. In standby the TV then uses a little more power. You can change this in Settings."
    public static let yes = "Keep reachable"
    public static let no = "Leave as it is"
}

/// The answers, one for each TV (by its address, as its ADB port is kept).
public protocol TVKeepAnswers: AnyObject {
    func answer(for ip: String) -> Bool?
    func set(_ yes: Bool, for ip: String)
}

/// UserDefaults "tv_keep_net_tvs": {address: yes or no}. The first time this version runs, every TV this Mac had ADB
/// with before ("adb.ports") is taken as "yes": it was kept on the network already, and people who update aren't asked.
public final class UserDefaultsTVKeepAnswers: TVKeepAnswers {
    static let key = "tv_keep_net_tvs", portsKey = "adb.ports"
    private let defaults: UserDefaults

    public init(defaults: UserDefaults = .standard) {
        self.defaults = defaults
        if defaults.object(forKey: Self.key) == nil {
            let before = (defaults.dictionary(forKey: Self.portsKey) ?? [:]).keys
            defaults.set(Dictionary(uniqueKeysWithValues: before.map { ($0, true) }), forKey: Self.key)
        }
    }

    public func answer(for ip: String) -> Bool? { (defaults.dictionary(forKey: Self.key) ?? [:])[ip] as? Bool }

    public func set(_ yes: Bool, for ip: String) {
        var all = defaults.dictionary(forKey: Self.key) ?? [:]
        all[ip] = yes
        defaults.set(all, forKey: Self.key)
    }
}

public final class MemoryTVKeepAnswers: TVKeepAnswers {
    public var answers: [String: Bool]
    public init(_ answers: [String: Bool] = [:]) { self.answers = answers }
    public func answer(for ip: String) -> Bool? { answers[ip] }
    public func set(_ yes: Bool, for ip: String) { answers[ip] = yes }
}
