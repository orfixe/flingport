// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Testing
import Foundation
import CoreGraphics
@testable import FlingKit

/// Port: the D-pad / Media presets, the keys' look, the pairing offer and the now-playing card
/// (desktop tests/test_layout.py and the PC panel's 0.10.7 rules).
struct PanelPresetTests {
    @Test func dpadPreset() {
        let l = PanelLayout.preset("dpad")
        #expect(l.normalized().preset == "dpad")
        #expect(l.pad == "dpad" && l.onlyMode == .dpad)
        #expect(!l.shows("apps") && !l.shows("keyboard") && !l.shows("cast"))
        #expect(l.shows("tv") && l.shows("modes") && l.shows("volume"))
        #expect(l.keyScale == 1.25)
        #expect(abs(l.ringScale - 1.5) < 1e-9)          // bigger alone: 1.25 × 1.2
    }

    @Test func mediaPreset() {
        let l = PanelLayout.preset("media")
        #expect(l.normalized().preset == "media")
        #expect(l.onlyMode == .media)
        #expect(l.castFirst && l.shows("cast"))
        #expect(!l.shows("apps") && !l.shows("keyboard"))
        #expect(l.ringScale == l.keyScale)
    }

    @Test func padIsPartOfThePreset() {
        // the same blocks with the tabs are not the D-pad preset any more
        let tabs = PanelLayout.preset("dpad").withPad(nil)
        #expect(tabs.preset == nil && tabs.onlyMode == nil)
        #expect(PanelLayout.standard.withPad("media").preset == nil)
        #expect(PanelLayout.standard.withPad("media").onlyMode == .media)
        #expect(PanelLayout(preset: nil, order: [], hidden: [], tiles: 0, keys: "m", pad: "nope").normalized().pad == nil)
        #expect(PanelLayout.presetIDs.allSatisfy { PanelLayout.presetNames[$0] != nil })
    }

    @Test func olderStoredLayoutHasNoPad() throws {
        let d = UserDefaults(suiteName: "layout-\(UUID().uuidString)")!
        let old = #"{"preset":"big","order":["tv","modes","volume","apps","keyboard","cast"],"hidden":[],"tiles":3,"keys":"l"}"#
        d.set(Data(old.utf8), forKey: "panelLayout")
        let l = PanelLayout.load(d)
        #expect(l.preset == "big" && l.pad == nil)
        PanelLayout.preset("media").save(d)
        #expect(PanelLayout.load(d).preset == "media")
        #expect(PanelLayout.load(d).pad == "media")
    }
}

struct KeyLookTests {
    @Test func defaultsAndStorage() {
        let d = UserDefaults(suiteName: "look-\(UUID().uuidString)")!
        #expect(KeyLook.load(d) == .standard)
        d.set("sparkly", forKey: "keysStyle")
        d.set("hexagon", forKey: "keysShape")
        #expect(KeyLook.load(d) == .standard)            // unknown values → the default
        KeyLook(style: .outline, shape: .square).save(d)
        #expect(KeyLook.load(d) == KeyLook(style: .outline, shape: .square))
        KeyLook.standard.save(d)
        #expect(d.string(forKey: "keysStyle") == nil && d.string(forKey: "keysShape") == nil)
    }

    @Test func styleMapping() {
        let tonal = KeyLook(style: .tonal)
        #expect(tonal.paint(accented: false) == .init(fill: .tonal, ink: .normal, line: .none, hover: .accentSoft))
        #expect(tonal.paint(accented: true).fill == .accentSoft)
        #expect(tonal.paint(accented: true).ink == .accent)

        let filled = KeyLook(style: .filled)
        #expect(filled.paint(accented: false).fill == .accent)
        #expect(filled.paint(accented: false).ink == .onAccent)
        #expect(filled.paint(accented: true, ringArrow: false).fill == .accent)
        // the ring's arrows stay tonal so that OK stands out
        #expect(filled.paint(accented: false, ringArrow: true).fill == .tonal)

        let outline = KeyLook(style: .outline)
        #expect(outline.paint(accented: false) == .init(fill: .clear, ink: .normal, line: .subtle, hover: .faint))
        #expect(outline.paint(accented: true).line == .accent)

        let ghost = KeyLook(style: .ghost)
        #expect(ghost.paint(accented: false) == .init(fill: .clear, ink: .normal, line: .none, hover: .tonal))
        #expect(ghost.paint(accented: true).fill == .tonal)
        #expect(KeyLook.pressed.fill == .accent && KeyLook.pressed.ink == .onAccent)
    }

