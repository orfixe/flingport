// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Testing
@testable import FlingKit

@Suite("Arabic: right to left") struct RightToLeftTests {
    @Test func aSentenceThatBeginsWithALatinNameIsMarked() {
        #expect(RightToLeft.marked("FlingPort يعطّل التطبيقات فقط.") == "\u{200F}FlingPort يعطّل التطبيقات فقط.")
        #expect(RightToLeft.marked("{app} لا يرد") == "\u{200F}{app} لا يرد")
        #expect(RightToLeft.marked("© 2026 orfixe والمساهمون").hasPrefix("\u{200F}"))
    }

    @Test func otherTextsStayAsTheyAre() {
        for s in ["", "LIVE", "18%", "المصدر: VLC", "«Fling» on the TV", "Mi TV Stick 4K: 60%"] { #expect(RightToLeft.marked(s) == s) }
    }

    @Test func aSignWithoutLettersKeepsItsOrder() { #expect(RightToLeft.kept("⌘.") == "\u{200E}⌘.") }

    @Test func aPressCountsFromTheSideTheSliderBegins() {
        #expect(RightToLeft.along(36, width: 200, turned: false) == 36)
        #expect(RightToLeft.along(164, width: 200, turned: true) == 36)
        #expect(RightToLeft.along(200, width: 200, turned: true) == 0)
    }
}
