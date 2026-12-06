// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port (as on Android 0.10.8 `liveType`): "Type on TV" goes to the TV letter by letter as
/// it is typed. A TV adds what it is sent to its field, so only the change goes: Del for each
/// removed character, then the new ones (sending the whole field each time made "c", "ca",
/// "cat" into "ccacat"). Flingport's keyboard on the TV over ADB is the exception: it sets
/// the field to exactly the text it gets.
public enum LiveTyping {
    public enum Step: Equatable, Sendable {
        /// Del pressed this many times.
        case delete(Int)
        /// These characters added at the end of the TV's field.
        case insert(String)
        /// The TV's field becomes exactly this text (Flingport's keyboard on the TV).
        case setField(String)
    }

    /// The steps that take the TV's field from `sent` to `now`.
    public static func steps(sent: String, now: String, setsWholeField: Bool) -> [Step] {
        guard sent != now else { return [] }
        if setsWholeField { return [.setField(now)] }
        // common start by whole characters, so an emoji or an accented letter is never split
        var a = sent.startIndex, b = now.startIndex
        while a < sent.endIndex, b < now.endIndex, sent[a] == now[b] {
            a = sent.index(after: a)
            b = now.index(after: b)
        }
        // one Del per code point, as the TV deletes them (Android's codePointCount)
        let removed = sent[a...].unicodeScalars.count
        let added = String(now[b...])
        var out: [Step] = []
        if removed > 0 { out.append(.delete(removed)) }
        if !added.isEmpty { out.append(.insert(added)) }
        return out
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
    private let setsWholeField: @MainActor () -> Bool
    private let perform: @MainActor (LiveTyping.Step, String) async -> Bool

    /// `perform(step, fieldText)` sends one step and says whether it reached the TV;
    /// `fieldText` is the whole text the field holds after it (for a way that sets the field at once).
    public init(setsWholeField: @escaping @MainActor () -> Bool,
                perform: @escaping @MainActor (LiveTyping.Step, String) async -> Bool) {
        self.setsWholeField = setsWholeField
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
                    guard await self.perform(s, text) else { return }
                    switch s {
                    case .delete:
                        if !self.sent.unicodeScalars.isEmpty { self.sent.unicodeScalars.removeLast() }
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

    /// The field was emptied here without touching the TV (hidden, another TV).
    public func forget() {
        enqueue { [weak self] in self?.sent = "" }
    }

    /// Waits until everything queued has gone (tests).
    public func flush() async { await chain?.value }

    private func enqueue(_ work: @escaping @MainActor () async -> Void) {
        let previous = chain
        chain = Task { @MainActor in
            await previous?.value
            await work()
        }
    }
}
