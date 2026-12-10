// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Testing
import Foundation
@testable import FlingKit

/// The tile rule per kind of TV: Samsung / LG / Roku tiles from the TV's own list, no tiles where
/// apps can't be opened, and a tile hidden only on the TV's exact "no".
@Suite struct FavoriteAppsKindsTests {
    let yt = "com.google.android.youtube.tv", vlc = "org.videolan.vlc"

    // MARK: the TV's own list

    @Test func samsungByIdOrName() {
        let own = [
            FavoriteApp(name: "Kanal 5", link: "tizen:3201111111111:2", package: ""),
            FavoriteApp(name: "Нетфликс", link: TizenLink(id: SamsungProtocol.knownApps["Netflix"]!).link, package: ""),
            FavoriteApp(name: "YouTube", link: "tizen:9999999999:2", package: ""),
            FavoriteApp(name: "YouTube Kids", link: "tizen:8888888888:2", package: ""),
        ]
        let tiles = FavoriteApps.catalogTiles(fromTV: own, knownIDs: SamsungProtocol.knownApps)
        #expect(tiles.map(\.name) == ["YouTube", "Нетфликс"])        // catalog order, the TV's own entries
        #expect(tiles[0].link == "tizen:9999999999:2")
    }

    @Test func lgAndRokuByTheirIDs() {
        let lg = [FavoriteApp(name: "Prime", link: "amazon", package: ""),
                  FavoriteApp(name: "Live TV", link: "com.webos.app.livetv", package: "")]
        #expect(FavoriteApps.catalogTiles(fromTV: lg, knownIDs: NetTVProto.webosKnownIDs).map(\.link) == ["amazon"])
        let roku = [FavoriteApp(name: "Disney Plus", link: "291097", package: ""),
                    FavoriteApp(name: "Amazon Prime Video", link: "77777", package: ""),
                    FavoriteApp(name: "The Roku Channel", link: "151908", package: "")]
        #expect(FavoriteApps.catalogTiles(fromTV: roku, knownIDs: NetTVProto.rokuKnownIDs).map(\.link) == ["77777", "291097"])
    }

    @Test func aliasesAreWholeNames() {
        #expect(FavoriteApps.catalogApp(FavoriteApp(name: "Disney+", link: "x", package: ""))?.name == "Disney+")
        #expect(FavoriteApps.catalogApp(FavoriteApp(name: "Apple TV+", link: "x", package: ""))?.name == "Apple TV")
        #expect(FavoriteApps.catalogApp(FavoriteApp(name: "YouTube Music", link: "x", package: "")) == nil)
    }

    @Test func ownListTilesOnlyWithoutASavedSet() {
        let tile = FavoriteApp(name: "Netflix", link: "12", package: "")
        #expect(FavoriteApps.shown(saved: nil, installed: nil, fromTV: [tile]) == [tile])
        #expect(FavoriteApps.shown(saved: nil, installed: nil, seen: [yt], fromTV: []).isEmpty)  // not listed yet
        let mine = FavoriteApp(name: "Kanal 5", link: "5", package: "")
        #expect(FavoriteApps.shown(saved: [mine], installed: nil, fromTV: [tile]) == [mine])
    }

    // MARK: no apps on Philips, Panasonic, Kodi, DLNA

    @Test func noAppBlockWhereAppsDontOpen() {
        for kind in [NetTVKind.philips, .viera, .kodi, .dlna] {
            #expect(!kind.capabilities.shows(block: "apps"), "\(kind)")
        }
        for kind in [NetTVKind.webos, .roku, .firetv] {
            #expect(kind.capabilities.shows(block: "apps"), "\(kind)")
        }
    }

    // MARK: pm path

    @Test func pmPathCommandOnlyForPackages() {
        #expect(FavoriteApps.pmPathCommand(vlc) == "pm path org.videolan.vlc; echo __END__")
        #expect(FavoriteApps.pmPathCommand("x; reboot") == nil)
    }

    @Test func onlyAWholeEmptyAnswerIsMissing() {
        #expect(FavoriteApps.presence(pmPath: "__END__\n") == .missing)
        #expect(FavoriteApps.presence(pmPath: "\r\n__END__\r\n") == .missing)
        #expect(FavoriteApps.presence(pmPath: "package:/data/app/vlc/base.apk\n__END__\n") == .installed)
        #expect(FavoriteApps.presence(pmPath: "") == .unknown)                       // short answer
        #expect(FavoriteApps.presence(pmPath: "package:/data/app/x.apk") == .unknown)  // cut before the marker
        #expect(FavoriteApps.presence(pmPath: nil) == .unknown)                      // timeout / error
        #expect(FavoriteApps.presence(pmPath: "cmd: Can't find service: package\n__END__\n") == .unknown)
    }

    @Test func missingHidesUntilTheTVListsIt() {
        let app = FavoriteApp(package: vlc)
        #expect(FavoriteApps.shown(saved: [app], installed: nil, missing: [vlc]).isEmpty)
        #expect(FavoriteApps.shown(saved: [app], installed: [vlc], missing: [vlc]) == [app])
        #expect(FavoriteApps.shown(saved: nil, installed: nil, seen: ["com.netflix.ninja"],
                                   missing: ["com.netflix.ninja"]).isEmpty)
    }

    @Test func missingIsKeptPerTV() {
        let d = UserDefaults(suiteName: "missing-\(UUID().uuidString)")!
        FavoriteApps.setMissing(vlc, true, tv: "A", in: d)
        #expect(FavoriteApps.missing(tv: "A", from: d) == [vlc])
        #expect(FavoriteApps.missing(tv: "B", from: d).isEmpty)
        FavoriteApps.setMissing(vlc, false, tv: "A", in: d)
        #expect(FavoriteApps.missing(tv: "A", from: d).isEmpty)
    }

    @Test func didntOpenLine() {
        #expect(FavoriteApps.didntOpen("VLC") == "The TV didn't open VLC.")
        #expect(TVHelperText.notInstalled("VLC") == "VLC isn't installed on the TV.")
    }
}
