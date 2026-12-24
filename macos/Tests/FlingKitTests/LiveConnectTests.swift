// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import XCTest
@testable import FlingKit

/// LIVE pressed again while it connects. `adb connect` to a TV that is off waits 10 s and more; here it waits
/// until the test lets it go. XCTest for LiveRunTests' reason.
@MainActor
final class LiveConnectTests: XCTestCase {
    /// Every TV is away until its `adb connect` was let through.
    private final class SlowADB: ProcessRunning, @unchecked Sendable {
        private let lock = NSCondition()
        private var open: Set<String> = [], up: Set<String> = []
        private var asked: [String] = []
        private var no = false
        /// Nobody at the address: `adb connect` ends at once with nothing.
        var answersNo: Bool {
            get { lock.lock(); defer { lock.unlock() }; return no }
            set { lock.lock(); no = newValue; lock.unlock() }
        }
        func let_(_ ip: String) { lock.lock(); open.insert(ip); lock.broadcast(); lock.unlock() }
        var connects: [String] { lock.lock(); defer { lock.unlock() }; return asked }

        func run(_ executable: String, _ args: [String], timeout: TimeInterval) throws -> ProcessResult {
            lock.lock(); defer { lock.unlock() }
            var out = "List of devices attached\n"
            if let i = args.firstIndex(of: "connect") {
                let ip = String(args[i + 1].split(separator: ":")[0])
                asked.append(ip)
                let end = Date(timeIntervalSinceNow: 10)
                while !no, !open.contains(ip), lock.wait(until: end) {}
                if open.contains(ip) { up.insert(ip) }
                out = ""
            } else if args.contains("devices") {
                out += up.map { "\($0):5555\tdevice\n" }.joined()
            }
            return ProcessResult(exitCode: 0, stdout: out, stderr: "")
        }
    }

    private static let a = "192.0.2.7", b = "192.0.2.8"
    private let adb = SlowADB()
    private var dir: URL!
    private var suite = ""
    private var screen: TVScreen!
    private var pids: [Int32] = [], errors: [LiveError] = []

    override func setUp() async throws {
        suite = "live-connect-\(UUID().uuidString)"
        dir = FileManager.default.temporaryDirectory.appendingPathComponent(suite)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let exe = dir.appendingPathComponent("scrcpy").path
        try "#!/bin/sh\necho \"$*\" >> '\(dir.path)/starts'\nexec /bin/sleep 60\n".write(toFile: exe, atomically: true, encoding: .utf8)
        try FileManager.default.setAttributes([.posixPermissions: 0o755], ofItemAtPath: exe)
        screen = TVScreen(defaults: UserDefaults(suiteName: suite)!, runner: adb, find: { $0 == "scrcpy" ? exe : "/nowhere/adb" })
        screen.onStarted = { [unowned self] pid, _ in pids.append(pid) }
        screen.onError = { [unowned self] in errors.append($0) }
    }

    override func tearDown() async throws {
        adb.let_(Self.a); adb.let_(Self.b)
        screen.stopForQuit()
        UserDefaults(suiteName: suite)?.removePersistentDomain(forName: suite)
        try? FileManager.default.removeItem(at: dir)
    }

    private var starts: [String] {
        ((try? String(contentsOf: dir.appendingPathComponent("starts"), encoding: .utf8)) ?? "").split(separator: "\n").map(String.init)
    }
    private func until(_ seconds: Double = 4, _ done: () -> Bool) async -> Bool {
        let end = Date().addingTimeInterval(seconds)
        while !done(), Date() < end { try? await Task.sleep(nanoseconds: 10_000_000) }
        return done()
    }
    private func connecting(_ ip: String, _ times: Int = 1) async -> Bool {
        await until { adb.connects.filter { $0 == ip }.count == times }
    }

