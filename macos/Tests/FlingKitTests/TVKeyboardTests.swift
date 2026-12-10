// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Testing
@testable import FlingKit

@Suite struct TVKeyboardTests {
    @Test func commandsCarryTheTextAsBase64AndHandBack() {
        let gboard = "com.google.android.inputmethod.latin/com.android.inputmethod.latin.LatinIME"
        let out = TVKeyboard.commands(text: "Привет", previous: gboard, enter: false)
        let lines = out.split(separator: "\n").map(String.init)
        #expect(lines == ["V \(gboard)", "S " + Data("Привет".utf8).base64EncodedString(), "X"])
        #expect(out.hasSuffix("\n"))
    }

    @Test func enterIsSentBeforeHandingBack() {
        let lines = TVKeyboard.commands(text: "a", previous: nil, enter: true).split(separator: "\n")
        #expect(lines.suffix(2) == ["E", "X"])
    }

    @Test func noReturnToOurselvesOrTheRemoteBridge() {
        for prev in [TVKeyboard.ime, "com.google.android.tv.remote.service/.Ime", ""] {
            let out = TVKeyboard.commands(text: "x", previous: prev, enter: false)
            #expect(!out.hasPrefix("V "))
        }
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
        #expect(TVHelperInstall.next(after: nil) == .done)
        #expect(TVHelperInstall.next(after: "Failure [INSTALL_FAILED_VERSION_DOWNGRADE]") == .done)
        #expect(TVHelperInstall.next(after: "Failure [INSTALL_FAILED_UPDATE_INCOMPATIBLE: Package app.fling.keyboard signatures do not match]") == .replace)
        #expect(TVHelperInstall.next(after: "Existing package signatures do not match newer version") == .replace)
        #expect(TVHelperInstall.next(after: "Failure [INSTALL_FAILED_INSUFFICIENT_STORAGE]") == .fail)
    }

    @Test func keyboardUpdatesOnlyOlderCopies() {
        #expect(TVAgent.installedCode("") < TVKeyboard.versionCode)                       // missing
        #expect(TVAgent.installedCode("    versionCode=3 minSdk=21") < TVKeyboard.versionCode)
        #expect(!(TVAgent.installedCode("    versionCode=4 minSdk=21") < TVKeyboard.versionCode))
        #expect(!(TVAgent.installedCode("    versionCode=9 minSdk=21") < TVKeyboard.versionCode))
    }
}
