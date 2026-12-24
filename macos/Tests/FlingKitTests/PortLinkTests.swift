// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
//
// Port (Android / PC 0.10.8 on the Mac): errors offer their fix in place, one link state for
// the dot / title / error line, the remote reconnecting by itself with backoff, live typing
// that sends only the change, the pairing code field.
import Foundation
import Testing
@testable import FlingKit

private struct Quiet: ProcessRunning {
    func run(_ executable: String, _ args: [String], timeout: TimeInterval) throws -> ProcessResult {
        ProcessResult(exitCode: 0, stdout: "", stderr: "", timedOut: false)
    }
    func run(_ executable: String, _ args: [String]) throws -> String { "" }
}

private let demoTV = DeviceInfo(ip: "192.0.2.10", name: "Demo TV", model: "Google TV")

// MARK: - the fix in the error line

@Suite struct PortErrorFixTests {
    @Test func eachErrorKindGetsItsFix() {
        #expect(TVConnectionText.fix(for: TVConnectionText.noDevice, hasDevice: false) == .chooseTV)
        #expect(TVConnectionText.fix(for: TVConnectionText.noTV, hasDevice: false) == .chooseTV)
        #expect(TVConnectionText.fix(for: TVConnectionText.forgotten, hasDevice: true) == .pairAgain)
        #expect(TVConnectionText.fix(for: TVConnectionText.notPaired, hasDevice: true) == .pairAgain)
        #expect(TVConnectionText.fix(for: TVConnectionText.pinRejected, hasDevice: true) == .pairAgain)
        #expect(TVConnectionText.fix(for: TVConnectionText.dropped, hasDevice: true) == .reconnect)
        #expect(TVConnectionText.fix(for: TVConnectionText.reconnecting, hasDevice: true) == .reconnect)
        #expect(TVConnectionText.fix(for: TVConnectionText.unreachable, hasDevice: true) == .retry)
        #expect(TVConnectionText.fix(for: TVConnectionText.timeout, hasDevice: true) == .retry)
        #expect(TVConnectionText.fix(for: TVConnectionText.generic, hasDevice: true) == .retry)
        #expect(TVConnectionText.fix(for: SamsungText.noAnswer, hasDevice: true) == .retry)
        #expect(TVConnectionText.fix(for: NetTVText.denied, hasDevice: true) == .retry)
    }

    @Test func noButtonWhereThereIsNothingToPress() {
        #expect(TVConnectionText.fix(for: nil, hasDevice: true) == nil)
        #expect(TVConnectionText.fix(for: TVConnectionText.wrongPIN, hasDevice: true) == nil, "fixed in the code field")
        #expect(TVConnectionText.fix(for: "Clipboard is empty", hasDevice: true) == nil)
        #expect(TVConnectionText.fix(for: TVConnectionText.dropped, hasDevice: false) == nil, "no TV: nothing to reconnect")
    }

    @Test func linkErrorsAreTheOnesAWorkingLinkClears() {
        #expect(TVConnectionText.isLinkError(TVConnectionText.dropped))
        #expect(TVConnectionText.isLinkError(TVConnectionText.unreachable))
        #expect(TVConnectionText.isLinkError(TVConnectionText.reconnecting))
        #expect(!TVConnectionText.isLinkError(TVConnectionText.forgotten), "pairing, not the link")
        #expect(!TVConnectionText.isLinkError(nil))
        #expect(TVConnectionText.isProgressNote(TVConnectionText.dropped), "it connects again by itself: grey")
    }

    @MainActor @Test func appStateOffersTheFixForItsError() {
        let state = AppState(catt: nil, browsers: BrowserReader(runner: Quiet()))
        state.selectedDevice = demoTV
        state.lastError = TVConnectionText.forgotten
        #expect(state.errorFix == .pairAgain)
        state.lastError = "Clipboard is empty"
        #expect(state.errorFix == nil)
    }
}

// MARK: - one link state

@Suite struct PortLinkStateTests {
    let t0 = Date(timeIntervalSinceReferenceDate: 1000)

