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

    /// The parts of a switch in `room`, each at least as wide as asked: of one width when all fit so, else a
    /// long word takes more and the rest is shared; without room all get narrower alike.
    public static func parts(_ asked: [CGFloat], room: CGFloat) -> [CGFloat] {
        let n = CGFloat(asked.count), sum = asked.reduce(0, +)
        guard n > 0, sum > 0 else { return asked }
        if (asked.max() ?? 0) <= room / n { return asked.map { _ in room / n } }
        return sum <= room ? asked.map { $0 + (room - sum) / n } : asked.map { $0 * room / sum }
    }

    /// The remote's switch of pages in a panel this wide: how much its words are made smaller at the most
    /// (1: not at all); `tabEdge` at each side of a word, 14 at each side of the switch.
    public static func tabs(_ words: [String], panel: CGFloat) -> CGFloat {
        let w = words.map { width($0, size: 11.5, weight: .semibold) }
        return zip(parts(w.map { $0 + 2 * tabEdge }, room: panel - 28), w).map { min(1, ($0 - 2 * tabEdge) / max(1, $1)) }.min() ?? 1
    }
    public static let tabEdge: CGFloat = 6

    /// Smaller than this a word would not be readable, and it is cut.
    public static let leastTab: CGFloat = 0.8

    /// "Connection…" as a name under an icon: "Connection".
    public static func name(_ word: String) -> String {
        word.hasSuffix("…") ? String(word.dropLast()).trimmingCharacters(in: .whitespaces) : word
    }
}
