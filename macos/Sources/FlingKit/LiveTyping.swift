// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port (as on Android 0.10.8 `liveType`): "Type on TV" goes to the TV letter by letter as
/// it is typed. A TV adds what it is sent to its field, so only the change goes: Del for each
/// removed sign, then the new ones (sending the whole field each time made "c", "ca",
/// "cat" into "ccacat"). FlingPort's keyboard on the TV over ADB is the exception: it sets
/// the field to exactly the text it gets.
public enum LiveTyping {
    public enum Step: Equatable, Sendable {
        /// Del pressed this many times.
        case delete(Int)
        /// These characters added at the end of the TV's field.
        case insert(String)
        /// The TV's field becomes exactly this text (FlingPort's keyboard on the TV).
        case setField(String)
    }

    /// Where Android's Backspace at `end` leaves the cursor (BaseKeyListener; the PC's fling_typing.back): a whole emoji of
    /// several code points goes at one press (a family, a skin tone, a flag, a keycap), a combining accent goes alone.
    static func back(_ t: [Unicode.Scalar], _ end: Int) -> Int {
        var i = end - 1, c = t[i]
        if c == "\n", i > 0, t[i - 1] == "\r" { return i - 1 }
        if isFlag(c) {
            var n = 1
            while i - n >= 0, isFlag(t[i - n]) { n += 1 }
            return n % 2 == 0 ? i - 1 : i
        }
        if c.value == 0x20E3 {
            let j = i > 0 && isVariation(t[i - 1]) ? i - 1 : i
            return j > 0 && "0123456789#*".unicodeScalars.contains(t[j - 1]) ? j - 1 : i
        }
        if c.value == 0xE007F {
            while i > 0, (0xE0020...0xE007E).contains(t[i - 1].value) { i -= 1 }
            return i > 0 && isEmoji(t[i - 1]) ? i - 1 : end - 1
        }
        if isVariation(c) {
            guard i > 0 else { return i }
            i -= 1                                             // the sign it belongs to goes with it
            c = t[i]
        }
        guard isEmoji(c) else { return i }
        func tone(_ i: Int) -> Int {                           // a skin tone goes with its hand
            guard (0x1F3FB...0x1F3FF).contains(t[i].value) else { return i }
            let j = i > 0 && isVariation(t[i - 1]) ? i - 1 : i
            return j > 0 && isEmoji(t[j - 1]) ? j - 1 : i
        }
        i = tone(i)
        while i >= 2, t[i - 1].value == 0x200D {
            var j = i - 2
            if isVariation(t[j]), j > 0 { j -= 1 }
            guard isEmoji(t[j]) else { break }
            i = tone(j)
        }
        return i
    }
    /// `s` after one Backspace at its end.
    static func afterBack(_ s: String) -> String {
        let t = Array(s.unicodeScalars)
        return t.isEmpty ? s : text(t[..<back(t, t.count)])
    }
    private static func text(_ t: ArraySlice<Unicode.Scalar>) -> String {
        var s = String.UnicodeScalarView()
        s.append(contentsOf: t)
        return String(s)
    }
    private static func isVariation(_ c: Unicode.Scalar) -> Bool { (0xFE00...0xFE0F).contains(c.value) }
    private static func isFlag(_ c: Unicode.Scalar) -> Bool { (0x1F1E6...0x1F1FF).contains(c.value) }
    private static func isEmoji(_ c: Unicode.Scalar) -> Bool {
        switch c.value {
        case 0x1F000...0x1FAFF, 0x2190...0x21FF, 0x2300...0x23FF, 0x25AA...0x27BF, 0x2900...0x297F, 0x2B00...0x2BFF,
             0xA9, 0xAE, 0x203C, 0x2049, 0x2122, 0x2139, 0x3030, 0x303D, 0x3297, 0x3299: return true
        default: return false
        }
    }

    /// The steps that take the TV's field from `sent` to `now`.
    public static func steps(sent: String, now: String, setsWholeField: Bool) -> [Step] {
        guard sent != now else { return [] }
        if setsWholeField { return [.setField(now)] }
        let have = Array(sent.unicodeScalars), want = Array(now.unicodeScalars)
        let common = zip(have, want).prefix { $0 == $1 }.count
        var end = have.count, presses = 0
        while end > common { end = back(have, end); presses += 1 }
        var out: [Step] = []
        if presses > 0 { out.append(.delete(presses)) }
        // from where the last press left the cursor: it may have taken more than the change ("👨‍👩‍👧" → "👨‍👩")
        if want.count > end { out.append(.insert(text(want[end...]))) }
        return out
    }
}

/// Port: the TV's open text field as it last said: its number, its text, a password.
public struct TVTextFieldState: Equatable, Sendable {
    public var field: UInt64
    public var text: String
    public var password: Bool
    /// Which opening of a field this is. Google TV gives the field a new number with every
    /// change (counter_field 171, 173, 174…), so only an opening starts a new one.
    public var opening: Int

    public init(field: UInt64, text: String, password: Bool, opening: Int = 0) {
        self.field = field
        self.text = text
        self.password = password
        self.opening = opening
    }

