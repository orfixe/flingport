// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation
import Testing
@testable import FlingKit

/// An Android TV with an app that draws its own keyboard, as measured on a box (Android 14, YouTube): no word of a text
/// field; a–z, digits and the space arrive (capitals as small letters), Cyrillic is dropped, signs become others; a Del in
/// the empty field closes the app; Enter presses the microphone, which has the focus.
final class OwnKeyboardTV: ATVTransporting, @unchecked Sendable {
    private let lock = NSLock()
    private var pending: [Data] = [], waiter: CheckedContinuation<Data, Error>?, closed = false
    private var _text = "", _microphone = 0, _links: [String] = [], _app: String, _keys: [Int32] = [], _edits = 0, _starts = 0
    /// Announces a field like an ordinary app.
    private let field: Bool
    let noLinks: Bool

    init(app: String = "com.google.android.youtube.tv", field: Bool = false, noLinks: Bool = false) {
        (_app, self.field, self.noLinks) = (app, field, noLinks)
    }
    private func read<T>(_ f: () -> T) -> T { lock.lock(); defer { lock.unlock() }; return f() }
    var text: String { read { _text } }
    var microphone: Int { read { _microphone } }
    var links: [String] { read { _links } }
    var app: String { read { _app } }
    var keys: [Int32] { read { _keys } }
    var edits: Int { read { _edits } }
    var starts: Int { read { _starts } }

    func start() async throws {
        read { _starts += 1 }
        var w = ProtoWriter()
        w.message(1) { c in c.varint(1, 0x26F) }
        push(w.data)
        push(ATVHex.data("1200")!)
        push(ATVHex.data("c202020801")!)
        say(app: _app, field: field)
    }

    /// RemoteImeKeyInject: the app on screen, with a field or without.
    func say(app: String, field: Bool = false) {
        read { _app = app }
        var w = ProtoWriter()
        w.message(20) { m in
            m.message(1) { a in if field { a.varint(1, 7) }; a.string(12, app) }
            if field { m.message(2) { f in f.varint(1, 3); f.string(2, "") } }
        }
        push(w.data)
    }

    func send(_ message: Data) async throws {
        let r = try ProtoReader(parsing: message)
        if let k = try r.message(10), let raw = k.varint(1) { press(Int32(truncatingIfNeeded: raw)) }
        if let b = try r.message(21), let e = try b.message(3), let o = try e.message(2), let s = try o.string(3) { type(s) }
        if let l = try r.message(90), let link = try l.string(1) {
            if noLinks { throw ATVError.connectionClosed }
            read { _links.append(link) }
        }
    }
    private func press(_ code: Int32) {
        var closes = false
        read {
            _keys.append(code)
            if code == 67 { if _text.isEmpty { closes = !field } else { _text.removeLast() } }
            if code == 66, !field { _microphone += 1 }
        }
        if closes { say(app: "com.google.android.apps.tv.launcherx") }
    }
    private func type(_ s: String) {
        read {
            _edits += 1
            if field { _text += s; return }
            for u in s.lowercased().unicodeScalars {
                switch u {
                case "a"..."z", "0"..."9", " ": _text.unicodeScalars.append(u)
                case "-": _text += "½"
                case ".": _text += "¾"
                case "&": _text += "7"
                default: break
                }
            }
        }
    }

    func receiveMessage() async throws -> Data {
        try await withCheckedThrowingContinuation { c in
            lock.lock()
            if !pending.isEmpty { let m = pending.removeFirst(); lock.unlock(); c.resume(returning: m); return }
            if closed { lock.unlock(); c.resume(throwing: ATVError.connectionClosed); return }
            waiter = c
            lock.unlock()
        }
    }
    func push(_ m: Data) {
        lock.lock()
        if let w = waiter { waiter = nil; lock.unlock(); w.resume(returning: m); return }
        pending.append(m)
        lock.unlock()
    }
    func cancel() {
        lock.lock(); closed = true; let w = waiter; waiter = nil; lock.unlock()
        w?.resume(throwing: ATVError.connectionClosed)
    }

