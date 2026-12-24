// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Testing
import Foundation
@testable import FlingKit

/// Port: which device gets the volume (`AudioChain`), the same cases as
/// android/test/AudioChainCheck.java: an Android TV alone, a box on a network TV, on a TV over
/// HDMI-CEC only, on a receiver / soundbar, a box whose volume is fixed, a network TV alone.
struct AudioChainTests {

    private func box(_ level: Int, _ max: Int) -> AudioChain.Facts {
        var f = AudioChain.Facts()
        f.selfName = "Demo Box"
        f.selfLevel = level
        f.selfMax = max
        return f
    }

    private func withTV(_ f: AudioChain.Facts) -> AudioChain.Facts {
        var f = f
        f.tv = true
        f.tvName = "Demo TV"
        f.tvHost = "192.0.2.10"
        f.tvLevel = 40
        return f
    }

    private func kinds(_ c: AudioChain) -> [AudioChain.Kind] { c.hops.map(\.kind) }

    @Test func anAndroidTVItself() {
        var f = box(20, 100)
        f.selfName = "Demo TV"
        f.selfIsTV = true
        f.tv = true                                   // its own CEC line at address 0: still itself
        var c = AudioChain.decide(f)
        #expect(kinds(c) == [.itself])
        #expect(c.main?.known == true && c.main?.percent == 20)
        #expect(c.main?.via == .device)
        #expect(c.mainIsOnScreen)
        f.selfLevel = -1
        #expect(AudioChain.decide(f).main?.known == false, "no level: the keys")

        // with a soundbar in System Audio: the soundbar is the main one, the TV's keys reach it
        f = box(30, 100)
        f.selfIsTV = true
        f.receiver = true
        f.receiverActive = true
        f.receiverName = "Demo Bar"
        c = AudioChain.decide(f)
        #expect(kinds(c) == [.receiver], "1.1.0: one sound, one control")
        #expect(c.main?.via == .device)
        #expect(c.main?.known == false)
        #expect(c.main?.name == "Demo Bar")
        #expect(!c.mainIsOnScreen)
        #expect(!c.autoOpen, "the TV's own level under it is no box holding the sound down")

        // nothing known at all (no ADB, no CEC): the device itself
        #expect(kinds(AudioChain.decide(box(-1, -1))) == [.itself])
    }

    @Test func aBoxOnANetworkTV() {
        var f = box(15, 15)
        f.tv = true
        f.tvName = "Demo TV"
        f.tvHost = "192.0.2.10"
        f.tvLevel = 23
        var c = AudioChain.decide(f)
        #expect(kinds(c) == [.tv, .box])
        #expect(c.main?.via == .network)
        #expect(c.main?.host == "192.0.2.10")
        #expect(c.main?.known == true && c.main?.percent == 23)
        #expect(!c.autoOpen, "a box at its top stays closed")
        f.selfLevel = 9
        c = AudioChain.decide(f)
        #expect(c.autoOpen, "a box below its top opens by itself")
        #expect(c.hop(.box)?.level == 9)
        // a TV that takes keys only: no level, the box still a tap away
        f.tvLevel = -1
        c = AudioChain.decide(f)
        #expect(kinds(c) == [.tv, .box])
        #expect(c.main?.known == false)
        #expect(c.main?.via == .network)
        // the box's own level unknown (no ADB): just the TV
        #expect(kinds(AudioChain.decide(withTV(box(-1, -1)))) == [.tv])
    }

    @Test func aBoxOnATVOverHDMICECOnly() {
        var f = box(15, 15)
        f.tv = true
        f.tvName = "Demo TV"
        // the box keeps its keys (no forwarding): only the box's own level can be changed
        var c = AudioChain.decide(f)
        #expect(kinds(c) == [.box])
        #expect(c.main?.known == true)
        // the box passes its keys on: the TV's keys through the box, no box slider
        f.selfFixed = true
        c = AudioChain.decide(f)
        #expect(kinds(c) == [.tv])
        #expect(c.main?.via == .device)
        #expect(c.main?.known == false)
        #expect(c.main?.name == "Demo TV")
        #expect(!c.mainIsOnScreen)
    }

