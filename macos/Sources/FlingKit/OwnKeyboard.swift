// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation

/// Apps on an Android TV that draw a keyboard of their own (YouTube, Kinopoisk): the TV says nothing about a text field,
/// and what the remote types arrives only in part. Measured on a box with Android 14 in YouTube: letters a–z, digits and
/// the space arrive, capitals as small ones; Cyrillic is dropped without a word; signs become others ("-" → "½"). One Del
/// too many is "Back" and closes the app, and Enter presses whatever key the app has in focus. One rule on the PC, Android and here.
public enum OwnKeyboard {
    public static let youTube = "com.google.android.youtube.tv"

    /// Every character of `text` arrives.
    public static func types(_ text: String) -> Bool {
        text.unicodeScalars.allSatisfy { ("a"..."z").contains($0) || ("A"..."Z").contains($0) || ("0"..."9").contains($0) || $0 == " " }
    }

    /// YouTube's search for the whole line.
    public static func searchLink(_ line: String) -> String {
        let plain = CharacterSet(charactersIn: "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")
        return "https://www.youtube.com/results?search_query=" + (line.addingPercentEncoding(withAllowedCharacters: plain) ?? "")
    }

    static func openCommand(_ link: String) -> String { "am start -a android.intent.action.VIEW -d " + quote(link) }
    static func quote(_ s: String) -> String { "'" + s.replacingOccurrences(of: "'", with: "'\\''") + "'" }

    public static let noLetters = "This app has a keyboard of its own and takes no such letters or signs from a remote."
    public static let noLetter = "The TV's keyboard has no such letter."
    public static let check = "Check on the TV screen."
    public static let searchHint = "Enter: search on YouTube"
    public static let keysHint = "Enter: type it on the TV's own keyboard"

    /// What became of a line after Enter.
    public enum Entered: Equatable, Sendable {
        /// It went; `known`: the TV showed it.
        case went(known: Bool)
        /// The line stays; `onTV` is what the TV has of it by now; `why` is for the person (nil: nothing to do).
        case stays(onTV: String, why: String?)
    }

    /// What is known of the app on screen.
    @MainActor
    public final class Now {
        /// The TV told of a text field since this app opened: its keyboard is the TV's.
        var fieldSeen = false
        /// Characters FlingPort put there since the focus last moved: no more than these may be deleted.
        public internal(set) var count = 0
        /// The TV had its time to say what is on screen.
        var waited = false
        /// Changes when the screen may be another one: a line being typed on it stops.
        private(set) var turn = 0

        func moved() { count = 0; turn &+= 1 }
        func appChanged() { fieldSeen = false; moved() }
        func linkEnded() { waited = false; appChanged() }
    }
}

extension AppState {
    /// The app on the TV has a keyboard of its own: it is known, and the TV has told of no text field since it opened.
    public var tvHasOwnKeyboard: Bool {
        usesATVSession && tvCurrentApp != nil && tvTextField == nil && !ownKeyboard.fieldSeen
    }

    /// Said under the line before Enter.
    public var ownKeyboardHint: String? {
        guard tvHasOwnKeyboard else { return nil }
        if tvCurrentApp == OwnKeyboard.youTube { return OwnKeyboard.searchHint }
        return adbIsOn() ? OwnKeyboard.keysHint : nil
    }

    /// Right after connecting the TV gets about a second for its first word. The failure when there is no connection.
    func ownKeyboardSettled() async -> Error? {
        guard usesATVSession, tvCurrentApp == nil, !ownKeyboard.waited else { return nil }
        let ip = selectedDevice?.ip
        // only when there is no session: connecting again would close the one that is up
        if let ip, let atv, await atv.isUp(ip) {} else if let failure = await connectedATV() { return failure }
        let end = ContinuousClock.now + ownKeyboardWait
        while tvCurrentApp == nil, selectedDevice?.ip == ip, !Task.isCancelled {
            if ContinuousClock.now >= end {
                // it has said it, and only this Mac hasn't got round to it: that isn't silence
                guard let ip, let atv, await atv.appOnScreen(ip) != nil, ContinuousClock.now < end + .seconds(5) else { break }
            }
            try? await Task.sleep(for: .milliseconds(20))
        }
        if selectedDevice?.ip == ip { ownKeyboard.waited = true }
        return nil
    }

    /// Enter after a line in such an app. `onTV`: what live typing has put there already; `asked`: the TV it was typed for. Key 66 is never pressed.
    public func enterOnOwnKeyboard(_ line: String, onTV: String, for asked: String? = nil) async -> OwnKeyboard.Entered {
        guard !line.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { return .stays(onTV: onTV, why: nil) }
        guard tvHasOwnKeyboard, let app = tvCurrentApp, let ip = selectedDevice?.ip, asked == nil || asked == ip else { return .stays(onTV: onTV, why: OwnKeyboard.check) }
        if app == OwnKeyboard.youTube {
            let link = OwnKeyboard.searchLink(line)
            var went = await openOnATV(link) == nil
            if !went, selectedDevice?.ip == ip, let r = await adbRun?(ip, OwnKeyboard.openCommand(link)) {
                went = r.ok && !FireTVProto.viewFailed(r.out)
                if went { lastError = nil }
            }
            guard went else { return .stays(onTV: onTV, why: lastError ?? OwnKeyboard.check) }
            ownKeyboard.moved()
            return .went(known: false)
        }
        // the TV has more than the line begins with: only our own letters may go
        var there = onTV
        while !line.hasPrefix(there), !there.isEmpty {
            guard selectedDevice?.ip == ip, ownKeyboard.count > 0, await pressTVKey(LiveTyping.delKey) else { return .stays(onTV: there, why: OwnKeyboard.check) }
            there.unicodeScalars.removeLast()
        }
        let rest = String(line.dropFirst(there.count))
        if rest.isEmpty { return .went(known: false) }
        guard selectedDevice?.ip == ip else { return .stays(onTV: there, why: nil) }
        if OwnKeyboard.types(rest) { return await sendTVText(rest) ? .went(known: false) : .stays(onTV: there, why: lastError) }
        guard adbIsOn(), let run = adbRun else { return .stays(onTV: there, why: OwnKeyboard.noLetters) }
        let turn = ownKeyboard.turn
        let typed = await ScreenTyping(app: app, run: { await run(ip, $0) }, goesOn: { [weak self] in
            self?.selectedDevice?.ip == ip && self?.ownKeyboard.turn == turn
        }).type(rest)
        ownKeyboard.count = 0                        // the focus is elsewhere now: nothing of it may be deleted
        switch typed {
        case .done(let known): return .went(known: known)
        case .stopped(let part, let why): return .stays(onTV: there + part, why: why)
        }
    }
}
