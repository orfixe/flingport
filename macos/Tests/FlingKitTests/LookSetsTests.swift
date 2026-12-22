// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Testing
@testable import FlingKit

/// Port: the eight sets, and the theme, accent and icon chosen each by itself.
@Suite struct LookSetsTests {
    private func fresh() -> UserDefaults {
        let name = "look-tests-\(UUID().uuidString)"
        let d = UserDefaults(suiteName: name)!
        d.removePersistentDomain(forName: name)
        return d
    }

    @Test func thereAreEightSetsWithTheSharedIds() {
        #expect(LookSet.allCases.map(\.rawValue) == ["fling", "system", "night", "paper", "sea", "sunset", "forest", "graphite"])
        #expect(LookIcon.allCases.map(\.rawValue) == LookSet.allCases.map(\.rawValue))
    }

    @Test func everySetIsItsOwnMixAndIsFoundBack() {
        #expect(Set(LookSet.allCases.map { "\($0.choice)" }).count == 8)
        for set in LookSet.allCases { #expect(set.choice.set == set) }
    }

    @Test func settingsFromBeforeReadAsTheSignatureSet() {
        let d = fresh()
        #expect(LookChoice.load(d) == LookSet.fling.choice)
        #expect(LookChoice.load(d).set == .fling)
    }

    @Test func eachPartIsStoredByItselfAndTheDefaultLeavesNoKey() {
        let d = fresh()
        for set in LookSet.allCases {
            set.choice.save(d)
            #expect(LookChoice.load(d) == set.choice)
        }
        var own = LookSet.night.choice
        own.accent = .amber                       // one part changed: no set is marked, the rest stays
        own.save(d)
        #expect(LookChoice.load(d) == own)
        #expect(LookChoice.load(d).set == nil)
        #expect(LookChoice.load(d).theme == .midnight)
        LookChoice.standard.save(d)
        for key in ["lookTheme", "lookAccent", "lookIcon"] { #expect(d.object(forKey: key) == nil) }
    }

    @Test func aDamagedOrNewerValueFallsBackForThatPartOnly() {
        let d = fresh()
        d.set("neon", forKey: "lookTheme")
        d.set("pink", forKey: "lookAccent")
        d.set(7, forKey: "lookIcon")
        #expect(LookChoice.load(d) == LookChoice(theme: .system, accent: .pink, icon: .fling))
    }

    @Test func aThemeWithItsOwnBackgroundSaysWhetherItIsDark() {
        for theme in LookTheme.allCases {
            guard let hex = theme.background, let bg = lookRGB(hex) else {
                #expect([.system, .light, .dark].contains(theme))
                continue
            }
            let dark = theme.dark == true
            // macOS's own text on it: white on a dark theme, black on a light one, at least 7 : 1
            #expect(lookContrast(bg, dark ? (1, 1, 1) : (0, 0, 0)) >= 7)
        }
    }

    /// The accent carries text and marks on the window of every theme it can meet.
    @Test func everyAccentReadsOnEveryThemesBackground() {
        for theme in LookTheme.allCases {
            for dark in theme.dark.map({ [$0] }) ?? [true, false] {
                let bg = theme.background.flatMap(lookRGB) ?? (dark ? (0.16, 0.16, 0.17) : (0.93, 0.93, 0.93))
                for accent in LookAccent.allCases {
                    guard let c = accent.hex(dark: dark).flatMap(lookRGB) else { continue }
                    #expect(lookContrast(bg, c) >= 3, "\(accent) on \(theme)")
                }
            }
        }
    }

    @Test func theSignReadsOnEveryIconsPlate() {
        for icon in LookIcon.allCases {
            guard let c = icon.colours, let from = lookRGB(c.from), let to = lookRGB(c.to), let sign = lookRGB(c.sign) else {
                #expect(icon == .system)
                continue
            }
            // the plate's dark corner carries the sign; its light corner (Sunset's orange) only has to
            // keep the sign's shape
            #expect(lookContrast(to, sign) >= 3, "\(icon)")
            #expect(lookContrast(from, sign) >= 2, "\(icon)")
        }
    }

    @Test(arguments: [(0.0, 0.48, 1.0), (1.0, 0.84, 0.04), (1.0, 1.0, 1.0), (0.6, 0.6, 0.62), (0.2, 0.8, 0.3)])
    func theSystemIconKeepsAWhiteSignReadable(r: Double, g: Double, b: Double) {
        let plate = LookIcon.systemPlate(r: r, g: g, b: b)
        let from = (r: plate.from[0], g: plate.from[1], b: plate.from[2]), to = (r: plate.to[0], g: plate.to[1], b: plate.to[2])
        #expect(lookContrast(to, (1, 1, 1)) >= 3)
        #expect(lookContrast(from, (1, 1, 1)) >= 2)
        #expect(plate.from.allSatisfy { (0...1).contains($0) } && plate.to.allSatisfy { (0...1).contains($0) })
    }

    @Test func hexColoursAreRead() {
        #expect(lookRGB("#FFFFFF").map { $0.r } == 1)
        #expect(lookRGB("151b28").map { Int(($0.b * 255).rounded()) } == 0x28)
        #expect(lookRGB("#12") == nil)
        #expect(lookRGB("#zzzzzz") == nil)
    }
}
