// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation
import Testing
@testable import FlingKit

/// One app is one tile (TASK B): the four faults confirmed on the PC, then the rules.
struct FavoriteAppsSameTests {
    private let store = UserDefaults(suiteName: "same-\(UUID().uuidString)")!
    private let bare = FavoriteApp(name: "Netflix", link: "netflix://", package: "")
    private let whole = FavoriteApp(name: "Netflix", link: "netflix://", package: "com.netflix.ninja")
    private let tubi = FavoriteApp(name: "Tubi", link: "https://tubitv.com/", package: "com.tubitv")

    @Test func linkWithAndWithoutItsPackageIsOneTile() {
        #expect(FavoriteApps.adding(whole, to: [bare]) == nil)
        #expect(FavoriteApps.adding(bare, to: [whole]) == nil)
    }

    @Test func sameAnswerTwiceKeepsTheTile() {
        let own = [FavoriteApp(name: "YouTube", link: "youtube.leanback.v4", package: ""), FavoriteApp(name: "YouTube", link: "youtube.leanback.v4", package: "")]
        #expect(FavoriteApps.catalogTiles(fromTV: own).map(\.name) == ["YouTube"])
        #expect(FavoriteApps.filled([], listed: ["com.google.android.youtube.tv", "com.google.android.youtube.tv"], label: { _ in nil }).map(\.name) == ["YouTube"])
    }

    @Test func repeatsAreNotSaved() {
        FavoriteApps.save([whole, whole, tubi], tv: "TV", to: store)
        #expect(FavoriteApps.saved(tv: "TV", from: store)?.count == 2)
    }

