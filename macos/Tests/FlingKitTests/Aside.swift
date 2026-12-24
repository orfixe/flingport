// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation

/// Where the tests' own long work goes: neither to the shared pool nor to `.global()`. Both have as many threads as
/// the Mac has cores, the program answers from there too, and on GitHub's runner (three) seconds of counting in one
/// test held up the limits of the others. A queue with a name gets a thread of its own. What takes the processor
/// goes to one of the two below, so there are never more than two such at once; the rest only waits for something.
enum Aside {
    /// What counts or reads for long, one after another.
    static let counting = DispatchQueue(label: "test.counting")
    /// clang, codesign, openssl, one after another.
    static let programs = DispatchQueue(label: "test.programs")
}

func aside<T: Sendable>(_ queue: DispatchQueue = DispatchQueue(label: "test.aside"), _ work: @escaping @Sendable () throws -> T) async throws -> T {
    try await withCheckedThrowingContinuation { c in
        queue.async { c.resume(with: Result { try work() }) }
    }
}

func aside<T: Sendable>(_ queue: DispatchQueue = DispatchQueue(label: "test.aside"), _ work: @escaping @Sendable () -> T) async -> T {
    await withCheckedContinuation { c in
        queue.async { c.resume(returning: work()) }
    }
}