    @Test func theRemoteSessionDecidesForAPairedAndroidTV() {
        #expect(TVLinkState.resolve(hasTV: true, remoteSession: true, phase: .up, online: nil) == .up)
        #expect(TVLinkState.resolve(hasTV: true, remoteSession: true, phase: .connecting(since: t0), online: true) == .connecting,
                "the port answers but the remote is not up: not green")
        #expect(TVLinkState.resolve(hasTV: true, remoteSession: true, phase: .connecting(since: t0), online: false) == .offline)
        #expect(TVLinkState.resolve(hasTV: true, remoteSession: true, phase: .idle, online: true) == .up)
    }

    @Test func otherTVsGoByTheReachabilityCheck() {
        #expect(TVLinkState.resolve(hasTV: true, remoteSession: false, phase: .connecting(since: t0), online: true) == .up)
        #expect(TVLinkState.resolve(hasTV: true, remoteSession: false, phase: .idle, online: false) == .offline)
        #expect(TVLinkState.resolve(hasTV: true, remoteSession: false, phase: .idle, online: nil) == .unknown)
        #expect(TVLinkState.resolve(hasTV: false, remoteSession: true, phase: .up, online: true) == .unknown)
    }

    @Test func dotTitleAndLineSayTheSame() {
        #expect(TVLinkState.connecting.title == TVLinkState.connectingText)
        #expect(TVLinkState.connecting.dotHelp == TVLinkState.connectingText)
        #expect(TVLinkState.offline.title == TVLinkState.offlineText)
        #expect(TVLinkState.up.title == nil, "the usual title: what plays")
        #expect(TVConnectionText.isProgressNote(TVLinkState.connectingText))
    }

    @Test func reconnectShowsAfterFiveSecondsOfConnecting() {
        #expect(!TVLinkState.offersReconnect(phase: .connecting(since: t0), now: t0.addingTimeInterval(4.9)))
        #expect(TVLinkState.offersReconnect(phase: .connecting(since: t0), now: t0.addingTimeInterval(5)))
        #expect(!TVLinkState.offersReconnect(phase: .up, now: t0.addingTimeInterval(60)))
        #expect(!TVLinkState.offersReconnect(phase: .idle, now: t0.addingTimeInterval(60)))
    }
}

// MARK: - reconnecting by itself

/// Records the waits asked for and lets them pass at once.
private final class Waits: @unchecked Sendable {
    private let lock = NSLock()
    private var list: [TimeInterval] = []
    func add(_ w: TimeInterval) { lock.lock(); list.append(w); lock.unlock() }
    var all: [TimeInterval] { lock.lock(); defer { lock.unlock() }; return list }
}

@MainActor
private func waitUntil(_ timeout: TimeInterval = 2, _ cond: () -> Bool) async -> Bool {
    let start = Date()
    while Date().timeIntervalSince(start) < timeout {
        if cond() { return true }
        try? await Task.sleep(nanoseconds: 5_000_000)
    }
    return cond()
}

@Suite struct PortReconnectTests {
    @Test func backoffDoublesUpToThirtySeconds() {
        var b = ReconnectBackoff()
        let waits = (0..<8).map { _ in b.take() }
        #expect(waits == [1, 2, 4, 8, 16, 30, 30, 30])
        b.reset()
        #expect(b.take() == 1)
    }

    @MainActor @Test func droppedSessionIsTriedAgainWithBackoffUntilItIsUp() async {
        let waits = Waits()
        let r = ATVReconnector(sleep: { waits.add($0) })
        var phases: [TVLinkPhase] = []
        r.onPhase = { phases.append($0) }
        var attempts = 0
        r.dropped(host: "192.0.2.10") {
            attempts += 1
            if attempts < 4 { throw ATVError.connectionFailed("down") }
        }
        if case .connecting = r.phase {} else { Issue.record("connecting at once") }
        // The waits are simulated, but each retry still has to get back onto
        // the main actor while other suites run in parallel on CI.
        #expect(await waitUntil(10) { r.phase == .up })
        #expect(attempts == 4)
        #expect(waits.all == [1, 2, 4, 8])
        #expect(!r.isRunning)
        #expect(phases.last == .up)
    }

