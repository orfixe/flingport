// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: what "TV details" does on the TV over ADB (PC: State.adb_action): closes the app on the screen,
/// opens the TV's settings, restarts the TV.
public enum TVCommand {
    public static let settings = "am start -a android.settings.SETTINGS"

    /// The window in front and the app beneath it, then the home screen this TV uses. Only reads.
    /// Plain `dumpsys window`: since Android 10 the focus isn't in its "windows" part.
    public static let front = "dumpsys window 2>/dev/null | grep -E 'mCurrentFocus|mFocusedApp'; echo __HOME__; "
        + "cmd package resolve-activity --brief -a android.intent.action.MAIN -c android.intent.category.HOME 2>/dev/null"

    /// Closing these does nothing, or takes the remote, the picture or ADB away.
    static func isSystem(_ package: String) -> Bool {
        package == "android" || package == TVAgent.package || package.contains("launcher")
            || ["com.android.systemui", "com.android.settings", "com.android.tv.settings", "com.android.shell", "com.android.permissioncontroller",
                "com.google.android.permissioncontroller", "com.android.packageinstaller", "com.google.android.packageinstaller",
                "com.google.android.gms", "com.google.android.katniss", "com.google.android.tv.remote.service",
                "com.google.android.apps.mediashell"].contains(package)
    }

    /// Goes into a command on the TV: letters, digits, dots and _ only.
    static func isPackage(_ s: String) -> Bool {
        let parts = s.split(separator: ".", omittingEmptySubsequences: false)
        return s.count <= 200 && s.first?.isLetter == true
            && parts.allSatisfy { !$0.isEmpty && $0.utf8.allSatisfy { c in (48...57).contains(c) || (65...90).contains(c) || (97...122).contains(c) || c == 95 } }
    }

    /// The app on the TV's screen; nil: the home screen, the system's own, or the TV didn't say.
    public static func frontApp(_ out: String) -> String? {
        let parts = out.components(separatedBy: "__HOME__")
        guard parts.count == 2 else { return nil }
        // "… u0 com.example.video/.Main t12}" and "com.example.home/.Home"
        func package(_ line: Substring) -> String? {
            line.split(whereSeparator: { " {}=".contains($0) }).first { $0.contains("/") }
                .flatMap { $0.split(separator: "/", omittingEmptySubsequences: false).first.map(String.init) }
        }
        let home = parts[1].split(whereSeparator: \.isNewline).compactMap(package).last
        let lines = parts[0].split(whereSeparator: \.isNewline)
        // the window in front first; a window with no app (a volume bar) leaves it to the app beneath
        for key in ["mCurrentFocus", "mFocusedApp"] {
            guard let p = lines.filter({ $0.contains(key) }).compactMap(package).last else { continue }
            return isPackage(p) && !isSystem(p) && p != home ? p : nil
        }
        return nil
    }
}

extension ADBClient {
    public func frontApp(ip: String) -> String? {
        guard let r = try? shell(ip, TVCommand.front, timeout: 8), !r.timedOut else { return nil }
        return TVCommand.frontApp(r.stdout)
    }

    /// What went wrong, in the TV's words; nil: done. `am` says "Error" and still ends with 0.
    static func trouble(_ r: ProcessResult?) -> String? {
        guard let r, !r.timedOut else { return "The TV didn't answer." }
        let said = r.stdout + "\n" + r.stderr
        guard r.exitCode != 0 || said.contains("Error") || said.contains("Exception") else { return nil }
        return ADBParse.lastLine(said).map { String($0.prefix(200)) } ?? "The TV didn't answer."
    }

    /// The app that is on the screen now, not the one that was when the window opened.
    public func closeFrontApp(ip: String) -> String? {
        guard let app = frontApp(ip: ip) else { return "No foreground app found" }
        return Self.trouble(try? shell(ip, "am force-stop \(app)"))
    }

    public func openSettings(ip: String) -> String? { Self.trouble(try? shell(ip, TVCommand.settings)) }

    /// The link goes with the TV, sometimes before adb hears "done": that isn't a failure.
    public func reboot(ip: String) -> String? {
        guard let r = try? adb(["-s", serial(ip), "reboot"], timeout: 15) else { return "The TV didn't answer." }
        if r.succeeded || r.timedOut { return nil }
        let said = (r.stdout + "\n" + r.stderr).lowercased()
        if said.contains("closed") && !said.contains("not found") { return nil }
        return Self.trouble(r)
    }
}
