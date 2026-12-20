// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port (desktop fling_app.py `yt_audio_track`, `yt_send_audio_track`, `yt_lounge_command`):
/// the audio track (a dub) picked in a YouTube tab goes to the TV with the cast. The browser
/// extension reads it from the page's player (`audio_track: {"id": "ru.3", "video": <id>}`, only
/// when it is not the video's default one); the TV's YouTube app is told over the YouTube Lounge
/// API once the video plays: `setAudioTrack` with videoId + audioTrackId, the command YouTube's
/// own remote sends. catt's cast (setPlaylist) carries no track, so the TV would start with the
/// video's original one.
public enum YouTubeAudioTrack {
    /// The extension's report → the track id, or nil when it is not about the video being cast
    /// (another video, a malformed id, "und").
    public static func pick(_ raw: Any?, url: String) -> String? {
        guard let d = raw as? [String: Any], let id = d["id"] as? String, let video = d["video"] as? String,
              isTrackID(id), let cast = URLClassifier.youTubeVideoID(url), video == cast else { return nil }
        return id
    }

    /// A tab report older than this is not trusted for a track (the extension's heartbeat is
    /// 1 min; PortServices.BrowserTab.fresh uses the same 3 minutes).
    public static let reportMaxAge: TimeInterval = 180

    /// Port: "Cast this tab" / ⌃⌥⌘C read Safari / Chrome over AppleScript, which can't see the
    /// player's audio track. The extension's last tab report (already checked by `pick`) lends
    /// its track when it is recent and about the same YouTube video as the tab being cast.
    public static func fromReport(track: String?, reportURL: String, reportedAt: Date,
                                  castURL: String, now: Date = Date(),
                                  maxAge: TimeInterval = reportMaxAge) -> String? {
        guard let track, isTrackID(track),
              now.timeIntervalSince(reportedAt) < maxAge, now.timeIntervalSince(reportedAt) > -5,
              let reported = URLClassifier.youTubeVideoID(reportURL),
              let cast = URLClassifier.youTubeVideoID(castURL), reported == cast else { return nil }
        return track
    }

    /// 1–40 of A–Z a–z 0–9 _ . - and not "und" (the player's "undetermined").
    public static func isTrackID(_ s: String) -> Bool {
        guard (1...40).contains(s.count), s != "und" else { return false }
        return s.unicodeScalars.allSatisfy { c in
            c.isASCII && (CharacterSet.alphanumerics.contains(c) || "_.-".unicodeScalars.contains(c))
        }
    }
}

/// Port (desktop fling_app.py `yt_captions`, `yt_tab_commands`): the captions turned on in a
/// YouTube tab go to the TV with the cast. The extension reports them only while they are on
/// (`captions: {"lang": "en", "video": <id>}`); the TV's YouTube app gets `setSubtitlesTrack`
/// with videoId + languageCode (what pyytlounge's set_closed_captions sends) once the video plays.
public enum YouTubeCaptions {
    /// The extension's report → the BCP-47 language code, or nil when it is not about the video
    /// being cast or not a plain language code.
    public static func pick(_ raw: Any?, url: String) -> String? {
        guard let d = raw as? [String: Any], let lang = d["lang"] as? String, let video = d["video"] as? String,
              isLanguageCode(lang), let cast = URLClassifier.youTubeVideoID(url), video == cast else { return nil }
        return lang
    }

    /// As `YouTubeAudioTrack.fromReport`: the extension's recent report of the same video lends
    /// its captions to a "Cast this tab" read over AppleScript.
    public static func fromReport(lang: String?, reportURL: String, reportedAt: Date, castURL: String,
                                  now: Date = Date(), maxAge: TimeInterval = YouTubeAudioTrack.reportMaxAge) -> String? {
        guard let lang, isLanguageCode(lang),
              now.timeIntervalSince(reportedAt) < maxAge, now.timeIntervalSince(reportedAt) > -5,
              let reported = URLClassifier.youTubeVideoID(reportURL),
              let cast = URLClassifier.youTubeVideoID(castURL), reported == cast else { return nil }
        return lang
    }

    /// "en", "pt-BR", "zh-Hans", "es-419": 2–3 ASCII letters, then up to three -parts of
    /// 1–8 ASCII letters or digits; 24 characters at most.
    public static func isLanguageCode(_ s: String) -> Bool {
        let parts = s.split(separator: "-", omittingEmptySubsequences: false)
        guard s.count <= 24, (1...4).contains(parts.count), (2...3).contains(parts[0].count),
              parts[0].allSatisfy({ $0.isASCII && $0.isLetter }) else { return false }
        return parts.dropFirst().allSatisfy { p in
            (1...8).contains(p.count) && p.allSatisfy { $0.isASCII && ($0.isLetter || $0.isNumber) }
        }
    }
}

