// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Testing
@testable import FlingKit

/// 1.1.1: "stay on the network asleep" is asked about once for each TV; nothing is written to a TV before its answer.
@MainActor @Suite(.serialized) struct TVKeepAskTests {
    private let ip = "192.0.2.77"

    private func until(_ timeout: TimeInterval = 4, _ cond: () -> Bool) async -> Bool {
        let end = Date().addingTimeInterval(timeout)
        while !cond(), Date() < end { try? await Task.sleep(for: .milliseconds(20)) }
        return cond()
    }

    /// ADB that comes up by itself for a TV it worked with (as at every start), and what was sent to that TV.
    private func up(_ answers: MemoryTVKeepAnswers, master: Bool = true) async -> (adb: ADBController, written: () -> Int) {
        let r = ADBScriptRunner()
        r.on(["dumpsys"], stdout: "__UP__\n1 1\n")
        let ports = MemoryADBPortStore(); ports.ports[ip] = 5555
        let adb = ADBController(locate: { "/nowhere/adb" }, makeClient: { ADBClient(executable: $0, runner: r, store: ports, probe: { _, _ in true }) },
                                keepAnswers: answers, keepMaster: { master })
        adb.use(ip: ip)
        _ = await until { adb.isConnected }
        await adb.settle()
        return (adb, { r.calls.filter { c in TVKeepAwake.commands.contains { c.joined(separator: " ").contains($0) } }.count })
    }

    @Test func theRule() {
        #expect(TVKeepAsk.step(master: true, answer: nil) == .ask)
        #expect(TVKeepAsk.step(master: true, answer: true) == .write)
        #expect(TVKeepAsk.step(master: true, answer: false) == .leave)
        for answer in [nil, true, false] as [Bool?] { #expect(TVKeepAsk.step(master: false, answer: answer) == .leave, "the switch in Settings is the master") }
    }

    @Test func nothingIsWrittenBeforeTheAnswer() async {
        let answers = MemoryTVKeepAnswers(), (adb, written) = await up(answers)
        #expect(adb.isConnected && adb.keepQuestion == ip, "ADB is up: the panel asks")
        try? await Task.sleep(for: .milliseconds(300))
        #expect(written() == 0, "and the TV's settings are as they were")
        adb.answerKeep(true)
        #expect(await until { written() == TVKeepAwake.commands.count }, "yes: done at once")
        #expect(adb.keepQuestion == nil && answers.answers == [ip: true], "asked once, kept for this TV")
    }

    @Test func aNoWritesNothingNowOrLater() async {
        let answers = MemoryTVKeepAnswers(), (adb, written) = await up(answers)
        adb.answerKeep(false)
        try? await Task.sleep(for: .milliseconds(300))
        #expect(written() == 0 && adb.keepQuestion == nil && answers.answers == [ip: false])
        let (again, later) = await up(answers)            // the next start
        try? await Task.sleep(for: .milliseconds(300))
        #expect(again.isConnected && again.keepQuestion == nil && later() == 0, "not asked again, nothing written")
    }

    @Test func withTheSwitchOffNobodyIsAsked() async {
        let (adb, written) = await up(MemoryTVKeepAnswers(), master: false)
        try? await Task.sleep(for: .milliseconds(300))
        #expect(adb.isConnected && adb.keepQuestion == nil && written() == 0)
        let (yes, none) = await up(MemoryTVKeepAnswers([ip: true]), master: false)
        try? await Task.sleep(for: .milliseconds(300))
        #expect(yes.isConnected && none() == 0, "a yes given before doesn't outrank the switch")
    }

    @Test func anotherTVChosenTakesTheQuestionAway() async {
        let (adb, written) = await up(MemoryTVKeepAnswers())
        #expect(adb.keepQuestion == ip)
        adb.use(ip: "192.0.2.78")
        #expect(adb.keepQuestion == nil)
        adb.answerKeep(true)                              // a press that came late answers nothing
        try? await Task.sleep(for: .milliseconds(200))
        #expect(written() == 0)
    }

    /// The one place where a TV's "no" can be taken back, as on the PC: the switch in Settings turned on by hand.
    @Test func theSwitchTurnedOnByHandIsAYesForTheChosenTV() async {
        let answers = MemoryTVKeepAnswers([ip: false]), (adb, written) = await up(answers)
        try? await Task.sleep(for: .milliseconds(200))
        #expect(written() == 0, "it said no")
        adb.keepSwitchedOn()
        #expect(await until { written() == TVKeepAwake.commands.count }, "done at once")
        #expect(answers.answers == [ip: true] && adb.keepQuestion == nil)
        let unasked = MemoryTVKeepAnswers(), (waiting, sent) = await up(unasked)
        #expect(waiting.keepQuestion == ip)
        waiting.keepSwitchedOn()
        #expect(await until { sent() == TVKeepAwake.commands.count } && waiting.keepQuestion == nil && unasked.answers == [ip: true], "an open question is answered by it too")
    }

    @Test func theSwitchSaysNothingForATVWithoutADBOrWhileOff() async {
        let off = MemoryTVKeepAnswers(), (adb, written) = await up(off, master: false)
        adb.keepSwitchedOn()                                // the setting is still off: not a yes
        try? await Task.sleep(for: .milliseconds(200))
        #expect(written() == 0 && off.answers.isEmpty)
        let none = MemoryTVKeepAnswers()
        let idle = ADBController(locate: { nil }, keepAnswers: none, keepMaster: { true })
        idle.use(ip: ip)
        idle.keepSwitchedOn()                               // no ADB with the chosen TV: nobody to say yes for
        #expect(none.answers.isEmpty && !idle.isConnected)
    }

    /// People who update: a TV this Mac had ADB with before this version was kept on the network already.
    @Test func anUpdatedInstallationIsNotAsked() async throws {
        let name = "fling-keepask-\(UUID().uuidString)", d = try #require(UserDefaults(suiteName: name))
        defer { d.removePersistentDomain(forName: name) }
        d.set([ip: 5555], forKey: "adb.ports")
        let answers = UserDefaultsTVKeepAnswers(defaults: d)
        #expect(answers.answer(for: ip) == true, "known before: yes, without a question")
        #expect(answers.answer(for: "192.0.2.90") == nil, "a TV that is new to this Mac is asked about")
        d.set([ip: 5555, "192.0.2.90": 5555], forKey: "adb.ports")
        #expect(UserDefaultsTVKeepAnswers(defaults: d).answer(for: "192.0.2.90") == nil, "only once: ADB made with this version is no answer")
        answers.set(false, for: ip)
        #expect(UserDefaultsTVKeepAnswers(defaults: d).answer(for: ip) == false, "the answer outlives a restart")
    }

    @Test func aNewInstallationAsks() throws {
        let name = "fling-keepask-\(UUID().uuidString)", d = try #require(UserDefaults(suiteName: name))
        defer { d.removePersistentDomain(forName: name) }
        #expect(UserDefaultsTVKeepAnswers(defaults: d).answer(for: ip) == nil)
    }
}