    @Test func aBoxOnAReceiverOrSoundbar() {
        var f = withTV(box(15, 15))
        f.receiver = true
        f.receiverActive = true
        f.receiverName = "Demo AVR"
        // over HDMI-CEC only, the box passes its keys on: the receiver's keys; the TV a tap away
        f.selfFixed = true
        var c = AudioChain.decide(f)
        #expect(kinds(c) == [.receiver, .tv])
        #expect(c.main?.via == .device)
        #expect(c.main?.known == false)
        // the receiver on the network with a level: its slider; the TV's and the box's levels under it
        f.selfFixed = false
        f.receiverHost = "192.0.2.20"
        f.receiverLevel = 35
        c = AudioChain.decide(f)
        #expect(kinds(c) == [.receiver, .tv, .box])
        #expect(c.main?.host == "192.0.2.20")
        #expect(c.main?.known == true && c.main?.percent == 35)
        // on the network, keys only
        f.receiverLevel = -1
        c = AudioChain.decide(f)
        #expect(c.main?.via == .network)
        #expect(c.main?.known == false)
        // a receiver FlingPort can't reach (CEC only, the box keeps its keys): the box, not the TV
        f.receiverHost = nil
        c = AudioChain.decide(f)
        #expect(c.main?.kind == .box)
        // a receiver on the bus that isn't playing (System Audio off): the TV as before
        f.receiverActive = false
        c = AudioChain.decide(f)
        #expect(c.main?.kind == .tv)
    }

    @Test func aBoxWithFixedVolumeHasNoSliderAnywhere() {
        var f = withTV(box(15, 15))
        f.selfFixed = true
        #expect(kinds(AudioChain.decide(f)) == [.tv])
        f = box(15, 15)
        f.selfFixed = true
        let c = AudioChain.decide(f)
        #expect(kinds(c) == [.itself])
        #expect(c.main?.known == false, "the keys, no slider")
    }

    @Test func aNetworkTVOnItsOwn() {
        var f = AudioChain.Facts()
        f.direct = true
        f.selfName = "Demo TV"
        f.selfLevel = 12
        f.selfMax = 100
        var c = AudioChain.decide(f)
        #expect(kinds(c) == [.tv])
        #expect(c.main?.known == true && c.main?.percent == 12)
        #expect(c.mainIsOnScreen)
        f.selfLevel = -1
        c = AudioChain.decide(f)
        #expect(c.main?.known == false)
        #expect(c.others.isEmpty)
    }

    // MARK: - what the Mac knows → facts

    @Test func factsFromTheRemoteAndTheBoxsHDMICEC() {
        let v = TVVolume(level: 9, max: 15, muted: false)
        // no ADB: the level, and the old sign of a level held at the top
        var f = AudioChain.facts(name: "Demo Box", reported: v, cec: nil, levelHeld: false)
        #expect(f.selfLevel == 9 && f.selfMax == 15 && !f.selfFixed && !f.tv)
        f = AudioChain.facts(name: "Demo Box", reported: v, cec: nil, levelHeld: true)
        #expect(f.selfFixed)

        // the box says it passes its keys on; the TV and the receiver on its bus
        var cec = CECVolume(forwarding: true, audioSystem: "AVR", audioSystemActive: true)
        cec.tv = true
        cec.tvName = "TV"
        cec.tvVendor = 0x00E091
        cec.audioSystemVendor = 0x0005CD
        f = AudioChain.facts(name: "Demo Box", reported: v, cec: cec, levelHeld: false)
        #expect(f.selfFixed && f.tv && f.receiver && f.receiverActive)
        #expect(f.tvName == nil && f.tvMaker == "LG", "\"TV\" is no name: the maker instead")
        #expect(f.receiverName == nil && f.receiverMaker == "Denon")
        let c = AudioChain.decide(f)
        #expect(kinds(c) == [.receiver])
        #expect(c.main?.via == .device)

        // it says it doesn't: the old sign doesn't count
        cec.forwarding = false
        #expect(!AudioChain.facts(name: "Demo Box", reported: v, cec: cec, levelHeld: true).selfFixed)
        // it doesn't say: the old sign does
        cec.forwarding = nil
        #expect(AudioChain.facts(name: "Demo Box", reported: v, cec: cec, levelHeld: true).selfFixed)
        // a TV itself never has "fixed volume"
        cec.selfIsTV = true
        cec.forwarding = true
        #expect(!AudioChain.facts(name: "Demo TV", reported: v, cec: cec, levelHeld: true).selfFixed)
    }