/// The YouTube Lounge API, as casttube (what catt casts YouTube with) speaks it: the TV's
/// YouTube screen id (here from the TV's DIAL service, port 8008: the Mac has no Cast channel
/// of its own), a lounge token for it, a bind, then one command.
public enum YouTubeLounge {
    static let base = "https://www.youtube.com/api/lounge"
    public static let loungeHeader = "X-YouTube-LoungeId-Token"

    /// DIAL: the YouTube app's state on the TV, with its screen id while it runs.
    public static func dialRequest(host: String) -> URLRequest? {
        guard let url = URL(string: "http://\(bracketed(host)):8008/apps/YouTube") else { return nil }
        var r = URLRequest(url: url, timeoutInterval: 4)
        r.httpMethod = "GET"
        return r
    }

    /// The screen id in the DIAL answer, only while YouTube runs (asking another app's
    /// screen would not reach the player that casts).
    public static func screenID(dial xml: String) -> String? {
        if let state = tag("state", in: xml), state.lowercased() != "running" { return nil }
        guard let id = tag("screenId", in: xml), !id.isEmpty, id.count <= 200 else { return nil }
        return id
    }

    public static func tokenRequest(screenID: String) -> URLRequest {
        post("\(base)/pairing/get_lounge_token_batch", form: [("screen_ids", screenID)], token: nil)
    }

    public static func loungeToken(_ data: Data) -> String? {
        guard let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let screens = obj["screens"] as? [[String: Any]],
              let token = screens.first?["loungeToken"] as? String, !token.isEmpty else { return nil }
        return token
    }

    /// The bind that opens a session as a remote (casttube's BIND_DATA, named Flingport).
    public static func bindRequest(token: String, remoteID: String) -> URLRequest {
        post("\(base)/bc/bind?RID=1&VER=8&CVER=1",
             form: [("device", "REMOTE_CONTROL"), ("id", remoteID), ("name", "Flingport"),
                    ("mdx-version", "3"), ("pairing_type", "cast"), ("app", "android-phone-13.14.55")],
             token: token)
    }

