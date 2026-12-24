// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation
import Testing
@testable import FlingKit

/// The second window ("Apps"): the actions, the one reason for an empty place, what plays.
struct AppsWindowTests {
    private func profile(_ yes: [TVOperation], down: [TVOperation] = [], no: [TVOperation] = [], ask: [TVOperation] = []) -> TVProfile {
        var p = TVProfile()
        for o in yes { p.answers[o] = .yes }
        for o in down { p.answers[o] = .down }
        for o in no { p.answers[o] = .no }
        for o in ask { p.answers[o] = .ask }
        return p
    }
    private var all: TVProfile { profile(TVOperation.allCases) }
    private func there(_ p: TVProfile) -> AppsFacts {
        var f = AppsFacts()
        f.hasTV = true; f.knownTVs = 1; f.link = .up; f.profile = p; f.cards = 1; f.cardsOn = 1
        return f
    }
    private func names(_ i: [AppsActions.Item]) -> [AppsAction] { i.map(\.action) }

    // MARK: actions

    @Test func onlyWhatTheTVCanDoFourAtMost() {
        let a = AppsActions()
        #expect(names(a.shown(all)) == [.sleep, .files, .screenshot, .input])
        #expect(a.shown(TVProfile()).isEmpty)                                    // unknown isn't yes
        #expect(names(a.shown(profile([.sleep, .cast], no: [.adb], ask: [.inputs]))) == [.sleep, .files, .clipboard])
        #expect(a.shown(profile([.sleep], down: [.cast])).map(\.ready) == [true, false, false])
        #expect(names(a.shown(all, lacks: [.files, .slideshow])) == [.sleep, .screenshot, .input, .settings])
    }

    @Test func whatIsBesideIsntRepeated() {
        #expect(names(AppsActions().shown(all, remote: [.input, .settings])) == [.sleep, .files, .screenshot, .clipboard])
        #expect(names(AppsActions().shown(all, cards: [.sleep])).contains(.sleep) == false)
        // what the person put here stays beside a mini app
        #expect(names(AppsActions(chosen: [.sleep]).shown(all, cards: [.sleep])) == [.sleep])
    }

    @Test func theEmptiedSetStaysEmptyAfterARestart() {
        let d = UserDefaults(suiteName: "apps-\(UUID().uuidString)")!
        #expect(AppsActions.load(d).chosen == nil)
        var a = AppsActions.load(d)
        for x in names(a.shown(all)) { a = a.removing(x, shown: a.shown(all)); a.save(d) }
        a = AppsActions.load(d)
        #expect(a.chosen == [] && a.shown(all).isEmpty)
        var f = there(all)
        f.actions = a
        #expect(AppsState.actions(f) == .actionsEmptied)
        #expect(AppsState.actionsEmptied.fixes == [.addAction, .usualActions])
        AppsActions().save(d)                                                     // "Restore the set"
        #expect(names(AppsActions.load(d).shown(all)) == [.sleep, .files, .screenshot, .input])
        d.set(["teleport"], forKey: "appsActions")                                // of a newer FlingPort
        #expect(AppsActions.load(d).chosen == nil)
        d.set(["sleep", "teleport", "sleep"], forKey: "appsActions")
        #expect(AppsActions.load(d).chosen == [.sleep])
    }

    @Test func changesKeepWhatThisTVCant() {
        let p = profile([.sleep, .cast, .inputs], no: [.adb])
        let a = AppsActions(chosen: [.sleep, .screenshot, .input])
        #expect(names(a.shown(p)) == [.sleep, .input])
        #expect(a.moving(.input, by: -1, shown: a.shown(p)).chosen == [.input, .screenshot, .sleep])
        #expect(a.moving(.sleep, by: -1, shown: a.shown(p)) == a)
        #expect(a.adding(.files, shown: a.shown(p)).chosen == [.sleep, .screenshot, .input, .files])
        #expect(a.offered(p, shown: a.shown(p)) == [.files, .clipboard, .slideshow])
        // the added one is seen even when hidden ones would fill the four
        let full = AppsActions(chosen: [.sleep, .screenshot, .apk, .optimize])
        #expect(names(full.adding(.input, shown: full.shown(p)).shown(all)).contains(.input))
    }

