// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Testing
@testable import FlingKit

@Suite struct TVLinkWatchTests {
    @Test func firstAnswerIsSilent() {
        var w = TVLinkWatch()
        #expect(w.observe(host: "10.0.0.2", online: true) == nil)
        #expect(w.link == .up)
    }

    @Test func lostOnlyAfterTwoFailures() {
        var w = TVLinkWatch()
        _ = w.observe(host: "10.0.0.2", online: true)
        #expect(w.observe(host: "10.0.0.2", online: false) == nil)
        #expect(w.link == .up)
        #expect(w.observe(host: "10.0.0.2", online: false) == .lost)
        #expect(w.observe(host: "10.0.0.2", online: false) == nil)   // said once
        #expect(w.link == .down)
        #expect(w.observe(host: "10.0.0.2", online: true) == .reachable)
    }

    @Test func oneLostCheckSaysNothing() {
        var w = TVLinkWatch()
        _ = w.observe(host: "10.0.0.2", online: true)
        #expect(w.observe(host: "10.0.0.2", online: false) == nil)
        #expect(w.observe(host: "10.0.0.2", online: true) == nil)
        #expect(w.observe(host: "10.0.0.2", online: false) == nil)
    }

    @Test func offAtStartIsSilentThenOnIsSaid() {
        var w = TVLinkWatch()
        #expect(w.observe(host: "10.0.0.2", online: false) == nil)
        #expect(w.observe(host: "10.0.0.2", online: false) == nil)
        #expect(w.link == .down)
        #expect(w.observe(host: "10.0.0.2", online: true) == .reachable)
    }

    @Test func anotherTVStartsOver() {
        var w = TVLinkWatch()
        _ = w.observe(host: "10.0.0.2", online: true)
        #expect(w.observe(host: "10.0.0.3", online: false) == nil)
        #expect(w.link == .unknown)
        #expect(w.observe(host: "10.0.0.3", online: false) == nil)   // silent: never seen up
        #expect(w.observe(host: nil, online: nil) == nil)
        #expect(w.link == .unknown)
    }
}
