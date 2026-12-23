// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Testing
import Foundation
@testable import FlingKit

/// Port: a box plugged into a TV says over ADB what its HDMI-CEC does with the volume keys
/// (desktop/tests/test_tvaudio.py, `cec_forwarding` / `cec_audio_system`). Read, not guessed,
/// and nothing here depends on who made the box or the TV.
struct CECVolumeTests {

    private func output(setting: String = "", cec: String = "", global: String = "null", master: String = "null",
                        dump: String = "") -> String {
        [setting, cec, global, master, dump].joined(separator: "\n__FLING__\n")
    }

    private let avr = "  CEC: logical_address: 0x05 device_type: 5 cec_version: 5 vendor_id: 0x0000a0 "
        + "display_name: AV Receiver power_status: 0 physical_address: 0x1000 port_id: 1\n"
    private let tv = "  CEC: logical_address: 0x00 device_type: 0 cec_version: 5 vendor_id: 0x00e091 "
        + "display_name: TV power_status: 0 physical_address: 0x0000 port_id: -1\n"

    // MARK: - what the box says

    @Test func android12SaysWhetherItPassesTheKeysOn() {
        #expect(ADBParse.cecVolume(output(setting: "volume_control_enabled = 1", cec: "hdmi_cec_enabled = 1")).forwarding == true)
        #expect(ADBParse.cecVolume(output(setting: "volume_control_enabled = 0", cec: "hdmi_cec_enabled = 1")).forwarding == false)
        // the setting stays 1 with HDMI-CEC itself off: nothing is passed on
        #expect(ADBParse.cecVolume(output(setting: "volume_control_enabled = 1", cec: "hdmi_cec_enabled = 0")).forwarding == false)
        // the second answer missing is not held against the first
        #expect(ADBParse.cecVolume(output(setting: "volume_control_enabled = 1", cec: "")).forwarding == true)
    }

    @Test func olderAndroidSaysItInTheGlobalSettings() {
        let unknown = "Error: unknown command 'cec_setting'"
        #expect(ADBParse.cecVolume(output(setting: unknown, cec: unknown, global: "1", master: "1")).forwarding == true)
        #expect(ADBParse.cecVolume(output(setting: unknown, cec: unknown, global: "0", master: "1")).forwarding == false)
        #expect(ADBParse.cecVolume(output(setting: unknown, cec: unknown, global: "1", master: "0")).forwarding == false)
        #expect(ADBParse.cecVolume(output(setting: unknown, cec: unknown, global: "1", master: "null")).forwarding == true)
    }

    @Test func aBoxThatSaysNothingIsNotGuessedAbout() {
        #expect(ADBParse.cecVolume(output(setting: "Error", cec: "Error")).forwarding == nil)
        #expect(ADBParse.cecVolume("").forwarding == nil)
        #expect(ADBParse.cecVolume("").keysOnly == nil)
        #expect(ADBParse.cecVolume("garbage with no separators").audioSystem == nil)
    }

    @Test func aReceiverOrSoundbarOnTheBus() {
        let playing = ADBParse.cecVolume(output(setting: "volume_control_enabled = 0", cec: "hdmi_cec_enabled = 1",
                                                dump: tv + avr + "  mSystemAudioActivated: true\n"))
        #expect(playing.audioSystem == "AV Receiver")
        #expect(playing.audioSystemActive)
        // the box keeps its keys: its own level stays a slider; that the receiver's volume is the
        // main one is AudioChain's choice (AudioChainTests)
        #expect(playing.keysOnly == false)

        let silent = ADBParse.cecVolume(output(setting: "volume_control_enabled = 0", cec: "hdmi_cec_enabled = 1",
                                               dump: tv + avr + "  mSystemAudioActivated: false\n"))
        #expect(silent.audioSystem == "AV Receiver" && !silent.audioSystemActive)
        #expect(silent.keysOnly == false)

        // "system audio" with no receiver on the bus means nothing; a TV alone is no receiver
        let none = ADBParse.cecVolume(output(setting: "volume_control_enabled = 0", cec: "hdmi_cec_enabled = 1",
                                             dump: tv + "  mSystemAudioActivated: true\n"))
        #expect(none.audioSystem == nil && !none.audioSystemActive && none.keysOnly == false)

        // a name with odd characters is cleaned and cut, a missing one is ""
        let odd = ADBParse.cecVolume(output(dump: "logical_address: 0x05 display_name: Sound<b>bar\u{7}! "
                                            + String(repeating: "x", count: 80) + " power_status: 0\n"))
        #expect(odd.audioSystem?.hasPrefix("Soundbbar x") == true && (odd.audioSystem?.count ?? 0) <= 40)
        #expect(ADBParse.cecVolume(output(dump: "logical_address: 0x05 vendor_id: 0x01\n")).audioSystem == "")
    }