    // MARK: the one reason

    @Test func noTV() {
        var f = AppsFacts()
        let by: [(TVFindPhase, AppsState)] = [(.idle, .noTV), (.done, .noTV), (.searching, .searching), (.empty, .notFound),
                                             (.noNetwork, .noNetwork), (.noPermission, .noPermission), (.vpnBlocks, .vpn)]
        for (phase, want) in by { f.search = phase; #expect(AppsState.window(f) == want) }
        f.knownTVs = 2
        for (phase, _) in by { f.search = phase; #expect(AppsState.window(f) == .chooseTV) }
        #expect(AppsState.searching.fixes.first == .cancelFind && AppsState.notFound.fixes == [.find, .address])
        #expect(AppsState.noPermission.fixes.first == .network)
    }

    @Test func pairingAndSilence() {
        var f = there(TVProfile())
        #expect(AppsState.window(f) == nil)
        f.pairing = .offered
        #expect(AppsState.window(f) == .pair)
        f.link = .offline; f.silence = .off
        #expect(AppsState.window(f) == .away(.off))                               // it can't be paired now
        f.pairing = .code
        #expect(AppsState.window(f) == .code)                                     // under way: that is what the person does
        #expect(AppsState.away(.off).fixes == [.checkAgain, .wake, .otherTV])
        #expect(AppsState.away(.otherNetwork).fixes == [.checkAgain, .otherTV])
        #expect(AppsState.away(.notAllowed).fixes.first == .network)
    }

    @Test func oneReasonSilencesTheSections() {
        var f = AppsFacts()
        #expect(AppsState.window(f) != nil && AppsState.actions(f) == nil && AppsState.cards(f) == nil)
        f = there(profile([], no: TVOperation.allCases))
        #expect(AppsState.actions(f) == .noActions)
        f.cards = 0; f.cardsOn = 0
        #expect(AppsState.cards(f) == .noCards && AppsState.noCards.fixes == [.usualCards])
        f.link = .offline
        #expect(AppsState.actions(f) == nil && AppsState.cards(f) == nil)
        #expect(AppsState.waits([.state, .keys], .away(nil)) && AppsState.waits([.sleep], .noTV))
        #expect(!AppsState.waits([.wifi], .noTV) && !AppsState.waits([.keys], nil) && !AppsState.waits([.keys], .code))
    }

    @Test func emptySections() {
        var off = there(all)
        off.link = .offline
        #expect(off.shownActions.count == 4 && off.shownActions.allSatisfy { !$0.ready })
        off.hasTV = false
        #expect(off.shownActions.isEmpty)
        #expect(AppsState.actions(there(TVProfile())) == nil)                     // not known yet: nothing is claimed
        #expect(AppsState.actions(there(profile([], no: [.sleep, .cast, .inputs, .settings], ask: [.adb]))) == .actionsNeedADB)
        var f = there(all)
        #expect(AppsState.actions(f) == nil && AppsState.cards(f) == nil)
        f.cardsOn = 0
        #expect(AppsState.cards(f) == .cardsOff)
        f.showsCards = false                                                      // the block hidden in Settings
        #expect(AppsState.cards(f) == nil)
        f.onRemote = [.input]; f.actions = AppsActions(chosen: [.input])
        #expect(AppsState.actions(f) == nil)                                      // it is on the remote, not missing
    }

    @Test func theAppsChooser() {
        #expect(AppsState.chooser(.here, query: "", matches: 5) == nil)
        #expect(AppsState.chooser(.here, query: " zz ", matches: 0) == .nothingFound("zz"))
        #expect(AppsState.chooser(.failed, query: "you", matches: 1) == .listFailed)
        #expect(AppsState.chooser(.notAllowed, query: "", matches: 8)?.fixes == [.connect])
        #expect(AppsState.chooser(.unsupported, query: "", matches: 8)?.fixes == [.package])
        #expect(AppsState.chooser(.empty, query: "", matches: 0)?.fixes == [.readApps])
        #expect(AppsState.chooser(.reading, query: "", matches: 0) == nil)
    }

    @Test func whereTheListIs() {
        #expect(AppsList.of(own: 3, android: false, adb: false, consent: nil, listed: 0, reading: false) == .here)
        #expect(AppsList.of(own: 0, android: false, adb: false, consent: nil, listed: 0, reading: false) == .empty)
        #expect(AppsList.of(own: nil, android: false, adb: true, consent: true, listed: 0, reading: false) == .unsupported)
        #expect(AppsList.of(own: nil, android: true, adb: false, consent: true, listed: 0, reading: false) == .notAllowed)
        #expect(AppsList.of(own: nil, android: true, adb: true, consent: false, listed: 0, reading: false) == .here)      // a no isn't asked again
        #expect(AppsList.of(own: nil, android: true, adb: true, consent: true, listed: 0, reading: true) == .reading)
        #expect(AppsList.of(own: nil, android: true, adb: true, consent: true, listed: 0, reading: false) == .failed)
        #expect(AppsList.of(own: nil, android: true, adb: false, consent: nil, listed: 20, reading: false) == .here)
        #expect(AppsList.of(own: nil, android: true, adb: true, consent: nil, listed: 0, reading: false) == .declined)
    }

    @Test func everyEmptyPlaceHasAWayOn() {
        let states: [AppsState] = [.noTV, .searching, .notFound, .noNetwork, .noPermission, .vpn, .chooseTV, .pair, .contacting,
                                   .code, .checkingCode, .allow, .denied, .pairFailed, .away(nil), .actionsEmptied, .noActions, .actionsNeedADB,
                                   .noCards, .cardsOff, .noApps, .listNotAllowed, .listDeclined, .listEmpty, .listUnsupported, .listFailed, .nothingFound("x")]
        for s in states {
            #expect(!s.title.isEmpty && (s.isInPanel ? s.fixes.isEmpty : !s.fixes.isEmpty), "\(s)")
            #expect(Set(s.fixes.map(\.title)).count == s.fixes.count, "\(s)")
        }
    }

    // MARK: now

    @Test func oneSessionOneCard() {
        #expect(AppsNow.decide(casting: true, tvPlays: true, away: false) == .cast)
        #expect(AppsNow.decide(casting: false, tvPlays: true, away: false) == .tv)
        #expect(AppsNow.decide(casting: true, tvPlays: true, away: true) == .none)       // read before, not now
        #expect(AppsNow.decide(casting: false, tvPlays: true, away: false, onRemote: true) == .none)
        #expect(AppsNow.cardIsIdle(playing: false, away: false, ownCardShown: false) && AppsNow.cardIsIdle(playing: true, away: false, ownCardShown: true))
        #expect(!AppsNow.cardIsIdle(playing: true, away: false, ownCardShown: false) && AppsNow.cardIsIdle(playing: true, away: true, ownCardShown: false))
        #expect(AppsNow.isPage("Big Buck Bunny - YouTube", of: "Big Buck Bunny") && !AppsNow.isPage("Mail", of: "Big Buck Bunny"))
        #expect(!AppsNow.isPage("Mail", of: nil))
    }

    @MainActor @Test func factsOfTheApp() {
        let state = AppState(catt: nil, browsers: BrowserReader())
        #expect(AppsState.window(state.appsFacts(adb: nil, declined: false)) == .noTV)
        state.selectedDevice = DeviceInfo(ip: "192.0.2.20", name: "TV", model: "")
        #expect(state.appsPairing(declined: false) == .none)                      // whether it has the remote isn't known yet
        state.lastError = TVConnectionText.forgotten
        #expect(state.appsPairing(declined: true) == .offered)
    }
}
