// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Combine
import Foundation
import Testing
@testable import FlingKit

/// What FlingPort says each kind of TV can do (TVProfile.swift), and what is made of it.
@MainActor @Suite struct TVProfileTests {
    private let tv = DeviceInfo(ip: "192.0.2.9", name: "Den", model: "Demo")

    private func android(paired: Bool, port: Bool?, online: Bool? = true, model: String = "Demo", cast: Bool = true) async -> AppState {
        let s = TVBench.state(cast: cast)
        let tv = DeviceInfo(ip: self.tv.ip, name: self.tv.name, model: model)
        s.devices = [tv]
        s.selectedDevice = tv
        if let online {
            s.reach = { _, _ in online }
            await s.checkOnline(force: true); await s.checkOnline(force: true)
        }
        s.hasRemotePort = port.map { [tv.ip: $0] } ?? [:]
        s.applyTVRemote(paired: paired, isOn: nil, currentApp: nil)
        return s
    }

    private func net(_ kind: NetTVKind, _ state: NetTVHub.State = .ready, mac: String = "") -> AppState {
        let t = TVBench.net(kind, mac: mac), s = TVBench.state(net: [t])
        TVBench.choose(s, t.device, state)
        s.applyTVRemote(paired: state == .ready, isOn: nil, currentApp: nil)
        return s
    }

    private func answers(_ s: AppState, adb: String? = nil, _ ops: TVOperation...) -> [TVAnswer] {
        let p = s.tvProfile(adb: adb)
        return ops.map { p[$0] }
    }

    @Test func noTVNoAnswers() {
        let p = TVBench.state().tvProfile(adb: nil)
        #expect(TVOperation.allCases.allSatisfy { p[$0] == .unknown })
    }

    @Test func aPairedAndroidTV() async {
        let s = await android(paired: true, port: true)
        #expect(answers(s, .remote, .apps, .off, .sleep, .settings, .cast) == Array(repeating: .yes, count: 6))
        #expect(answers(s, .inputs, .channels) == [.unknown, .unknown], "nobody said it is a TV set")
        #expect(answers(s, .adb) == [.ask])
        #expect(answers(s, adb: tv.ip, .adb) == [.yes])
        #expect(answers(s, adb: "192.0.2.77", .adb) == [.ask], "ADB to another TV")
        #expect(s.hasKey(TVKey.input))
    }

    @Test func aBoxHasNoInputs() async {
        for model in ["Chromecast", "MIBOX4", "SHIELD Android TV", "onn. 4K", "MiTV-AYFR0"] {
            let s = await android(paired: true, port: true, model: model)
            #expect(answers(s, .inputs) == [.no] && !s.hasKey(TVKey.input), "\(model)")
            #expect(s.widgetCan?.keys.contains("INPUT") == false)
        }
        #expect(!TVBox.says("BRAVIA 4K") && !TVBox.says("Boxer"))
    }

    @Test func anUnpairedAndroidTVAsks() async {
        let s = await android(paired: false, port: true)
        #expect(answers(s, .remote, .apps, .off, .adb) == [.ask, .ask, .ask, .ask])
        #expect(answers(s, adb: tv.ip, .off, .settings, .remote) == [.yes, .yes, .ask], "ADB turns it off, the remote is to be paired")
        let away = await android(paired: false, port: true, online: false)
        #expect(answers(away, .remote, .cast, .adb) == [.down, .down, .down])
    }

    @Test func aPairedTVThatIsAway() async {
        let s = await android(paired: true, port: true, online: false)
        #expect(answers(s, .remote, .apps, .off, .media, .volume) == Array(repeating: .down, count: 5))
        #expect(answers(s, .on) == [.no], "its card isn't known: nothing to wake it with")
    }

    @Test func nothingKnownIsNotYes() async {
        let s = await android(paired: false, port: nil, online: nil)
        let p = s.tvProfile(adb: nil)
        #expect(!TVOperation.allCases.contains { p[$0] == .yes })
        #expect(p[.remote] == .unknown && p[.cast] == .unknown && p[.adb] == .unknown)
    }

    @Test func aChromecastWithoutARemote() async {
        let s = await android(paired: false, port: false, model: "Chromecast")
        #expect(answers(s, .remote, .apps, .off, .sleep, .settings, .inputs, .channels, .adb, .mute) == Array(repeating: .no, count: 9))
        #expect(answers(s, .cast) == [.yes])
        #expect(TVToolOffer(state: s, adb: nil).actions.isEmpty)
        #expect(TVBench.extras(s).neverTurnsOff)
        let bare = await android(paired: false, port: false, cast: false)
        #expect(answers(bare, .cast) == [.no], "no catt on this Mac")
    }

