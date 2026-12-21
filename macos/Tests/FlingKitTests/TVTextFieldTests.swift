// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Testing
@testable import FlingKit

/// Port: the TV's text field as the remote session reports it (messages as a Google TV 14
/// sends them), and the type field following it.
@Suite struct TVTextFieldTests {
    /// RemoteImeKeyInject (20): app_info (1) {counter 1, int2 = inputType, app_package 12},
    /// text_field_status (2) {counter_field 1, value 2}.
    static func keyInject(field: UInt64?, text: String = "", inputType: UInt64 = 1) -> Data {
        var w = ProtoWriter()
        w.message(20) { k in
            k.message(1) { a in
                a.varint(1, 7)
                if inputType != 0 { a.varint(2, inputType) }
                a.string(12, "com.google.android.youtube.tv")
            }
            if let field {
                k.message(2) { s in
                    s.varint(1, field)
                    if !text.isEmpty { s.string(2, text) }
                }
            }
        }
        return w.data
    }

    /// RemoteImeShowRequest (22): remote_text_field_status (2) {counter_field, value, start, end}.
    static func show(field: UInt64, text: String) -> Data {
        var w = ProtoWriter()
        w.message(22) { r in
            r.message(2) { s in
                s.varint(1, field)
                if !text.isEmpty { s.string(2, text) }
                s.varint(3, UInt64(text.count))
                s.varint(4, UInt64(text.count))
            }
        }
        return w.data
    }

    /// RemoteImeBatchEdit (21) with no edits: ime_counter 1 when the keyboard opens, 0 (absent) when it closes.
    static func emptyBatch(imeCounter: UInt64) -> Data {
        var w = ProtoWriter()
        w.message(21) { b in
            if imeCounter != 0 { b.varint(1, imeCounter) }
            b.varint(2, 4)
        }
        return w.data
    }

    @Test func aFieldOpensWithItsText() throws {
        let msg = try ATVRemoteMessage.parse(Self.keyInject(field: 31, text: "cat"))
        #expect(msg.textField == .opened(field: 31, text: "cat", password: false))
        #expect(msg.imeFieldCounter == 31, "the counters still come from it")
        #expect(msg.currentApp == "com.google.android.youtube.tv")
    }

    @Test func aPasswordFieldIsSaid() throws {
        // 129 = TYPE_CLASS_TEXT | TYPE_TEXT_VARIATION_PASSWORD
        #expect(try ATVRemoteMessage.parse(Self.keyInject(field: 5, inputType: 129)).textField
                == .opened(field: 5, text: "", password: true))
        #expect(ATVTextField.isPassword(inputType: 0xE1), "web password")
        #expect(ATVTextField.isPassword(inputType: 0x12), "number password")
        #expect(!ATVTextField.isPassword(inputType: 0x91), "a visible password shows its letters")
        #expect(!ATVTextField.isPassword(inputType: 1))
    }

    @Test func everyChangeBringsTheWholeText() throws {
        #expect(try ATVRemoteMessage.parse(Self.show(field: 31, text: "cats")).textField
                == .changed(field: 31, text: "cats"))
        #expect(try ATVRemoteMessage.parse(Self.show(field: 31, text: "")).textField
                == .changed(field: 31, text: ""), "an emptied field")
    }

    @Test func theFieldClosing() throws {
        #expect(try ATVRemoteMessage.parse(Self.keyInject(field: nil)).textField == .closed)
        #expect(try ATVRemoteMessage.parse(Self.emptyBatch(imeCounter: 0)).textField == .closed)
        #expect(try ATVRemoteMessage.parse(Self.emptyBatch(imeCounter: 1)).textField == .keyboardShown,
                "the same message with counter 1: the keyboard showed again")
    }

    @Test func theKeyboardShowingAgainBringsBackItsField() {
        let field = TVTextFieldState(field: 60, text: "ca", password: false)
        #expect(TVTextFieldState.after(nil, .keyboardShown, closed: field) == field)
        #expect(TVTextFieldState.after(nil, .keyboardShown) == nil, "nothing was open: nothing to show")
        let open = TVTextFieldState(field: 61, text: "cat", password: false)
        #expect(TVTextFieldState.after(open, .keyboardShown, closed: field) == open,
                "the echo after our own edit changes nothing")
    }

    @Test func onlyDotsAreNotText() {
        #expect(TVTextFieldState(field: 1, text: "•••", password: true).masked)
        #expect(TVTextFieldState(field: 1, text: "**", password: true).masked)
        #expect(!TVTextFieldState(field: 1, text: "secret", password: true).masked, "a password the TV says is shown")
        #expect(!TVTextFieldState(field: 1, text: "", password: true).masked)
    }

    @Test func stateFollowsTheReports() {
        var s = TVTextFieldState.after(nil, .opened(field: 3, text: "", password: true))
        let first = s?.opening
        s = TVTextFieldState.after(s, .changed(field: 3, text: "••"))
        #expect(s?.password == true && s?.text == "••", "still a password")
        // Google TV numbers the field anew with every letter: still the same field, same opening
        s = TVTextFieldState.after(s, .changed(field: 7, text: "•••"))
        #expect(s?.opening == first && s?.password == true && s?.field == 7)
        let next = TVTextFieldState.after(s, .opened(field: 9, text: "", password: false), fresh: 2)
        #expect(next?.opening != first, "a field the TV opens is a new one")
        #expect(TVTextFieldState.after(s, .closed) == nil)
    }

    @MainActor @Test func theTVsTextIsTakenOnlyWhenQuiet() async {
        var tv = ""
        var steps: [LiveTyping.Step] = []
        var clock = Date(timeIntervalSince1970: 1_000_000)
        let typist = LiveTypist(setsWholeField: { false }, now: { clock }) { step, _ in
            steps.append(step)
            switch step {
            case .delete(let n): tv.unicodeScalars.removeLast(n)
            case .insert(let s): tv += s
            case .setField(let s): tv = s
            }
            return true
        }
        // the field opened on the TV with "cat" (typed there before)
        #expect(typist.adopt("cat", force: true))
        tv = "cat"
        typist.update("cats")
        await typist.flush()
        #expect(steps == [.insert("s")], "only the new letter goes, nothing typed twice")
        // a late answer to our own step ("cat") right after it must not roll the field back
        #expect(!typist.adopt("cat"))
        clock += 0.5
        #expect(!typist.adopt("cat"))
        #expect(typist.sent == "cats")
        // quiet: the TV's text (typed on the TV) is taken, and changes go from it
        clock += 0.2
        #expect(typist.adopt("cats!"))
        tv = "cats!"
        typist.update("cats")
        await typist.flush()
        #expect(steps.last == .delete(1))
        #expect(tv == "cats")
    }
}