    @Test func fifteenCopiesDontPushAnotherAppOut() {
        FavoriteApps.save(Array(repeating: whole, count: 15) + [tubi], tv: "TV", to: store)
        #expect(FavoriteApps.saved(tv: "TV", from: store)?.last == tubi)
        #expect(FavoriteApps.filled(Array(repeating: FavoriteApp(name: "Site", link: "https://example.com/a", package: ""), count: 15),
                                    listed: ["com.tubitv"], label: { _ in nil }).contains { $0.package == "com.tubitv" })
    }

    @Test func linksIntoOneAppStayApartAndWhole() {
        let one = FavoriteApp(name: "Film", link: "netflix://title/1?source=a&t=5", package: "com.netflix.ninja")
        let two = FavoriteApp(name: "Series", link: "netflix://title/2", package: "com.netflix.ninja")
        FavoriteApps.save([whole, one, two, one], tv: "TV", to: store)
        #expect(FavoriteApps.saved(tv: "TV", from: store) == [whole, one, two])
        #expect(Set([whole, one, two].map(\.id)).count == 3)
        // the TV's list keeps them too
        #expect(FavoriteApps.filled([whole, one, two], listed: ["com.netflix.ninja"], label: { _ in nil }) == [whole, one, two])
    }

    @Test func nothingIsGuessed() {
        let kids = FavoriteApp(name: "YouTube", link: "market://launch?id=com.google.android.youtube.tvkids", package: "com.google.android.youtube.tvkids")
        let tv = FavoriteApp(TVApp.catalog[0])
        #expect(FavoriteApps.unique([tv, kids]).count == 2)                       // one name, a like package
        let a = FavoriteApp(name: "A", link: "demo://open/x", package: "org.a"), b = FavoriteApp(name: "B", link: "demo://open/x", package: "org.b")
        let bare = FavoriteApp(name: "C", link: "demo://open/x", package: "")
        #expect(FavoriteApps.unique([a, b, bare]).count == 3)                     // whose link it is isn't known
        #expect(FavoriteApps.unique([bare, a]) == [FavoriteApp(name: "C", link: "demo://open/x", package: "org.a")])
    }

    /// The same rule as the PC's (desktop/fling_appid.py).
    @Test func theTVsOwnIDIsTheApp() {
        let samsung = FavoriteApp(name: "Netflix", link: "tizen:3201907018807:4", package: "")
        let got = FavoriteApps.unique([FavoriteApp(name: "Кино", link: "netflix://", package: "com.netflix.ninja"), samsung])
        #expect(got == [FavoriteApp(name: "Кино", link: "tizen:3201907018807:4", package: "com.netflix.ninja")])
        #expect(FavoriteApps.unique([samsung, whole]).map(\.link) == ["tizen:3201907018807:4"])
        let other = FavoriteApp(name: "Netflix", link: "tizen:999:2", package: "")
        #expect(FavoriteApps.unique([samsung, other]).count == 2)                 // the name proves nothing
        #expect(FavoriteApps.unique([other, FavoriteApp(name: "X", link: "tizen:999:4", package: "")]).count == 1)
        let amazon = FavoriteApp(package: "com.amazon.firetv.youtube"), usual = FavoriteApp(TVApp.catalog[0])
        #expect(FavoriteApps.unique([usual, amazon]) == [usual])
        let fire = Set((1...10).map { "org.demo.app\($0)" } + ["com.amazon.firetv.youtube"])
        #expect(FavoriteApps.shown(saved: [usual], installed: fire) == [usual])   // it is there, under Amazon's name
    }

    @Test func theFirstPlaceAndThePersonsNameStay() {
        let mine = FavoriteApp(name: "Кино", link: "netflix://", package: "com.netflix.ninja")
        #expect(FavoriteApps.unique([bare, tubi, mine]) == [mine, tubi])
        #expect(FavoriteApps.unique([mine, tubi, whole]) == [mine, tubi])
        // an older link of the same app, with nothing chosen in it
        #expect(FavoriteApps.unique([FavoriteApp(name: "Tubi", link: "https://tubitv.com", package: "com.tubitv"), tubi]).count == 1)
    }

    @Test func migrationKeepsACopyAndDoesNothingTheSecondTime() throws {
        let old = try JSONEncoder().encode([bare, tubi, whole])
        store.set(old, forKey: "favApps.Hall")
        let clean = try JSONEncoder().encode([tubi])
        store.set(clean, forKey: "favApps.Kitchen")
        FavoriteApps.migrate(store)
        let once = store.data(forKey: "favApps.Hall")
        #expect(FavoriteApps.saved(tv: "Hall", from: store) == [whole, tubi])
        #expect(store.data(forKey: "favAppsBefore110.Hall") == old)
        #expect(store.data(forKey: "favApps.Kitchen") == clean && store.data(forKey: "favAppsBefore110.Kitchen") == nil)
        FavoriteApps.migrate(store)
        #expect(store.data(forKey: "favApps.Hall") == once && store.data(forKey: "favAppsBefore110.Hall") == old)
        #expect(FavoriteApps.putBack(tv: "Hall", in: store) && store.data(forKey: "favApps.Hall") == old)
    }

    @Test func oneBadRecordOrABrokenListIsNotLost() {
        let partly = Data(#"[{"name":"Tubi","link":"https://tubitv.com/","package":"com.tubitv"},{"name":7}]"#.utf8)
        store.set(partly, forKey: "favApps.TV")
        #expect(FavoriteApps.saved(tv: "TV", from: store) == [tubi])
        let broken = Data("[{".utf8)
        store.set(broken, forKey: "favApps.Old")
        FavoriteApps.migrate(store)
        #expect(store.data(forKey: "favApps.Old") == broken)
        FavoriteApps.save([whole], tv: "Old", to: store)
        #expect(store.data(forKey: "favAppsBefore110.Old") == broken)
    }

    @MainActor @Test func addingAgainShowsTheTileThatIsThere() {
        let state = AppState(catt: nil, browsers: BrowserReader())
        state.selectedDevice = DeviceInfo(ip: "192.0.2.20", name: "TV", model: "")
        let extras = RemoteExtrasController(state: state, store: store)
        let mine = FavoriteApp(name: "Кино", link: "netflix://", package: "com.netflix.ninja")
        let full = [mine] + (1...14).map { FavoriteApp(package: "org.demo.app\($0)") }
        extras.setFavorites(full)
        #expect(!extras.addFavorite(whole) && extras.already == mine && state.lastError == nil)     // not "no more room"
        #expect(extras.favorites == full)
        // hidden, as the TV said it hasn't it: comes back with its name and place
        FavoriteApps.setMissing("com.netflix.ninja", true, tv: "TV", in: store)
        #expect(!extras.favorites.contains(mine))
        #expect(extras.addFavorite(whole) && extras.favorites == full && extras.already == nil)
    }
}
