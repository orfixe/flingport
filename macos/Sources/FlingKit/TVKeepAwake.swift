// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port of desktop fling_keepawake.keep: a box in standby often drops off the network (Android 13+
/// Low Power Standby, the Wi-Fi sleep policy, Xiaomi's suspend), and then ADB, the remote and Wake
/// stop working. While ADB answers these are switched off; again each time ADB comes up, since
/// some boxes put them back after an update. Each may fail: that is fine. Setting: "tv_keep_net".
public enum TVKeepAwake {
    /// Xiaomi's suspend switch by its two names: a Mi TV Stick's, and a Mi Box S's (MiTV-AFKR0,
    /// Android 14), which with it on left the Wi-Fi ~2 h after the screen went off (PC e23d1c0).
    public static let suspendKeys = ["sleep_mode_mitv_go_suspend", "mitv_go_suspend"]

    /// The same commands as the PC (checked there on a Mi TV Stick and a Mi Box S, Android 14).
    /// Each suspend switch is turned off only where it exists and is on.
    public static let commands = [
        "settings put global low_power_standby_enabled 0",
        "settings put global wifi_sleep_policy 2",
    ] + suspendKeys.map { k in
        #"v=$(settings get global \#(k)); [ "$v" = "1" ] && settings put global \#(k) 0; echo ok"#
    }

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
