// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: putting a helper app (keyboard, agent) on a TV other FlingPort builds may have been at.
/// Another build's copy signed with another key is replaced (uninstall, install); a newer
/// copy (INSTALL_FAILED_VERSION_DOWNGRADE) is kept and counts as done. As on the PC and Android.
public enum TVHelperInstall {
    public enum Next: Equatable { case done, replace, fail }

    /// What to do after `adb install -r` said `error` (nil: it worked).
    public static func next(after error: String?) -> Next {
        guard let e = error else { return .done }
        if e.contains("VERSION_DOWNGRADE") { return .done }
        if e.contains("UPDATE_INCOMPATIBLE") || e.localizedCaseInsensitiveContains("signatures do not match") { return .replace }
        return .fail
    }

    /// Blocking. nil when the helper is there, else why not.
    public static func install(_ package: String, apk: String, ip: String, adb: ADBClient) -> String? {
        let why = adb.install(ip: ip, apks: [apk])
        switch next(after: why) {
        case .done: return nil
        case .fail: return why
        case .replace:
            _ = try? adb.adb(["-s", adb.serial(ip), "uninstall", package], timeout: 30)   // signed by someone else
            let again = adb.install(ip: ip, apks: [apk])
            return next(after: again) == .done ? nil : again
        }
    }
}
