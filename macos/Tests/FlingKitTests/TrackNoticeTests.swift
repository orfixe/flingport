// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// The "new video on the TV" notification (TrackNotice.swift): title, channel / app, cover or app icon.
// swift-testing: needs full Xcode.
import Foundation
import Testing
@testable import FlingKit

@Suite struct TrackNoticeTests {
    private let icon = URL(fileURLWithPath: "/tmp/demo-icons/com.example.player.png")
    private let art = URL(string: "https://example.com/art/demo.jpg")!

    @Test func test_title_is_the_video_and_text_the_channel_and_app() {
        let np = ADBNowPlaying(state: .playing, title: "Demo video", artist: "Demo channel", artwork: art)
        let n = TrackNotice.make(title: "Demo video", adb: np, appName: "Demo Player", appIcon: icon, tab: nil)
        #expect(n.title == "Demo video")
        #expect(n.detail == "Demo channel · Demo Player")
        #expect(n.picture == .cover(art))
    }

    @Test func test_another_title_on_adb_lends_neither_channel_nor_cover() {
        let np = ADBNowPlaying(state: .playing, title: "Older video", artist: "Demo channel", artwork: art)
        let n = TrackNotice.make(title: "Demo video", adb: np, appName: "Demo Player", appIcon: icon, tab: nil)
        #expect(n.detail == "Demo Player")
        #expect(n.picture == .appIcon(icon))                    // the playing app's icon instead
    }

    @Test func test_the_cast_tab_gives_the_cover_when_its_title_holds_the_video() {
        let tab = TabRef(url: "https://www.youtube.com/watch?v=demo123", title: "Demo video - YouTube", browser: .chrome)
        let n = TrackNotice.make(title: "Demo video", adb: nil, appName: nil, appIcon: nil, tab: tab)
        #expect(n.picture == .cover(URL(string: "https://img.youtube.com/vi/demo123/hqdefault.jpg")!))
        #expect(n.detail == "YouTube")
    }

    @Test func test_a_tab_about_something_else_lends_nothing() {
        let tab = TabRef(url: "https://www.youtube.com/watch?v=demo123", title: "Another clip - YouTube", browser: .chrome)
        let n = TrackNotice.make(title: "Demo video", adb: nil, appName: nil, appIcon: nil, tab: tab)
        #expect(n.picture == nil && n.detail.isEmpty)           // macOS shows FlingPort's icon; text "Now on TV"
    }

    @Test func test_channel_named_as_the_app_is_said_once() {
        let np = ADBNowPlaying(state: .playing, title: "Demo video", artist: "Demo Player")
        let n = TrackNotice.make(title: "Demo video", adb: np, appName: "demo player", appIcon: nil, tab: nil)
        #expect(n.detail == "Demo Player")
    }
}
