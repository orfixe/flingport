// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Testing
import Foundation
@testable import FlingKit

/// The tile rule shared with the PC and Android: no tile for an app the TV didn't name.
@Suite struct FavoriteAppsShownTests {
    let vlc = FavoriteApp(package: "org.videolan.vlc")
    let yt = "com.google.android.youtube.tv", nf = "com.netflix.ninja", tubi = "com.tubitv"
    func whole(_ extra: [String]) -> Set<String> { Set(extra + (0..<10).map { "x.y.p\($0)" }) }

    @Test func nothingUntilTheTVSaysSomething() {
        #expect(FavoriteApps.shown(saved: nil, installed: nil).isEmpty)
    }

    @Test func theTVsOwnListMakesTheTiles() {
        #expect(FavoriteApps.shown(saved: nil, installed: [yt, nf]).map(\.package) == [yt, nf])
    }

    @Test func remoteOnlySeenAppsTheRemoteCanOpen() {
        // Tubi opens by an https link: not made from "seen" alone
        #expect(FavoriteApps.shown(saved: nil, installed: nil, seen: [nf, tubi]).map(\.package) == [nf])
    }

    @Test func savedTilesGoOnlyOnAWholeList() {
        #expect(FavoriteApps.shown(saved: [vlc], installed: nil) == [vlc])
        #expect(FavoriteApps.shown(saved: [vlc], installed: [yt]) == [vlc])          // short answer: no change
        #expect(FavoriteApps.shown(saved: [vlc], installed: whole([yt])).isEmpty)    // whole list without it
        #expect(FavoriteApps.shown(saved: [vlc], installed: whole(["org.videolan.vlc"])) == [vlc])
    }

    @Test func seenIsKeptPerTV() {
        let d = UserDefaults(suiteName: "seen-\(UUID().uuidString)")!
        #expect(FavoriteApps.sawOpen(nf, tv: "A", in: d))
        #expect(!FavoriteApps.sawOpen(nf, tv: "A", in: d))
        #expect(!FavoriteApps.sawOpen("org.example.unknown", tv: "A", in: d))
        #expect(FavoriteApps.seen(tv: "A", from: d) == [nf])
        #expect(FavoriteApps.seen(tv: "B", from: d).isEmpty)
    }
}
