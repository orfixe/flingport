// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// The power key's rules (PowerKey.swift): one press per TV within 3 s, by the TV's reported state,
// never replayed; SLEEP / WAKEUP over ADB. swift-testing: needs full Xcode.
import Foundation
import Testing
@testable import FlingKit

private struct NoProcesses: ProcessRunning {
    func run(_ executable: String, _ args: [String], timeout: TimeInterval) throws -> ProcessResult {
        ProcessResult(exitCode: 0, stdout: "", stderr: "", timedOut: false)
    }
    func run(_ executable: String, _ args: [String]) throws -> String { "" }
}

/// A clock the test moves by hand.
private final class Clock: @unchecked Sendable {
    var t = Date(timeIntervalSince1970: 1_000_000)
}

@Suite struct PowerKeyRuleTests {
    @Test func test_intent_follows_the_reported_state() {
        #expect(PowerKey.intent(isOn: true) == .turnOff)
        #expect(PowerKey.intent(isOn: false) == .turnOn)
        #expect(PowerKey.intent(isOn: nil) == .toggle)
    }

    @Test func test_remote_protocol_uses_power_for_every_direction() {
        // Google TV ignores 223 / 224 over the remote protocol: 26 is the only key that works there
        for i in [PowerKey.Intent.turnOff, .turnOn, .toggle] { #expect(PowerKey.remoteCode(for: i) == 26) }
    }

    @Test func test_only_power_toggles() {
        #expect(PowerKey.toggles(26))
        #expect(!PowerKey.toggles(TVKey.sleep))
        #expect(!PowerKey.toggles(TVKey.wakeUp))
        #expect(!PowerKey.toggles(ATVKeyCode.home))
    }

    @Test func test_second_press_within_three_seconds_is_held_back() {
        let clock = Clock()
        let p = PowerPresses(now: { clock.t })
        #expect(p.allow("192.0.2.10"))
        clock.t += 0.3                                // a double click
        #expect(!p.allow("192.0.2.10"))
        clock.t += 2.5                                // 2.8 s after the first
        #expect(!p.allow("192.0.2.10"))
        clock.t += 0.3                                // 3.1 s after the first
        #expect(p.allow("192.0.2.10"))
    }

    @Test func test_a_held_back_press_does_not_restart_the_wait() {
        let clock = Clock()
        let p = PowerPresses(now: { clock.t })
        #expect(p.allow("192.0.2.10"))
        clock.t += 2
        #expect(!p.allow("192.0.2.10"))
        clock.t += 1.1                                // 3.1 s after the one that went
        #expect(p.allow("192.0.2.10"))
    }

    @Test func test_each_tv_has_its_own_wait() {
        let clock = Clock()
        let p = PowerPresses(now: { clock.t })
        #expect(p.allow("192.0.2.10"))
        #expect(p.allow("192.0.2.11"))
        #expect(!p.allow("192.0.2.10"))
    }

    @Test func test_no_tv_and_a_clock_set_back_never_block() {
        let clock = Clock()
        let p = PowerPresses(now: { clock.t })
        #expect(p.allow(nil))
        #expect(p.allow(nil))
        #expect(p.allow("192.0.2.10"))
        clock.t -= 60                                 // the Mac's clock was set back
        #expect(p.allow("192.0.2.10"))
    }

    @Test func test_mouse_only_live_never_wakes_the_tv_but_the_picture_may() {
        let mouse = Scrcpy.arguments(serial: "s", title: "T", mode: .mouseOnly,
                                     options: LiveOptions(), lowLatency: false)
        #expect(mouse.contains("--no-power-on"))
        let screen = Scrcpy.arguments(serial: "s", title: "T", mode: .screen,
                                      options: LiveOptions(), lowLatency: false)
        #expect(!screen.contains("--no-power-on"))
    }
}

@MainActor
@Suite struct PowerKeyAppTests {
    private func makeState() -> AppState {
        let state = AppState(catt: nil, browsers: BrowserReader(runner: NoProcesses()))
        state.devices = [DeviceInfo(ip: "192.0.2.20", name: "Demo TV", model: "Demo")]
        state.selectedDevice = state.devices.first
        return state
    }

    private func controller(_ state: AppState) -> (RemoteExtrasController, UserDefaults, String) {
        let name = "fling-tests-\(UUID().uuidString)"
        let d = UserDefaults(suiteName: name)!
        return (RemoteExtrasController(state: state, store: d), d, name)
    }

    @Test func test_every_way_to_the_power_key_counts_as_a_press() async {
        let state = makeState()
        await state.pressTVKey(ATVKeyCode.power)            // the red key, widgets, extension, scenes
        #expect(!state.powerPresses.allow("192.0.2.20"))
        let other = makeState()
        await other.toggleTVPower()                         // menu / hotkey
        #expect(!other.powerPresses.allow("192.0.2.20"))
    }

    @Test func test_one_way_keys_are_not_held_back() async {
        let state = makeState()
        await state.pressTVKey(TVKey.sleep)
        await state.pressTVKey(TVKey.wakeUp)
        #expect(state.powerPresses.allow("192.0.2.20"))     // neither counted as a power press
    }

    @Test func test_turn_off_after_the_red_key_is_not_sent_again() async {
        let state = makeState()
        state.tvPaired = true
        state.tvIsOn = true
        let (c, d, name) = controller(state)
        defer { d.removePersistentDomain(forName: name) }
        await state.pressTVKey(ATVKeyCode.power)
        var adb: [Int32] = []
        state.adbKey = { adb.append($0); return true }
        #expect(await c.turnOff())                          // held back: the TV is still switching
        #expect(adb.isEmpty)
    }

    @Test func test_known_state_decides_and_on_does_nothing_more() async {
        let state = makeState()
        state.tvPaired = true
        state.tvIsOn = true
        let (c, d, name) = controller(state)
        defer { d.removePersistentDomain(forName: name) }
        #expect(await c.turnOn())                           // already on: no key at all
        #expect(state.powerPresses.allow("192.0.2.20"))
    }

    @Test func test_unknown_state_uses_one_way_keys_over_adb() async {
        let state = makeState()
        state.tvPaired = true
        let (c, d, name) = controller(state)
        defer { d.removePersistentDomain(forName: name) }
        var adb: [Int32] = []
        state.adbKey = { adb.append($0); return true }
        #expect(await c.turnOff())
        #expect(await c.turnOn())
        #expect(adb == [TVKey.sleep, TVKey.wakeUp])
        #expect(state.powerPresses.allow("192.0.2.20"))     // no POWER went
    }

    @Test func test_unpaired_tv_turns_off_over_adb() async {
        let state = makeState()
        let (c, d, name) = controller(state)
        defer { d.removePersistentDomain(forName: name) }
        var adb: [Int32] = []
        state.adbKey = { adb.append($0); return true }
        #expect(await c.turnOff())
        #expect(adb == [TVKey.sleep])
    }
}
