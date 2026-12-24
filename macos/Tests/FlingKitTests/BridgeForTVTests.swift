// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Testing
@testable import FlingKit

/// The extension's window shows the living room; meanwhile the kitchen is chosen in the panel.
@Suite struct BridgeForTVTests {
    private let living = "192.0.2.10", kitchen = "192.0.2.11"

    private func refusal(_ body: [String: Any], chosen: String?) -> BridgeActions.Failure? {
        do { try BridgeActions.check(body, chosen: chosen); return nil } catch { return error as? BridgeActions.Failure }
    }

    @Test func aCommandIsForTheTVThatWasShown() {
        for a in ["home", "tv_off", "play_pause", "volume", "volume_step", "cast", "key", "text", "launch"] {
            #expect(refusal(["action": a, "tv": living], chosen: living) == nil)
            let no = refusal(["action": a, "tv": living], chosen: kitchen)
            #expect(no?.code == "other_tv" && no?.http == 409, "\(a)")
            #expect(refusal(["action": a, "tv": living], chosen: nil)?.code == "no_device")
            #expect(refusal(["action": a, "tv": 7], chosen: kitchen)?.code == "other_tv")
        }
        #expect(BridgeActions.features.contains("for_tv"))
    }

    @Test func anOlderExtensionWorksAsBefore() {
        for body in [["action": "home"], ["action": "home", "tv": ""], ["action": "home", "tv": NSNull()]] as [[String: Any]] {
            #expect(refusal(body, chosen: kitchen) == nil && refusal(body, chosen: nil) == nil)
        }
    }

    @Test func whatIsForNoTVOrNamesItsOwnIsNotRefused() {
        for a in ["open_panel", "toggle_panel", "cast_tab", "scene", "scene_stop", "group_volume", "select_device",
                  "rescan", "refresh", "open_setup", "recent_clear", "notify_track"] {
            #expect(refusal(["action": a, "tv": living], chosen: kitchen) == nil, "\(a)")
        }
    }

    @Test func waitingClicksNeverReachAnotherTV() {
        var c = VolumeClicks()
        c.add(5, for: living)
        #expect(c.take(for: living) == 1)
        #expect(c.take(for: kitchen) == nil && c.pending == 0)
        #expect(c.take(for: living) == nil, "not back again with the first TV")
        c.add(5, for: living)
        c.add(-2, for: kitchen)
        #expect(c.pending == -2)
        c.drop(for: living)                    // the living room's failure comes late
        #expect(c.take(for: kitchen) == -1)
    }
}
