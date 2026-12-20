// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Testing
@testable import FlingKit

@Suite struct TVKeepAwakeTests {
    func r(_ code: Int32, _ out: String = "", _ err: String = "") -> ProcessResult {
        ProcessResult(exitCode: code, stdout: out, stderr: err, timedOut: false)
    }

    @Test func sameCommandsAsThePC() {
        #expect(TVKeepAwake.commands.count == 4)
        // a Mi Box S names Xiaomi's suspend switch mitv_go_suspend, a Mi TV Stick sleep_mode_mitv_go_suspend
        #expect(TVKeepAwake.commands[2] == #"v=$(settings get global sleep_mode_mitv_go_suspend); [ "$v" = "1" ] && settings put global sleep_mode_mitv_go_suspend 0; echo ok"#)
        #expect(TVKeepAwake.commands[3] == #"v=$(settings get global mitv_go_suspend); [ "$v" = "1" ] && settings put global mitv_go_suspend 0; echo ok"#)
        #expect(TVKeepAwake.commands[0].hasSuffix("low_power_standby_enabled 0"))
        #expect(TVKeepAwake.commands[1].hasSuffix("wifi_sleep_policy 2"))
    }

    @Test func whatCountsAsDone() {
        #expect(TVKeepAwake.worked(r(0)))
        #expect(TVKeepAwake.worked(r(0, "ok\n")))
        #expect(!TVKeepAwake.worked(r(255)))
        #expect(!TVKeepAwake.worked(r(0, "", "Unknown setting")))
        #expect(!TVKeepAwake.worked(r(0, "java.lang.SecurityException")))
    }
}
