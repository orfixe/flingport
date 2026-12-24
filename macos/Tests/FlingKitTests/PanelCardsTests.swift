// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation
import Testing
@testable import FlingKit

/// A mini app that only repeats what the panel shows isn't there (PanelCards.covered).
@MainActor @Suite struct PanelCardsTests {
    private let volume = "MMM-FlingPortVolume"
    private var noVolume: PanelLayout { PanelLayout.standard.toggling("volume") }
    private func covered(_ p: PanelNow) -> Set<String> { PanelCards.covered(p) }

    @Test func theVolumeRow() {
        #expect(covered(PanelNow(layout: .standard)).contains(volume))
        #expect(!covered(PanelNow(layout: noVolume)).contains(volume), "taken off by the person")
        #expect(!covered(PanelNow(layout: .standard, paired: false)).contains(volume), "no remote, no row")
        #expect(!covered(PanelNow(layout: .standard, blocks: ["tv", "modes"])).contains(volume), "not on this TV")
        #expect(covered(PanelNow(layout: noVolume, casting: true)).contains(volume), "the row under what is cast")
        #expect(covered(PanelNow(layout: noVolume, paired: false, castRow: true)).contains(volume))
        #expect(!covered(PanelNow(layout: noVolume.toggling("cast"), casting: true, castRow: true)).contains(volume))
    }

    /// A whole card for "Back": gone, whatever is on the panel.
    @Test func cardsOfOneKeyAreGone() {
        let one = Set(["Back", "Home", "Play", "Mute", "VolStep", "Source", "Info", "Channels"].map { "MMM-FlingPort" + $0 })
        for p in [PanelNow(layout: .standard), PanelNow(layout: noVolume.toggling("modes")), PanelNow(layout: .standard, paired: false)] {
            #expect(one.isSubset(of: covered(p)))
        }
        #expect(PanelCards.isOneKey("MMM-FlingportBack"), "its name up to 0.13.4")
        #expect(!PanelCards.isOneKey("MMM-FlingPortKeys") && !PanelCards.isOneKey("weather"))
    }

    @Test func nothingElseIsTouched() {
        let own = ["Keys", "Sleep", "Favorites", "Climate", "Dim", "Agent", "Tools", "Break", "About"].map { "MMM-FlingPort" + $0 }
        #expect(covered(PanelNow(layout: .standard, casting: true, castRow: true, ownNow: true)).isDisjoint(with: own + ["weather"]))
    }