    /// Kind by kind: what is a certain "no" whatever the link, the rest follows it.
    @Test func theOtherMakers() {
        let no: [NetTVKind: Set<TVOperation>] = [
            .webos: [.adb], .roku: [.volume, .settings, .adb], .philips: [.apps, .settings, .cast, .adb], .viera: [.apps, .on, .adb],
            .kodi: [.apps, .off, .on, .sleep, .settings, .adb],
            .dlna: [.remote, .apps, .off, .on, .sleep, .settings, .adb, .inputs, .channels], .firetv: [.volume],
        ]
        for (kind, never) in no {
            let ready = net(kind).tvProfile(adb: nil), said = Set(TVOperation.allCases.filter { ready[$0] == .no })
            #expect(never.isSubset(of: said), "\(kind): \(never.subtracting(said))")
            for o in TVOperation.allCases where !said.contains(o) && o != .on { #expect(ready[o] == .yes, "\(kind) \(o)") }
            for o in said { #expect(net(kind, .denied).tvProfile(adb: nil)[o] == .no) }
        }
        #expect(answers(net(.webos, .waiting), .remote, .off) == [.ask, .ask])
        #expect(answers(net(.webos, .error), .remote) == [.ask], "no key of it kept: it would ask")
        #expect(answers(net(.roku, .error), .remote) == [.down])
        #expect(answers(net(.webos, mac: "aa:bb:cc:00:00:01"), .on) == [.unknown], "Wake-on-LAN: its own setting decides")
        #expect(answers(net(.webos), .on) == [.no])
        #expect(answers(net(.vizio, .error), .remote, .off, .volume) == [.ask, .ask, .no])
        #expect(answers(net(.bravia, .error), .remote) == [.ask])
        let vidaa = net(.vidaa, .error).tvProfile(adb: nil)
        #expect(TVOperation.allCases.allSatisfy { vidaa[$0] == .no })
    }

    @Test func aSamsungNotAllowedYet() {
        let sam = SamsungTV(ip: "192.0.2.40", name: "Hall", model: "Q", mac: "aa:bb:cc:00:00:01")
        let s = TVBench.state(samsung: [sam])
        s.selectedDevice = sam.device
        #expect(answers(s, .remote, .apps, .off, .inputs, .adb, .on) == [.ask, .ask, .ask, .ask, .no, .unknown])
    }

    // MARK: cards

    private func card(_ module: String, _ config: String = "{}") -> InstalledWidget {
        InstalledWidget(module: module, version: "1", permissions: [.keys], needsServer: false, hosts: [], config: config, height: 0, enabled: true)
    }

    @Test func aCardWithNothingToDoIsntShown() async {
        let keys = card("MMM-FlingPortKeys", #"{"keys":[{"steps":[{"key":"POWER"}]},{"steps":[{"launch":"https://www.youtube.com/"}]}]}"#)
        let sleep = card("MMM-FlingPortSleep"), other = card("MMM-Demo")
        let none = TVBench.state()
        #expect(!none.fits(keys, sleeping: false) && !none.fits(sleep, sleeping: true) && none.fits(other, sleeping: false))
        let kodi = net(.kodi)
        #expect(!kodi.fits(keys, sleeping: false) && !kodi.fits(sleep, sleeping: false))
        #expect(kodi.fits(card("MMM-FlingportKeys", #"{"keys":[{"steps":[{"key":"KEYCODE_HOME"}]}]}"#), sleeping: false), "the name it had")
        #expect(kodi.fits(card("MMM-FlingPortKeys", #"{"keys":[{"steps":[{"launch":"https://youtu.be/abc"}]}]}"#), sleeping: false))
        #expect(net(.roku).fits(keys, sleeping: false) && net(.roku).fits(sleep, sleeping: false))
        #expect(!net(.roku).fits(card("MMM-FlingPortKeys", #"{"keys":[{"steps":[{"volume":20}]}]}"#), sleeping: false))
        let unpaired = await android(paired: false, port: true)
        #expect(!unpaired.fits(sleep, sleeping: false) && unpaired.fits(sleep, sleeping: true), "a running timer can be cancelled")
        unpaired.adbTo = { "192.0.2.9" }
        #expect(unpaired.fits(sleep, sleeping: false))
        let one = { (name: String) in self.card("MMM-FlingPort" + name) }
        #expect(!net(.roku).fits(one("Volume"), sleeping: false) && net(.roku).fits(one("VolStep"), sleeping: false))
        #expect(!net(.dlna).fits(one("Channels"), sleeping: false) && kodi.fits(one("Home"), sleeping: false))
        #expect(kodi.fits(card("MMM-FlingPortFavorites", #"{"items":[{"url":"https://youtu.be/abc"}]}"#), sleeping: false))
        #expect(!kodi.fits(card("MMM-FlingPortFavorites", #"{"items":[{"url":"https://www.netflix.com/"}]}"#), sleeping: false))
        #expect(WidgetCan(keys: ["NEXT", "OK"]).object["keys"] as? [String] == ["CENTER", "DPAD_CENTER", "MEDIA_NEXT", "NEXT", "OK"], "as a config may spell them")
    }

    @Test func theFirstSet() {
        #expect(BundledWidget.startSet() == ["MMM-FlingPortKeys", "MMM-FlingPortSleep"])
        #expect(BundledWidget.startSet(agent: true, climate: true).suffix(2) == ["MMM-FlingPortClimate", "MMM-FlingPortAgent"])
    }

    @Test func aToolsLateAnswerIsNotForTheNextTV() async {
        var offer = TVToolOffer(actions: [.input], online: true, tv: "192.0.2.10")
        let p = ToolsWidgetProvider(changes: Empty().eraseToAnyPublisher(), offer: { offer }) { _ in offer.tv = "192.0.2.11"; return true }
        await #expect(throws: (any Error).self) { _ = try await p.widgetCall("run", ["action": "input"]) }
        _ = try? await p.widgetCall("run", ["action": "input"])
        #expect(!String(describing: (try? await p.widgetCall("get", [:])) ?? "").contains("192.0.2"))
    }

    // MARK: who a TV is

    @Test func idsDecideNotNamesOrAddresses() {
        let a = TVIdentity(macs: ["AA-BB-CC-00-00-01"], cast: "0a1b2c3d4e5f6071")
        #expect(a.same(TVIdentity(macs: ["aa:bb:cc:00:00:01"])) == true)
        #expect(a.same(TVIdentity(macs: ["aa:bb:cc:00:00:02"])) == false)
        #expect(a.same(TVIdentity(macs: ["aa:bb:cc:00:00:02"], cast: "0A1B2C3D-4E5F6071")) == true, "its other card")
        #expect(a.same(TVIdentity(serial: "x")) == nil && TVIdentity().same(TVIdentity()) == nil)
    }

    // MARK: power goes once

    @Test func aPowerKeyThatMayHaveArrivedIsFollowedByNothing() async {
        for (there, wakes) in [(true, 0), (false, 1)] {
            let s = net(.roku), hub = s.netTV!
            var woken = 0
            hub.wake = { _ in woken += 1; return true }
            hub.knock = { _ in there }
            hub.key(ATVKeyCode.power)                     // nobody at that address: the request itself fails
            await hub.flushSending("192.0.2.30")
            #expect(woken == wakes, "there: \(there)")
        }
    }

    @Test func offAsksWhoIsThere() async {
        let mine = TVBench.net(.viera, uuid: "uuid-a"), s = TVBench.state(net: [mine]), hub = s.netTV!
        TVBench.choose(s, mine.device)
        var asked = 0
        hub.whoIsThere = { _ in asked += 1; return TVBench.net(.viera, uuid: "uuid-b") }
        #expect(await !hub.turnOff())
        #expect(asked == 1 && hub.state == .ready, "nothing was sent, so nothing failed")
    }

    // MARK: checking the connection

    @Test func theCheckSaysWhereItEnds() async throws {
        let s = await android(paired: true, port: true)
        s.checkNetwork = { false }
        #expect(await s.checkConnection()?.trouble?.step == .network)
        s.checkNetwork = { true }
        s.reach = { _, _ in false }
        var c = try #require(await s.checkConnection())
        #expect(c.trouble?.step == .tv && c[.port] == .skipped && c.lines.count == 5)
        s.reach = { _, ports in ports != [6466] }
        c = try #require(await s.checkConnection())
        #expect(c[.tv] == .ok && c[.port] == .failed && c[.pairing] == .ok)
        s.reach = { _, _ in true }
        c = try #require(await s.checkConnection())
        #expect(c.trouble == nil && c[.adb] == .none)
        s.adbTo = { "192.0.2.9" }
        #expect(await s.checkConnection()?[.adb] == .ok)
        let new = await android(paired: false, port: true)
        new.checkNetwork = { true }
        #expect(await new.checkConnection()?.trouble?.step == .pairing)
        new.reach = { _, ports in ports != [6466] }
        #expect(await new.checkConnection()?.trouble == nil, "a Chromecast has no remote: nothing is wrong")
        #expect(await TVBench.state().checkConnection() == nil)
    }

    /// Only knocks: no link is opened, nothing is pressed or woken.
    @Test func theCheckTouchesNothing() async {
        for kind in [NetTVKind.webos, .roku, .philips, .firetv] {
            let s = net(kind, .error), hub = s.netTV!
            var woken = 0
            hub.wake = { _ in woken += 1; return true }
            s.checkNetwork = { true }
            let line = s.lastError
            _ = await s.checkConnection()
            #expect(woken == 0 && hub.lastSent == nil && hub.state == .error && s.lastError == line)
        }
    }
}