    @MainActor @Test func aSecondDropWhileTryingChangesNothing() async {
        let waits = Waits()
        let gate = AsyncStream<Void>.makeStream()
        let r = ATVReconnector(sleep: { w in waits.add(w); for await _ in gate.stream { return } })
        r.dropped(host: "192.0.2.10") {}
        r.dropped(host: "192.0.2.10") {}
        #expect(await waitUntil { waits.all.count == 1 })
        gate.continuation.finish()
        #expect(await waitUntil { r.phase == .up })
        #expect(waits.all == [1], "one schedule, not two")
    }

    @MainActor @Test func aTVThatForgotThisMacIsNotKnockedOnForever() async {
        let r = ATVReconnector(sleep: { _ in })
        var attempts = 0
        r.dropped(host: "192.0.2.10") {
            attempts += 1
            throw ATVError.tlsHandshakeFailed("-9806")
        }
        #expect(await waitUntil { r.phase == .idle })
        #expect(attempts == 1)
        #expect(!r.isRunning)
    }

    @MainActor @Test func reconnectTriesAtOnceAndStartsTheWaitsOver() async {
        let waits = Waits()
        let r = ATVReconnector(sleep: { waits.add($0) })
        var attempts = 0
        r.reconnectNow(host: "192.0.2.10") { attempts += 1 }
        #expect(await waitUntil { r.phase == .up })
        #expect(attempts == 1)
        #expect(waits.all.isEmpty, "no wait before a pressed Reconnect")
    }

    @MainActor @Test func choosingAnotherTVStopsTheAttempts() async {
        let r = ATVReconnector(sleep: { _ in try await Task.sleep(nanoseconds: 5_000_000_000) })
        var attempts = 0
        r.dropped(host: "192.0.2.10") { attempts += 1 }
        r.stop()
        try? await Task.sleep(nanoseconds: 50_000_000)
        #expect(r.phase == .idle)
        #expect(attempts == 0)
        #expect(!r.isRunning)
    }

    @MainActor @Test func aSessionUpFromAPressEndsTheAttempts() async {
        let r = ATVReconnector(sleep: { _ in try await Task.sleep(nanoseconds: 5_000_000_000) })
        r.dropped(host: "192.0.2.10") {}
        r.connected(host: "192.0.2.10")
        #expect(r.phase == .up)
        #expect(!r.isRunning)
    }

    @Test func givesUpOnlyWhenTryingAgainCannotHelp() {
        #expect(ATVReconnector.givesUp(after: ATVError.notPaired))
        #expect(ATVReconnector.givesUp(after: ATVError.tlsHandshakeFailed("x")))
        #expect(ATVReconnector.givesUp(after: ATVError.superseded))
        #expect(!ATVReconnector.givesUp(after: ATVError.connectionFailed("x")))
        #expect(!ATVReconnector.givesUp(after: ATVError.connectionTimeout))
        #expect(!ATVReconnector.givesUp(after: ATVError.reconnecting))
    }

    @MainActor @Test func appStateOnlyReconnectsAPairedAndroidTV() {
        let state = AppState(catt: nil, browsers: BrowserReader(runner: Quiet()))
        state.selectedDevice = demoTV
        state.atvLinkDropped()                       // no remote (atv nil): nothing to do
        #expect(state.tvLinkPhase == .idle)
        #expect(!state.offersReconnect())
    }
}

// MARK: - live typing

@Suite struct PortLiveTypingTests {
    @Test func onlyTheChangeGoes() {
        #expect(LiveTyping.steps(sent: "", now: "c", setsWholeField: false) == [.insert("c")])
        #expect(LiveTyping.steps(sent: "c", now: "ca", setsWholeField: false) == [.insert("a")])
        #expect(LiveTyping.steps(sent: "cat", now: "ca", setsWholeField: false) == [.delete(1)])
        #expect(LiveTyping.steps(sent: "cat", now: "cow", setsWholeField: false) == [.delete(2), .insert("ow")])
        #expect(LiveTyping.steps(sent: "cat", now: "", setsWholeField: false) == [.delete(3)])
        #expect(LiveTyping.steps(sent: "cat", now: "cat", setsWholeField: false) == [])
    }

