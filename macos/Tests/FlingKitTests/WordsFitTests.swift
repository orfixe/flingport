// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import AppKit
import Testing
@testable import FlingKit

/// Port: the words of the narrowest places, measured in every language with the system's font. The tables are read
/// from the sources: they are in the app, which the tests can't import. The whole windows are drawn and read by
/// Fling/ShotFit.swift (FLING_SHOT_FIT=1).
@Suite struct WordsFitTests {
    private static let app = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()
        .deletingLastPathComponent().appendingPathComponent("Sources/Fling")

    private static func isThere() -> Bool { FileManager.default.fileExists(atPath: app.appendingPathComponent("ExtraL10n.swift").path) }

    /// Every table, read once: reading them for each test kept a small machine busy for half a minute, and the
    /// tests with a time of their own waited behind it. Read off the shared pool: the tests that need it wait
    /// without a thread (six of them held all three of GitHub's runner for three seconds).
    private static let tables = Task { try await aside(Aside.counting) { try read() } }

    /// phrase → language → its words. The Russian ones may be in several tables: all of them.
    private static func words(_ phrases: [String]) async throws -> [String: [(String, String)]] {
        let all = try await tables.value
        return Dictionary(uniqueKeysWithValues: phrases.map { ($0, [("en", $0)] + (all[$0] ?? [])) })
    }

