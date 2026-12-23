// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: putting a helper app (the agent) on a TV other FlingPort builds may have been at.
/// Another build's copy signed with another key is replaced (uninstall, install): only when Android itself says so
/// (INSTALL_FAILED_UPDATE_INCOMPATIBLE), any other failure leaves what is there. A newer copy
/// (INSTALL_FAILED_VERSION_DOWNGRADE) is kept and counts as done. As on the PC and Android.
public enum TVHelperInstall {
    public enum Next: Equatable { case done, replace, fail }

    /// What to do after an install; `code` is Android's own word, never the text shown to people.
    static func next(after f: ADBClient.InstallFailure?) -> Next {
        guard let f else { return .done }
        switch f.code {
        case "INSTALL_FAILED_VERSION_DOWNGRADE": return .done
        case "INSTALL_FAILED_UPDATE_INCOMPATIBLE": return .replace
        default: return .fail
        }
    }

    /// Blocking. nil when the helper is there, else why not.
    static func install(_ package: String, apk: String, ip: String, adb: ADBClient) -> ADBClient.InstallFailure? {
        let why = adb.installing(ip: ip, apks: [apk])
        switch next(after: why) {
        case .done: return nil
        case .fail: return why
        case .replace:
            _ = try? adb.adb(["-s", adb.serial(ip), "uninstall", package], timeout: 30)   // signed by someone else
            let again = adb.installing(ip: ip, apks: [apk])
            return next(after: again) == .done ? nil : again
        }
    }
}
