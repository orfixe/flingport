// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation
import Testing
@testable import FlingKit

/// ~/Library/Logs/Fling.log: how big it gets and what isn't in it.
@Suite struct LogTests {
    @Test func theLogStaysSmallAndKeepsTheOneBefore() throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("log-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: dir) }
        let file = dir.appendingPathComponent("Fling.log"), log = ATVLog(fileURL: file, maxBytes: 2000)
        for i in 0..<200 { log.log("test", "line \(i)") }
        let now = try String(contentsOf: file, encoding: .utf8), before = try String(contentsOf: file.appendingPathExtension("1"), encoding: .utf8)
        #expect(now.utf8.count < 2200 && before.utf8.count < 2200 && now.contains("line 199"))
        #expect(try FileManager.default.contentsOfDirectory(atPath: dir.path).count == 2)
        #expect(now.split(separator: "\n").count + before.split(separator: "\n").count > 40, "nothing lost in the change")
    }

    /// Nothing about keys, typed text, codes, tokens or TVs' names goes into a log line.
    @Test func theSourcesLogNoSecrets() async throws {
        let sources = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent().appendingPathComponent("Sources")
        let files = try #require(FileManager.default.enumerator(at: sources, includingPropertiesForKeys: nil)).compactMap { $0 as? URL }.filter { $0.pathExtension == "swift" }
        #expect(files.count > 50)
        let found = try await offPool {                     // seconds of reading: not on the shared pool
            var found: [String] = []
            let bad = try Regex(#"(?i)\\\([^)]*(keycode|text\b|pin\b|code\b|token|secret|clientkey|psk|password|\.name\b)[^)]*\)"#)
            for f in files {
                for (n, line) in try String(contentsOf: f, encoding: .utf8).split(separator: "\n", omittingEmptySubsequences: false).enumerated()
                where line.contains("ATVLog.shared.log(") || line.contains("NSLog(") {
                    if String(line).firstMatch(of: bad) != nil { found.append("\(f.lastPathComponent):\(n + 1) \(line.trimmingCharacters(in: .whitespaces))") }
                }
            }
            return found
        }
        #expect(found.isEmpty, "\(found)")
    }
}
