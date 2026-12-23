// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Testing
import Foundation
@testable import FlingKit

/// Port: "Add TV by IP…" checks the address the way the PC does (IPv4 only).
struct NetTVAddTests {
    @Test func ipv4() {
        #expect(AppState.isIPv4("192.0.2.10"))
        #expect(AppState.isIPv4("0.0.0.0"))
        #expect(AppState.isIPv4("255.255.255.255"))
        #expect(!AppState.isIPv4("192.0.2.256"))
        #expect(!AppState.isIPv4("192.0.2"))
        #expect(!AppState.isIPv4("192.0.2.1.5"))
        #expect(!AppState.isIPv4("192..2.1"))
        #expect(!AppState.isIPv4("tv.local"))
        #expect(!AppState.isIPv4("192.0.2.1 "))
        #expect(!AppState.isIPv4("١٩٢.0.2.1"))          // Arabic-Indic digits are digits, not ASCII
    }

    @Test func nothingThereLine() {
        let line = NetTVText.nothingAt("192.0.2.7")
        #expect(line.contains("answers at 192.0.2.7."))
        // "Add TV by IP…" also finds these (NetTVHub.identify), so the line names them too
        for name in ["Samsung", "LG", "Roku", "Philips", "Panasonic", "Kodi", "Fire TV", "DLNA"] {
            #expect(line.contains(name), "\(name) missing")
        }
        // the Russian pattern in Fling/NetTVL10n.swift is written against this exact wording
        #expect(line.hasPrefix("No Samsung, LG, Roku, Philips, Panasonic, Kodi, Fire TV or DLNA renderer answers at 192.0.2.7."))
    }

    @MainActor @Test func forgetDropsTheTV() {
        let d = UserDefaults(suiteName: "nettv-forget-\(UUID().uuidString)")!
        let hub = NetTVHub(defaults: d)
        hub.media = MediaTVDriver(defaults: d, logins: MemoryKodiLogins(), locateADB: { nil })
        hub.forget(ip: "192.0.2.20")                     // unknown: nothing happens
        #expect(hub.known.isEmpty)
    }
}

/// A TV's address as typed by hand (PC parse_ip, 4e95b4d).
@Suite struct TVAddressTypedTests {
    @Test func test_typed_forms() {
        for (typed, want) in [("192.168.1.50", "192.168.1.50"), (" 192.168.1.50 ", "192.168.1.50"),
                              ("192,168,1,50", "192.168.1.50"), ("192.168.001.010", "192.168.1.10"),
                              ("10. 0. 0. 7", "10.0.0.7")] {
            let r = AppState.parseTVAddress(typed)
            #expect(r.ip == want && r.why == nil, "\(typed)")
        }
    }

    @Test func test_not_an_address() {
        for typed in ["", "192.168.1", "192.168.1.256", "tv.local", "192.168.1.50:8009", "١٩٢.١.١.١", "1.2.3.0004"] {
            let r = AppState.parseTVAddress(typed)
            #expect(r.ip == nil && r.why == NetTVText.notAnIP, "\(typed)")
        }
    }

    @Test func test_never_a_tvs_address() {
        for typed in ["0.0.0.0", "127.0.0.1", "239.255.255.250", "192.168.1.255", "192.168.1.0", "255.255.255.255"] {
            let r = AppState.parseTVAddress(typed)
            #expect(r.ip == nil && r.why == NetTVText.noSuchTVAddress, "\(typed)")
        }
    }

    @Test func test_this_macs_own_address() {
        let r = AppState.parseTVAddress("192.168.77.248", own: ["127.0.0.1", "192.168.77.248"])
        #expect(r.ip == nil && r.why == NetTVText.ownAddress)
        #expect(AppState.parseTVAddress("192.168.77.121", own: ["192.168.77.248"]).ip == "192.168.77.121")
    }
}

/// Port: makers whose remote isn't finished on the Mac are not looked for (NetTVHub.unfinished).
struct UnfinishedBrandsTests {
    @Test func notLookedForUntilTheyCanBePaired() async {
        #expect(NetTVHub.unfinished == [.vizio, .bravia, .vidaa])
        // nothing answers at a documentation address: no maker is made up from silence or a refusal
        #expect(await NetTVHub.identify(ip: "192.0.2.77", ssdp: []) == nil)
        // the line under "Add TV by IP…" names only what is looked for
        let line = NetTVText.nothingAt("192.0.2.7")
        for name in ["Vizio", "Bravia", "VIDAA"] { #expect(!line.contains(name), "\(name)") }
    }
}
