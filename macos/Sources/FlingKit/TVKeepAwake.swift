// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port of desktop fling_keepawake.keep: a box in standby often drops off the network (Android 13+
/// Low Power Standby, the Wi-Fi sleep policy, Xiaomi's suspend), and then ADB, the remote and Wake
/// stop working. While ADB answers these are switched off; again each time ADB comes up, since
/// some boxes put them back after an update. Each may fail: that is fine. Setting: "tv_keep_net".
public enum TVKeepAwake {
    /// The same commands as the PC (checked there on a Mi TV Stick, Android 14).
    public static let commands = [
        "settings put global low_power_standby_enabled 0",
        "settings put global wifi_sleep_policy 2",
        #"v=$(settings get global sleep_mode_mitv_go_suspend); [ "$v" = "1" ] && settings put global sleep_mode_mitv_go_suspend 0; echo ok"#,
    ]

    /// Did the command work? As the PC: exit 0 and no "unknown" / "error" / "exception".
    public static func worked(_ r: ProcessResult) -> Bool {
        let out = (r.stdout + r.stderr).lowercased()
        return r.exitCode == 0 && !r.timedOut
            && !out.contains("unknown") && !out.contains("error") && !out.contains("exception")
    }

    /// Blocking. What worked.
    @discardableResult
    public static func keep(ip: String, adb: ADBClient) -> [String] {
        var done: [String] = []
        for cmd in commands {
            if let r = try? adb.shell(ip, cmd, timeout: 8), worked(r) { done.append(cmd) }
        }
        ATVLog.shared.log("app", "\(ip): kept on the network asleep (\(done.count)/\(commands.count))")
        return done
    }
}
