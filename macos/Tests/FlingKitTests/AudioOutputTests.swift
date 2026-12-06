// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Testing
import Foundation
@testable import FlingKit

/// Port: where the sound goes, from `dumpsys audio` over ADB (`AudioOutputParse`), and what the
/// volume block shows for it (`AudioChain`): a Bluetooth speaker, a soundbar on optical with
/// fixed volume, HDMI ARC with HDMI-CEC, a USB DAC, no ADB.
///
/// The fixtures are representative of AOSP's `dumpsys audio` on Android 9–14 (AudioService /
/// AudioDeviceBroker dump formats), written for these tests — not taken from a specific device.
/// Names are demo names.
struct AudioOutputTests {

    // MARK: - fixtures (representative, not from a specific device)

    /// Android 9 (a Fire TV style box): a Bluetooth speaker plays; the old one-number masks.
    static let android9Bluetooth = """
    Audio routes:
      mMainType=0x0
      mBluetoothName=Demo Speaker
    Audio event log: phone state
    Stream volumes (device: index)
    - STREAM_VOICE_CALL:
       Muted: false
       Min: 1
       Max: 5
       Current: 2 (speaker): 4, 80 (bt_a2dp): 5, 40000000 (default): 4
       Devices: speaker
    - STREAM_MUSIC:
       Muted: false
       Min: 0
       Max: 15
       Current: 400 (hdmi): 15, 80 (bt_a2dp): 8, 40000000 (default): 11
       Devices: bt_a2dp
    - STREAM_ALARM:
       Muted: false
       Min: 0
       Max: 7
       Current: 40000000 (default): 6
       Devices: speaker

    Ringer mode:
    - mode (internal) = NORMAL
      mFixedVolumeDevices=0x40400
      mFullVolumeDevices=0x0
      mUseFixedVolume=false
    Audio event log: volume changes (logged when command received by AudioService)
    11-02 20:14:03.120 adjustStreamVolume(stream:STREAM_MUSIC dir:ADJUST_RAISE flags:0x1111) from u/pid:1000/1234
    """

    /// Android 12 box (as a Mi box answers): HDMI to the TV, its level held for HDMI-CEC.
    static let android12HDMI = """
    Audio routes:
      mMainType=0x0
      mBluetoothName=null
    Stream volumes (device: index)
    - STREAM_MUSIC:
       Muted: false
       Muted Internally: false
       Min: 0
       Max: 15
       streamVolume:15
       Current: 400 (hdmi): 15, 40000000 (default): 15
       Devices: hdmi(400)
    - STREAM_ALARM:
       Devices: hdmi(400)
      mFixedVolumeDevices=0x400
      mFullVolumeDevices=
    """

    /// Android 12 box with a Bluetooth speaker: the name only in AudioDeviceBroker's list.
    static let android12Bluetooth = """
    Audio routes:
      mMainType=0x0
      mBluetoothName=null
    AudioDeviceBroker:
     mConnectedDevices:
      DeviceInfo: type:0x80 (bt_a2dp) name:Demo Party Box addr:00:00:00:00:00:00 codec: 0 peer addr:null group:-1
    Stream volumes (device: index)
    - STREAM_MUSIC:
       Muted: false
       Min: 0
       Max: 15
       streamVolume:9
       Current: 400 (hdmi): 15, 80 (bt_a2dp): 9, 40000000 (default): 15
       Devices: bt_a2dp(80)
      mFixedVolumeDevices=0x400
      mFullVolumeDevices=
    """

    /// Android 11 TV set: a soundbar on optical (S/PDIF), fixed, no HDMI-CEC.
    static let android11Optical = """
    Stream volumes (device: index)
    - STREAM_MUSIC:
       Muted: false
       Muted Internally: false
       Min: 0
       Max: 100
       streamVolume:100
       Current: 2 (speaker): 30, 80000 (spdif): 100, 40000000 (default): 30
       Devices: spdif(80000)
      mFixedVolumeDevices=0x400,0x80000
      mFullVolumeDevices=
    """

    /// Android 13 TV set: a soundbar over HDMI ARC in System Audio (full volume, keys over CEC).
    static let android13ARC = """
    Stream volumes (device: index)
    - STREAM_MUSIC:
       Muted: false
       Min: 0
       Max: 100
       streamVolume:100
       Current: 2 (speaker): 25, 40000 (hdmi_arc): 100, 40000000 (default): 25
       Devices: hdmi_arc(40000)
      mFixedVolumeDevices=0x400
      mFullVolumeDevices=0x40000,0x40001
    """

    /// Android 14 box with a USB DAC.
    static let android14USB = """
    AudioDeviceBroker:
     mConnectedDevices:
      [DeviceInfo: type:0x4000 (usb_device) name:USB-Audio - Demo DAC addr:card=1;device=0 codec: 0]
    Stream volumes (device: index)
    - STREAM_MUSIC:
       Muted: false
       Min: 0
       Max: 15
       streamVolume:6
       Current: 400 (hdmi): 15, 4000 (usb_device): 6, 40000000 (default): 15
       Devices: usb_device(4000)
      mFixedVolumeDevices=0x400
      mFullVolumeDevices=
    """