    /// The panel's side, paired with this TV at 10.9.9.8 and connected.
    @MainActor static func state(_ tv: OwnKeyboardTV, connect: Bool = true) async throws -> AppState {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("fling-own-\(UUID().uuidString)", isDirectory: true)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        try Data().write(to: dir.appendingPathComponent("atv-identity.p12"))
        try Data().write(to: dir.appendingPathComponent("atv-client-cert.der"))
        let store = ATVCertificateStore(directory: dir)
        store.recordPairedHost("10.9.9.8")
        let remote = ATVRemoteClient(store: store, transportFactory: { _, _ in tv })
        let s = AppState(catt: nil, browsers: BrowserReader(runner: SilentRunner()), atv: AndroidTVRemote(store: store, remote: remote, retryWaits: [], refusalMemory: 60))
        s.selectedDevice = DeviceInfo(ip: "10.9.9.8", name: "Box", model: "")
        s.applyTVRemote(paired: true, isOn: nil, currentApp: nil)
        if connect {
            await s.connectTV()
            #expect(await until { s.tvCurrentApp == tv.app })
        }
        return s
    }
    @MainActor static func until(_ cond: () -> Bool) async -> Bool {
        for _ in 0..<250 where !cond() { try? await Task.sleep(for: .milliseconds(20)) }
        return cond()
    }
}

/// Only what FlingPort had before the rule: the older code fails these.
@MainActor
@Suite struct OwnKeyboardFaultTests {
    @Test func russianIsNotCalledSent() async throws {
        let tv = OwnKeyboardTV(), s = try await OwnKeyboardTV.state(tv)
        #expect(await s.sendTVText("привет") == false)
        #expect(s.lastError != nil && tv.text.isEmpty)
        #expect(await s.sendTVText("ac-dc") == false, "the TV would show another sign")
        #expect(tv.text.isEmpty)
    }

    @Test func aDelTooManyDoesNotCloseTheApp() async throws {
        let tv = OwnKeyboardTV(), s = try await OwnKeyboardTV.state(tv)
        #expect(await s.liveType(.insert("ab"), field: "ab"))
        #expect(await OwnKeyboardTV.until { tv.text == "ab" })
        for _ in 0..<4 { await s.liveType(.delete(1), field: "") }
        #expect(tv.text.isEmpty && tv.app == "com.google.android.youtube.tv")
    }

    @Test func nothingIsDeletedAfterAnArrow() async throws {
        let tv = OwnKeyboardTV(), s = try await OwnKeyboardTV.state(tv)
        await s.liveType(.insert("ab"), field: "ab")
        await s.pressTVKey(ATVKeyCode.dpadDown)
        await s.liveType(.delete(2), field: "")
        #expect(!tv.keys.contains(67) && tv.text == "ab")
    }

    @Test func enterIsNeverPressedThere() async throws {
        let tv = OwnKeyboardTV(), s = try await OwnKeyboardTV.state(tv)
        await s.liveType(.insert("cat"), field: "cat")
        await s.pressTVKey(66)
        #expect(tv.microphone == 0 && !tv.keys.contains(66))
    }

    /// Live typing connects by itself: the first letter waits for the TV's word on what is on screen.
    @Test func theFirstLettersWaitForTheTVsWord() async throws {
        let tv = OwnKeyboardTV(), s = try await OwnKeyboardTV.state(tv, connect: false)
        #expect(await s.liveType(.insert("п"), field: "п") == false)
        #expect(tv.edits == 0)
    }

    /// A TV that names its app the moment it is connected is heard: the panel listens before it connects.
    @Test func theTVsFirstWordIsHeard() async throws {
        for _ in 0..<20 {
            let tv = OwnKeyboardTV(), s = try await OwnKeyboardTV.state(tv, connect: false)
            await s.connectTV()
            #expect(await OwnKeyboardTV.until { s.tvCurrentApp == tv.app })
        }
    }

    /// The TV says nothing about its app: the first letter waits. Another TV chosen in that moment doesn't get it.
    @Test func aLetterIsForTheTVItWasTypedOn() async throws {
        let tv = OwnKeyboardTV(app: ""), s = try await OwnKeyboardTV.state(tv, connect: false)
        await s.connectTV()
        let letter = Task { await s.liveType(.insert("a"), field: "a") }
        try await Task.sleep(for: .milliseconds(150))
        s.selectedDevice = DeviceInfo(ip: "10.9.9.7", name: "Other", model: "")
        #expect(await letter.value == false && tv.edits == 0)
    }

    /// The first letter doesn't end a session that is up to begin it again: the TV would forget its open field.
    @Test func theFirstLetterKeepsTheSession() async throws {
        let tv = OwnKeyboardTV(app: ""), s = try await OwnKeyboardTV.state(tv, connect: false)
        await s.connectTV()
        #expect(await s.liveType(.insert("a"), field: "a") && tv.starts == 1)
    }