    @Test func anyAlphabetAndEmojiAreNotSplit() {
        #expect(LiveTyping.steps(sent: "кот", now: "кит", setsWholeField: false) == [.delete(2), .insert("ит")])
        #expect(LiveTyping.steps(sent: "a👍", now: "a", setsWholeField: false) == [.delete(1)])
        #expect(LiveTyping.steps(sent: "a", now: "a👍🏽", setsWholeField: false) == [.insert("👍🏽")])
        // Android's Backspace takes a skin-toned emoji whole: a second Del would take the letter before it
        #expect(LiveTyping.steps(sent: "a👍🏽", now: "a", setsWholeField: false) == [.delete(1)])
    }

    /// One Backspace each (android.text.method.BaseKeyListener), as on the PC and Android. An imitation: not measured on a TV.
    @Test func oneBackspaceTakesAWholeEmoji() {
        for sign in ["👨‍👩‍👧", "👍🏽", "✋🏽", "👩🏽‍🚀", "🏳️‍🌈", "🇺🇦", "1️⃣", "#⃣", "🏴\u{E0067}\u{E0062}\u{E0065}\u{E006E}\u{E0067}\u{E007F}", "❤️", "\r\n", "я", "🙂"] {
            #expect(LiveTyping.steps(sent: "ab" + sign, now: "ab", setsWholeField: false) == [.delete(1)], "\(sign)")
            #expect(LiveTyping.afterBack("ab" + sign) == "ab")
        }
        #expect(LiveTyping.afterBack("🇺🇦🇺") == "🇺🇦", "half a flag alone")
        #expect(LiveTyping.afterBack("e\u{301}") == "e", "an accent goes alone")
        #expect(LiveTyping.afterBack("") == "")
        #expect(LiveTyping.steps(sent: "👨‍👩‍👧", now: "👨‍👩", setsWholeField: false) == [.delete(1), .insert("👨‍👩")])
        #expect(LiveTyping.steps(sent: "a👍🏽", now: "a👍", setsWholeField: false) == [.delete(1), .insert("👍")])
    }

    /// The PC's cases (desktop/tests/test_typing_path.py) and its stand-in of a field: the signs that go at one press are listed, not worked out.
    @MainActor @Test func everyStringLetterByLetterAndAwayAgain() async {
        let family = "👨\u{200D}👩\u{200D}👧", whole = [family, "👍🏽", "🇫🇮", "1\u{FE0F}\u{20E3}", "❤\u{FE0F}"].map { Array($0.unicodeScalars) }
        for s in ["Ёжик 42", "Привет, TV!", "abc где def", "\"a\" «б» - — & % %s", "é e\u{301} ñ й", "a\(family)b👍🏽🇫🇮1\u{FE0F}\u{20E3}❤\u{FE0F}",
                  "שלום 12 עולם", "مرحبا"] {
            var tv: [Unicode.Scalar] = Array("ab ".unicodeScalars), inserted = 0
            let typist = LiveTypist(setsWholeField: { false }) { step, _ in
                switch step {
                case .delete(let n):
                    for _ in 0..<n { tv.removeLast(min(tv.count, whole.first { w in tv.suffix(w.count).elementsEqual(w) }?.count ?? 1)) }
                case .insert(let t): tv += Array(t.unicodeScalars); inserted += 1
                case .setField(let t): tv = Array(t.unicodeScalars)
                }
                return true
            }
            _ = typist.adopt("ab ", force: true)
            for i in 1...s.count { typist.update("ab " + s.prefix(i)); await typist.flush() }
            #expect(tv == Array(("ab " + s).unicodeScalars), "\(s)")
            inserted = 0
            typist.update("ab ")
            await typist.flush()
            #expect(tv == Array("ab ".unicodeScalars), "\(s)")
            #expect(inserted == 0, "never one Delete too many: \(s)")
            // one part of a family changed
            typist.update("ab " + family)
            typist.update("ab 👨\u{200D}👩\u{200D}👦")
            await typist.flush()
            #expect(tv == Array("ab 👨\u{200D}👩\u{200D}👦".unicodeScalars))
        }
    }

