// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: how much of the app a language has words for, counted from the translation tables
/// themselves. The language pickers mark a language "partial" by this, not by a written list:
/// a pack that grows past the line loses the mark by itself.
public enum LangCoverage {
    /// From this share of the app's phrases a language counts as whole.
    public static let whole = 0.95

    /// The share of `phrases` (the app's English phrases that are translated anywhere) that
    /// `translated` has. Phrases outside `phrases` don't count; nothing to translate is whole.
    public static func share(translated: Set<String>, of phrases: Set<String>) -> Double {
        guard !phrases.isEmpty else { return 1 }
        return Double(translated.intersection(phrases).count) / Double(phrases.count)
    }

    public static func isPartial(_ share: Double) -> Bool { share < whole }
}
