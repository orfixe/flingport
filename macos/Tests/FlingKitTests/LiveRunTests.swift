// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import XCTest
@testable import FlingKit

/// LIVE's running side with a shell script in scrcpy's place and an adb that always has the TV.
/// XCTest: a process of its own, away from the tests that switch the shared guard to "enforce".
@MainActor
final class LiveRunTests: XCTestCase {
    private func expect(_ ok: Bool, _ message: String = "", line: UInt = #line) { XCTAssertTrue(ok, message, line: line) }

    private struct ADB: ProcessRunning {
        var state = "device"
        func run(_ executable: String, _ args: [String], timeout: TimeInterval) throws -> ProcessResult {
            ProcessResult(exitCode: 0, stdout: "List of devices attached\n192.0.2.7:5555\t\(state)\n", stderr: "")
        }
    }

    private static let ip = "192.0.2.7"

    @MainActor private final class Bench {
        let dir: URL
        let suite = "live-run-\(UUID().uuidString)"
        let screen: TVScreen
        var errors: [LiveError] = []
        var typed = ""
        var pids: [Int32] = []
        var adbWorked: [String] = []

        /// Each start writes its arguments as one line of `starts`, then does `body`.
        init(_ body: String, adb state: String = "device") throws {
            dir = FileManager.default.temporaryDirectory.appendingPathComponent(suite)
            try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
            let exe = dir.appendingPathComponent("scrcpy").path
            try "#!/bin/sh\necho \"$*\" >> '\(dir.path)/starts'\n\(body)\n".write(toFile: exe, atomically: true, encoding: .utf8)
            try FileManager.default.setAttributes([.posixPermissions: 0o755], ofItemAtPath: exe)
            screen = TVScreen(defaults: UserDefaults(suiteName: suite)!, runner: ADB(state: state),
                              find: { $0 == "scrcpy" ? exe : "/nowhere/adb" })
            screen.onError = { [unowned self] in errors.append($0) }
            screen.onUntypable = { [unowned self] in typed += $0 }
            screen.onADB = { [unowned self] ip, port in adbWorked.append("\(ip):\(port)") }
            screen.onStarted = { [unowned self] pid, _ in pids.append(pid) }
        }

        var starts: [String] {
            ((try? String(contentsOf: dir.appendingPathComponent("starts"), encoding: .utf8)) ?? "")
                .split(separator: "\n").map(String.init)
        }

        func alive(_ pid: Int32) -> Bool { kill(pid, 0) == 0 }

        func until(_ seconds: Double = 8, _ done: () -> Bool) async -> Bool {
            let end = Date().addingTimeInterval(seconds)
            while !done(), Date() < end { try? await Task.sleep(nanoseconds: 20_000_000) }
            return done()
        }

        func close() {
            screen.stopForQuit()
            for pid in pids where alive(pid) { kill(pid, SIGKILL) }
            UserDefaults(suiteName: suite)?.removePersistentDomain(forName: suite)
            try? FileManager.default.removeItem(at: dir)
        }
    }

    // `exec`: the script becomes the sleep, so no child is left behind
    private static let stays = "exec /bin/sleep 60"
    private static let deaf = "trap '' TERM\necho ready > \"$(dirname \"$0\")/ready\"\nwhile :; do /bin/sleep 0.2; done"

    func testSaysTheTVLetADBInOnlyWhenItDid() async throws {
        let b = try Bench(Self.stays); defer { b.close() }
        b.screen.open(.screen, ip: Self.ip)
        expect(await b.until { b.screen.running == .screen })
        expect(b.adbWorked == ["192.0.2.7:5555"])
        for state in ["unauthorized", "offline"] {
            let no = try Bench(Self.stays, adb: state); defer { no.close() }
            no.screen.open(.screen, ip: Self.ip)
            expect(await no.until { !no.errors.isEmpty })
            expect(no.adbWorked.isEmpty, state)
        }
    }

    func testStartsStopsAndAsksTwiceForOne() async throws {
        let b = try Bench(Self.stays); defer { b.close() }
        b.screen.open(.screen, ip: Self.ip)
        b.screen.open(.screen, ip: Self.ip)                // asked twice; pressed twice is a cancel (LiveConnectTests)
        expect(await b.until { b.screen.running == .screen && b.starts.count == 1 })
        try await Task.sleep(nanoseconds: 300_000_000)
        expect(b.pids.count == 1)
        b.screen.toggle(.screen, ip: Self.ip)
        expect(b.screen.running == nil)
        expect(await b.until { !b.alive(b.pids[0]) })
        expect(b.errors.isEmpty)
    }

    func testLeavingTheTVWhileItOpensStartsNothing() async throws {
        let b = try Bench(Self.stays); defer { b.close() }
        b.screen.open(.screen, ip: Self.ip)
        b.screen.stop()
        try await Task.sleep(nanoseconds: 500_000_000)
        expect(b.pids.isEmpty && !b.screen.busy && b.screen.running == nil)
    }

    func testAnotherModeOrOptionReplacesTheRunningOne() async throws {
        let b = try Bench(Self.stays); defer { b.close() }
        b.screen.open(.screen, ip: Self.ip)
        expect(await b.until { b.starts.count == 1 })
        b.screen.setOptions(LiveOptions(quality: .fast), ip: Self.ip)
        expect(await b.until { b.starts.count == 2 })
        expect(b.starts.last?.contains("--max-size=960") == true)
        b.screen.toggle(.mouseOnly, ip: Self.ip)
        expect(await b.until { b.starts.count == 3 && b.screen.running == .mouseOnly })
        expect(await b.until { !b.alive(b.pids[0]) && !b.alive(b.pids[1]) })
        expect(b.alive(b.pids[2]) && b.errors.isEmpty)
    }

    /// Closed (or the TV left) a moment before quitting, with a scrcpy that doesn't react.
    func testQuitLeavesNoClosingScrcpyBehind() async throws {
        let b = try Bench(Self.deaf); defer { b.close() }
        b.screen.open(.mouseOnly, ip: Self.ip)
        let ready = b.dir.appendingPathComponent("ready").path
        expect(await b.until { FileManager.default.fileExists(atPath: ready) })
        b.screen.stop()
        b.screen.stopForQuit()
        usleep(200_000)                                    // the main queue no longer runs after a quit
        expect(!b.alive(b.pids[0]))
    }

    func testADeafOneIsKilledAfterStop() async throws {
        let b = try Bench(Self.deaf); defer { b.close() }
        b.screen.open(.screen, ip: Self.ip)
        let ready = b.dir.appendingPathComponent("ready").path
        expect(await b.until { FileManager.default.fileExists(atPath: ready) })
        b.screen.stop()
        expect(await b.until { !b.alive(b.pids[0]) })
    }

    /// scrcpy ends with 2 when the TV's connection drops, and prints only a warning.
    func testADroppedTVIsSaidInWords() async throws {
        let b = try Bench("/bin/sleep 0.3; echo 'WARN: Device disconnected' >&2; exit 2"); defer { b.close() }
        b.screen.open(.screen, ip: Self.ip)
        expect(await b.until { !b.errors.isEmpty })
        expect(b.errors == [.closed(TVLinkState.offlineText)])
        expect(b.screen.running == nil && b.starts.count == 1)
    }

    func testDiesAtOnceWithItsReason() async throws {
        let b = try Bench("echo 'ERROR: Server connection failed' >&2; exit 1"); defer { b.close() }
        b.screen.open(.screen, ip: Self.ip)
        expect(await b.until { !b.errors.isEmpty })
        expect(b.errors == [.closed("Server connection failed")])
        expect(b.screen.running == nil && b.starts.count == 1)
    }

    func testARefusingEncoderGetsOnePlainStart() async throws {
        let b = try Bench("echo '[server] ERROR: Capture/encoding error: android.media.MediaCodec$CodecException' >&2; exit 2")
        defer { b.close() }
        b.screen.open(.screen, ip: Self.ip)
        expect(await b.until { !b.errors.isEmpty })
        try await Task.sleep(nanoseconds: 400_000_000)
        expect(b.starts.count == 2 && b.errors == [.closed("scrcpy 2")])      // the TV is there: not "isn't answering"
        expect(b.starts.first?.contains("--video-codec-options") == true)
        expect(b.starts.last?.contains("--video-codec-options") == false)
        expect(b.screen.prefersPlain(Self.ip) && !b.screen.prefersPlain("192.0.2.8"))
    }

    func testAMissingUHIDGetsOneStartWithTaps() async throws {
        let b = try Bench("echo '[server] ERROR: Could not open /dev/uhid' >&2; exit 2"); defer { b.close() }
        b.screen.setOptions(LiveOptions(mouse: .tvCursor), ip: Self.ip)
        b.screen.open(.screen, ip: Self.ip)
        expect(await b.until { !b.errors.isEmpty })
        expect(b.starts.count == 2 && b.starts.last?.contains("--mouse=sdk") == true)
        b.errors = []
        b.screen.open(.mouseOnly, ip: Self.ip)
        expect(await b.until { !b.errors.isEmpty })
        expect(b.errors == [.noUHID] && b.starts.count == 3)
    }

    /// The TV's log arrives in pieces cut anywhere.
    func testALetterCutInTwoPiecesStillArrives() async throws {
        let b = try Bench("printf 'WARN: Could not inject char u+04' >&2; /bin/sleep 0.3; printf '44\\nWARN: Could not inject char u+0438\\n' >&2; \(Self.stays)")
        defer { b.close() }
        b.screen.open(.screen, ip: Self.ip)
        expect(await b.until(3) { b.typed.count >= 2 })
        expect(b.typed == "фи")
    }

    /// Read more slowly than it comes, it would fill the Mac's memory (GBs within seconds).
    func testEndlessOutputDoesNotPileUp() async throws {
        func megabytes() -> Int {
            var info = task_vm_info_data_t()
            var count = mach_msg_type_number_t(MemoryLayout<task_vm_info_data_t>.size / MemoryLayout<integer_t>.size)
            _ = withUnsafeMutablePointer(to: &info) {
                $0.withMemoryRebound(to: integer_t.self, capacity: Int(count)) {
                    task_info(mach_task_self_, task_flavor_t(TASK_VM_INFO), $0, &count)
                }
            }
            return Int(info.phys_footprint >> 20)
        }
        let b = try Bench("exec /usr/bin/yes 'INFO: 60 fps'"); defer { b.close() }
        let before = megabytes(), began = Date()
        b.screen.open(.screen, ip: Self.ip)
        expect(await b.until { b.screen.running == .screen })
        for _ in 0..<20 { try await Task.sleep(nanoseconds: 50_000_000) }
        let grown = megabytes() - before, took = Date().timeIntervalSince(began)
        expect(grown < 200, "\(grown) MB more")
        expect(took < 5, "\(took) s for one second")
        b.screen.stop()
        expect(await b.until { !b.alive(b.pids[0]) })
    }

    /// The user turns to another app one second after the picture came: it stays there.
    func testScrcpyIsNotPulledBackOnceItWasInFront() async {
        var tick = 0, front = false, asked = 0
        await TVScreen.bringForward(isActive: { front }, activate: { asked += 1; front = true },
                                    pause: { tick += 1; if tick == 8 { front = false } })
        expect(asked == 1, "\(asked) times")
        // a window that is slow to open is asked for three times, then left
        asked = 0
        await TVScreen.bringForward(isActive: { false }, activate: { asked += 1 }, pause: {})
        expect(asked == 3)
    }
}
