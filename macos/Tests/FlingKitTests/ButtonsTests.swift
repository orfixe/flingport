// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation
import Testing
@testable import FlingKit

/// Port: what takes a click, what a closed panel says, and what the catalogue's "Open" answers.
@Suite struct ButtonsTests {
    @Test func aSmallKeyTakesClicksInThirtyTwoPoints() {
        #expect(HitTarget.room(26) == 3 && 26 + 2 * HitTarget.room(26) == HitTarget.least)
        #expect(HitTarget.room(14) == 9)
        #expect(HitTarget.room(32) == 0 && HitTarget.room(44) == 0, "a big one stays as it is")
        #expect(HitTarget.room(14, most: 4) == 4, "a neighbour is close")
    }

    @Test func aMenusFailureIsSaidOnlyWithThePanelClosed() {
        let no = "The TV didn't answer in time. Try again."
        #expect(TVConnectionText.aloud(no, panelShown: false) == no)
        #expect(TVConnectionText.aloud(no, panelShown: true) == nil, "the panel has the line itself")
        #expect(TVConnectionText.aloud(nil, panelShown: false) == nil)
        #expect(TVConnectionText.aloud("Connecting to the TV…", panelShown: false) == nil, "not a failure")
    }

    private struct TV: CatalogADB {
        let code: Int32
        func ready(ip: String, connect: Bool) async -> String? { nil }
        func run(ip: String, args: [String], timeout: TimeInterval) async -> ProcessResult { ProcessResult(exitCode: code, stdout: "", stderr: "") }
    }

    @Test func openingACatalogueAppTellsWhetherTheTVTookIt() async throws {
        let app = try #require(Catalog.apps.first)
        #expect(await CatalogInstaller(adb: TV(code: 0)).open(app, ip: "192.0.2.20"))
        #expect(await !CatalogInstaller(adb: TV(code: 252)).open(app, ip: "192.0.2.20"))
    }

    @Test func aPermissionGoneWithAnUpdateIsToldFromOneNeverGiven() throws {
        let name = "fling-access-\(UUID().uuidString)", d = try #require(UserDefaults(suiteName: name))
        defer { d.removePersistentDomain(forName: name) }
        func lost(_ trusted: Bool, _ version: String) -> Bool { AccessMemory.lost(trusted: trusted, version: version, in: d) }
        #expect(!lost(false, "1.0.0"), "never given")
        #expect(!lost(true, "1.0.0"))
        #expect(!lost(false, "1.0.0"), "taken away by hand")
        #expect(lost(false, "1.1.0") && lost(false, "1.1.0"), "until it is given again")
        #expect(!lost(true, "1.1.0") && !lost(false, "1.1.0"))
    }
}
