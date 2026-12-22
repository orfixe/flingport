// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Testing
@testable import FlingKit

/// Port: Settings → About → Check for updates. No test here asks the network.
@Suite struct UpdateCheckTests {
    private func answer(_ tag: String, page: String = "https://example.org/elsewhere") -> Data {
        try! JSONSerialization.data(withJSONObject: ["tag_name": tag, "html_url": page])
    }

    @Test func versionsCompareByNumbersNotByText() {
        #expect(UpdateCheck.isNewer("0.13.10", than: "0.13.9"))
        #expect(UpdateCheck.isNewer("v0.14.0", than: "0.13.6"))
        #expect(UpdateCheck.isNewer("1.0", than: "0.99.99"))
        #expect(!UpdateCheck.isNewer("0.13.6", than: "0.13.6"))
        #expect(!UpdateCheck.isNewer("0.13", than: "0.13.0"))
        #expect(!UpdateCheck.isNewer("0.13.5", than: "0.13.6"))
    }

    @Test func theSameVersionIsTheLatest() {
        #expect(UpdateCheck.outcome(status: 200, data: answer("v0.13.6"), mine: "0.13.6") == .latest)
    }

    @Test func anOlderReleaseThanThisBuildIsNotOffered() {
        #expect(UpdateCheck.outcome(status: 200, data: answer("v0.13.5"), mine: "0.13.6") == .latest)
    }

    @Test func aNewerReleaseComesWithItsPageOnGitHub() {
        let page = URL(string: "https://github.com/orfixe/flingport/releases/tag/v0.14.0")!
        #expect(UpdateCheck.outcome(status: 200, data: answer("v0.14.0"), mine: "0.13.6") == .newer(version: "0.14.0", page: page))
    }

    @Test func thePageIsBuiltHereAndNeverTakenFromTheAnswer() {
        guard case .newer(_, let page) = UpdateCheck.outcome(status: 200, data: answer("v9.0", page: "https://evil.example/x"), mine: "0.13.6")
        else { Issue.record("a newer version was expected"); return }
        #expect(page.host == "github.com")
        #expect(page.path == "/orfixe/flingport/releases/tag/v9.0")
    }

    @Test(arguments: ["", "latest", "v1.2/../../x", "1.2.3?x=1", "v1.2.3.4.5", "1.2 beta"])
    func aTagThatIsNotAVersionIsNotRead(tag: String) {
        #expect(UpdateCheck.outcome(status: 200, data: answer(tag), mine: "0.13.6") == .failed)
    }

    @Test func aLimitOrAnErrorPageIsAFailureNotAnUpdate() {
        #expect(UpdateCheck.outcome(status: 403, data: answer("v9.0"), mine: "0.13.6") == .failed)
        #expect(UpdateCheck.outcome(status: 200, data: Data("<html>".utf8), mine: "0.13.6") == .failed)
    }
}