    @Test func flingportsKeyboardOverADBGetsTheWholeField() {
        #expect(LiveTyping.steps(sent: "cat", now: "ca", setsWholeField: true) == [.setField("ca")])
        #expect(LiveTyping.steps(sent: "cat", now: "", setsWholeField: true) == [.setField("")])
    }

    @MainActor @Test func aFastTypistNeverGetsLettersDoubled() async {
        var tv = ""
        let typist = LiveTypist(setsWholeField: { false }) { step, _ in
            await Task.yield()
            switch step {
            case .delete(let n): tv.unicodeScalars.removeLast(n)
            case .insert(let s): tv += s
            case .setField(let s): tv = s
            }
            return true
        }
        for text in ["c", "ca", "cat", "ca", "car", "cart"] { typist.update(text) }
        await typist.flush()
        #expect(tv == "cart")
        #expect(typist.sent == "cart")
    }

    @MainActor @Test func returnIsTheTVsEnterAndTheFieldStartsFresh() async {
        var log: [String] = []
        let typist = LiveTypist(setsWholeField: { false }) { step, _ in
            if case .insert(let s) = step { log.append("text:" + s) }
            return true
        }
        typist.update("ca")
        typist.submit("cat") { log.append("enter") }
        typist.update("")                            // the field emptied after Return: the TV keeps its text
        await typist.flush()
        #expect(log == ["text:ca", "text:t", "enter"])
        #expect(typist.sent == "")
    }

    /// Port: without the paired remote ADB adds the text (`input text`) and Dels go over ADB
    /// too, in the TV's own keyboard (FlingPort's keyboard for the TV is gone).
    @MainActor @Test func withoutTheRemoteADBAddsTheTextAndDeletes() async {
        let state = AppState(catt: nil, browsers: BrowserReader(runner: Quiet()))
        state.selectedDevice = demoTV
        var got: [String] = []
        state.adbTypeText = { got.append("text:" + $0); return true }
        state.adbEditKey = { got.append("key:\($0)"); return true }
        #expect(!state.liveTypingSetsWholeField, "only the change goes, as with the remote")
        await state.liveType(.insert("cat"), field: "cat")
        await state.liveType(.delete(1), field: "ca")
        #expect(got == ["text:cat", "key:67"])
    }

    @MainActor @Test func aLostChangeIsSentAgainWithTheNextOne() async {
        var tv = ""
        var up = true
        let typist = LiveTypist(setsWholeField: { false }) { step, _ in
            guard up else { return false }
            switch step {
            case .delete(let n): tv.unicodeScalars.removeLast(n)
            case .insert(let s): tv += s
            case .setField(let s): tv = s
            }
            return true
        }
        typist.update("c")
        await typist.flush()
        up = false
        typist.update("ca")                              // lost: the remote is down
        await typist.flush()
        #expect(typist.sent == "c", "only what the TV took")
        up = true
        typist.update("cat")
        await typist.flush()
        #expect(tv == "cat")
        #expect(typist.sent == "cat")
    }

    @MainActor @Test func delsThatFailPartwayAreCountedOneByOne() async {
        var tv = "cart"
        var budget = 1                                   // one Del gets through, then the link drops
        let typist = LiveTypist(setsWholeField: { false }) { step, _ in
            switch step {
            case .delete(let n):
                #expect(n == 1, "one Del at a time")
                guard budget > 0 else { return false }
                budget -= 1
                tv.unicodeScalars.removeLast(n)
            case .insert(let s): tv += s
            case .setField(let s): tv = s
            }
            return true
        }
        typist.update("cart")                            // the TV already shows it
        await typist.flush()
        tv = "cart"
        typist.update("ca")
        await typist.flush()
        #expect(tv == "car" && typist.sent == "car")
        budget = 10
        typist.update("cab")
        await typist.flush()
        #expect(tv == "cab")
    }

