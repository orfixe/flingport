// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Testing
import Foundation
@testable import FlingKit

/// Port: the YouTube audio track and captions picked in the browser tab (desktop `yt_audio_track`,
/// `yt_captions`, `yt_send_after_start`), against a scripted TV / YouTube — no network.
struct YouTubeAudioTrackTests {
    let url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=30"

    @Test func picksOnlyTheCastVideosTrack() {
        #expect(YouTubeAudioTrack.pick(["id": "ru.3", "video": "dQw4w9WgXcQ"], url: url) == "ru.3")
        #expect(YouTubeAudioTrack.pick(["id": "en-US.4", "video": "dQw4w9WgXcQ"], url: "https://youtu.be/dQw4w9WgXcQ") == "en-US.4")
        #expect(YouTubeAudioTrack.pick(["id": "ru.3", "video": "other00000"], url: url) == nil)
        #expect(YouTubeAudioTrack.pick(["id": "und", "video": "dQw4w9WgXcQ"], url: url) == nil)
        #expect(YouTubeAudioTrack.pick(["id": "ru 3&x=1", "video": "dQw4w9WgXcQ"], url: url) == nil)
        #expect(YouTubeAudioTrack.pick(["id": String(repeating: "a", count: 41), "video": "dQw4w9WgXcQ"], url: url) == nil)
        #expect(YouTubeAudioTrack.pick(["id": "ru.3"], url: url) == nil)
        #expect(YouTubeAudioTrack.pick("ru.3", url: url) == nil)
        #expect(YouTubeAudioTrack.pick(nil, url: url) == nil)
        #expect(YouTubeAudioTrack.pick(["id": "ru.3", "video": "dQw4w9WgXcQ"], url: "https://example.com/v.mp4") == nil)
    }

    /// "Cast this tab" from the panel (AppleScript, no track): the extension's last report lends it.
    @Test func panelCastBorrowsTheReportedTrack() {
        let now = Date()
        let report = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
        func lend(_ track: String?, _ reportURL: String = report, age: TimeInterval = 20, cast: String) -> String? {
            YouTubeAudioTrack.fromReport(track: track, reportURL: reportURL, reportedAt: now.addingTimeInterval(-age),
                                         castURL: cast, now: now)
        }
        // same video id (another URL form, a start time) → the track is used
        #expect(lend("ru.3", cast: url) == "ru.3")
        #expect(lend("ru.3", cast: "https://youtu.be/dQw4w9WgXcQ") == "ru.3")
        // another video → not used
        #expect(lend("ru.3", cast: "https://www.youtube.com/watch?v=other000000") == nil)
        // a stale report → not used
        #expect(lend("ru.3", age: YouTubeAudioTrack.reportMaxAge + 1, cast: url) == nil)
        #expect(lend("ru.3", age: 179, cast: url) == "ru.3")
        // no track reported, a bad id, not YouTube at all → nothing
        #expect(lend(nil, cast: url) == nil)
        #expect(lend("und", cast: url) == nil)
        #expect(lend("ru.3", "https://example.com/page", cast: "https://example.com/page") == nil)
        #expect(lend("ru.3", cast: "https://example.com/v.mp4") == nil)
    }

    @Test func dialScreenID() {
        let running = """
        <?xml version="1.0" encoding="UTF-8"?>
        <service xmlns="urn:dial-multiscreen-org:schemas:dial"><name>YouTube</name>
        <options allowStop="true"/><state>running</state>
        <additionalData><screenId>demo-screen-123</screenId><theme>cl</theme></additionalData></service>
        """
        #expect(YouTubeLounge.screenID(dial: running) == "demo-screen-123")
        #expect(YouTubeLounge.screenID(dial: running.replacingOccurrences(of: "running", with: "stopped")) == nil)
        #expect(YouTubeLounge.screenID(dial: "<service><state>running</state></service>") == nil)
        #expect(YouTubeLounge.dialRequest(host: "192.0.2.10")?.url?.absoluteString == "http://192.0.2.10:8008/apps/YouTube")
    }

