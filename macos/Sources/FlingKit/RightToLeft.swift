// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: Arabic, and the windows a Mac in Arabic turns round.
public enum RightToLeft {
    /// A sentence that begins with a Latin name ("FlingPort …", "{app} …") was laid out left to right, its
    /// parts and its full stop in the wrong places: an unseen mark in front says it is Arabic.
    public static func marked(_ text: String) -> String {
        guard let first = text.unicodeScalars.first(where: { $0.properties.isAlphabetic }), !arabic(first),
              text.unicodeScalars.contains(where: arabic) else { return text }
        return "\u{200F}" + text
    }

    /// "−1:04" and "⌘." have no letter to say which way they go: in Arabic they showed as "1:04−" and ".⌘".
    public static func kept(_ sign: String) -> String { "\u{200E}" + sign }

    private static func arabic(_ s: Unicode.Scalar) -> Bool { s.properties.isAlphabetic && (0x0600...0x06FF).contains(s.value) }

    /// How far along a slider a press is. SwiftUI draws a turned slider from the right, but still counts a
    /// press from the left: a click on the handle at 18 % set 82 %.
    public static func along(_ x: CGFloat, width: CGFloat, turned: Bool) -> CGFloat { turned ? width - x : x }
}