    private static func read() throws -> [String: [(String, String)]] {
        var out: [String: [(String, String)]] = [:]
        for name in try FileManager.default.contentsOfDirectory(atPath: app.path) where name.hasSuffix(".swift") && name.contains("L10n") {
            var lang = "ru"
            for line in try String(contentsOf: app.appendingPathComponent(name), encoding: .utf8).components(separatedBy: "\n") {
                if line.contains("static let"), let m = line.firstMatch(of: #/static let ([a-z]{2}): \[String: String\]/#) { lang = String(m.1) }
                if line.hasSuffix("\": ["), let m = line.wholeMatch(of: #/        "([a-z]{2})": \[/#) { lang = String(m.1) }     // LookL10n
                guard line.contains("\": \"") else { continue }
                let parts = line.components(separatedBy: "\": \"")
                var seen: Set<String> = []                  // a phrase counts once in a line
                for (before, after) in zip(parts, parts.dropFirst()) {
                    guard let q = before.lastIndex(of: "\"") else { continue }
                    let p = String(before[before.index(after: q)...])
                    if seen.insert(p).inserted { out[p, default: []].append((lang, String(after.prefix { $0 != "\"" }))) }
                }
            }
        }
        return out
    }

    private static func size(_ s: String, _ font: NSFont, in width: CGFloat = .greatestFiniteMagnitude) -> CGSize {
        (s as NSString).boundingRect(with: CGSize(width: width, height: .greatestFiniteMagnitude),
                                     options: [.usesLineFragmentOrigin, .usesFontLeading], attributes: [.font: font]).size
    }

    /// Whole, no word broken: one word on one line, at the smallest the view may make it; more on two lines, at the
    /// size WordSize chooses (SwiftUI breaks a word before it makes the text smaller).
    private static func fits(_ s: String, _ points: CGFloat, _ weight: NSFont.Weight, scale: CGFloat, width: CGFloat, lines: Int) -> Bool {
        let font = NSFont.systemFont(ofSize: points * scale, weight: weight)
        let one = size("Ag", font).height
        return size(s, font, in: width).height <= one * (CGFloat(lines) + 0.6)
            && (lines == 1 || WordSize.lines(s) == 1 ? size(s, font).width <= width : {
                let chosen = NSFont.systemFont(ofSize: WordSize.of(s, size: points, weight: weight, width: width, least: scale), weight: weight)
                return s.components(separatedBy: " ").allSatisfy { size($0, chosen).width <= width }
            }())
    }

    private func check(_ phrases: [String], _ points: CGFloat, _ weight: NSFont.Weight, scale: CGFloat, width: CGFloat, lines: Int) async throws {
        for (phrase, all) in try await Self.words(phrases) {
            #expect(all.count >= 29, "\(phrase): \(all.count) languages")
            for (lang, s) in all {
                #expect(Self.fits(s, points, weight, scale: scale, width: width, lines: lines), "\(lang) \(phrase): \(s)")
            }
        }
    }

    @Test func theMeasureFindsWhatIsCut() {
        #expect(!Self.fits("Einstellungen", 11, .regular, scale: 1, width: 68, lines: 1))        // as it was: 84 less 8 at each side
        #expect(Self.fits("Einstellungen", 11, .regular, scale: 0.75, width: 82, lines: 1))
        #expect(!Self.fits("one two three four five six", 11, .regular, scale: 1, width: 40, lines: 2))
    }

    /// RemoteModes.TextKey in NumbersPage: 92 points less 5 at each side.
    @Test(.enabled(if: isThere())) func theWordsBesideTheNumbersFit() async throws {
        try await check(["Input", "Guide", "Info", "Settings"], 11, .regular, scale: 0.75, width: 82, lines: 2)
    }

    /// MiniPanelView.MiniWordKey: half of the mini panel, less its edges, the padding and the picture.
    @Test(.enabled(if: isThere())) func theMiniPanelsWordsFit() async throws {
        let key = (MiniPanel.width - 24 - 6) / 2
        try await check(["Tab to the TV", "Link to the TV"], 11.5, .semibold, scale: 0.75, width: key - 12 - 24, lines: 2)
    }

    /// language → these phrases, in order.
    private static func rows(_ phrases: [String]) async throws -> [String: [String]] {
        let all = try await words(phrases)
        var out: [String: [String]] = [:]
        for lang in Set(all.values.joined().map(\.0)) {
            out[lang] = phrases.map { p in all[p]!.first { $0.0 == lang }?.1 ?? p }
        }
        return out
    }

    /// RemoteModes' switch in the narrowest panel: every word whole, in every language.
    @Test(.enabled(if: isThere())) func theRemotesTabsKeepThePanelsWidth() async throws {
        let panel = PanelGeometry.widths["s"]!
        #expect(WordRoom.tabs(["Frecce", "Touchpad", "Numeri", "Contenuti multimediali"], panel: panel) < WordRoom.leastTab,
                "as it was in Italian")
        let all = try await Self.rows(["Arrows", "Touchpad", "Numbers", "Media"])
        #expect(all.count == 31)
        for (lang, words) in all { #expect(WordRoom.tabs(words, panel: panel) >= WordRoom.leastTab, "\(lang): \(words)") }
    }

    @Test func aSwitchsPartsAreAlikeUntilAWordIsLong() {
        #expect(WordRoom.parts([40, 50, 40, 30], room: 240) == [60, 60, 60, 60])
        #expect(WordRoom.parts([100, 40, 40, 20], room: 240) == [110, 50, 50, 30])
        #expect(WordRoom.parts([200, 100], room: 150) == [100, 50])
        #expect(WordRoom.parts([], room: 100).isEmpty)
    }

    /// DeviceFooter: half of the panel is left for the dot, the TV's name and ▾, in every language and size.
    @Test(.enabled(if: isThere())) func theFootsWordsShowInMostLanguages() async throws {
        let all = try await Self.rows(["Connection…", "Theme", "Settings…"]).mapValues { $0.map(WordRoom.name) }
        #expect(all.count == 31)
        #expect(Set(all.filter { !WordRoom.foot($0.value, panel: 316) }.keys) == ["uk", "hy", "ka"])
        #expect(all.values.allSatisfy { WordRoom.foot($0, panel: PanelGeometry.widths["l"]!) })
    }

    /// MiniPanelView.idleKeys: only the Hungarian "Be-/kikapcsolás" has no room.
    @Test(.enabled(if: isThere())) func theMiniPanelsKeysHaveTheirWords() async throws {
        let all = try await Self.rows(["Back", "Home", "Power"])
        #expect(all.count == 31)
        let without = all.filter { !WordRoom.row($0.value, size: 10.5, weight: .medium, least: 0, gap: 36, room: MiniPanel.width - 24 - 30) }
        #expect(Set(without.keys) == ["hu"])
    }

    /// KeyboardHelp.step: five in the narrowest panel (14 and 10 at each side, 2 between, 1 inside).
    @Test(.enabled(if: isThere())) func theKeyboardsWordsFit() async throws {
        let step = (PanelGeometry.widths["s"]! - 28 - 20 - 8) / 5 - 2
        try await check(["Space"], 11, .semibold, scale: 0.75, width: step, lines: 2)
        try await check(["Choose", "Open", "Pause", "Volume", "Back"], 10, .regular, scale: 0.75, width: step, lines: 2)
    }

    /// DesktopWidget's SmallLook: what is said beside power, in the narrowest small widget (the system's margins off).
    @Test func theDesktopWidgetsReasonsFit() {
        let all: [DeskRemote.Failure] = [.closed, .noTV, .notPaired, .noNetwork, .away, .notSent]
        for f in all {
            for ru in [true, false] {
                let s = f.text(russian: ru)
                #expect(Self.fits(s, 10, .medium, scale: 1, width: 155 - 32 - 52 - 6, lines: 3), "\(s)")
            }
        }
    }
}
