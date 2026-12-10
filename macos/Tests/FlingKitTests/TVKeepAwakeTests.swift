// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Testing
@testable import FlingKit

@Suite struct TVKeepAwakeTests {
    func r(_ code: Int32, _ out: String = "", _ err: String = "") -> ProcessResult {
        ProcessResult(exitCode: code, stdout: out, stderr: err, timedOut: false)
    }

    @Test func sameCommandsAsThePC() {
        #expect(TVKeepAwake.commands.count == 3)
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
