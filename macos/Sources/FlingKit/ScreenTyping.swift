// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation

/// The keys of an app's own keyboard, as `uiautomator dump` shows the screen. Nothing of it is kept or logged.
struct ScreenKeys: Equatable {
    struct Box: Equatable {
        var x0 = 0, y0 = 0, x1 = 0, y1 = 0
        var x: Int { (x0 + x1) / 2 }
        var y: Int { (y0 + y1) / 2 }
        func holds(_ b: Box) -> Bool { x0 <= b.x0 && y0 <= b.y0 && x1 >= b.x1 && y1 >= b.y1 }
        /// "[0,10][20,30]"
        init?(_ s: String) {
            let n = s.split(whereSeparator: { !$0.isNumber && $0 != "-" }).compactMap { Int($0) }
            guard n.count == 4, n[2] > n[0], n[3] > n[1] else { return nil }
            (x0, y0, x1, y1) = (n[0], n[1], n[2], n[3])
        }
    }
    struct Node: Equatable { var label: String, box: Box, focused: Bool }

    private(set) var nodes: [Node] = []
    private(set) var hasPassword = false

    /// nil: not a screen.
    init?(xml: String) {
        guard let from = xml.range(of: "<hierarchy"), let to = xml.range(of: "</hierarchy>") else { return nil }
        final class Reader: NSObject, XMLParserDelegate {
            var nodes: [Node] = [], password = false
            func parser(_ p: XMLParser, didStartElement e: String, namespaceURI: String?, qualifiedName: String?, attributes a: [String: String]) {
                guard e == "node" else { return }
                if a["password"] == "true" { password = true }
                guard let box = Box(a["bounds"] ?? "") else { return }
                let text = a["text"] ?? ""
                nodes.append(Node(label: (text.isEmpty ? a["content-desc"] ?? "" : text).lowercased(), box: box, focused: a["focused"] == "true"))
            }
        }
        let reader = Reader(), p = XMLParser(data: Data(xml[from.lowerBound..<to.upperBound].utf8))
        p.delegate = reader
        guard p.parse(), !reader.nodes.isEmpty else { return nil }
        nodes = reader.nodes
        hasPassword = reader.password
    }

    private static let space: Set<String> = [" ", "␣", "space", "пробел"]
    /// The keys that change the letters, by what is written on them.
    private static let pages: [Page: Set<String>] = [
        .cyrillic: ["ru", "рус", "русский", "абв", "а б в", "русская раскладка"],
        .latin: ["en", "eng", "english", "abc", "a b c", "лат", "англ", "английский"],
        .digits: ["123", "?123", "&123", "1 2 3", "123?", "12#", "#123"],
    ]

    enum Page: CaseIterable {
        case cyrillic, latin, digits
        /// nil: a sign or another alphabet, which this doesn't look for.
        static func of(_ c: Character) -> Page? {
            guard let u = c.unicodeScalars.first, c.unicodeScalars.count == 1 else { return nil }
            if (0x0400...0x04FF).contains(u.value) { return .cyrillic }
            if ("a"..."z").contains(u) { return .latin }
            return ("0"..."9").contains(u) ? .digits : nil
        }
    }

    /// The one key with this on it; a key and the words inside it are one. nil: none, or it isn't clear which.
    private func only(_ labels: Set<String>) -> Box? {
        var found: [Box] = []
        for n in nodes where labels.contains(n.label) {
            if let i = found.firstIndex(where: { $0.holds(n.box) || n.box.holds($0) }) {
                if found[i].holds(n.box) { continue }
                found[i] = n.box
            } else { found.append(n.box) }
        }
        return found.count == 1 ? found[0] : nil
    }
    func key(_ c: Character) -> Box? { c == " " ? only(Self.space) : only([String(c)]) }
    func switchTo(_ page: Page) -> Box? { only(Self.pages[page] ?? []) }

    /// How many places on the screen show `text`: one more after a press means that it is typed.
    func shows(_ text: String) -> Int { nodes.count { $0.label.contains(text) } }

    /// The key that has the focus.
    var focus: Box? {
        let f = nodes.filter(\.focused)
        return f.min { ($0.box.x1 - $0.box.x0) * ($0.box.y1 - $0.box.y0) < ($1.box.x1 - $1.box.x0) * ($1.box.y1 - $1.box.y0) }?.box
    }
}

/// A line pressed letter by letter on the keyboard an app draws itself, over ADB. Every press goes only into the window that
/// was read; the first thing that isn't as expected stops it. Nothing is pressed before every letter has been found.
@MainActor
struct ScreenTyping {
    enum Result: Equatable {
        case done(known: Bool)
        case stopped(typed: String, why: String)
    }
    let app: String
    let run: (String) async -> (out: String, ok: Bool)?
    let goesOn: () -> Bool
    /// The whole line has this long.
    var limit: Duration = .seconds(90)

    private struct Screen { var window: String, keys: ScreenKeys }
    static let mark = "__FLING__"
    private static let window = "dumpsys window | grep -m1 mCurrentFocus"
    static let read: String = {
        let file = "/data/local/tmp/fling-keys.xml"
        return "\(window); echo \(mark); uiautomator dump \(file) >/dev/null 2>&1 && cat \(file); rm -f \(file); echo; echo \(mark); \(window)"
    }()
    static func press(_ what: String, in window: String) -> String {
        "f=$(\(Self.window) | sed 's/^ *//'); [ \"$f\" = \(OwnKeyboard.quote(window)) ] && \(what) && echo \(mark)"
    }

