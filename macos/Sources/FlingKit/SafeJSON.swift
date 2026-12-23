// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation

/// Port: JSON that came from elsewhere. JSONSerialization goes one call deeper for every bracket and stops only at 512
/// of them; on a background thread's small stack the app is gone before that. No real answer is nearly as deep as this.
enum SafeJSON {
    static let maxDepth = 100
    struct TooDeep: Error {}

    static func object(with data: Data, options: JSONSerialization.ReadingOptions = []) throws -> Any {
        guard !isTooDeep(data) else { throw TooDeep() }
        return try JSONSerialization.jsonObject(with: data, options: options)
    }

    /// Brackets outside of strings. Broken JSON may be miscounted: the reader refuses it anyway, no deeper than counted.
    static func isTooDeep(_ data: Data) -> Bool {
        data.withUnsafeBytes { (b: UnsafeRawBufferPointer) in
            var depth = 0, inString = false, escaped = false
            for c in b {
                if inString {
                    if escaped { escaped = false } else if c == 0x5C { escaped = true } else if c == 0x22 { inString = false }
                } else if c == 0x22 {
                    inString = true
                } else if c == 0x5B || c == 0x7B {
                    depth += 1
                    if depth > maxDepth { return true }
                } else if c == 0x5D || c == 0x7D {
                    depth -= 1
                }
            }
            return false
        }
    }
}