    // MARK: - the parser

    @Test func aBluetoothSpeakerOnAndroid9() throws {
        let o = try #require(AudioOutputParse.parse(Self.android9Bluetooth))
        #expect(o.port == .bluetooth && o.device == "bt_a2dp")
        #expect(o.name == "Demo Speaker")
        #expect(o.level == 8 && o.max == 15)
        #expect(!o.fixed, "the old mask 0x40400 holds HDMI and ARC, not Bluetooth")
        #expect(o.external)
    }

    @Test func aBluetoothSpeakerNamedOnlyInTheDeviceList() throws {
        let o = try #require(AudioOutputParse.parse(Self.android12Bluetooth))
        #expect(o.port == .bluetooth)
        #expect(o.name == "Demo Party Box")
        #expect(o.level == 9 && o.max == 15)
    }

    @Test func aBoxOnHDMIIsHeldForCEC() throws {
        let o = try #require(AudioOutputParse.parse(Self.android12HDMI))
        #expect(o.port == .hdmi && o.fixed && !o.external)
        #expect(o.name == nil, "mBluetoothName=null is no name")
    }

    @Test func opticalWithFixedVolume() throws {
        let o = try #require(AudioOutputParse.parse(Self.android11Optical))
        #expect(o.port == .optical && o.fixed && o.external)
    }

    @Test func hdmiARCInSystemAudio() throws {
        let o = try #require(AudioOutputParse.parse(Self.android13ARC))
        #expect(o.port == .hdmiARC && o.full && !o.fixed && o.arc)
    }

    @Test func aUSBDAC() throws {
        let o = try #require(AudioOutputParse.parse(Self.android14USB))
        #expect(o.port == .usb && o.name == "Demo DAC" && o.level == 6 && !o.fixed)
    }

    @Test func nothingReadable() {
        #expect(AudioOutputParse.parse("") == nil)
        #expect(AudioOutputParse.parse("Can't find service: audio") == nil)
        #expect(AudioOutputParse.parse("- STREAM_MUSIC:\n   Devices: default\n") == nil)
    }

    @Test func outputNamesAndMasks() {
        #expect(AudioOutputParse.port("hdmi_earc") == .hdmiEARC)
        #expect(AudioOutputParse.port("ble_speaker") == .bluetooth)
        #expect(AudioOutputParse.port("aux_line") == .line)
        #expect(AudioOutputParse.port("usb_headset") == .usb)
        #expect(AudioOutputParse.listed(0x80000, in: [0x400, 0x80000]))
        #expect(AudioOutputParse.listed(0x400, in: [0x40400]), "an Android 9 mask")
        #expect(!AudioOutputParse.listed(0x80, in: [0x40400]))
        #expect(!AudioOutputParse.listed(0x40000, in: [0x40001]), "eARC's own number is no mask")
        // a name fit to show: no control characters, not too long
        #expect(AudioOutputParse.clean("Demo\u{7}<b>Speaker</b>") == "DemobSpeakerb")
        #expect(AudioOutputParse.clean(String(repeating: "x", count: 80)).count == 40)
    }

    /// The filter run on the device keeps every line the parser reads.
    @Test func theFilterOnTheDeviceKeepsWhatIsRead() throws {
        let cmd = ADBClient.audioOutputCommand
        let start = try #require(cmd.firstIndex(of: "'")), end = try #require(cmd.lastIndex(of: "'"))
        let pattern = String(cmd[cmd.index(after: start)..<end])
        let re = try NSRegularExpression(pattern: pattern)
        for fixture in [Self.android9Bluetooth, Self.android12Bluetooth, Self.android11Optical,
                        Self.android13ARC, Self.android14USB, Self.android12HDMI] {
            let kept = fixture.split(whereSeparator: \.isNewline).map(String.init).filter {
                re.firstMatch(in: $0, range: NSRange($0.startIndex..., in: $0)) != nil
            }.joined(separator: "\n")
            #expect(AudioOutputParse.parse(kept) == AudioOutputParse.parse(fixture))
            #expect(!kept.contains("adjustStreamVolume"), "the event logs stay on the TV")
        }
    }