    /// Raised, Glass and High contrast (desktop fling_app.key_colors).
    @Test func newLooks() {
        let soft = KeyLook(style: .soft)
        #expect(soft.paint(accented: false) == .init(fill: .raised, ink: .normal, line: .none, hover: .lift, effect: .raised))
        #expect(soft.paint(accented: true).fill == .accentSoft && soft.paint(accented: true).effect == .raised)
        // the pad is one raised piece with flat arrows on it
        #expect(soft.paint(accented: false, ringArrow: true).fill == .clear)
        #expect(soft.paint(accented: false, ringArrow: true).effect == .flat)
        #expect(soft.ring == .init(fill: .raised, line: .none, lineWidth: 0, effect: .raised))

        let glass = KeyLook(style: .glass)
        #expect(glass.paint(accented: false) == .init(fill: .glass, ink: .normal, line: .glass, hover: .glassLight, effect: .glass))
        #expect(glass.paint(accented: true).fill == .accentGlass && glass.paint(accented: true).line == .accentGlass)
        #expect(glass.ring?.effect == .glass)

        let contrast = KeyLook(style: .contrast)
        #expect(contrast.paint(accented: false) == .init(fill: .window, ink: .normal, line: .firm, hover: .contrast))
        #expect(contrast.paint(accented: false).lineWidth(accented: false) == 2)
        #expect(contrast.paint(accented: true) == .init(fill: .ink, ink: .window, line: .none, hover: .inkSoft))
        #expect(contrast.paint(accented: false, ringArrow: true).line == .none)
        #expect(contrast.ring == .init(fill: .clear, line: .firm, lineWidth: 2, effect: .flat))
        // pressed: the text colour, OK still the accent
        #expect(contrast.pressedPaint(accented: false).fill == .ink && contrast.pressedPaint(accented: false).ink == .window)
        #expect(contrast.pressedPaint(accented: true) == KeyLook.pressed)
        #expect(soft.pressedPaint(accented: false) == KeyLook.pressed)

        #expect(KeyLook(style: .ghost).ring == nil)
        #expect(KeyLook(style: .outline).ring?.line == .subtle)
        #expect(KeyLook(style: .tonal).paint(accented: false).effect == .flat)
        #expect(KeyLook(style: .tonal).paint(accented: false).lineWidth(accented: false) == 1.25)
    }

    @Test func newLooksAreStored() {
        let d = UserDefaults(suiteName: "PanelLookTests-new-\(UUID().uuidString)")!
        for style in [KeyStyle.soft, .glass, .contrast] {
            KeyLook(style: style, shape: .squircle).save(d)
            #expect(KeyLook.load(d) == KeyLook(style: style, shape: .squircle))
        }
    }

    @Test func shapes() {
        #expect(KeyLook(shape: .round).cornerRadius(width: 30, height: 30) == 15)
        #expect(KeyLook(shape: .round).cornerRadius(width: 92, height: 28) == 14)    // a capsule
        #expect(abs(KeyLook(shape: .squircle).cornerRadius(width: 50, height: 50) - 17) < 1e-9)
        #expect(abs(KeyLook(shape: .square).cornerRadius(width: 50, height: 50) - 7) < 1e-9)
        #expect(KeyLook.pressScale(pressed: true, reduceMotion: false) < 1)
        #expect(KeyLook.pressScale(pressed: true, reduceMotion: true) == 1)
        #expect(KeyLook.pressScale(pressed: false, reduceMotion: false) == 1)
        #expect(KeyStyle.allCases.map(\.title) == ["Tonal", "Filled", "Outline", "No fill", "Raised", "Glass", "High contrast"])
        #expect(KeyShape.allCases.map(\.title) == ["Round", "Rounded", "Square"])
    }
}

struct PairOfferTests {
    let tv = "192.0.2.10"

    @Test func noTVNoOffer() {
        let o = PairOffer.decide(device: nil, paired: false, declined: [], forgot: false)
        #expect(!o.showsOffer && !o.showsWake && !o.showsNotNeeded)
        #expect(!PairOffer.decide(device: nil, paired: false, declined: [], forgot: true).showsOffer)
    }

    @Test func unpairedTVGetsOfferWithNotNeeded() {
        let o = PairOffer.decide(device: tv, paired: false, declined: [], forgot: false)
        #expect(o.showsOffer && o.showsWake && o.showsNotNeeded)
        #expect(!PairOffer.decide(device: tv, paired: true, declined: [], forgot: false).showsOffer)
    }

