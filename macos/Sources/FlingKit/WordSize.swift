// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import AppKit

/// Port: SwiftUI breaks a long word in two before it makes a text of two lines smaller. So the size is
/// chosen by the longest word.
public enum WordSize {
    /// One word is made smaller on its one line; more words may take two.
    public static func lines(_ s: String) -> Int { s.contains(" ") ? 2 : 1 }

    /// The size at which every word fits `width` whole: `size`, or less, down to `least` of it.
    public static func of(_ s: String, size: CGFloat, weight: NSFont.Weight = .regular, width: CGFloat, least: CGFloat) -> CGFloat {
        let words = s.components(separatedBy: " ")
        // measured at each size: the system's font gets relatively wider as it gets smaller
        return stride(from: size, to: size * least, by: -0.25).first { points in
            let font = NSFont.systemFont(ofSize: points, weight: weight)
            return words.allSatisfy { ($0 as NSString).size(withAttributes: [.font: font]).width <= width - 1 }
        } ?? size * least
    }
}
