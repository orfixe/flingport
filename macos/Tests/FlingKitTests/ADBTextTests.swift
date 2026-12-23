// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Testing
@testable import FlingKit

/// Port: typing over ADB alone adds Latin text with `input text` (the keyboard APK is gone).
@Suite struct ADBTextTests {
    @Test func latinGoesQuotedWithSpacesAsPercentS() {
        #expect(ADBText.command("cat videos") == "input text 'cat%svideos'")
        #expect(ADBText.command("it's & (1)") == "input text 'it'\\''s%s&%s(1)'")
    }

    @Test func theTVsOwnKeyboardGoesBackNotOursOrTheRemoteBridge() {
        let list = "app.fling.keyboard/.FlingKeyboard\ncom.google.android.tv.remote.service/.Ime\ncom.google.android.inputmethod.latin/com.android.inputmethod.latin.LatinIME\n"
        #expect(ADBText.keyboardToKeep(enabled: list) == "com.google.android.inputmethod.latin/com.android.inputmethod.latin.LatinIME")
        #expect(ADBText.keyboardToKeep(enabled: "app.fling.keyboard/.FlingKeyboard\n") == nil)
    }

    @Test func otherAlphabetsAndLineBreaksAskForTheRemote() {
        #expect(ADBText.command("Привет") == nil)
        #expect(ADBText.command("a\nb") == nil)
        #expect(ADBText.command("") == nil)
    }
}

/// A real Android TV box (2026-12-06): after each accepted edit the TV sends
/// RemoteImeShowRequest (22) with the field's text and a NEW field number; edits
/// carrying the old number were dropped, so only the first letter arrived.
@Suite struct ImeShowRequestTests {

    // remote_ime_show_request { 1: 1, 2: { counter_field: 222, value: "c", start: 1, end: 1, 5: 1 } }
    static let showC = Data([0xb2, 0x01, 0x10, 0x08, 0x01, 0x12, 0x0c,
                             0x08, 0xde, 0x01, 0x12, 0x01, 0x63, 0x18, 0x01, 0x20, 0x01, 0x28, 0x01])

    @Test func showRequestCarriesTheNewFieldNumber() throws {
        let msg = try ATVRemoteMessage.parse(Self.showC)
        #expect(msg.imeFieldCounter == 222)
        #expect(msg.imeFieldFromShow, "the TV's own number replaces ours, even when lower")
        #expect(!msg.imeFromKeyInject, "a show request says nothing about the IME counter")
    }

    @Test func nextEditCarriesTheNumberTheTVJustGave() throws {
        let msg = try ATVRemoteMessage.parse(Self.showC)
        let edit = ATVRemoteMessage.imeBatchEdit(text: "a", imeCounter: 97, fieldCounter: msg.imeFieldCounter ?? 0)
        // field_counter (2) = 222 as a varint right after ime_counter (1) = 97
        #expect(edit.starts(with: [0xaa, 0x01]))
        #expect(edit.range(of: Data([0x08, 0x61, 0x10, 0xde, 0x01])) != nil)
    }

    @Test func aBatchEchoBesideAShowRequestDoesNotTakeTheCounter() throws {
        // one envelope with a batch-edit echo (21: 1/1) and a show request (22: field 222)
        let both = Data([0xaa, 0x01, 0x04, 0x08, 0x01, 0x10, 0x01]) + Self.showC
        let msg = try ATVRemoteMessage.parse(both)
        #expect(msg.imeFieldCounter == 222)
        #expect(msg.imeCounter == 1)
        #expect(!msg.imeFromKeyInject, "so the client only raises its counter with the echo, never lowers it")
    }

    @Test func helperInstallOutcomes() {
        func after(_ output: String) -> TVHelperInstall.Next {          // what adb printed, through the real reading of it
            struct Says: ProcessRunning {
                let out: String
                func run(_ executable: String, _ args: [String], timeout: TimeInterval) throws -> ProcessResult { ProcessResult(exitCode: 1, stdout: "", stderr: out) }
            }
            return TVHelperInstall.next(after: ADBClient(executable: "/fake/adb", runner: Says(out: output), store: MemoryADBPortStore(), probe: { _, _ in true })
                .installing(ip: "192.0.2.20", apks: ["a.apk"]))
        }
        #expect(TVHelperInstall.next(after: nil) == .done)
        #expect(after("Failure [INSTALL_FAILED_VERSION_DOWNGRADE]") == .done)
        #expect(after("Failure [INSTALL_FAILED_UPDATE_INCOMPATIBLE: Package app.fling.tv signatures do not match]") == .replace)
        #expect(after("Existing package signatures do not match newer version") == .fail, "only Android's own code takes an app away")
        #expect(after("Failure [INSTALL_FAILED_INSUFFICIENT_STORAGE]") == .fail)
        #expect(after("error: device offline") == .fail)
    }
}
