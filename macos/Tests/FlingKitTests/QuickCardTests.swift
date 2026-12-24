// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation
import Testing
@testable import FlingKit

/// "Quick keys" and "Favourites" drawn by the app keep the rules of the mini apps' pages.
@MainActor
struct QuickCardTests {
    private final class TV: WidgetTV {
        var state = WidgetState(), did: [String] = [], fails = false
        func widgetState() -> WidgetState { state }
        private func go(_ s: String) throws { if fails { throw WidgetError("The TV didn't get it.") }; did.append(s) }
        func widgetKey(_ code: Int32) async throws { try go("key \(code)") }
        func widgetVolume(_ percent: Int) async throws { try go("volume \(percent)") }
        func widgetLaunch(_ url: URL) async throws { try go("launch \(url.absoluteString)") }
    }
    private func card(_ module: String, _ config: String, _ tv: TV, hosts: [String] = [], file: URL? = nil) -> QuickCard {
        let w = InstalledWidget(module: "MMM-FlingPort" + module, version: "1.0.0", permissions: [.state, .keys, .volume, .launch], needsServer: false,
                                hosts: hosts, config: config, height: 0, enabled: true)
        let b = WidgetBridge(widget: w, store: WidgetKV(file: file ?? FakeModule.tempFolder().appendingPathComponent("s.json")), tv: tv)
        b.active = true
        let q = QuickCard(bridge: b)
        q.take(tv.state)
        return q
    }
    private func box(_ name: String = "Box", launch: WidgetCan.Launch = .yes) -> TV {
        let tv = TV()
        tv.state.tvName = name; tv.state.tvID = name; tv.state.tvMark = "mark of " + name; tv.state.online = true; tv.state.volume = 40
        tv.state.can = WidgetCan(keys: ["HOME", "PLAY_PAUSE"], volume: true, launch: launch)
        return tv
    }

