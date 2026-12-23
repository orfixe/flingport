// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Testing
import Foundation
@testable import FlingKit

@Suite struct TVMACBookTests {
    @Test func parsesARP() {
        #expect(TVMACBook.parseARP("? (192.168.77.238) at a4:83:e7:1:2:3 on en0 ifscope [ethernet]") == "a4:83:e7:01:02:03")
        #expect(TVMACBook.parseARP("? (192.168.77.238) at (incomplete) on en0 ifscope [ethernet]") == nil)
        #expect(TVMACBook.parseARP("192.168.77.238 (192.168.77.238) -- no entry") == nil)
        #expect(TVMACBook.parseARP("? (192.168.77.255) at ff:ff:ff:ff:ff:ff on en0") == nil)
    }

    @Test func firstRealMAC() {
        #expect(TVMACBook.firstMAC("4C:24:CE:01:02:03\n") == "4c:24:ce:01:02:03")
        #expect(TVMACBook.firstMAC("02:00:00:00:00:00\n00:11:22:33:44:55") == "00:11:22:33:44:55")
        #expect(TVMACBook.firstMAC("cat: no such file") == nil)
    }

    /// A box on the cable: its Wi-Fi card is there too, but asleep.
    @Test func theCardInUseIsLearnt() throws {
        let net = FileManager.default.temporaryDirectory.appendingPathComponent("tvnet-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: net) }
        func card(_ name: String, _ mac: String, _ state: String) throws {
            let d = net.appendingPathComponent(name)
            try FileManager.default.createDirectory(at: d, withIntermediateDirectories: true)
            try (mac + "\n").write(to: d.appendingPathComponent("address"), atomically: true, encoding: .utf8)
            try (state + "\n").write(to: d.appendingPathComponent("operstate"), atomically: true, encoding: .utf8)
        }
        func learnt() throws -> String? {
            TVMACBook.firstMAC(try SystemProcessRunner().run("/bin/sh", ["-c", TVMACBook.cardsCommand(net.path)], timeout: 5).stdout)
        }
        try card("wlan0", "00:11:22:33:44:01", "down")
        #expect(try learnt() == "00:11:22:33:44:01", "neither says it is up: as before")
        try card("eth0", "00:11:22:33:44:02", "up")
        #expect(try learnt() == "00:11:22:33:44:02")
        try card("wlan0", "00:11:22:33:44:01", "up")
        try card("eth0", "00:11:22:33:44:02", "down")
        #expect(try learnt() == "00:11:22:33:44:01")
    }

    @Test func remembersPerAddress() {
        let d = UserDefaults(suiteName: "tvmac-\(UUID().uuidString)")!
        let book = TVMACBook(defaults: d)
        book.set("a4:83:e7:01:02:03", for: "10.0.0.2")
        #expect(book.mac(for: "10.0.0.2") == "a4:83:e7:01:02:03")
        #expect(book.mac(for: "10.0.0.3") == nil)
    }
}