    /// The TV shows dots in place of the text (a password): its text can't be taken.
    public var masked: Bool {
        !text.isEmpty && text.allSatisfy { "•●∙·*".contains($0) }
    }

    /// The field after a report from the TV; `closed` is the one the keyboard last closed on.
    /// `fresh`: the opening number a newly opened field gets (unique while FlingPort runs).
    public static func after(_ now: TVTextFieldState?, _ report: ATVTextField,
                             closed: TVTextFieldState? = nil, fresh: Int = 0) -> TVTextFieldState? {
        switch report {
        case .keyboardShown:
            // after our own edits Google TV echoes the same message: an open field stays as it is
            return now ?? closed
        case .opened(let field, let text, let password):
            return TVTextFieldState(field: field, text: text, password: password, opening: fresh)
        case .changed(let field, let text):
            // the same field with its new text (and its new number); one we haven't seen open
            // is the TV opening it too
            guard let now else {
                return TVTextFieldState(field: field, text: text, password: false, opening: fresh)
            }
            return TVTextFieldState(field: field, text: text, password: now.password, opening: now.opening)
        case .closed:
            return nil
        }
    }
}

/// Port: one "Type on TV" field's link to the TV. Changes go out in order, one at a time, and
/// each is worked out from what the TV's field holds by then, so a fast typist never gets
/// letters doubled or lost.
@MainActor
public final class LiveTypist {
    /// What the TV's field holds from this field (the steps the TV took).
    public private(set) var sent = ""
    private var chain: Task<Void, Never>?
    /// Changes queued or going out; when the last step went (`adopt` waits for quiet).
    private var pending = 0
    private var lastStepAt = Date.distantPast
    private let setsWholeField: @MainActor () -> Bool
    /// The clock quiet is measured by (tests move it by hand).
    private let now: @MainActor () -> Date
    private let perform: @MainActor (LiveTyping.Step, String) async -> Bool

    /// `perform(step, fieldText)` sends one step and says whether it reached the TV;
    /// `fieldText` is the whole text the field holds after it (for a way that sets the field at once).
    public init(setsWholeField: @escaping @MainActor () -> Bool,
                now: @escaping @MainActor () -> Date = { Date() },
                perform: @escaping @MainActor (LiveTyping.Step, String) async -> Bool) {
        self.setsWholeField = setsWholeField
        self.now = now
        self.perform = perform
    }

    /// The field now holds `text`: the TV follows.
    public func update(_ text: String) {
        enqueue { [weak self] in
            guard let self else { return }
            let steps = LiveTyping.steps(sent: self.sent, now: text, setsWholeField: self.setsWholeField())
            // Port: `sent` follows only the steps the TV took (one Del at a time); after a step
            // that didn't reach it, the rest waits and the next change sends what was lost.
            for step in steps {
                let single: [LiveTyping.Step]
                if case .delete(let n) = step { single = Array(repeating: .delete(1), count: n) } else { single = [step] }
                for s in single {
                    self.lastStepAt = self.now()
                    defer { self.lastStepAt = self.now() }
                    guard await self.perform(s, text) else { return }
                    switch s {
                    case .delete:
                        self.sent = LiveTyping.afterBack(self.sent)
                    case .insert(let added): self.sent += added
                    case .setField(let field): self.sent = field
                    }
                }
            }
        }
    }

    /// Return: what is pending goes, then `then` (the TV's Enter); the field starts fresh,
    /// while the TV keeps its text.
    public func submit(_ text: String, then: @escaping @MainActor () async -> Void) {
        update(text)
        enqueue { [weak self] in
            await then()
            self?.sent = ""
        }
    }

    /// Return in an app with its own keyboard: what is pending goes, then `then` with what the TV has; it says what
    /// the TV has afterwards ("" when the line is done with).
    public func enter(_ text: String, then: @escaping @MainActor (String) async -> String) {
        update(text)
        enqueue { [weak self] in
            guard let self else { return }
            self.sent = await then(self.sent)
        }
    }

    /// The field was emptied here without touching the TV (hidden, another TV).
    public func forget() {
        enqueue { [weak self] in self?.sent = "" }
    }

    /// Port: the TV says its field holds `text` (typed on the TV, or the field just opened):
    /// changes from here are worked out from it. Only when nothing is queued and no step went
    /// out for `quiet` seconds, so a late answer to our own step never rolls the field back;
    /// false when it wasn't taken.
    @discardableResult
    public func adopt(_ text: String, quiet: TimeInterval = 0.6, force: Bool = false) -> Bool {
        guard force || (pending == 0 && now().timeIntervalSince(lastStepAt) >= quiet) else { return false }
        sent = text
        return true
    }

    /// Nothing of this field is on the TV or on its way there.
    public var isClean: Bool { pending == 0 && sent.isEmpty }

    /// Waits until everything queued has gone (tests).
    public func flush() async { await chain?.value }

    private func enqueue(_ work: @escaping @MainActor () async -> Void) {
        let previous = chain
        pending += 1
        chain = Task { @MainActor in
            await previous?.value
            await work()
            self.pending -= 1
        }
    }
}