    @Test func theCommandOnlyReads() {
        #expect(!ADBClient.cecCommand.contains(" set "))
        #expect(!ADBClient.cecCommand.contains(" put "))
        // the CEC settings, the bus and (port) where the sound goes (AudioOutputTests)
        #expect(ADBClient.cecCommand.components(separatedBy: "__FLING__").count == 6)
    }

    // MARK: - switching it

    @Test func whoCanBeSwitchedToHDMICEC() {
        func bus(_ vendor: Int?, receiver: String? = nil, tvItself: Bool = false) -> Bool {
            var c = CECVolume(forwarding: false, audioSystem: receiver)
            c.tv = true; c.tvVendor = vendor; c.selfIsTV = tvItself
            return c.canForward
        }
        #expect(bus(0x00E091) && bus(nil), "an LG, and a TV that names no maker")
        #expect(!bus(CECVolume.samsungVendor), "a Samsung ignores it")
        #expect(bus(CECVolume.samsungVendor, receiver: ""), "a receiver takes the keys whatever the TV")
        #expect(!bus(0x00E091, tvItself: true))
    }

    /// The command itself, in a real shell with stand-ins for the box's tools.
    @Test func theSwitchFallsBackOnlyOnAnOlderAndroid() throws {
        func sent(_ on: Bool, cmd: String) throws -> String {
            let p = Process(), out = Pipe()
            p.executableURL = URL(fileURLWithPath: "/bin/sh")
            p.arguments = ["-c", "cmd() { \(cmd); }; settings() { echo \"settings $*\"; }; " + ADBClient.cecSwitchCommand(on)]
            p.standardOutput = out
            try p.run(); p.waitUntilExit()
            return String(decoding: out.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
                .trimmingCharacters(in: .whitespacesAndNewlines)
        }
        #expect(try sent(true, cmd: "echo volume_control_enabled = 1") == "")
        #expect(try sent(true, cmd: "echo Unknown command: cec_setting") == "settings put global hdmi_control_volume_control_enabled 1")
        #expect(try sent(false, cmd: "return 255") == "settings put global hdmi_control_volume_control_enabled 0")
    }

    @MainActor private func box(_ runner: ADBScriptRunner) async -> ADBController {
        let name = "cec-\(UUID().uuidString)"
        let c = ADBController(locate: { "/adb" }, makeClient: {
            ADBClient(executable: $0, runner: runner, store: UserDefaultsADBPortStore(defaults: UserDefaults(suiteName: name)!),
                      probe: { _, _ in true })
        })
        runner.on(["devices"], stdout: "List of devices attached\n192.0.2.9:5555\tdevice\n")
        c.use(ip: "192.0.2.9")
        await c.connect()
        await c.settle()
        return c
    }

    @MainActor @Test func itWorkedOnlyWhenTheBoxSaysSo() async {
        for (answer, worked) in [("1", true), ("0", false)] {
            let r = ADBScriptRunner()
            r.on(["cec_setting set"])
            r.on(["cec_setting get"], stdout: output(setting: "volume_control_enabled = \(answer)", cec: "hdmi_cec_enabled = 1"))
            let c = await box(r)
            #expect(c.connectedClient != nil)
            #expect(!r.calls.joined().contains { $0.contains("cec_setting set") }, "never by itself")
            var told: CECVolume?
            c.onCECVolume = { _, cec in told = cec }
            #expect(await c.setCECVolume(true) == worked)
            #expect(told?.forwarding == worked, "the panel hears what the box says")
            #expect(!c.switchingCEC)
        }
    }

    /// LIVE had the box over ADB and the panel never asked it: one slider, the box's own, for a TV that is known.
    @MainActor @Test func aBoxLIVEReachedIsAskedToo() async {
        let ip = "192.0.2.9", name = "cec-\(UUID().uuidString)"
        let d = UserDefaults(suiteName: name)!
        defer { d.removePersistentDomain(forName: name) }
        let store = UserDefaultsADBPortStore(defaults: d), r = ADBScriptRunner()
        r.on(["cec_setting get"], stdout: output(setting: "volume_control_enabled = 0", cec: "hdmi_cec_enabled = 1"))
        r.on(["dumpsys media_session"], stdout: "Sessions Stack - have 0 sessions:\n__UP__\n100.0 50.0\n")
        r.on(["devices"], stdout: "List of devices attached\n\(ip):5555\tdevice\n")
        let c = ADBController(locate: { "/adb" }, makeClient: {
            ADBClient(executable: $0, runner: r, store: store, probe: { _, _ in true })
        })
        var told: [String] = []
        c.onCECVolume = { ip, cec in if cec != nil { told.append(ip) } }
        c.use(ip: ip)
        c.tick(); await c.settle()
        #expect(r.calls.isEmpty, "ADB never worked for it: not asked, the TV would show a question")

        c.worked(ip: "192.0.2.10", port: 5555); await c.settle()
        #expect(store.port(for: "192.0.2.10") == 5555 && store.port(for: ip) == nil, "each TV its own")
        #expect(told.isEmpty)

        c.worked(ip: ip, port: 5555); await c.settle()
        #expect(store.port(for: ip) == 5555 && c.isConnected)
        #expect(told == [ip])

        c.worked(ip: ip, port: 41234); await c.settle()
        #expect(store.port(for: ip) == 5555, "wireless debugging's port lasts until the TV restarts")
    }

    @MainActor @Test func withoutADBNothingIsSwitched() async {
        let c = ADBController(locate: { nil })
        c.use(ip: "192.0.2.9")
        #expect(await c.setCECVolume(true) == false)
    }

    // MARK: - the slider

    @Test func whatTheBoxSaysDecidesNotAStuckWalk() {
        var f = FixedVolume()
        let top = TVVolume(level: 15, max: 15, muted: false)
        let mid = TVVolume(level: 7, max: 15, muted: false)

        // it passes its keys on: no slider, at any level
        f.told(host: "box", keysOnly: true)
        #expect(f.shown(top, host: "box") == nil)
        #expect(f.shown(mid, host: "box") == nil)

        // it says it doesn't: the slider stays, even after a walk that got stuck at the top
        f.told(host: "box", keysOnly: false)
        f.walkStuck(host: "box", level: 15, max: 15, target: 6)
        #expect(f.shown(top, host: "box") == top)

        // it says nothing (no ADB): the old sign is all there is
        f.told(host: "box", keysOnly: nil)
        #expect(f.shown(top, host: "box") == top)
        f.walkStuck(host: "box", level: 15, max: 15, target: 6)
        #expect(f.shown(top, host: "box") == nil)
        #expect(f.shown(mid, host: "box") == mid)

        // another box is not this one
        f.told(host: "box", keysOnly: true)
        #expect(f.shown(top, host: "other") == top)
    }

    @MainActor @Test func theSliderGoesAndComesBackWithWhatTheBoxSays() async {
        let runner = SilentRunner()
        let state = AppState(catt: CattClient(executable: "/usr/bin/catt", runner: runner),
                             browsers: BrowserReader(runner: runner))
        await state.select(device: DeviceInfo(ip: "192.0.2.9", name: "Box", model: "Chromecast"))
        let v = TVVolume(level: 9, max: 15, muted: false)
        state.gotTVVolume(v)
        #expect(state.tvVolume == v)

        state.gotCECVolume(host: "192.0.2.9", CECVolume(forwarding: true))
        #expect(state.tvVolume == nil, "the keys, no slider")
        state.gotCECVolume(host: "192.0.2.8", CECVolume(forwarding: false))      // another box's word
        #expect(state.tvVolume == nil)
        state.gotCECVolume(host: "192.0.2.9", CECVolume(forwarding: false))      // switched off on the TV
        #expect(state.tvVolume == v, "the slider is back with the level the box reported")
        state.gotCECVolume(host: "192.0.2.9", nil)                               // ADB went away
        #expect(state.tvVolume == v)
    }
}
