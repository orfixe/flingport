// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: typing on the TV over ADB alone (no paired remote), as on the PC and Android since
/// FlingPort's own keyboard for the TV was dropped: `input text` adds Latin letters, digits and
/// signs to the focused field, in the TV's own keyboard. Other alphabets need the paired remote.
public enum ADBText {
    /// The shell command that adds `text` to the TV's field; nil when it has a character
    /// `input text` can't type (anything outside printable ASCII, a line break).
    public static func command(_ text: String) -> String? {
        guard !text.isEmpty, text.unicodeScalars.allSatisfy({ $0.value >= 0x20 && $0.value < 0x7F }) else { return nil }
        // `input text` reads %s as a space; the rest goes single-quoted through the TV's shell
        // ("%s" typed as such can't be told apart: it goes as a space)
        let spaced = text.replacingOccurrences(of: " ", with: "%s")
        return "input text '" + spaced.replacingOccurrences(of: "'", with: "'\\''") + "'"
    }

    /// Said when the text has letters ADB can't type.
    public static let needsRemote = "Over ADB only Latin letters, digits and signs reach the TV. Pair the remote (TV keys) to type in any language."

    /// FlingPort's keyboard for the TV (app.fling.keyboard), which older versions put there.
    static let oldKeyboard = "app.fling.keyboard"
    /// The remote service's input method: never set by hand (it crashes).
    static let remoteBridge = "com.google.android.tv.remote.service"

    /// The keyboard to give the TV back when ours was its keyboard: the first ordinary one.
    static func keyboardToKeep(enabled list: String) -> String? {
        list.split(whereSeparator: \.isNewline).map { $0.trimmingCharacters(in: .whitespaces) }
            .first { !$0.isEmpty && !$0.hasPrefix(oldKeyboard + "/") && !$0.hasPrefix(remoteBridge) }
    }

    /// Port (as on the PC and Android): when ADB connects, the old keyboard comes off the TV;
    /// if it was the TV's keyboard, the TV's own goes back first. Blocking; quiet on failure.
    static func removeOldKeyboard(ip: String, adb: ADBClient) {
        func sh(_ cmd: String) -> String {
            guard let r = try? adb.shell(ip, cmd, timeout: 8) else { return "" }
            return r.stdout
        }
        guard sh("pm list packages \(oldKeyboard)").contains("package:\(oldKeyboard)") else { return }
        if sh("settings get secure default_input_method").hasPrefix(oldKeyboard + "/"),
           let keep = keyboardToKeep(enabled: sh("ime list -s")) {
            _ = sh("ime set \(keep)")
        }
        _ = sh("pm uninstall \(oldKeyboard)")
    }
}
