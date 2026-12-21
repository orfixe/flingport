// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Testing
@testable import FlingKit

/// Port: what the panel's mini view has in it (`MiniPanel`); MiniPanelView only draws it.
@Suite struct MiniPanelTests {
    @Test func playPauseIsAtTheCentreWithAndWithoutAQueue() {
        for queue in [false, true] {
            let g = MiniPanel.playingKeys(queue: queue)
            #expect(g.count == 3 && g[0].count == g[2].count, "side groups as wide as each other")
            #expect(g[1].count == 3 && g[1][1] == .playPause)
            #expect(g[0] == [.back, .home] && g[2].last == .power)
        }
        #expect(MiniPanel.playingKeys(queue: false)[2] == [.stop, .power])
        #expect(MiniPanel.playingKeys(queue: true)[2] == [.next, .power], "with a queue Stop is in the menu")
        #expect(MiniPanel.menuHasStop(playing: true, queue: true))
        #expect(!MiniPanel.menuHasStop(playing: true, queue: false) && !MiniPanel.menuHasStop(playing: false, queue: true))
        #expect(MiniPanel.idleKeys == [.back, .home, .power])
    }

    @Test func whatIsLeftAndTheBar() {
        #expect(MiniPanel.left(position: 116, duration: 596) == "−8:00")
        #expect(MiniPanel.left(position: nil, duration: 3725) == "−1:02:05")
        #expect(MiniPanel.left(position: 10, duration: nil) == nil)
        #expect(MiniPanel.left(position: 700, duration: 596) == nil, "a position past the end says nothing")
        #expect(MiniPanel.left(position: 5, duration: 0) == nil && MiniPanel.left(position: 5, duration: .infinity) == nil)
        #expect(MiniPanel.progress(position: 149, duration: 596) == 0.25)
        #expect(MiniPanel.progress(position: 900, duration: 596) == 1 && MiniPanel.progress(position: -3, duration: 596) == 0)
        #expect(MiniPanel.progress(position: nil, duration: 596) == nil && MiniPanel.progress(position: 3, duration: nil) == nil)
    }

    @Test func onlyAPanelThatIsSetUpIsMini() {
        #expect(MiniPanel.shown(wanted: true, setupNeeded: false, firstRun: false, grantsMissing: false))
        #expect(!MiniPanel.shown(wanted: false, setupNeeded: false, firstRun: false, grantsMissing: false))
        #expect(!MiniPanel.shown(wanted: true, setupNeeded: true, firstRun: false, grantsMissing: false))
        #expect(!MiniPanel.shown(wanted: true, setupNeeded: false, firstRun: true, grantsMissing: false))
        #expect(!MiniPanel.shown(wanted: true, setupNeeded: false, firstRun: false, grantsMissing: true))
    }

    @Test func troubleIsSeenInTheMiniViewToo() {
        #expect(MiniPanel.trouble(hasTV: false, paired: false, casting: false, pairs: true) == .noTV)
        #expect(MiniPanel.trouble(hasTV: true, paired: false, casting: false, pairs: true) == .notPaired)
        #expect(MiniPanel.trouble(hasTV: true, paired: false, casting: true, pairs: true) == nil, "a cast needs no remote")
        #expect(MiniPanel.trouble(hasTV: true, paired: false, casting: false, pairs: false) == nil, "a Chromecast has none")
        #expect(MiniPanel.trouble(hasTV: true, paired: true, casting: false, pairs: true) == nil)
    }
}
