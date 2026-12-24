// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation
import Testing
@testable import FlingKit

/// One press on "Dim" after ADB went: connected again once, or said why not.
@MainActor @Suite struct AgentPressTests {
    typealias TV = AgentAgainTests.TV
    typealias Agent = AgentAgainTests.Agent

    private func make(_ tv: TV) async -> (ADBController, TVHelper, Locked<[String]>) {
        let store = MemoryADBPortStore()
        let adb = ADBController(locate: { "/fake/adb" }, makeClient: { ADBClient(executable: $0, runner: tv, store: store, probe: { _, _ in true }) })
        adb.use(ip: AgentAgainTests.ip)
        await adb.connect()
        await adb.settle()
        let h = TVHelper(adb: adb, defaults: TVBench.defaults(), icons: TVIconStore(folder: FakeModule.tempFolder()), resource: { _, _ in nil })
        let said = Locked<[String]>([])
        h.onMessage = { line in said.mutate { $0.append(line) } }
        tv.connects.mutate { $0 = 0 }
        return (adb, h, said)
    }

    @Test func aNewPortIsFoundByTheSamePress() async throws {
        let tv = TV(), a = try await Agent(), b = try await Agent()
        defer { b.hangUp() }
        tv.agent.mutate { $0 = a.port }
        let (adb, helper, said) = await make(tv)
        #expect(await helper.setDim(20) == 20)
        a.hangUp()
        tv.port.mutate { $0 = 37123 }
        tv.agent.mutate { $0 = b.port }
        #expect(await helper.setDim(40) == 40)
        await adb.settle()
        #expect(b.dims.get() == [40] && helper.dimLevel == 40 && said.get().isEmpty)
        #expect(adb.link == .connected(port: 37123))
    }

    @Test func aTVThatIsGoneIsSaidAndNothingIsClaimed() async throws {
        let tv = TV(), a = try await Agent()
        tv.agent.mutate { $0 = a.port }
        let (_, helper, said) = await make(tv)
        #expect(await helper.setDim(20) == 20)
        a.hangUp()
        tv.state.mutate { $0 = "gone" }
        #expect(await helper.setDim(20) == nil, "the level from before isn't an answer")
        #expect(tv.connects.get() == 1 && said.get() == [TVHelperText.noADB])
    }

    @Test func whatThePersonDisconnectedStaysSo() async throws {
        let tv = TV(), (adb, helper, _) = await make(tv)
        await adb.disconnect()
        #expect(await helper.setDim(20) == nil)
        #expect(tv.connects.get() == 0 && !adb.isConnected)
        await adb.connect()                                    // the button
        #expect(adb.isConnected)
    }

    @Test func aRefusedTVIsNotAskedAgainByAPress() async throws {
        let tv = TV(), (adb, helper, _) = await make(tv)
        tv.state.mutate { $0 = "unauthorized" }
        #expect(await helper.setDim(20) == nil)
        let first = tv.connects.get()
        #expect(await helper.setDim(20) == nil)
        #expect(first <= 1 && tv.connects.get() == first && adb.link == .waitingAllow)
    }
}