    /// 1.1.1: "Favourites" comes with a YouTube tile of its own, and "Quick keys" with a YouTube key: one card showed YouTube twice.
    @Test func aKeyThatAFavouritesTileRepeatsStepsAside() {
        let tv = box()
        let keys = card("Keys", #"{"keys":[{"name":"MOVIE","icon":"film","steps":[{"launch":"https://www.youtube.com/"}]},{"name":"PAUSE","icon":"play","steps":[{"key":"PLAY_PAUSE"}]},{"name":"Evening","steps":[{"launch":"https://www.youtube.com/"},{"volume":25}]}]}"#, tv)
        let tiles = card("Favorites", #"{"items":[{"name":"YouTube","url":"https://www.youtube.com/"},{"name":"A film","url":"https://www.youtube.com/watch?v=aqz-KE-bpKQ"}]}"#, tv).links
        #expect(keys.shown.map(\.name) == ["MOVIE", "PAUSE", "Evening"], "alone, the card keeps its key")
        #expect(keys.shown(beside: tiles).map(\.name) == ["PAUSE", "Evening"], "the tile opens the same app: one YouTube; a key of several steps stays")
        let film = card("Favorites", #"{"items":[{"name":"A film","url":"https://www.youtube.com/watch?v=aqz-KE-bpKQ"},{"name":"A site","url":"https://example.org/"}]}"#, tv).links
        #expect(keys.shown(beside: film).map(\.name) == ["MOVIE", "PAUSE", "Evening"], "a film or a site is not the app")
        let late = (0..<12).map { #"{"name":"S\#($0)","url":"https://example.org/\#($0)"}"# } + [#"{"name":"YouTube","url":"https://www.youtube.com/"}"#]
        let far = card("Favorites", "{\"items\":[\(late.joined(separator: ","))]}", tv).links
        #expect(keys.shown(beside: far).map(\.name) == ["MOVIE", "PAUSE", "Evening"], "only the tiles that are drawn count: the first twelve")
    }

    @Test func stepsGoInOrderAndWhatCantWorkIsPassedOver() async throws {
        let tv = box()
        let q = card("Keys", #"{"keys":[{"name":"Кино","icon":"film","steps":[{"launch":"https://www.youtube.com/"},{"wait":1},{"key":"POWER"},{"volume":25}]},{"name":"X","steps":[{"key":"POWER"}]}]}"#, tv)
        #expect(q.shown.map(\.name) == ["Кино"])
        await q.press(try #require(q.shown.first))
        #expect(tv.did == ["launch https://www.youtube.com/", "volume 25"] && q.line == nil && !q.busy)
    }

    @Test func quietGoesBackToTheOldLevelOfTheSameTV() async throws {
        let tv = box(), config = #"{"keys":[{"name":"QUIET","icon":"moon","steps":[{"quiet":10}]}]}"#, file = FakeModule.tempFolder().appendingPathComponent("s.json")
        let q = card("Keys", config, tv, file: file), k = try #require(q.shown.first)
        await q.press(k)
        #expect(q.before == 40)
        tv.state.tvID = "the sign of another run"
        let later = card("Keys", config, tv, file: file)
        for _ in 0..<100 where later.before == nil { try? await Task.sleep(for: .milliseconds(5)) }
        #expect(later.before == 40, "also after a restart")
        tv.state.tvID = "Box"
        await q.press(k)
        #expect(tv.did == ["volume 10", "volume 40"] && q.before == nil)
        await q.press(k)
        tv.state.tvName = "Other"; tv.state.tvID = "Other"; tv.state.tvMark = "another"
        q.take(tv.state)
        for _ in 0..<100 where q.before != nil { try? await Task.sleep(for: .milliseconds(5)) }
        #expect(q.before == nil, "another TV doesn't get this one's level")
    }

    @Test func aPressThatDidNotArriveCanBeRepeated() async throws {
        let tv = box(), q = card("Keys", #"{"keys":[{"name":"HOME","steps":[{"key":"HOME"}]}]}"#, tv)
        tv.fails = true
        await q.press(try #require(q.shown.first))
        #expect(q.canRepeat && q.line?.key == "AGAIN")
        tv.fails = false
        await q.repeatLast()
        #expect(tv.did == ["key 3"] && !q.canRepeat && q.line == nil)
    }

    @Test func noPressForAnotherTV() async throws {
        let tv = box(), q = card("Keys", #"{"keys":[{"name":"HOME","steps":[{"key":"HOME"}]}]}"#, tv)
        tv.state.tvID = "Other"                              // chosen since the card was drawn
        await q.press(try #require(q.shown.first))
        #expect(tv.did.isEmpty && q.line?.key == "SWITCHED")
    }

    @Test func aTVThatIsAwayIsSaidOnce() {
        let tv = box()
        tv.state.online = false
        #expect(card("Keys", "{}", tv).line?.key == "AWAY" && card("Keys", "{}", tv).away)
        tv.state.told = true
        #expect(card("Keys", "{}", tv).line == nil)
    }

    @Test func linksAreHttpsAndOncePerPlace() async {
        let tv = box()
        let q = card("Favorites", ##"{"items":[{"name":"A","url":"https://www.netflix.com/","color":"#8a0f12"},{"url":"https://netflix.com"},{"url":"http://a.example/"},{"name":"V","url":"https://youtu.be/aqz-KE-bpKQ","color":"red"}]}"##, tv)
        #expect(q.links.map(\.name) == ["A", "V"] && q.links[0].color == "#8a0f12" && q.links[1].color == nil && q.links[1].video == "aqz-KE-bpKQ")
        #expect(q.blocked == [QuickCard.pictures] && !q.showsPictures, "no picture is fetched unasked")
        tv.fails = true
        await q.open(q.links[0])
        #expect(q.line == QuickCard.Said(key: "FAILED", name: "A"))
        #expect(card("Favorites", "{}", tv).line?.key == "EMPTY")
    }

    /// The first keys are the module's own (MMM-FlingPortKeys.js, defaults).
    @Test func withoutSettingsTheModulesKeys() {
        let unset = card("Keys", "{}", box()).keys
        #expect(unset.map(\.name) == ["MOVIE", "PAUSE", "HOME"])
        #expect(!unset.flatMap(\.steps).contains { $0["volume"] != nil }, "a starting key leaves the volume alone, as the module's does")
        #expect(card("Keys", #"{"keys":[]}"#, box()).keys.isEmpty)
    }

    @Test func oneCardTwoEntriesNoPage() {
        #expect(CardGroup.drawn.isSuperset(of: CardGroup.allNative) && CardGroup.drawn.contains("MMM-FlingPortKeys"))
        #expect(!CardGroup.allNative.contains("MMM-FlingPortKeys"), "each keeps its settings")
    }
}