    @MainActor @Test func aTextTheRemoteAndADBBothMissedReportsNotDelivered() async throws {
        let dir = FileManager.default.temporaryDirectory
            .appendingPathComponent("fling-port-typing-\(UUID().uuidString)", isDirectory: true)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }
        let atv = AndroidTVRemote(store: ATVCertificateStore(directory: dir))   // never paired
        let state = AppState(catt: nil, browsers: BrowserReader(runner: Quiet()), atv: atv)
        state.selectedDevice = demoTV
        state.adbTypeText = { _ in false }               // ADB can't reach the TV either
        #expect(await state.liveType(.insert("c"), field: "c") == false)
        #expect(await state.liveType(.delete(1), field: "") == false)
        state.adbTypeText = { _ in true }
        #expect(await state.liveType(.insert("c"), field: "c"), "ADB took it")
    }

    @MainActor @Test func aFireTVGetsOnlyTheChangeOverItsADB() async {
        let name = "fling-tests-\(UUID().uuidString)"
        let d = UserDefaults(suiteName: name)!
        defer { d.removePersistentDomain(forName: name) }
        let hub = NetTVHub(defaults: d)
        hub.media = MediaTVDriver(defaults: d, logins: MemoryKodiLogins(), locateADB: { nil })
        hub.remember([NetTV(kind: .firetv, ip: "192.0.2.20", name: "Demo Fire TV", model: "AFTMM")])
        let state = AppState(catt: nil, browsers: BrowserReader(runner: Quiet()))
        state.enableNetTV(hub)
        state.selectedDevice = DeviceInfo(ip: "192.0.2.20", name: "Demo Fire TV", model: "AFTMM")
        state.tvPaired = true
        #expect(!state.liveTypingSetsWholeField, "input text adds to the Fire TV's field")
        #expect(LiveTyping.steps(sent: "c", now: "ca", setsWholeField: state.liveTypingSetsWholeField) == [.insert("a")])
        // no adb on this test Mac: the letters still went the Fire TV's way (and said why they failed)
        let delivered = await state.liveType(.insert("a"), field: "ca")
        #expect(!delivered)
        #expect(state.lastError == MediaTVText.noADB)
    }
}

// MARK: - the pairing code

@Suite struct PortPairingCodeTests {
    @Test func onlyHexDigitsUpperCaseAndOIsZero() {
        #expect(TVPairingCode.clean("a1b2c3") == "A1B2C3")
        #expect(TVPairingCode.clean("1o2O3") == "10203")
        #expect(TVPairingCode.clean("4G-5 h6!") == "456")
        #expect(TVPairingCode.clean("abcdef12") == "ABCDEF", "six at most")
        #expect(TVPairingCode.clean("") == "")
    }

    @Test func russianLayoutAndCyrillicOCount() {
        #expect(TVPairingCode.clean("фис") == "ABC")     // the A B C keys with the Russian layout on
        #expect(TVPairingCode.clean("1О2") == "102")     // Cyrillic capital O
    }

    @Test func lettersThatUpperCaseToTwoAreDroppedNotACrash() {
        #expect(TVPairingCode.clean("ßa1") == "A1")       // ß → "SS"
        #expect(TVPairingCode.clean("\u{FB00}b2") == "B2") // ﬀ → "FF"
        #expect(TVPairingCode.clean("İc3") == "C3")
    }

    @Test func aWrongCodeKeepsThePairingOpen() {
        #expect(TVPairingCode.keepsPairingOpen(after: ATVError.invalidPIN("PIN does not match this TV")))
        #expect(!TVPairingCode.keepsPairingOpen(after: ATVError.serverStatus(402)), "the TV closed it: start over")
        #expect(!TVPairingCode.keepsPairingOpen(after: ATVError.connectionClosed))
        #expect(TVConnectionText.message(for: ATVError.invalidPIN("x")) == TVConnectionText.wrongPIN)
    }
}