    @Test func loungeTokenAndSession() {
        let token = Data(#"{"screens":[{"screenId":"demo-screen-123","loungeToken":"TOKEN-1","expiration":1}]}"#.utf8)
        #expect(YouTubeLounge.loungeToken(token) == "TOKEN-1")
        #expect(YouTubeLounge.loungeToken(Data("{}".utf8)) == nil)
        let bind = """
        268
        [[0,["c","SID-ABC","",8]
        ]
        ,[1,["S","GSESS-1"]]
        ,[2,["loungeStatus",{}]]
        ]
        """
        let s = YouTubeLounge.session(bind)
        #expect(s?.sid == "SID-ABC" && s?.gsession == "GSESS-1")
        #expect(YouTubeLounge.session("[]") == nil)
    }

    @Test func setAudioTrackRequest() throws {
        let r = YouTubeLounge.audioTrackRequest(token: "TOKEN-1", sid: "SID-ABC", gsession: "GSESS-1",
                                                video: "dQw4w9WgXcQ", track: "ru.3")
        #expect(r.httpMethod == "POST")
        #expect(r.value(forHTTPHeaderField: YouTubeLounge.loungeHeader) == "TOKEN-1")
        let q = try #require(URLComponents(url: r.url!, resolvingAgainstBaseURL: false))
        #expect(q.host == "www.youtube.com" && q.path == "/api/lounge/bc/bind")
        let items = Dictionary(uniqueKeysWithValues: (q.queryItems ?? []).map { ($0.name, $0.value ?? "") })
        #expect(items["SID"] == "SID-ABC" && items["gsessionid"] == "GSESS-1" && items["VER"] == "8")
        let body = String(decoding: r.httpBody ?? Data(), as: UTF8.self)
        #expect(body == "count=1&req0__sc=setAudioTrack&req0_videoId=dQw4w9WgXcQ&req0_audioTrackId=ru.3")
        // a value can't add fields of its own
        #expect(YouTubeLounge.formBody([("a", "x&b=1")]) == "a=x%26b%3D1")
    }

    @Test func sendsOnceYouTubePlays() async {
        let log = Log()
        let fetch: YouTubeLounge.Fetch = { req in
            await log.add(req)
            let u = req.url!.absoluteString
            if u.contains(":8008/apps/YouTube") {
                let n = await log.count(":8008")
                let state = n >= 2 ? "running" : "starting"     // YouTube comes up on the second look
                return (Data("<service><state>\(state)</state><additionalData><screenId>demo-screen-123</screenId></additionalData></service>".utf8), 200)
            }
            if u.contains("get_lounge_token_batch") {
                return (Data(#"{"screens":[{"loungeToken":"TOKEN-1"}]}"#.utf8), 200)
            }
            if u.contains("RID=1") { return (Data(#"[[0,["c","SID-ABC","",8]],[1,["S","GSESS-1"]]]"#.utf8), 200) }
            return (Data(), 200)
        }
        let out = await YouTubeLounge.sendAudioTrack(host: "192.0.2.10", video: "dQw4w9WgXcQ", track: "ru.3",
                                                     fetch: fetch, sleep: { _ in })
        #expect(out == .sent)
        let urls = await log.urls
        #expect(urls.filter { $0.contains(":8008") }.count == 2)
        #expect(urls.last?.contains("SID=SID-ABC") == true)
        let token = await log.requests.first { $0.url!.absoluteString.contains("get_lounge_token_batch") }
        #expect(String(decoding: token?.httpBody ?? Data(), as: UTF8.self) == "screen_ids=demo-screen-123")
    }

    @Test func picksOnlyTheCastVideosCaptions() {
        #expect(YouTubeCaptions.pick(["lang": "en", "video": "dQw4w9WgXcQ"], url: url) == "en")
        #expect(YouTubeCaptions.pick(["lang": "zh-Hans", "video": "dQw4w9WgXcQ"], url: url) == "zh-Hans")
        #expect(YouTubeCaptions.pick(["lang": "es-419", "video": "dQw4w9WgXcQ"], url: url) == "es-419")
        #expect(YouTubeCaptions.pick(["lang": "en", "video": "other00000"], url: url) == nil)
        #expect(YouTubeCaptions.pick(["lang": "en"], url: url) == nil)
        #expect(YouTubeCaptions.pick(nil, url: url) == nil)
        for bad in ["", "e", "english", "en&x=1", "en ", "en-", "en-" + String(repeating: "a", count: 9), "ру", "en\n"] {
            #expect(YouTubeCaptions.pick(["lang": bad, "video": "dQw4w9WgXcQ"], url: url) == nil)
        }
        let now = Date()
        #expect(YouTubeCaptions.fromReport(lang: "de", reportURL: "https://youtu.be/dQw4w9WgXcQ",
                                           reportedAt: now.addingTimeInterval(-30), castURL: url, now: now) == "de")
        #expect(YouTubeCaptions.fromReport(lang: "de", reportURL: "https://youtu.be/other000000",
                                           reportedAt: now, castURL: url, now: now) == nil)
    }

    @Test func tabCommandsAndCaptionsRequest() throws {
        let both = YouTubeLounge.tabCommands(video: "dQw4w9WgXcQ", track: "ru.3", captions: "en")
        #expect(both.map(\.name) == ["setAudioTrack", "setSubtitlesTrack"])
        #expect(YouTubeLounge.tabCommands(video: "v", track: nil, captions: nil).isEmpty)
        #expect(YouTubeLounge.tabCommands(video: "v", track: "und", captions: "x y").isEmpty)
        let r = YouTubeLounge.commandRequest(token: "T", sid: "S", gsession: "G", command: both[1].name,
                                             params: both[1].pairs, rid: 3)
        #expect(String(decoding: r.httpBody ?? Data(), as: UTF8.self)
                == "count=1&req0__sc=setSubtitlesTrack&req0_videoId=dQw4w9WgXcQ&req0_languageCode=en")
        #expect(r.url?.absoluteString.contains("RID=3") == true)
    }

    @Test func sendsTrackAndCaptionsInOneSession() async {
        let log = Log()
        let fetch: YouTubeLounge.Fetch = { req in
            await log.add(req)
            let u = req.url!.absoluteString
            if u.contains(":8008/apps/YouTube") {
                return (Data("<service><state>running</state><additionalData><screenId>demo-screen-123</screenId></additionalData></service>".utf8), 200)
            }
            if u.contains("get_lounge_token_batch") { return (Data(#"{"screens":[{"loungeToken":"TOKEN-1"}]}"#.utf8), 200) }
            if u.contains("RID=1") { return (Data(#"[[0,["c","SID-ABC","",8]],[1,["S","GSESS-1"]]]"#.utf8), 200) }
            return (Data(), 200)
        }
        let cmds = YouTubeLounge.tabCommands(video: "dQw4w9WgXcQ", track: "ru.3", captions: "en")
        #expect(await YouTubeLounge.send(host: "192.0.2.10", commands: cmds, fetch: fetch, sleep: { _ in }) == .sent)
        let bodies = await log.requests.map { String(decoding: $0.httpBody ?? Data(), as: UTF8.self) }
        #expect(bodies.filter { $0.contains("req0__sc=") }.map { $0.contains("setAudioTrack") ? "a" : "c" } == ["a", "c"])
        #expect(await log.count("get_lounge_token_batch") == 1)                  // one token, one bind
        #expect(await YouTubeLounge.send(host: "192.0.2.10", commands: [], fetch: fetch, sleep: { _ in }) == .failed("bad input"))
    }

    @Test func givesUpWhenYouTubeNeverRuns() async {
        let log = Log()
        let fetch: YouTubeLounge.Fetch = { req in
            await log.add(req)
            return (Data("<service><state>stopped</state></service>".utf8), 200)
        }
        let out = await YouTubeLounge.sendAudioTrack(host: "192.0.2.10", video: "dQw4w9WgXcQ", track: "ru.3",
                                                     wait: 3, every: 1, fetch: fetch, sleep: { _ in })
        #expect(out == .notYouTube)
        #expect(await log.urls.allSatisfy { $0.contains(":8008") })      // nothing went to YouTube
        #expect(await log.urls.count == 4)
    }

    @Test func waitsForThePlayer() async {
        let log = Log()
        let fetch: YouTubeLounge.Fetch = { req in
            await log.add(req)
            return (Data(), 500)
        }
        let out = await YouTubeLounge.sendAudioTrack(host: "192.0.2.10", video: "dQw4w9WgXcQ", track: "ru.3",
                                                     wait: 2, every: 1, playing: { false },
                                                     fetch: fetch, sleep: { _ in })
        #expect(out == .notYouTube)
        #expect(await log.urls.isEmpty)                                    // the TV isn't asked before it plays
        #expect(await YouTubeLounge.sendAudioTrack(host: "192.0.2.10", video: "x", track: "und",
                                                   fetch: fetch, sleep: { _ in }) == .failed("bad input"))
    }
}

private actor Log {
    var requests: [URLRequest] = []
    func add(_ r: URLRequest) { requests.append(r) }
    var urls: [String] { requests.map { $0.url?.absoluteString ?? "" } }
    func count(_ s: String) -> Int { urls.filter { $0.contains(s) }.count }
}