    @Test func declinedHidesOnlyThatTV() {
        #expect(!PairOffer.decide(device: tv, paired: false, declined: [tv], forgot: false).showsOffer)
        #expect(PairOffer.decide(device: "192.0.2.11", paired: false, declined: [tv], forgot: false).showsOffer)
    }

    @Test func forgottenTVOffersPairingAgain() {
        // a Chromecast / speaker (no remote port) or one not checked yet: nothing to pair
        #expect(!PairOffer.decide(device: tv, paired: false, declined: [], forgot: false, hasRemote: false).showsOffer)
        let unknown = PairOffer.decide(device: tv, paired: false, declined: [], forgot: false, hasRemote: nil)
        #expect(unknown.showsWake && !unknown.showsPair)     // "Turn TV On" stays, pairing waits
        let o = PairOffer.decide(device: tv, paired: false, declined: [tv], forgot: true)
        #expect(o.showsOffer && !o.showsNotNeeded && !o.showsWake)
    }

    @Test func declineStorage() {
        let d = UserDefaults(suiteName: "pair-\(UUID().uuidString)")!
        #expect(PairOffer.declined(d).isEmpty)
        PairOffer.decline(tv, d)
        PairOffer.decline(tv, d)
        PairOffer.decline("192.0.2.11", d)
        #expect(PairOffer.declined(d) == [tv, "192.0.2.11"])
        PairOffer.undecline(tv, d)
        PairOffer.undecline("192.0.2.11", d)
        #expect(d.object(forKey: "pairNotNeeded") == nil)
    }
}

struct NowPlayingCardTests {
    @Test func theBarIsDrawnWhenItMoves() {
        #expect(NowPlayingCard.step(duration: 7200, moving: true) == 1)
        #expect(NowPlayingCard.step(duration: 10, moving: true) == 1.0 / 30)
        #expect(abs(NowPlayingCard.step(duration: 210, moving: true) - 0.3) < 0.001)
        #expect(NowPlayingCard.step(duration: 10, moving: false) == 1 && NowPlayingCard.step(duration: nil, moving: true) == 1)
    }

    @Test func coverIs16by9AndFit() {
        #expect(NowPlayingCard.coverHeight(width: 316) == 178)
        #expect(NowPlayingCard.fit(imageWidth: 1280, imageHeight: 720) == .fill)
        #expect(NowPlayingCard.fit(imageWidth: 480, imageHeight: 360) == .fill)   // 4:3 hqdefault: bars cropped
        #expect(NowPlayingCard.fit(imageWidth: 700, imageHeight: 600) == .fit)
        #expect(NowPlayingCard.fit(imageWidth: 600, imageHeight: 600) == .fit)    // an album
        #expect(NowPlayingCard.fit(imageWidth: 400, imageHeight: 600) == .fit)    // a poster
        #expect(NowPlayingCard.fit(imageWidth: 0, imageHeight: 0) == .fit)
    }

    @Test func progressGlidesWhilePlaying() {
        let t0 = Date(timeIntervalSince1970: 1_000_000)
        let p = NowPlayingCard.progress(elapsed: 50, duration: 100, playing: true, reportedAt: t0,
                                        now: t0.addingTimeInterval(2.5))
        #expect(abs(p - 0.525) < 1e-9)
        // paused: stays where the TV said
        #expect(NowPlayingCard.progress(elapsed: 50, duration: 100, playing: false, reportedAt: t0,
                                        now: t0.addingTimeInterval(5)) == 0.5)
    }

    @Test func progressBounds() {
        let t0 = Date(timeIntervalSince1970: 1_000_000)
        // never past the end, never more than 10 s ahead of the last report
        #expect(NowPlayingCard.progress(elapsed: 99, duration: 100, playing: true, reportedAt: t0,
                                        now: t0.addingTimeInterval(30)) == 1)
        #expect(NowPlayingCard.position(elapsed: 10, duration: 100, playing: true, reportedAt: t0,
                                        now: t0.addingTimeInterval(60)) == 20)
        // a clock that went back does not move the bar backwards
        #expect(NowPlayingCard.position(elapsed: 10, duration: 100, playing: true, reportedAt: t0,
                                        now: t0.addingTimeInterval(-5)) == 10)
        #expect(NowPlayingCard.progress(elapsed: nil, duration: 100, playing: true, reportedAt: t0, now: t0) == 0)
        #expect(NowPlayingCard.progress(elapsed: 5, duration: nil, playing: true, reportedAt: t0, now: t0) == 0)
        #expect(NowPlayingCard.position(elapsed: 5, duration: nil, playing: true, reportedAt: t0,
                                        now: t0.addingTimeInterval(1)) == 6)
    }
}
