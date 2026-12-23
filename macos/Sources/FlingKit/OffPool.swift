// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: work that waits (adb, another program, a socket) on a thread of its own. Swift's pool has one thread per
/// core: a few such waits in Task.detached fill it on a small Mac, and everything async stands still until they end.
/// The work isn't cancelled with the caller, as in Task.detached.
public func offPool<T: Sendable>(_ qos: DispatchQoS.QoSClass = .default, _ work: @escaping @Sendable () -> T) async -> T {
    await withCheckedContinuation { c in
        DispatchQueue.global(qos: qos).async { c.resume(returning: work()) }
    }
}

public func offPool<T: Sendable>(_ qos: DispatchQoS.QoSClass = .default, _ work: @escaping @Sendable () throws -> T) async throws -> T {
    try await withCheckedThrowingContinuation { c in
        DispatchQueue.global(qos: qos).async { c.resume(with: Result { try work() }) }
    }
}