    @Test func whichKeysThePanelHas() {
        let p = PanelNow(layout: .standard), media = PanelNow(layout: .preset("media"))
        for k in [ATVKeyCode.home, ATVKeyCode.back, ATVKeyCode.mediaPlayPause, TVKey.input, TVKey.channelUp, ATVKeyCode.volumeUp] { #expect(p.has(key: k)) }
        #expect(!PanelNow(layout: .standard, pages: [.dpad, .touch]).has(key: TVKey.input), "a TV without number keys")
        #expect(!PanelNow(layout: PanelLayout.standard.toggling("modes")).has(key: ATVKeyCode.home))
        #expect(media.layout.onlyMode == nil || !media.has(key: TVKey.input), "one page alone")
    }

    // MARK: "Quick keys"

    private func keys(_ steps: String...) -> InstalledWidget { card(steps.map { ("K", $0) }) }
    /// The keys the card comes with, by their names there.
    private func stock(_ steps: String...) -> InstalledWidget {
        card(steps.map { ([youtube: "YouTube", pause: "PAUSE", quiet: "QUIET"][$0] ?? "MOVIE", $0) })
    }
    private func card(_ all: [(name: String, steps: String)]) -> InstalledWidget {
        InstalledWidget(module: BundledWidget.keysModule, version: "1.0.0", permissions: [.keys, .volume, .launch, .state], needsServer: false, hosts: [],
                        config: #"{"keys":["# + all.map { "{\"name\":\"" + $0.name + "\",\"steps\":[" + $0.steps + "]}" }.joined(separator: ",") + "]}", height: 0, enabled: true)
    }
    private let youtube = #"{"launch":"https://www.youtube.com/"}"#, pause = #"{"key":"PLAY_PAUSE"}"#, quiet = #"{"quiet":10}"#
    private let tile: Set<String> = ["com.google.android.youtube.tv"]
    private let can = WidgetCan(keys: ["PLAY_PAUSE", "GUIDE", "HOME"], volume: true, launch: .yes)

    @Test func theStartingSetGoesWhenThePanelHasAllOfIt() {
        let w = stock(youtube, pause, quiet)
        #expect(PanelCards.repeats(w, PanelNow(layout: .standard, apps: tile)))
        // fewer than two keys that aren't on the panel: no card for one key
        #expect(PanelCards.repeats(w, PanelNow(layout: .standard)), "YouTube alone")
        #expect(PanelCards.repeats(w, PanelNow(layout: noVolume, apps: tile)), "the quiet key alone")
        #expect(!PanelCards.repeats(w, PanelNow(layout: noVolume)))
        #expect(PanelCards.repeats(w, PanelNow(layout: noVolume), can: WidgetCan(keys: ["PLAY_PAUSE"], volume: true, launch: .no)), "a TV that opens nothing")
        #expect(!PanelCards.repeats(keys(pause), PanelNow(layout: .standard, apps: tile)), "the person's own key stays, also when the panel has it")
        #expect(!PanelCards.repeats(keys(youtube, #"{"launch":"https://www.youtube.com/watch?v=aqz-KE-bpKQ"}"#), PanelNow(layout: .standard, apps: tile)), "a film of the person's own")
        #expect(!PanelCards.repeats(keys(youtube + "," + pause), PanelNow(layout: .standard, apps: tile)), "two steps in one press")
        #expect(!PanelCards.repeats(keys(), PanelNow(layout: .standard, apps: tile)))
    }

    /// The starting key's name with another step is the person's key, and so is the starting step under another name.
    @Test func aChangedStartingKeyIsThePersonsOwn() {
        let p = PanelNow(layout: .standard, apps: tile), power = #"{"key":"POWER"}"#
        #expect(PanelCards.repeats(card([("HOME", #"{"key":"HOME"}"#)]), p))
        #expect(!PanelCards.repeats(card([("HOME", power)]), p))
        #expect(!PanelCards.repeats(card([("PAUSE", pause), ("QUIET", #"{"quiet":25}"#)]), p))
        #expect(!PanelCards.repeats(card([("Films", youtube)]), p))
    }

    @Test func onlyTheRepeatsLeaveTheCard() {
        let p = PanelNow(layout: .standard), t = PanelCards.trimmed(can, for: stock(youtube, pause, quiet), p)
        #expect(t.launch == .yes && !t.volume && !t.keys.contains("PLAY_PAUSE"))
        // a key of several steps keeps them all
        let film = PanelCards.trimmed(can, for: stock(youtube + #",{"volume":25}"#, pause), p)
        #expect(film.volume && !film.keys.contains("PLAY_PAUSE"))
        // the person's own keys: all they do stays; what no key of the card does is of no matter
        let own = PanelCards.trimmed(can, for: keys(pause, quiet), p)
        #expect(own.volume && own.launch == .yes && own.keys.contains("PLAY_PAUSE"))
        // one own key beside the starting ones: it stays, their repeats go
        let mixed = PanelCards.trimmed(can, for: card([("PAUSE", pause), ("Home", #"{"key":"HOME"}"#)]), p)
        #expect(mixed.keys.contains("HOME") && !mixed.keys.contains("PLAY_PAUSE"))
        #expect(PanelCards.trimmed(can, for: keys(youtube + "," + pause), p).keys.contains("PLAY_PAUSE"))
        #expect(PanelCards.trimmed(can, for: keys(pause, quiet), PanelNow(layout: noVolume.toggling("modes"))) == can)
    }

    @Test func fromTheRealTV() async {
        let roku = TVBench.net(.roku), s = TVBench.state(net: [roku])
        TVBench.choose(s, roku.device)
        s.applyTVRemote(paired: true, isOn: nil, currentApp: nil)
        let now = s.panelNow(layout: .standard, ownNow: false)
        #expect(now.pages == Set(s.remotePages) && now.paired && !now.casting && !now.castRow)
        #expect(now.blocks.contains("volume") == s.remoteShows("volume"))
    }

    // MARK: the cards

    private func add(_ name: String, to c: WidgetCenter) throws {
        c.install(try WidgetPackage.read(folder: OwnCardsTests.modules.appendingPathComponent(name)), hosts: [])
    }

    @Test func aSavedCardStaysAndComesBack() throws {
        let root = FakeModule.tempFolder(), c = WidgetCenter(library: WidgetLibrary(root: root))
        for n in ["MMM-FlingPortVolume", "MMM-FlingPortKeys"] { try add(n, to: c) }
        c.setCovered(PanelCards.covered(PanelNow(layout: .standard)))
        #expect(c.shown.map(\.module) == ["MMM-FlingPortKeys"])
        #expect(c.widgets.count == 2 && c.widgets[0].enabled && WidgetLibrary(root: root).widgets.count == 2)
        c.setIdle("MMM-FlingPortVolume", false)                       // the TV takes a level: still a repeat
        c.move("MMM-FlingPortVolume", by: 1)
        #expect(c.shown.map(\.module) == ["MMM-FlingPortKeys"])
        c.setCovered(PanelCards.covered(PanelNow(layout: noVolume)))
        #expect(c.shown.map(\.module) == ["MMM-FlingPortKeys", "MMM-FlingPortVolume"])
    }

    @Test func aHiddenCardHasNoPage() throws {
        let c = WidgetCenter(library: WidgetLibrary(root: FakeModule.tempFolder())), id = "MMM-FlingPortVolume"
        c.setCovered([volume])
        c.setVisible(true)
        try add(id, to: c)
        #expect(!c.hasRunner(id) && !c.hasPage(id), "added while covered")
        c.setCovered([])
        #expect(c.hasRunner(id))
        c.setCovered([volume])
        #expect(!c.hasRunner(id) && !c.hasPage(id), "and dropped again")
        c.setHeight(id, 100)
        #expect(!c.hasRunner(id), "a changed setting makes none")
        #expect(c.shown.isEmpty, "nothing for the side window to open for")
    }

    @Test func notOfferedWhileThePanelHasIt() {
        let all = ["MMM-FlingPortVolume", "MMM-FlingPortKeys", "MMM-FlingPortHome", "MMM-Clock"]
        func offered(_ l: PanelLayout) -> [String] {
            BundledWidget.offered(all, installed: [], catalog: [:], covered: PanelCards.covered(PanelNow(layout: l)))
        }
        #expect(offered(.standard) == ["MMM-FlingPortKeys", "MMM-Clock"])
        #expect(offered(noVolume.toggling("modes")) == ["MMM-FlingPortVolume", "MMM-FlingPortKeys", "MMM-Clock"], "never a card of one key")
    }
}