    @Test func theWholeADBAnswerCarriesTheOutput() {
        let answer = ["volume_control_enabled = 1", "hdmi_cec_enabled = 1", "null", "null",
                      "  CEC: logical_address: 0x00 device_type: 0 vendor_id: 0x00e091 display_name: TV\n",
                      Self.android9Bluetooth].joined(separator: "\n__FLING__\n")
        let cec = ADBParse.cecVolume(answer)
        #expect(cec.forwarding == true && cec.tv)
        #expect(cec.output?.port == .bluetooth)
        #expect(cec.keysOnly == false, "a Bluetooth speaker's level is the box's own, CEC or not")
        // an answer from before (no audio part): no output, as before
        #expect(ADBParse.cecVolume(answer.components(separatedBy: "\n__FLING__\n").prefix(5)
            .joined(separator: "\n__FLING__\n")).output == nil)
    }

    // MARK: - what the volume block shows

    private func boxOnLG(_ out: String?, forwarding: Bool = true, selfIsTV: Bool = false) -> AudioChain {
        var cec = CECVolume(forwarding: forwarding)
        cec.tv = true
        cec.tvVendor = 0x00E091
        cec.selfIsTV = selfIsTV
        cec.output = out.flatMap(AudioOutputParse.parse)
        return AudioChain.decide(AudioChain.facts(name: "Demo Box", reported: nil, cec: cec, levelHeld: false))
    }

    @Test func aBluetoothSpeakerIsTheMainOneWithItsLevel() {
        let c = boxOnLG(Self.android9Bluetooth)
        #expect(c.hops.map(\.kind) == [.speaker], "the TV behind the box plays nothing")
        #expect(c.main?.name == "Demo Speaker" && c.main?.port == .bluetooth)
        #expect(c.main?.via == .device, "the box's own keys / slider")
        #expect(c.main?.level == 8 && c.main?.max == 15)
        #expect(!c.mainIsOnScreen, "its name is shown over the slider")
        // the remote's own word on the level comes first
        var cec = CECVolume(forwarding: true)
        cec.output = AudioOutputParse.parse(Self.android9Bluetooth)
        let f = AudioChain.facts(name: "Demo Box", reported: TVVolume(level: 10, max: 15, muted: false), cec: cec, levelHeld: false)
        #expect(AudioChain.decide(f).main?.level == 10)
    }

    @Test func opticalFixedSaysTheVolumeIsSetOnTheSoundbar() {
        let c = boxOnLG(Self.android11Optical, forwarding: false, selfIsTV: true)
        #expect(c.hops.count == 1)
        #expect(c.main?.kind == .speaker && c.main?.port == .optical)
        #expect(c.main?.fixed == true && c.main?.known == false, "no useless slider")
        #expect(c.main?.via == .device, "mute still goes through the set")
    }

    @Test func hdmiARCWithCEC() {
        // a soundbar in System Audio on the bus: it, named with the output
        var cec = CECVolume(forwarding: false, audioSystem: "Demo Bar", audioSystemActive: true)
        cec.selfIsTV = true
        cec.output = AudioOutputParse.parse(Self.android13ARC)
        var c = AudioChain.decide(AudioChain.facts(name: "Demo TV", reported: TVVolume(level: 25, max: 100, muted: false),
                                                   cec: cec, levelHeld: false))
        #expect(c.main?.kind == .receiver && c.main?.name == "Demo Bar" && c.main?.port == .hdmiARC)
        #expect(c.main?.via == .device, "the set's keys go to it over HDMI-CEC")
        // ARC in full volume with nothing named on the bus: still the soundbar's keys
        cec = CECVolume(forwarding: nil)
        cec.selfIsTV = true
        cec.output = AudioOutputParse.parse(Self.android13ARC)
        c = AudioChain.decide(AudioChain.facts(name: "Demo TV", reported: nil, cec: cec, levelHeld: false))
        #expect(c.hops.map(\.kind) == [.receiver])
        #expect(c.main?.port == .hdmiARC && c.main?.name == nil && !c.main!.fixed && !c.main!.known)
        // ARC on the set's own level (not full, not fixed): the set's slider, named "HDMI ARC"
        var o = AudioOutputParse.parse(Self.android13ARC)!
        o.full = false
        cec.output = o
        c = AudioChain.decide(AudioChain.facts(name: "Demo TV", reported: TVVolume(level: 25, max: 100, muted: false),
                                               cec: cec, levelHeld: false))
        #expect(c.main?.kind == .speaker && c.main?.port == .hdmiARC && c.main?.level == 25)
    }

    @Test func aUSBDACIsTheMainOne() {
        let c = boxOnLG(Self.android14USB)
        #expect(c.hops.map(\.kind) == [.speaker])
        #expect(c.main?.name == "Demo DAC" && c.main?.port == .usb && c.main?.level == 6)
    }

    @Test func hdmiToTheTVChangesNothing() {
        let with = boxOnLG(Self.android12HDMI)
        let without = boxOnLG(nil)
        #expect(with == without)
        #expect(with.hops.map(\.kind) == [.tv])
    }

    @Test func noADBKeepsWhatWasThere() {
        let f = AudioChain.facts(name: "Demo Box", reported: TVVolume(level: 7, max: 15, muted: false), cec: nil, levelHeld: false)
        let c = AudioChain.decide(f)
        #expect(c.hops.map(\.kind) == [.itself] && c.main?.level == 7 && c.main?.port == nil)
    }
}
