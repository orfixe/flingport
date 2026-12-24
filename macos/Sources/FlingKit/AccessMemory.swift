// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation

/// Port: macOS keeps "Accessibility" for one signature. An ad-hoc signed app has a new one with every build, so an
/// update takes the permission away while its switch in System Settings still stands on: switching it does nothing,
/// the old line has to go first. Remembering which version had it tells this from a permission never given.
public enum AccessMemory {
    static let key = "ax_granted_to"

    /// To be asked at each look at the permission; true: another version of the app had it, and this one hasn't.
    /// Taken away with the app unchanged, it is the person's own doing.
    public static func lost(trusted: Bool, version: String, in defaults: UserDefaults = .standard) -> Bool {
        let had = defaults.string(forKey: key)
        if trusted, had != version { defaults.set(version, forKey: key) }
        return !trusted && had != nil && had != version
    }

    public static let advice = "FlingPort was updated, and macOS forgot the permission. In Privacy & Security → Accessibility (macOS 27: Device Control and Data Access) select FlingPort, press −, then allow it here again."
}
