// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Testing
@testable import FlingKit

@Suite struct WordRoomTests {
    @Test func allTheWordsOrNone() {
        let words = ["Connection", "Theme", "Settings"]
        let whole = words.map { max(20, WordRoom.width($0, size: 9)) }.reduce(0, +) + 16
        #expect(WordRoom.row(words, size: 9, least: 20, gap: 8, room: whole))
        #expect(!WordRoom.row(words, size: 9, least: 20, gap: 8, room: whole - 1))
        #expect(WordRoom.row(["", ""], size: 9, least: 20, gap: 8, room: 48) && !WordRoom.row(["", ""], size: 9, least: 20, gap: 8, room: 47))
    }

    @Test func aNameHasNoDots() {
        #expect(WordRoom.name("Connection…") == "Connection" && WordRoom.name("Theme") == "Theme" && WordRoom.name("Bağlantı …") == "Bağlantı")
    }

    /// Half of the panel, less "via Tailscale" of a TV that is away: with both, the name was squeezed to nothing.
    @Test func theFootLeavesTheNameItsPlace() {
        let words = ["Connection", "Theme", "Settings"]
        #expect(WordRoom.foot(words, panel: 316) && WordRoom.foot(words, panel: 280))
        #expect(!WordRoom.foot(words, panel: 316, beside: "via Tailscale"))
        #expect(WordRoom.foot(["连接", "主题", "设置"], panel: 316, beside: "通过 Tailscale"))
    }
}
