// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import AppKit

/// Port: words under or beside a row's icons, for all of them or for none: a row where only some have a word
/// looks broken. Without room the icons keep their tooltips.
public enum WordRoom {
    public static func width(_ word: String, size: CGFloat, weight: NSFont.Weight = .regular) -> CGFloat {
        (word as NSString).size(withAttributes: [.font: NSFont.systemFont(ofSize: size, weight: weight)]).width.rounded(.up)
    }

    /// The whole row in `room`: each cell as wide as its word, `least` at the least, `gap` between them.
    public static func row(_ words: [String], size: CGFloat, weight: NSFont.Weight = .regular, least: CGFloat, gap: CGFloat, room: CGFloat) -> Bool {
        words.map { max(least, width($0, size: size, weight: weight)) }.reduce(0, +) + gap * CGFloat(max(0, words.count - 1)) <= room
    }

    /// The words at the panel's foot take at most half of its width, so the TV's name keeps its place; `beside`
    /// ("via Tailscale", for a TV that is away) stays whole there and takes its part of that half.
    public static func foot(_ words: [String], panel: CGFloat, beside: String? = nil) -> Bool {
        row(words, size: 9, least: 20, gap: 8, room: panel / 2 - (beside.map { width($0, size: 10.5) + 7 } ?? 0))
    }

    /// The least width of small tabs with these words: AppKit's own edges are about 38 for four.
    public static func tabs(_ words: [String]) -> CGFloat {
        words.reduce(CGFloat(10 * words.count)) { $0 + width($1, size: 11, weight: .medium) }
    }

    /// "Connection…" as a name under an icon: "Connection".
    public static func name(_ word: String) -> String {
        word.hasSuffix("…") ? String(word.dropLast()).trimmingCharacters(in: .whitespaces) : word
    }
}