    @Test func plainCECNamesAndMakers() {
        #expect(AudioChain.plainName(nil) && AudioChain.plainName("") && AudioChain.plainName(" TV "))
        #expect(AudioChain.plainName("avr") && AudioChain.plainName("Audio System") && AudioChain.plainName("Soundbar"))
        #expect(!AudioChain.plainName("Demo Bar 500"))
        #expect(AudioChain.tvMaker(vendor: 0x0000F0) == "Samsung")
        #expect(AudioChain.tvMaker(vendor: 0x123456) == nil)
        #expect(AudioChain.receiverMaker(vendor: 0x00A0DE) == "Yamaha")
        #expect(AudioChain.receiverMaker(vendor: 0x080046) == "Sony", "a TV maker's soundbar")
        #expect(AudioChain.receiverMaker(vendor: nil) == nil)
    }

    // MARK: - the bus as dumpsys hdmi_control prints it

    private let tvLine = "  CEC: logical_address: 0x00 device_type: 0 cec_version: 5 vendor_id: 0x00e091 "
        + "display_name: Demo TV power_status: 0 physical_address: 0x0000 port_id: -1\n"
    private let avrLine = "  CEC: logical_address: 0x05 device_type: 5 cec_version: 5 vendor_id: 41182 "
        + "display_name: AVR power_status: 0 physical_address: 0x1000 port_id: 1\n"

    @Test func theBusSaysWhatIsOnIt() {
        var cec = CECVolume(forwarding: nil)
        CECBus.read("getCecLocalDeviceTypes: [4]\n" + tvLine + avrLine, into: &cec)
        #expect(!cec.selfIsTV)
        #expect(cec.tv && cec.tvName == "Demo TV" && cec.tvVendor == 0x00E091)
        #expect(cec.audioSystemVendor == 0x00A0DE, "a decimal vendor id")

        var me = CECVolume(forwarding: nil)
        CECBus.read("  mDeviceType: 0\n" + tvLine, into: &me)
        #expect(me.selfIsTV, "an Android TV set is a TV itself")

        var none = CECVolume(forwarding: nil)
        CECBus.read("logical_address: 0x00 vendor_id: 0xffffff display_name: TV\n", into: &none)
        #expect(none.tv && none.tvVendor == nil && none.tvName == "TV")
        var empty = CECVolume(forwarding: nil)
        CECBus.read("", into: &empty)
        #expect(!empty.tv && !empty.selfIsTV)
    }

    @Test func theWholeAnswerOverADBFillsTheBus() {
        let out = ["volume_control_enabled = 1", "hdmi_cec_enabled = 1", "null", "null",
                   "getCecLocalDeviceTypes: 4\n" + tvLine + avrLine + "mSystemAudioActivated: true\n"]
            .joined(separator: "\n__FLING__\n")
        let cec = ADBParse.cecVolume(out)
        #expect(cec.forwarding == true && cec.tv && cec.audioSystemActive)
        #expect(cec.tvVendor == 0x00E091 && cec.audioSystemVendor == 0x00A0DE)
        #expect(cec.keysOnly == true)
    }

    // MARK: - the slider's steps