    /// A, then B, then C, quickly: leaving A ends late and must not end C's session, nor what is typed there.
    @Test func aLateGoodbyeIsNotTheNextTVs() async throws {
        let tv = OwnKeyboardTV(), s = try await OwnKeyboardTV.state(tv)
        #expect(await s.liveType(.insert("ab"), field: "ab"))
        await s.closeLeftSession()
        #expect(await s.liveType(.insert("c"), field: "abc"))
        #expect(await OwnKeyboardTV.until { tv.text == "abc" })
        #expect(s.tvCurrentApp == tv.app)
        // and when no TV is chosen it does end
        s.selectedDevice = nil
        await s.closeLeftSession()
        #expect(await OwnKeyboardTV.until { s.tvCurrentApp == nil })
    }

    @Test func anOrdinaryFieldIsAsBefore() async throws {
        let tv = OwnKeyboardTV(app: "org.demo.app", field: true), s = try await OwnKeyboardTV.state(tv)
        #expect(await OwnKeyboardTV.until { s.tvTextField != nil })
        #expect(await s.sendTVText("Привет, TV!"))
        await s.pressTVKey(67)
        await s.pressTVKey(66)
        #expect(tv.text == "Привет, TV" && tv.keys == [67, 66])
    }
}

@MainActor
@Suite struct OwnKeyboardTests {
    private let word = "привет"

    @Test func youTubeSearchesForTheWholeLine() async throws {
        let tv = OwnKeyboardTV(), s = try await OwnKeyboardTV.state(tv)
        #expect(s.tvHasOwnKeyboard && s.ownKeyboardHint == OwnKeyboard.searchHint)
        let typist = s.makeLiveTypist()
        typist.update("Ёж & cat")
        await typist.flush()
        #expect(tv.edits == 0, "held from the first such letter")
        var got: OwnKeyboard.Entered?
        typist.enter("Ёж & cat") { got = await s.enterOnOwnKeyboard("Ёж & cat", onTV: $0); return "" }
        await typist.flush()
        #expect(got == .went(known: false))
        #expect(tv.links == ["https://www.youtube.com/results?search_query=%D0%81%D0%B6%20%26%20cat"])
        #expect(tv.keys.isEmpty && s.lastError == nil)
    }

    @Test func theLinkGoesOverADBWhenTheRemoteFails() async throws {
        let tv = OwnKeyboardTV(noLinks: true), s = try await OwnKeyboardTV.state(tv)
        var ran: [String] = []
        s.adbRun = { _, c in ran.append(c); return ("Starting: Intent", true) }
        #expect(await s.enterOnOwnKeyboard("it's", onTV: "") == .went(known: false))
        #expect(ran == ["am start -a android.intent.action.VIEW -d 'https://www.youtube.com/results?search_query=it%27s'"])
    }

    @Test func withoutAWayTheLineStays() async throws {
        let tv = OwnKeyboardTV(app: "ru.kinopoisk.tv"), s = try await OwnKeyboardTV.state(tv)
        #expect(s.ownKeyboardHint == nil)
        #expect(await s.enterOnOwnKeyboard(word, onTV: "") == .stays(onTV: "", why: OwnKeyboard.noLetters))
        #expect(tv.keys.isEmpty && tv.edits == 0)
        // all of it is there: nothing more to press
        #expect(await s.liveType(.insert("Cat 9"), field: "Cat 9"))
        #expect(await s.enterOnOwnKeyboard("Cat 9", onTV: "Cat 9") == .went(known: false))
        #expect(tv.text == "cat 9" && tv.keys.isEmpty)
    }

    @Test func aFieldToldLaterIsTheOrdinaryWay() async throws {
        let tv = OwnKeyboardTV(app: "org.demo.app"), s = try await OwnKeyboardTV.state(tv)
        #expect(s.tvHasOwnKeyboard)
        tv.say(app: "org.demo.app", field: true)
        #expect(await OwnKeyboardTV.until { !s.tvHasOwnKeyboard })
        tv.say(app: "org.demo.app")                          // its keyboard closed: still an app with the TV's one
        #expect(await OwnKeyboardTV.until { s.tvTextField == nil })
        #expect(!s.tvHasOwnKeyboard)
        tv.say(app: "ru.kinopoisk")
        #expect(await OwnKeyboardTV.until { s.tvHasOwnKeyboard })
    }

