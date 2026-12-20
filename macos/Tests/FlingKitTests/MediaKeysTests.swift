// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// The Mac's media and volume keys on the TV (MediaKeys.swift). swift-testing: needs full Xcode.
import Foundation
import Testing
@testable import FlingKit

@Suite struct MediaKeysTests {
    /// data1 as macOS packs it: key type, state (0x0A down / 0x0B up), repeat bit.
    func data1(_ type: Int, down: Bool, repeat r: Bool = false) -> Int {
        (type << 16) | ((down ? 0x0A : 0x0B) << 8) | (r ? 1 : 0)
    }

    func down(_ k: MediaKey, repeat r: Bool = false) -> MediaKeyEvent { MediaKeyEvent(key: k, down: true, isRepeat: r) }
    func up(_ k: MediaKey) -> MediaKeyEvent { MediaKeyEvent(key: k, down: false, isRepeat: false) }

    @Test func test_events_are_read_from_data1() {
        #expect(MediaKeyEvent(subtype: 8, data1: data1(0, down: true)) == down(.volumeUp))
        #expect(MediaKeyEvent(subtype: 8, data1: data1(1, down: true, repeat: true)) == down(.volumeDown, repeat: true))
        #expect(MediaKeyEvent(subtype: 8, data1: data1(16, down: false)) == up(.playPause))
        #expect(MediaKeyEvent(subtype: 8, data1: data1(20, down: true))?.key == .previous)     // F7
        #expect(MediaKeyEvent(subtype: 8, data1: data1(19, down: true))?.key == .next)         // F9
        #expect(MediaKeyEvent(subtype: 8, data1: data1(7, down: true))?.key == .mute)
        #expect(MediaKeyEvent(subtype: 7, data1: data1(0, down: true)) == nil)                 // not aux buttons
        #expect(MediaKeyEvent(subtype: 8, data1: data1(2, down: true)) == nil)                 // brightness: the Mac's
        #expect(MediaKeyEvent(subtype: 8, data1: data1(14, down: true)) == nil)                // eject
        #expect(MediaKeyEvent(subtype: 8, data1: (0 << 16) | (0x0C << 8)) == nil)              // unknown state
    }

    @Test func test_every_key_is_a_bridge_action() {
        for k in MediaKey.allCases { #expect(BridgeActions.action(k.action) != nil, "\(k)") }
        #expect(MediaKey.volumeUp.repeats && MediaKey.volumeDown.repeats)
        #expect(!MediaKey.playPause.repeats && !MediaKey.mute.repeats && !MediaKey.next.repeats)
    }

    @Test func test_off_or_without_a_tv_the_keys_stay_the_macs() {
        var r = MediaKeyRouter()
        #expect(r.decide(down(.volumeUp), enabled: false, tvChosen: true, modifiers: false, now: 0) == .passThrough)
        #expect(r.decide(up(.volumeUp), enabled: false, tvChosen: true, modifiers: false, now: 0) == .passThrough)
        #expect(r.decide(down(.playPause), enabled: true, tvChosen: false, modifiers: false, now: 1) == .passThrough)
        #expect(r.decide(up(.playPause), enabled: true, tvChosen: false, modifiers: false, now: 1) == .passThrough)
        #expect(r.decide(down(.mute), enabled: true, tvChosen: true, modifiers: true, now: 2) == .passThrough)
    }

    @Test func test_a_press_goes_to_the_tv_and_its_release_is_kept_from_the_mac() {
        var r = MediaKeyRouter()
        #expect(r.decide(down(.playPause), enabled: true, tvChosen: true, modifiers: false, now: 0) == .take(action: "play_pause"))
        #expect(r.decide(up(.playPause), enabled: true, tvChosen: true, modifiers: false, now: 0.1) == .take(action: nil))
        // the release follows its press even when the setting changed in between
        #expect(r.decide(down(.mute), enabled: true, tvChosen: true, modifiers: false, now: 1) == .take(action: "mute"))
        #expect(r.decide(up(.mute), enabled: false, tvChosen: false, modifiers: false, now: 1.1) == .take(action: nil))
        #expect(r.decide(up(.mute), enabled: true, tvChosen: true, modifiers: false, now: 1.2) == .passThrough)
    }

    @Test func test_held_volume_repeats_at_the_panels_pace_others_once() {
        var r = MediaKeyRouter()
        #expect(r.decide(down(.volumeUp), enabled: true, tvChosen: true, modifiers: false, now: 0) == .take(action: "vol_up"))
        #expect(r.decide(down(.volumeUp, repeat: true), enabled: true, tvChosen: true, modifiers: false, now: 0.08) == .take(action: nil))
        #expect(r.decide(down(.volumeUp, repeat: true), enabled: true, tvChosen: true, modifiers: false, now: 0.16) == .take(action: "vol_up"))
        #expect(r.decide(down(.volumeUp, repeat: true), enabled: true, tvChosen: true, modifiers: false, now: 0.24) == .take(action: nil))
        #expect(r.decide(down(.volumeUp, repeat: true), enabled: true, tvChosen: true, modifiers: false, now: 0.30) == .take(action: "vol_up"))
        #expect(r.decide(down(.next), enabled: true, tvChosen: true, modifiers: false, now: 1) == .take(action: "next"))
        #expect(r.decide(down(.next, repeat: true), enabled: true, tvChosen: true, modifiers: false, now: 1.5) == .take(action: nil))
    }

    @Test func test_a_repeat_of_a_press_the_mac_had_stays_the_macs() {
        var r = MediaKeyRouter()
        #expect(r.decide(down(.volumeDown), enabled: true, tvChosen: false, modifiers: false, now: 0) == .passThrough)
        // the TV is chosen while the key is held: the rest of that hold is still the Mac's
        #expect(r.decide(down(.volumeDown, repeat: true), enabled: true, tvChosen: true, modifiers: false, now: 0.5) == .passThrough)
        #expect(r.decide(up(.volumeDown), enabled: true, tvChosen: true, modifiers: false, now: 0.6) == .passThrough)
    }

    @Test func test_the_setting_is_off_out_of_the_box() {
        let d = UserDefaults(suiteName: "MediaKeysTests-\(UUID().uuidString)")!
        #expect(MediaKeySetting.load(d) == false)
        MediaKeySetting.save(true, d)
        #expect(MediaKeySetting.load(d) == true)
        MediaKeySetting.save(false, d)
        #expect(MediaKeySetting.load(d) == false)
    }
}
