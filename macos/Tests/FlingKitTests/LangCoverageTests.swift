// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Testing
@testable import FlingKit

/// Port: the "partial" mark in the language pickers is decided by the share of translated phrases.
@Suite struct LangCoverageTests {
    private let phrases = Set((1...100).map { "phrase \($0)" })

    @Test func aLanguageWithEveryPhraseIsWhole() {
        let share = LangCoverage.share(translated: phrases, of: phrases)
        #expect(share == 1)
        #expect(!LangCoverage.isPartial(share))
    }

    @Test func theLineIs95Percent() {
        let at95 = LangCoverage.share(translated: Set(phrases.sorted().prefix(95)), of: phrases)
        let at94 = LangCoverage.share(translated: Set(phrases.sorted().prefix(94)), of: phrases)
        #expect(!LangCoverage.isPartial(at95))
        #expect(LangCoverage.isPartial(at94))
    }

    @Test func aThinPackIsPartial() {
        let share = LangCoverage.share(translated: ["phrase 1", "phrase 2"], of: phrases)
        #expect(abs(share - 0.02) < 0.0001)
        #expect(LangCoverage.isPartial(share))
    }

    @Test func wordsForPhrasesTheAppDoesNotHaveDoNotCount() {
        #expect(LangCoverage.share(translated: Set((1...200).map { "other \($0)" }), of: phrases) == 0)
    }

    @Test func nothingToTranslateIsWhole() {
        #expect(!LangCoverage.isPartial(LangCoverage.share(translated: [], of: [])))
    }
}
