// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Testing
import Foundation
@testable import FlingKit

@Suite struct TVMACBookTests {
    @Test func parsesARP() {
        #expect(TVMACBook.parseARP("? (192.168.50.238) at a4:83:e7:1:2:3 on en0 ifscope [ethernet]") == "a4:83:e7:01:02:03")
        #expect(TVMACBook.parseARP("? (192.168.50.238) at (incomplete) on en0 ifscope [ethernet]") == nil)
        #expect(TVMACBook.parseARP("192.168.50.238 (192.168.50.238) -- no entry") == nil)
        #expect(TVMACBook.parseARP("? (192.168.50.255) at ff:ff:ff:ff:ff:ff on en0") == nil)
    }

    @Test func remembersPerAddress() {
        let d = UserDefaults(suiteName: "tvmac-\(UUID().uuidString)")!
        let book = TVMACBook(defaults: d)
        book.set("a4:83:e7:01:02:03", for: "10.0.0.2")
        #expect(book.mac(for: "10.0.0.2") == "a4:83:e7:01:02:03")
        #expect(book.mac(for: "10.0.0.3") == nil)
    }
}