    private func screen(sameAs window: String? = nil) async -> Screen? {
        guard goesOn(), let r = await run(Self.read), goesOn() else { return nil }
        let p = r.out.components(separatedBy: Self.mark)
        guard p.count == 3 else { return nil }
        let before = p[0].trimmingCharacters(in: .whitespacesAndNewlines), after = p[2].trimmingCharacters(in: .whitespacesAndNewlines)
        // "mCurrentFocus=Window{4e1 u0 ru.kinopoisk.tv/ru.kinopoisk.Main}"
        guard before == after, before.contains(" \(app)/"), window == nil || window == before,
              let keys = ScreenKeys(xml: p[1]), !keys.hasPassword else { return nil }
        return Screen(window: before, keys: keys)
    }

    private func press(_ what: String, _ s: Screen) async -> Bool {
        guard goesOn(), let r = await run(Self.press(what, in: s.window)) else { return false }
        return r.ok && r.out.contains(Self.mark)
    }
    private func tap(_ b: ScreenKeys.Box, _ s: Screen) async -> Bool { await press("input tap \(b.x) \(b.y)", s) }

    /// The screen with the page `c` is on; its key pressed once at most.
    private func turned(to c: Character, _ s: Screen) async -> Screen? {
        if s.keys.key(c) != nil { return s }
        guard let page = ScreenKeys.Page.of(c), let key = s.keys.switchTo(page), await tap(key, s) else { return nil }
        return await screen(sameAs: s.window)
    }

    func type(_ line: String) async -> Result {
        let text = line.lowercased(), end = ContinuousClock.now + limit
        guard text.allSatisfy({ $0 == " " || ScreenKeys.Page.of($0) != nil }) else { return .stopped(typed: "", why: OwnKeyboard.noLetters) }
        guard var s = await screen() else { return .stopped(typed: "", why: OwnKeyboard.noLetters) }
        // every letter first, page by page
        for page in ScreenKeys.Page.allCases {
            let letters = Set(text.filter { ScreenKeys.Page.of($0) == page })
            guard let first = letters.sorted().first else { continue }
            // one of them may be missing ("ё") while the page is right
            if !letters.contains(where: { s.keys.key($0) != nil }) {
                guard let next = await turned(to: first, s) else { return .stopped(typed: "", why: OwnKeyboard.noLetters) }
                s = next
            }
            guard letters.allSatisfy({ s.keys.key($0) != nil }) else { return .stopped(typed: "", why: OwnKeyboard.noLetter) }
            if text.contains(" "), s.keys.key(" ") == nil { return .stopped(typed: "", why: OwnKeyboard.noLetter) }
        }
        var typed = "", arrows = false, known = true
        let original = Array(line)
        for (i, c) in text.enumerated() {
            func stop() -> Result { .stopped(typed: String(original[..<i]), why: OwnKeyboard.check) }
            guard ContinuousClock.now < end, let here = await turned(to: c, s), let key = here.keys.key(c) else { return stop() }
            s = here
            if arrows {
                guard let there = await walk(to: key, s, end) else { return stop() }
                s = there
                guard await press("input keyevent 23", s) else { return stop() }
            } else { guard await tap(key, s) else { return stop() } }
            typed.append(c)
            // read after the first letter (did the press work?), after each one by arrows, and at the end
            guard i == 0 || arrows || i == text.count - 1 else { continue }
            guard var after = await screen(sameAs: s.window) else { return .stopped(typed: String(original[...i]), why: OwnKeyboard.check) }
            if i == 0, after.keys == s.keys {            // nothing moved: this keyboard takes no touch
                arrows = true
                guard let there = await walk(to: key, after, end), await press("input keyevent 23", there),
                      let now = await screen(sameAs: s.window), now.keys != there.keys else { return stop() }
                (s, after) = (there, now)
            }
            known = after.keys.shows(typed) > s.keys.shows(typed)
            s = after
        }
        return .done(known: known)
    }

    /// The focus goes to `key` arrow by arrow; it must come nearer with each one.
    private func walk(to key: ScreenKeys.Box, _ from: Screen, _ end: ContinuousClock.Instant) async -> Screen? {
        var s = from
        for _ in 0..<40 {
            guard let at = s.keys.focus else { return nil }
            let dx = key.x - at.x, dy = key.y - at.y
            // the focus may be on what holds the words of the key, not on the whole keyboard
            if key.holds(at) || at.holds(key) && at.x1 - at.x0 <= 2 * (key.x1 - key.x0) && at.y1 - at.y0 <= 2 * (key.y1 - key.y0) { return s }
            // rows first: a row's ends may not line up with the next one's
            let down = key.y < at.y0 || key.y > at.y1
            let code = down ? (dy > 0 ? 20 : 19) : (dx > 0 ? 22 : 21)
            guard ContinuousClock.now < end, await press("input keyevent \(code)", s), let next = await screen(sameAs: s.window), let now = next.keys.focus else { return nil }
            guard down ? abs(key.y - now.y) < abs(dy) : abs(key.x - now.x) < abs(dx) && abs(now.y - at.y) <= (at.y1 - at.y0) / 2 else { return nil }
            s = next
        }
        return nil
    }
}
