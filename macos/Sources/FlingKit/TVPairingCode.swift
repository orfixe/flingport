// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port (as on Android `PIN_CHARS` / PC): the Android TV pairing code — six characters,
/// 0–9 and A–F, as the TV shows them.
public enum TVPairingCode {
    public static let length = 6

    /// What the code field keeps of what was typed: upper case, an O (Latin or Cyrillic)
    /// becomes 0 — they look alike on the TV — and anything else outside 0–9 / A–F is dropped.
    /// A Russian keyboard layout's letters on the A–F keys count as those letters.
    public static func clean(_ typed: String) -> String {
        var out = ""
        for ch in typed {
            guard let c = map(ch) else { continue }
            out.append(c)
            if out.count == length { break }
        }
        return out
    }

    private static let russianLayout: [Character: Character] = [
        "ф": "A", "и": "B", "с": "C", "в": "D", "у": "E", "а": "F",
    ]

    private static func map(_ ch: Character) -> Character? {
        // Port: ß → "SS", ﬀ → "FF" (two characters): such a letter is no code character.
        guard let lower = single(ch.lowercased()), let up = single(ch.uppercased()) else { return nil }
        if let c = russianLayout[lower] { return c }
        if lower == "o" || lower == "о" || lower == "щ" { return "0" }   // Latin O, Cyrillic О, Щ (the O key in Russian)
        return "0123456789ABCDEF".contains(up) ? up : nil
    }

    private static func single(_ s: String) -> Character? {
        s.count == 1 ? s.first : nil
    }

    /// A wrong code that the Mac caught before sending it: the TV still shows the same code
    /// and still waits for it, so the code field stays open (no new pairing).
    public static func keepsPairingOpen(after error: Error) -> Bool {
        if case ATVError.invalidPIN = error { return true }
        return false
    }
}