    @Test func whatArrives() {
        #expect(OwnKeyboard.types("Cat 42") && OwnKeyboard.types(""))
        for s in ["é", "п", "a-b", "🙂", "a\n"] { #expect(!OwnKeyboard.types(s)) }
    }

    // MARK: - the app's own keys, over ADB

    /// Kinopoisk's screen as it might be: a grid of letters, digits and Latin on other pages. Not seen on a real TV.
    final class Grid {
        var typed = "", page = "ru", window = "Window{1 u0 ru.kinopoisk.tv/ru.kinopoisk.Main}"
        var touch = true, password = false, twice = false, unreadable = false, focus = 0, sticks = false
        var popupAfter: Int?
        var commands: [String] = []
        var rows: [[String]] {
            switch page {
            case "ru": return [["а", "б", "в", "г", "д", "е"], ["и", "к", "н", "о", "п", "р"], ["т", "ж", "пробел", "123", "en"]] + (twice ? [["п"]] : [])
            case "en": return [["a", "b", "c", "t", "v", "x"], ["пробел", "123", "ru"]]
            default: return [["1", "2", "3", "4", "5", "9"], ["пробел", "en", "ru"]]
            }
        }
        var keys: [(label: String, r: Int, c: Int)] { rows.enumerated().flatMap { r, row in row.enumerated().map { ($0.element, r, $0.offset) } } }

        func press(_ label: String) {
            switch label {
            case "ru", "en", "123": page = label; focus = 0
            case "пробел": typed += " "
            default: typed += label
            }
        }
        var xml: String {
            let nodes = keys.enumerated().map { i, k in
                "<node text=\"\" content-desc=\"\(k.label.uppercased())\" focused=\"\(i == focus)\" password=\"false\" bounds=\"[\(k.c * 100),\(200 + k.r * 100)][\(k.c * 100 + 90),\(290 + k.r * 100)]\">"
                    + "<node text=\"\(k.label)\" content-desc=\"\" focused=\"false\" bounds=\"[\(k.c * 100 + 20),\(220 + k.r * 100)][\(k.c * 100 + 60),\(260 + k.r * 100)]\"/></node>"
            }.joined()
            return "<?xml version='1.0'?><hierarchy rotation=\"0\"><node text=\"\(typed)\" content-desc=\"\" password=\"\(password)\" focused=\"false\" bounds=\"[0,0][900,100]\"/>\(nodes)</hierarchy>"
        }
        func run(_ c: String) -> (out: String, ok: Bool)? {
            commands.append(c)
            if c == ScreenTyping.read {
                return ("  mCurrentFocus=\(window)\n\(ScreenTyping.mark)\n\(unreadable ? "" : xml)\n\(ScreenTyping.mark)\n  mCurrentFocus=\(window)\n", true)
            }
            guard c.contains("= '\("mCurrentFocus=" + window)' ]") else { return ("", false) }
            let what = c.components(separatedBy: " ] && ")[1].components(separatedBy: " && ")[0].split(separator: " ")
            if what[1] == "tap", touch, let x = Int(what[2]), let y = Int(what[3]),
               let k = keys.first(where: { $0.c == x / 100 && $0.r == (y - 200) / 100 }) { press(k.label) }
            if what[1] == "keyevent", !sticks {
                let at = keys[focus]
                func go(_ r: Int, _ c: Int) { if let i = keys.firstIndex(where: { $0.r == r && $0.c == c }) { focus = i } }
                switch what[2] {
                case "19": go(at.r - 1, at.c)
                case "20": go(at.r + 1, min(at.c, rows.count > at.r + 1 ? rows[at.r + 1].count - 1 : 0))
                case "21": go(at.r, at.c - 1)
                case "22": go(at.r, at.c + 1)
                default: press(at.label)
                }
            }
            if let n = popupAfter, typed.count >= n { window = "Window{2 u0 ru.kinopoisk.tv/ru.kinopoisk.Ad}" }
            return (ScreenTyping.mark + "\n", true)
        }
    }

    private func type(_ g: Grid, _ line: String) async -> ScreenTyping.Result {
        await ScreenTyping(app: "ru.kinopoisk.tv", run: { g.run($0) }, goesOn: { true }).type(line)
    }

    @Test func lettersArePressedAndSeen() async {
        let g = Grid()
        #expect(await type(g, "Привет") == .done(known: true))
        #expect(g.typed == "привет")
    }

    @Test func otherPagesAreTurnedOnce() async {
        let g = Grid()
        #expect(await type(g, "кот 42 cat") == .done(known: true))
        #expect(g.typed == "кот 42 cat")
    }

    @Test func aLetterThatIsNotThereIsSaidBeforeAnyPress() async {
        for line in ["ёж", "ежё"] {
            let g = Grid()
            #expect(await type(g, line) == .stopped(typed: "", why: OwnKeyboard.noLetter))
            #expect(g.typed.isEmpty)
        }
        let g = Grid()
        #expect(await type(g, "кот!") == .stopped(typed: "", why: OwnKeyboard.noLetters))
        #expect(g.commands.isEmpty)
    }

    @Test func notOnThatScreen() async {
        let password = Grid(), twice = Grid(), blind = Grid(), other = Grid()
        password.password = true; twice.twice = true; blind.unreadable = true
        other.window = "Window{1 u0 org.other/org.other.Main}"
        for g in [password, twice, blind, other] {
            guard case .stopped("", _) = await type(g, "привет") else { Issue.record("it went on"); continue }
            #expect(g.typed.isEmpty)
        }
    }

    @Test func anotherWindowStopsIt() async {
        let g = Grid()
        g.popupAfter = 3
        #expect(await type(g, "привет") == .stopped(typed: "При".lowercased(), why: OwnKeyboard.check))
        #expect(g.typed == "при")
    }

    @Test func aGridWithoutTouchGoesByArrows() async {
        let g = Grid()
        g.touch = false
        #expect(await type(g, "кот") == .done(known: true))
        #expect(g.typed == "кот")
        let stuck = Grid()
        stuck.touch = false; stuck.sticks = true
        #expect(await type(stuck, "кот") == .stopped(typed: "", why: OwnKeyboard.check))
        #expect(stuck.typed.isEmpty)
    }

    @Test func throughThePanel() async throws {
        let tv = OwnKeyboardTV(app: "ru.kinopoisk.tv"), s = try await OwnKeyboardTV.state(tv), g = Grid()
        s.adbIsOn = { true }
        s.adbRun = { ip, c in ip == "10.9.9.8" ? g.run(c) : nil }
        #expect(s.ownKeyboardHint == OwnKeyboard.keysHint)
        #expect(await s.enterOnOwnKeyboard("Привет", onTV: "") == .went(known: true))
        #expect(g.typed == "привет" && !tv.keys.contains(66))
        // another key of the remote on the way: it stops there
        let h = Grid()
        s.adbRun = { _, c in if h.typed.count == 2 { s.ownKeyboard.moved() }; return h.run(c) }
        guard case .stays(let there, _) = await s.enterOnOwnKeyboard("привет", onTV: "") else { Issue.record("it went on"); return }
        #expect(h.typed.hasPrefix(there) && h.typed.count <= 3)
    }
}

/// "Type on the TV" (LiveTypist): what the panel asks before it lets go of a line or switches to "Send on Return".
@MainActor
struct TypingLineTests {
    /// A TV's field that adds what it is sent.
    private final class Field { var text = "", takes = true }
    private func typist(_ f: Field) -> LiveTypist {
        LiveTypist(setsWholeField: { false }) { step, _ in
            guard f.takes else { return false }
            switch step {
            case .delete(let n): for _ in 0..<n { f.text = LiveTyping.afterBack(f.text) }        // as Android's own field
            case .insert(let s): f.text += s
            case .setField(let s): f.text = s
            }
            return true
        }
    }

