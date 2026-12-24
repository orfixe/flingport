// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation
import Testing
@testable import FlingKit

/// Port: why a TV is silent, from the Mac's own cards and routes (TVSilence.swift), as on the PC.
@Suite struct TVSilenceTests {
    private func card(_ name: String, _ ip: String, _ mask: String = "255.255.255.0") -> LocalNet.Card {
        LocalNet.Card(name: name, index: 4, ip: LocalNet.number(ip)!, mask: LocalNet.number(mask)!)
    }

    @Test func whatTheMacsNetworkSays() {
        let wifi = card("en0", "192.0.2.10"), other = card("feth1", "203.0.113.2")
        let tun = ["10.8.0.2"]
        let cases: [([LocalNet.Card], [String], String, String, TVSilence?)] = [
            ([], [], "", "192.0.2.1", .noNetwork),
            ([other], [], "203.0.113.2", "192.0.2.1", .noNetwork),             // a VPN's own card only
            ([wifi], [], "192.0.2.10", "198.51.100.1", .otherNetwork),
            ([wifi], tun, "10.8.0.2", "192.0.2.1", .vpn),
            ([wifi], tun, "", "192.0.2.1", .vpn),                              // lets nothing past itself
            ([wifi], tun, "192.0.2.10", "192.0.2.1", .off),                    // a VPN that leaves the home network alone
            ([wifi], [], "192.0.2.10", "192.0.2.1", .off),
            ([wifi, card("en7", "192.0.2.11")], [], "192.0.2.11", "192.0.2.1", .off),
            ([wifi], [], "", "192.0.2.1", .off),
            ([card("en0", "10.1.2.3", "255.255.0.0")], [], "10.1.2.3", "10.1.9.9", .off),      // a wider network
            ([wifi], [], "192.0.2.10", "100.100.1.1", nil),
            ([wifi], [], "192.0.2.10", "tv.local", nil),
            ([wifi], [], "192.0.2.10", "198.18.0.7", nil),
        ]
        for (cards, tunnels, from, ip, want) in cases {
            let got = TVSilence.why(ip, cards: cards, tunnels: tunnels, route: { _ in from }, tailnet: { Tailnet.isTailnetIP($0) })
            #expect(got == want, "\(ip) from \(from)")
        }
        #expect(TVSilence.why("192.0.2.1", cards: [wifi], tunnels: [], route: { _ in "" }, tailnet: { _ in true }) == nil)
    }

    private struct Quiet: ProcessRunning {
        func run(_ executable: String, _ args: [String]) throws -> String { "" }
    }

    @MainActor private func silent() -> (AppState, String) {
        let state = AppState(catt: nil, browsers: BrowserReader(runner: Quiet()))
        let tv = DeviceInfo(ip: "192.0.2.44", name: "Living room", model: "")
        state.devices = [tv]
        state.selectedDevice = tv
        state.reach = { _, _ in false }
        state.networkDenied = { _ in false }
        return (state, tv.ip)
    }

    @MainActor @Test func itIsSaidOnlyWhileTheTVIsSilent() async {
        for why in [TVSilence.noNetwork, .otherNetwork, .vpn, .off] {
            let (state, ip) = silent()
            state.silenceOf = { _ in why }
            state.lastError = NetTVText.noAnswer
            await state.checkOnline(force: true)
            #expect(state.silence(of: ip) == nil, "one miss says nothing yet")
            await state.checkOnline(force: true)
            #expect(state.silence(of: ip) == why)
            #expect(state.lastError == why.text, "not \"off or on another network\" any more")
            #expect(state.errorFix == .retry)
            state.reach = { _, _ in true }
            await state.checkOnline(force: true)
            #expect(state.silence(of: ip) == nil)
        }
        let (state, ip) = silent()
        state.silenceOf = { _ in nil }                             // can't tell: the usual line stays
        state.lastError = SamsungText.noAnswer
        await state.checkOnline(force: true)
        await state.checkOnline(force: true)
        #expect(state.tvOnline[ip] == false && state.silence(of: ip) == nil && state.lastError == SamsungText.noAnswer)
    }

    @MainActor @Test func macOSKeepingFlingPortOffTheNetworkIsNotATVTurnedOff() async {
        let (state, ip) = silent()
        state.silenceOf = { _ in .off }
        state.networkDenied = { _ in true }
        await state.checkOnline(force: true)
        await state.checkOnline(force: true)
        for _ in 0..<100 where state.silence(of: ip) != .notAllowed { try? await Task.sleep(for: .milliseconds(20)) }
        #expect(state.silence(of: ip) == .notAllowed)
        state.lastError = "Clipboard is empty"
        await state.checkOnline(force: true)
        #expect(state.lastError == "Clipboard is empty", "another matter stays")
    }

    @Test func wakingIsOfferedOnlyWhereItCanHelp() {
        #expect(TVSilence.allCases.filter(\.canWake) == [.off])
    }

    /// Read from the sources next to this file: the tables are in the app, which the tests can't import.
    @Test func everyReasonInEveryLanguage() async throws {
        let app = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()
            .deletingLastPathComponent().appendingPathComponent("Sources/Fling")
        let packs = try String(contentsOf: app.appendingPathComponent("ExtraL10n.swift"), encoding: .utf8)
        let languages = packs.components(separatedBy: ": [String: String] = [").count - 1
        #expect(languages >= 29)
        var russian = ""
        for name in ["L10nConnection.swift", "TVPicker.swift"] {
            russian += try String(contentsOf: app.appendingPathComponent(name), encoding: .utf8)
        }
        #expect(russian.contains("TVFindText.noNetwork: ") && russian.contains("TVFindText.vpnBlocks: ") && russian.contains("TVFindText.noPermission: "))
        #expect(TVSilence.vpn.text != TVFindText.vpnBlocks, "a silent TV may just be off")
        for why in TVSilence.allCases {
            let said = await aside(Aside.counting) { packs.components(separatedBy: "\"\(why.text)\": ").count - 1 }
            #expect(said == languages, "\(why)")
            if [.otherNetwork, .vpn, .off].contains(why) { #expect(russian.contains("\"\(why.text)\":"), "\(why)") }
        }
    }
}
