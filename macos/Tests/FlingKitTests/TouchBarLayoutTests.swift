// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Testing
@testable import FlingKit

/// Port: what is on the Touch Bar (TouchBarLayout.swift), for a TV with every key and for one with few.
struct TouchBarLayoutTests {
    typealias L = TouchBarLayout

    @Test func modeFollowsThePanel() {
        #expect(L.mode(casting: true, paired: false, hasTV: false) == .casting)
        #expect(L.mode(casting: false, paired: true, hasTV: false) == .noTV)
        #expect(L.mode(casting: false, paired: false, hasTV: true) == .unpaired)
        #expect(L.mode(casting: false, paired: true, hasTV: true) == .remote)
    }

    @Test func aTVWithEveryKey() {
        // an Android TV says nothing about its keys: all of them
        #expect(L.items(.remote, volumeSlider: true)
                == [.tv, .back, .home, .play, .smallSpace, .volume, .mute, .flexibleSpace, .power])
        #expect(L.items(.remote, volumeSlider: false)
                == [.tv, .back, .home, .play, .smallSpace, .volDown, .volUp, .mute, .flexibleSpace, .power])
    }

    @Test func aTVWithFewKeysShowsOnlyThose() {
        // a DLNA renderer: play / pause, volume and mute; no Back, no Home
        let dlna: (Int32) -> Bool = { NetTVKind.dlna.has(key: $0) }
        let bar = L.items(.remote, volumeSlider: false, hasKey: dlna)
        #expect(!bar.contains(.back) && !bar.contains(.home))
        #expect(bar.contains(.play) == dlna(ATVKeyCode.mediaPlayPause))
        #expect(bar.contains(.volUp) == dlna(ATVKeyCode.volumeUp))
        #expect(bar.first == .tv && bar.last == .power)                  // power goes its own way: always there
        // nothing but power: no stray space between groups that aren't there
        #expect(L.items(.remote, volumeSlider: false, hasKey: { $0 == ATVKeyCode.power }) == [.tv, .flexibleSpace, .power])
        // every kind of network TV: the bar holds only keys that TV has
        for kind in NetTVKind.allCases {
            for item in L.items(.remote, volumeSlider: false, hasKey: { kind.has(key: $0) }) {
                if let key = item.key { #expect(kind.has(key: key), "\(kind) \(item)") }
            }
        }
    }

    @Test func castingAndPairing() {
        #expect(L.items(.casting, volumeSlider: true) == [.tv, .rewind, .play, .forward, .smallSpace, .time, .castVolume])
        #expect(L.items(.casting, volumeSlider: false) == [.tv, .rewind, .play, .forward, .smallSpace, .time, .volDown, .volUp])
        #expect(L.items(.unpaired, volumeSlider: false) == [.tv, .pair])
        #expect(L.items(.noTV, volumeSlider: false) == [.pair])           // no TV: no name either
    }

    @Test func whatCustomizeMayUse() {
        for mode in L.Mode.allCases {
            for slider in [true, false] {
                let allowed = L.allowed(mode, volumeSlider: slider)
                let shown = L.items(mode, volumeSlider: slider).filter { !$0.isSpace }
                #expect(Set(shown).isSubset(of: Set(allowed)))            // the standard set can be put back
                #expect(allowed.contains(.flexibleSpace))
                #expect(Set(allowed).count == allowed.count)
            }
        }
        // a key the TV lacks can't be added by hand either
        #expect(!L.allowed(.remote, volumeSlider: false, hasKey: { $0 != ATVKeyCode.home }).contains(.home))
    }

    @Test func everyItemHasANameForVoiceOver() {
        for item in L.Item.allCases where !item.isSpace { #expect(!item.label.isEmpty, "\(item)") }
    }
}