    func testASecondPressCancelsAndTheLateAnswerStartsNothing() async throws {
        screen.toggle(.screen, ip: Self.a)
        let asked = await connecting(Self.a)
        XCTAssertTrue(asked && screen.busy)
        screen.toggle(.screen, ip: Self.a)
        XCTAssertFalse(screen.busy, "at once, not when adb is done")
        adb.let_(Self.a)
        try await Task.sleep(nanoseconds: 500_000_000)
        XCTAssertTrue(pids.isEmpty && starts.isEmpty && errors.isEmpty && screen.running == nil)
    }

    func testAfterCancellingTheNextOneDoesNotWait() async throws {
        screen.toggle(.screen, ip: Self.a)
        var asked = await connecting(Self.a)
        XCTAssertTrue(asked)
        screen.toggle(.screen, ip: Self.a)
        adb.let_(Self.b)                                   // A's connect goes on waiting
        let began = Date()
        screen.toggle(.screen, ip: Self.b)
        asked = await until { !self.starts.isEmpty }
        XCTAssertTrue(asked && starts.first?.contains(Self.b) == true)
        XCTAssertLessThan(Date().timeIntervalSince(began), 3)
    }

    func testThereAndBackAgainStartsOnlyTheLast() async throws {
        screen.open(.screen, ip: Self.a)
        var ok = await connecting(Self.a)
        XCTAssertTrue(ok)
        screen.open(.screen, ip: Self.b)
        ok = await connecting(Self.b)
        XCTAssertTrue(ok, "the other TV is asked, not dropped")
        screen.open(.screen, ip: Self.a)
        adb.let_(Self.b); adb.let_(Self.a)
        ok = await until { self.screen.running == .screen }
        XCTAssertTrue(ok)
        ok = await until { !self.starts.isEmpty }           // written by the program itself, some time after it was started
        XCTAssertTrue(ok)
        try await Task.sleep(nanoseconds: 400_000_000)
        XCTAssertEqual(starts.count, 1)
        XCTAssertTrue(starts.first?.contains(Self.a) == true && errors.isEmpty)
    }

    /// The mouse was asked for beside a picture that runs, then called off: the picture stays, and its end is still told.
    func testCallingOffTheOtherModeLeavesThePictureThatRuns() async throws {
        adb.let_(Self.a)
        screen.toggle(.screen, ip: Self.a)
        var ok = await until { self.screen.running == .screen }
        XCTAssertTrue(ok && !screen.busy)
        screen.toggle(.mouseOnly, ip: Self.b)
        XCTAssertEqual(screen.opening, .mouseOnly)
        screen.toggle(.mouseOnly, ip: Self.b)
        XCTAssertTrue(screen.running == .screen && screen.opening == nil)
        kill(pids[0], SIGKILL)
        ok = await until { !self.errors.isEmpty }
        XCTAssertTrue(ok && screen.running == nil)
    }

    /// Off, refused, late: said once, and the next press tries again.
    func testAfterAFailureTheNextPressTriesAgain() async throws {
        adb.answersNo = true
        screen.toggle(.screen, ip: Self.a)
        var ok = await until { !self.errors.isEmpty }
        XCTAssertTrue(ok)
        XCTAssertTrue(errors == [.notConnected] && !screen.busy && screen.running == nil)
        adb.answersNo = false
        adb.let_(Self.a)
        screen.toggle(.screen, ip: Self.a)
        ok = await until { self.screen.running == .screen }
        XCTAssertTrue(ok && errors.count == 1)
    }

    /// The TV was left (another chosen, the app closing) while it connects.
    func testLeavingTheTVCallsItOff() async throws {
        screen.toggle(.screen, ip: Self.a)
        let ok = await connecting(Self.a)
        XCTAssertTrue(ok)
        screen.stop()
        XCTAssertFalse(screen.busy)
        adb.let_(Self.a)
        try await Task.sleep(nanoseconds: 300_000_000)
        XCTAssertTrue(pids.isEmpty && errors.isEmpty)
    }
}