    @Test func cleanOnlyWhileNothingWent() async {
        let f = Field(), t = typist(f)
        #expect(t.isClean)
        t.update("Ёж")
        #expect(!t.isClean, "on its way")
        await t.flush()
        #expect(!t.isClean && f.text == "Ёж")
        t.forget()
        await t.flush()
        #expect(t.isClean && f.text == "Ёж", "the TV keeps its text")
        f.takes = false
        t.update("abc")
        await t.flush()
        #expect(t.isClean, "none of it arrived")
    }

    @Test func linesOfEveryKindArriveOnce() async {
        let f = Field(), t = typist(f)
        for line in ["Ёжик 42", "Ёжик", "Привет, TV!", "a & b % «x» \"y\" 'z'", "Приhello вет", "Прhello вет", "שלום עולם", "e\u{301}te\u{301}", "👨‍👩‍👧 ok", "🇺🇦🇺🇸", "🇺🇦", "", "かな"] {
            t.update(line)
            await t.flush()
            #expect(Array(f.text.unicodeScalars) == Array(line.unicodeScalars) && t.sent == line)
        }
    }

    @Test func aFastTypistLosesAndDoublesNothing() async {
        let f = Field(), t = typist(f), line = "Привет, мир & TV 100% 🙂 fin"
        for n in 1...line.count { t.update(String(line.prefix(n))) }
        for n in stride(from: line.count, to: 4, by: -1) { t.update(String(line.prefix(n))) }
        t.update(line)
        await t.flush()
        #expect(f.text == line)
    }
}