    @Test func aClickMovesOneStepOf5Percent() {
        #expect(VolumeStep.next(level: 37, max: 100, up: true) == 40)
        #expect(VolumeStep.next(level: 37, max: 100, up: false) == 35)
        #expect(VolumeStep.next(level: 40, max: 100, up: true) == 45)
        #expect(VolumeStep.next(level: 40, max: 100, up: false) == 35)
        #expect(VolumeStep.next(level: 100, max: 100, up: true) == 100)
        #expect(VolumeStep.next(level: 0, max: 100, up: false) == 0)
        // a TV that goes to 15: one unit is more than 5 %, so a step is one unit
        #expect(VolumeStep.next(level: 15, max: 15, up: false) == 14)
        #expect(VolumeStep.next(level: 7, max: 15, up: true) == 8)
        #expect(VolumeStep.next(level: 0, max: 15, up: true) == 1)
        // a TV that goes to 60: 5 % is 3 units
        #expect(VolumeStep.next(level: 30, max: 60, up: true) == 33)
        #expect(VolumeStep.next(level: 31, max: 60, up: false) == 30)
        // never a jump to the top
        for max in [15, 30, 60, 100] {
            for level in 0...max {
                let up = VolumeStep.next(level: level, max: max, up: true)
                #expect(up - level <= Swift.max(1, max / 20 + 1))
            }
        }
    }

    @Test func aTickOnEvery5PercentAndAtTheEnds() {
        #expect(VolumeStep.ticks(from: 34, to: 35, max: 100))
        #expect(!VolumeStep.ticks(from: 35, to: 36, max: 100))
        #expect(VolumeStep.ticks(from: 1, to: 0, max: 100))
        #expect(VolumeStep.ticks(from: 99, to: 100, max: 100))
        #expect(!VolumeStep.ticks(from: 40, to: 40, max: 100))
        #expect(VolumeStep.ticks(from: 7, to: 8, max: 15), "every unit of a 15-step TV is past a mark")
    }

    @Test func aClickOnTheHandleGrabsItAClickAwayIsAStep() {
        #expect(!VolumeStep.isStep(distance: 0))
        #expect(!VolumeStep.isStep(distance: -10))
        #expect(VolumeStep.isStep(distance: 30))
        #expect(VolumeStep.isStep(distance: -30))
    }

    // MARK: - the panel's chain

    @MainActor @Test func theChosenBoxsChainFollowsWhatItSays() async {
        let runner = SilentRunner()
        let state = AppState(catt: CattClient(executable: "/usr/bin/catt", runner: runner),
                             browsers: BrowserReader(runner: runner))
        await state.select(device: DeviceInfo(ip: "192.0.2.9", name: "Demo Box", model: "Chromecast"))
        state.gotTVVolume(TVVolume(level: 9, max: 15, muted: false))
        #expect(state.audioChain.hops.map(\.kind) == [.itself])
        #expect(state.audioChain.main?.level == 9)

        // the box passes its keys on to the TV: the TV's keys, no box slider
        var cec = CECVolume(forwarding: true)
        cec.tv = true
        cec.tvVendor = 0x00E091
        state.gotCECVolume(host: "192.0.2.9", cec)
        var c = state.audioChain
        #expect(c.hops.map(\.kind) == [.tv])
        #expect(c.main?.maker == "LG" && c.main?.known == false)

        // an Android TV set with a soundbar playing: the soundbar's keys, the TV's level under them
        cec = CECVolume(forwarding: false, audioSystem: "Demo Bar", audioSystemActive: true)
        cec.selfIsTV = true
        state.gotCECVolume(host: "192.0.2.9", cec)
        c = state.audioChain
        #expect(c.hops.map(\.kind) == [.receiver], "1.1.0: one sound, one control")
        #expect(c.main?.name == "Demo Bar")
        #expect(c.others.isEmpty)

        // another TV chosen: nothing of the last one's bus
        await state.select(device: DeviceInfo(ip: "192.0.2.8", name: "Other", model: "Chromecast"))
        #expect(state.cecVolume == nil)
        #expect(state.audioChain.hops.map(\.kind) == [.itself])
    }
}