    /// SID and gsessionid from the bind's answer (`["c","<SID>","",8]`, `["S","<gsessionid>"]`).
    public static func session(_ body: String) -> (sid: String, gsession: String)? {
        guard let sid = first(#"\["c","([^"]+)","#, in: body),
              let gs = first(#"\["S","([^"]+)"\]"#, in: body) else { return nil }
        return (sid, gs)
    }

    /// One command in the session: req0__sc=<command>, req0_<name>=<value>.
    public static func commandRequest(token: String, sid: String, gsession: String,
                                      command: String, params: [(String, String)], rid: Int = 2) -> URLRequest {
        var q = URLComponents()
        q.queryItems = [URLQueryItem(name: "SID", value: sid), URLQueryItem(name: "gsessionid", value: gsession),
                        URLQueryItem(name: "RID", value: String(rid)), URLQueryItem(name: "VER", value: "8"),
                        URLQueryItem(name: "CVER", value: "1")]
        let form = [("count", "1"), ("req0__sc", command)] + params.map { ("req0_" + $0.0, $0.1) }
        return post("\(base)/bc/bind?" + (q.percentEncodedQuery ?? ""), form: form, token: token)
    }

    public static func audioTrackRequest(token: String, sid: String, gsession: String,
                                         video: String, track: String) -> URLRequest {
        commandRequest(token: token, sid: sid, gsession: gsession, command: "setAudioTrack",
                       params: [("videoId", video), ("audioTrackId", track)])
    }

    /// A lounge command: its name and its fields (videoId first).
    public struct Command: Equatable, Sendable {
        public let name: String
        public let keys: [String]
        public let values: [String]
        public init(_ name: String, _ params: [(String, String)]) {
            self.name = name
            keys = params.map { $0.0 }
            values = params.map { $0.1 }
        }
        var pairs: [(String, String)] { Array(zip(keys, values)) }
    }

    /// What makes the TV's YouTube app play `video` as the tab did: the dub, the captions.
    public static func tabCommands(video: String, track: String?, captions: String?) -> [Command] {
        var out: [Command] = []
        if let track, YouTubeAudioTrack.isTrackID(track) {
            out.append(Command("setAudioTrack", [("videoId", video), ("audioTrackId", track)]))
        }
        if let captions, YouTubeCaptions.isLanguageCode(captions) {
            out.append(Command("setSubtitlesTrack", [("videoId", video), ("languageCode", captions)]))
        }
        return out
    }

    /// A form body, percent-encoded so that a value can't add fields of its own.
    public static func formBody(_ pairs: [(String, String)]) -> String {
        let allowed = CharacterSet(charactersIn: "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")
        func enc(_ s: String) -> String { s.addingPercentEncoding(withAllowedCharacters: allowed) ?? "" }
        return pairs.map { enc($0.0) + "=" + enc($0.1) }.joined(separator: "&")
    }

    // MARK: - sending

    public typealias Fetch = @Sendable (URLRequest) async throws -> (Data, Int)

    public static let urlSession: Fetch = { req in
        let (data, resp) = try await URLSession.shared.data(for: req)
        return (data, (resp as? HTTPURLResponse)?.statusCode ?? 0)
    }

    public enum Outcome: Equatable, Sendable { case sent, notYouTube, failed(String) }

    /// Waits (up to `wait` seconds, checking every `every`) until `playing` says the TV plays
    /// the cast and YouTube runs there, gives the player `settle` seconds to load the video's
    /// tracks, then asks it for `track`.
    public static func sendAudioTrack(host: String, video: String, track: String,
                                      wait: TimeInterval = 15, every: TimeInterval = 1.5, settle: TimeInterval = 2,
                                      playing: @Sendable () async -> Bool = { true },
                                      fetch: Fetch = urlSession,
                                      sleep: @Sendable (TimeInterval) async -> Void = { s in
                                          try? await Task.sleep(nanoseconds: UInt64(s * 1e9)) }) async -> Outcome {
        guard YouTubeAudioTrack.isTrackID(track) else { return .failed("bad input") }
        return await send(host: host, commands: tabCommands(video: video, track: track, captions: nil),
                          wait: wait, every: every, settle: settle, playing: playing, fetch: fetch, sleep: sleep)
    }

    /// As `sendAudioTrack`, for any of `tabCommands` (the dub and the captions), one session.
    public static func send(host: String, commands: [Command],
                            wait: TimeInterval = 15, every: TimeInterval = 1.5, settle: TimeInterval = 2,
                            playing: @Sendable () async -> Bool = { true },
                            fetch: Fetch = urlSession,
                            sleep: @Sendable (TimeInterval) async -> Void = { s in
                                try? await Task.sleep(nanoseconds: UInt64(s * 1e9)) }) async -> Outcome {
        guard !commands.isEmpty, let dial = dialRequest(host: host) else { return .failed("bad input") }
        var screen: String?
        var waited: TimeInterval = 0
        while true {
            if await playing(), case let (d, code)? = try? await fetch(dial), code == 200,
               let id = screenID(dial: String(decoding: d, as: UTF8.self)) {
                screen = id
                break
            }
            if waited >= wait || Task.isCancelled { break }
            await sleep(every)
            waited += every
        }
        guard let screen else { return .notYouTube }
        await sleep(settle)
        do {
            let (td, tc) = try await fetch(tokenRequest(screenID: screen))
            guard tc == 200, let token = loungeToken(td) else { return .failed("lounge token \(tc)") }
            let (bd, bc) = try await fetch(bindRequest(token: token, remoteID: UUID().uuidString))
            guard bc == 200, let s = session(String(decoding: bd, as: UTF8.self)) else { return .failed("bind \(bc)") }
            for (i, cmd) in commands.enumerated() {
                let (_, cc) = try await fetch(commandRequest(token: token, sid: s.sid, gsession: s.gsession,
                                                             command: cmd.name, params: cmd.pairs, rid: 2 + i))
                if cc != 200 { return .failed("\(cmd.name) \(cc)") }
            }
            return .sent
        } catch {
            return .failed(error.localizedDescription)
        }
    }

    // MARK: - helpers

    private static func post(_ url: String, form: [(String, String)], token: String?) -> URLRequest {
        var r = URLRequest(url: URL(string: url)!, timeoutInterval: 10)
        r.httpMethod = "POST"
        r.setValue("application/x-www-form-urlencoded", forHTTPHeaderField: "Content-Type")
        if let token { r.setValue(token, forHTTPHeaderField: loungeHeader) }
        r.httpBody = Data(formBody(form).utf8)
        return r
    }

    private static func bracketed(_ host: String) -> String {
        host.contains(":") && !host.hasPrefix("[") ? "[\(host)]" : host
    }

    private static func tag(_ name: String, in xml: String) -> String? {
        first("<\(name)>\\s*([^<]*?)\\s*</\(name)>", in: xml)
    }

    private static func first(_ pattern: String, in s: String) -> String? {
        guard let rx = try? NSRegularExpression(pattern: pattern),
              let m = rx.firstMatch(in: s, range: NSRange(s.startIndex..., in: s)), m.numberOfRanges > 1,
              let r = Range(m.range(at: 1), in: s) else { return nil }
        return String(s[r])
    }
}
