// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import CryptoKit
import Foundation
import Testing
@testable import FlingKit

private func temporaryFolder() throws -> URL {
    let d = FileManager.default.temporaryDirectory.appendingPathComponent("fling-faults-\(UUID().uuidString)")
    try FileManager.default.createDirectory(at: d, withIntermediateDirectories: true)
    return d
}

/// Subtitles that are odd, broken or another film's.
@Suite struct SubtitleFaultsTests {
    @Test func anotherEpisodesSubtitlesAreNotTaken() throws {
        let dir = try temporaryFolder()
        defer { try? FileManager.default.removeItem(at: dir) }
        func folder(_ name: String, _ files: [String]) throws -> String {
            let d = dir.appendingPathComponent(name)
            try FileManager.default.createDirectory(at: d, withIntermediateDirectories: true)
            for f in files { try Data("x".utf8).write(to: d.appendingPathComponent(f)) }
            return d.path
        }
        func found(_ video: String, _ lang: String = "ru") -> String? {
            MediaFiles.findSubtitles(forVideo: video, language: lang).map { ($0 as NSString).lastPathComponent }
        }
        let a = try folder("a", ["Episode 1.srt", "Episode 10.ru.srt"])
        #expect(found("\(a)/Episode 1.mkv") == "Episode 1.srt")
        let b = try folder("b", ["Episode 10.srt"])
        #expect(found("\(b)/Episode 1.mkv") == nil)
        #expect(found("\(b)/Episode 10.mkv") == "Episode 10.srt")
        let c = try folder("Season 2", ["1.ru.srt", "2.ru.srt"])
        #expect(found("\(c)/2.mkv") == "2.ru.srt")
        let d = try folder("Inception", ["English.srt"])           // the film's own folder
        #expect(found("\(d)/Inception.mkv", "en") == "English.srt")
        let e = try folder("e", ["Film.ru.srt", "Film.en.srt"])
        #expect(found("\(e)/Film.mkv") == "Film.ru.srt")
    }

    @Test func aBrokenByteCostsOnlyItself() {
        let text = "Привет, мир. Как дела?"
        var cut = Data(text.utf8.dropLast(0)); cut.append(0xD0)    // the file ends in the middle of a letter
        #expect(MediaFiles.decodeText(cut).hasPrefix(text))
        var bad = Data("Привет ".utf8); bad.append(0xFF); bad += Data(" мир".utf8)
        #expect(MediaFiles.decodeText(bad).hasPrefix("Привет ") && MediaFiles.decodeText(bad).hasSuffix(" мир"))
        #expect(MediaFiles.decodeText(text.data(using: .windowsCP1251)!) == text)
        #expect(MediaFiles.decodeText("Ils sont partis voir le café hier soir".data(using: .windowsCP1252)!) == "Ils sont partis voir le café hier soir")
        #expect(MediaFiles.decodeText(Data([0xEF, 0xBB, 0xBF]) + Data(text.utf8)) == text)
        #expect(MediaFiles.decodeText(text.data(using: .utf16)!) == text)
        #expect(MediaFiles.decodeText(Data()) == "")
    }

    @Test func whatTheTVGetsIsVTT() {
        let cue = "00:00:01.000 --> 00:00:02.000\nHi"
        #expect(MediaFiles.toVTT(cue, ext: "vtt") == "WEBVTT\n\n" + cue)
        #expect(MediaFiles.toVTT("WEBVTT\n\n" + cue, ext: "vtt") == "WEBVTT\n\n" + cue)
        #expect(MediaFiles.toVTT("", ext: "srt") == "WEBVTT\n\n")
        let ass = "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
            + "Dialogue: 0,0:00:01.00,0:00:02.50,D,,0,0,0,,{\\an8}One\\N\\NTwo, three\nDialogue: broken\nDialogue: 0,x,y,D,,0,0,0,,No"
        #expect(MediaFiles.toVTT(ass, ext: "ass") == "WEBVTT\n\n00:00:01.000 --> 00:00:02.500\nOne\nTwo, three\n")
    }
}

@Suite struct CastFileFaultsTests {
    private func get(_ url: URL) async -> (Int, Data)? {
        let c = URLSessionConfiguration.ephemeral
        c.connectionProxyDictionary = [:]
        c.timeoutIntervalForRequest = 5
        guard let (d, r) = try? await URLSession(configuration: c).data(from: url) else { return nil }
        return ((r as? HTTPURLResponse)?.statusCode ?? 0, d)
    }

    @Test func twoFilesSentAtOnceBothHaveALink() async throws {
        let dir = try temporaryFolder()
        defer { try? FileManager.default.removeItem(at: dir) }
        let file = dir.appendingPathComponent("a.mp4").path
        try Data("film".utf8).write(to: URL(fileURLWithPath: file))
        for _ in 0..<15 {
            let s = CastFileServer(), links = Locked<[URL]>([])
            DispatchQueue.concurrentPerform(iterations: 4) { i in
                if let u = try? s.publish(file, name: "\(i).mp4", tv: "127.0.0.1") { links.mutate { $0.append(u) } }
            }
            #expect(links.get().count == 4)
            for u in links.get() { #expect(await get(u)?.0 == 200) }
            s.stop()
        }
    }

    @Test func oddNamesAndOddFiles() async throws {
        let dir = try temporaryFolder()
        defer { try? FileManager.default.removeItem(at: dir) }
        let s = CastFileServer()
        defer { s.stop() }
        for name in ["a b#c%20?.mp4", "🎬 Фильм «1».mkv", "it's \"q\" & <b>;$(x).mp4", String(repeating: "я", count: 120) + ".mp4", "е\u{0308}ж.mp4", "100%.mp3"] {
            let f = dir.appendingPathComponent(name)
            try Data(name.utf8).write(to: f)
            let r = await get(try s.publish(f.path, name: name, tv: "127.0.0.1"))
            #expect(r?.0 == 200 && r?.1 == Data(name.utf8), "\(name)")
        }
        let f = dir.appendingPathComponent("live.mp4")
        try Data().write(to: f)
        let link = try s.publish(f.path, name: "live.mp4", tv: "127.0.0.1")
        #expect(await get(link)?.1 == Data())
        try Data("grown".utf8).write(to: f)
        #expect(await get(link)?.1 == Data("grown".utf8))
        try FileManager.default.setAttributes([.posixPermissions: 0], ofItemAtPath: f.path)
        #expect(await get(link)?.0 == 404)
        #expect(throws: (any Error).self) { try s.publish(f.path, name: "live.mp4", tv: "127.0.0.1") }
        try FileManager.default.removeItem(at: f)
        #expect(await get(link)?.0 == 404)
        #expect(throws: (any Error).self) { try s.publish(dir.path, name: "x.mp4", tv: "127.0.0.1") }
    }
}

/// The queue when something goes wrong: catt is a fake that is told lines, statuses are given by hand.
@MainActor @Suite struct QueueFaultsTests {
    @MainActor final class Bench {
        let catt = MediaQueueFilesTests.Catt(), server = CastFileServer()
        let settings: PortSettings, q: MediaQueue, dir: URL
        var tv = "127.0.0.1", errors: [String] = [], notes: [String] = []

        init(_ defaults: UserDefaults) throws {
            dir = try temporaryFolder()
            settings = PortSettings(defaults: defaults)
            q = MediaQueue(launcher: catt, settings: settings, files: server, fetchWait: .seconds(30))
            q.executable = "/fake/catt"
            q.device = { [unowned self] in tv }
            q.error = { [unowned self] in errors.append($0) }
            q.notify = { [unowned self] in notes.append($0) }
        }

        func items(_ names: [String]) throws -> [MediaItem] {
            try names.map {
                let f = dir.appendingPathComponent($0)
                try Data("x".utf8).write(to: f)
                return MediaItem(src: f.path, subtitles: "off")
            }
        }
        var runs: Int { catt.runs.get().count }
        func until(_ ok: () -> Bool) async -> Bool {
            for _ in 0..<250 { if ok() { return true }; try? await Task.sleep(for: .milliseconds(20)) }
            return false
        }
        /// The run `n` (from 1) is on the TV.
        func plays(_ n: Int) async throws {
            #expect(await until { runs == n })
            let run = try #require(catt.runs.get().dropFirst(n - 1).first), link = try #require(run.args.last)
            run.line("Playing \"x\" on \"Demo\"...")
            server.onServed?(try #require(URL(string: link)).pathComponents[2], "192.0.2.7", "127.0.0.1")
            #expect(await until { q.phase == .playing })
        }
        func exit(_ n: Int, _ code: Int32, _ line: String? = nil) {
            let run = catt.runs.get()[n - 1]
            if let line { run.line(line) }
            run.exit(code)
        }
        func status(_ title: String, _ at: TimeInterval, of: TimeInterval, _ st: PlaybackState = .playing) {
            q.observe(CastStatus(title: title, elapsed: at, duration: of, volume: nil, muted: false, state: st))
        }
        func quiet() async { try? await Task.sleep(for: .milliseconds(1600)) }
    }

    private func bench(_ body: (Bench) async throws -> Void) async throws {
        let name = "fling-faults-\(UUID().uuidString)", d = UserDefaults(suiteName: name)!
        let b = try Bench(d)
        defer { b.q.stop(); try? FileManager.default.removeItem(at: b.dir); d.removePersistentDomain(forName: name) }
        try await body(b)
    }

    @Test func aTVLostInTheMiddleOfAFilmKeepsTheQueueThere() async throws {
        try await bench { b in
            b.q.play(try b.items(["a.mp4", "b.mp4"]))
            try await b.plays(1)
            b.status("a", 1200, of: 3600)
            b.exit(1, 1, "Error: lost")
            #expect(await b.until { b.q.phase == .stopped })
            #expect(b.runs == 1 && b.errors.count == 1 && b.q.current?.name == "a")
            b.q.resumeQueue()
            #expect(await b.until { b.runs == 2 })
            #expect(b.catt.runs.get()[1].args.contains("1200"))
        }
    }

    @Test func aBadFileIsSkippedWithItsOwnReason() async throws {
        try await bench { b in
            b.q.play(try b.items(["a.mp4", "b.mp4", "c.mp4", "d.mp4"]))
            try await b.plays(1)
            b.q.next()
            #expect(await b.until { b.runs == 2 })
            b.exit(2, 1, "Error: Failed to load media")
            try await b.plays(3)
            #expect(b.notes.last?.contains("b") == true)
            b.exit(3, 9)                                       // says nothing: not the reason of the one before
            #expect(await b.until { b.runs == 4 })
            #expect(b.notes.last?.contains("catt 9") == true, "\(b.notes)")
        }
    }

    @Test func aStatusOfTheFilmBeforeIsNotThisOnes() async throws {
        try await bench { b in
            let items = try b.items(["a.mp4", "b.mp4", "c.mp4"])
            b.q.play(items)
            try await b.plays(1)
            b.status("a", 2400, of: 3600)
            b.q.next()
            try await b.plays(2)
            b.status("a", 2402, of: 3600)                      // asked for before the TV took b
            #expect(b.settings.resumePosition(MediaFiles.resumeKey(items[1].src)) == nil)
            b.status("b", 3595, of: 3600)
            b.exit(2, 0)
            #expect(await b.until { b.runs == 3 }, "b ended: c comes")
        }
    }

    @Test func aShortClipEndsBetweenTwoPolls() async throws {
        try await bench { b in
            b.q.play(try b.items(["a.mp4", "b.mp4", "c.mp4"]))
            try await b.plays(1)
            b.status("a", 2, of: 5)
            try await Task.sleep(for: .seconds(2.5))
            b.exit(1, 0)
            #expect(await b.until { b.runs == 2 })
            try await b.plays(2)
            b.status("b", 2, of: 5, .paused)                   // paused, then stopped: not finished
            try await Task.sleep(for: .seconds(2.5))
            b.exit(2, 0)
            #expect(await b.until { b.q.phase == .stopped })
            #expect(b.runs == 2)
        }
    }

    @Test func aSlideshowMovesOnWithRepeatOneAndSaysItsEnd() async throws {
        try await bench { b in
            b.settings.repeatMode = .one
            b.settings.slideSeconds = 2
            b.q.play(try b.items(["a.jpg", "b.jpg"]), slideshow: true)
            #expect(await b.until { b.runs == 1 })
            b.exit(1, 0)
            #expect(await b.until { b.runs == 2 })
            #expect(b.q.current?.name == "b")
            b.q.toggleSlideshowPause()
            b.exit(2, 0)
            #expect(await b.until { b.q.phase == .showing })
            b.q.toggleSlideshowPause()
            #expect(b.q.phase == .idle && b.notes.last == "Slideshow finished")
        }
    }

    @Test func anotherTVChosenGetsNoPhotoByItself() async throws {
        try await bench { b in
            b.settings.slideSeconds = 2
            b.q.play(try b.items(["a.jpg", "b.jpg"]), slideshow: true)
            #expect(await b.until { b.runs == 1 })
            b.exit(1, 0)
            #expect(await b.until { b.q.phase == .showing })
            b.tv = "192.0.2.9"
            #expect(await b.until { b.q.phase == .stopped })
            #expect(b.runs == 1)
        }
    }

    @Test func stopCastingStopsTheSlideshowToo() async throws {
        try await bench { b in
            b.settings.slideSeconds = 2
            let state = AppState(catt: nil, browsers: BrowserReader(runner: SilentRunner()))
            state.onStopCast = { b.q.beforeOtherCast() }           // as PortServices does
            b.q.play(try b.items(["a.jpg", "b.jpg"]), slideshow: true)
            #expect(await b.until { b.runs == 1 })
            b.exit(1, 0)
            #expect(await b.until { b.q.phase == .showing })
            await state.stopCasting()
            try await Task.sleep(for: .seconds(2.5))
            #expect(b.runs == 1 && b.q.phase == .stopped)
        }
    }
}

/// A Samsung whose renderer moved, and the app library's checks.
@MainActor @Suite struct SendingFaultsTests {
    @Test func aRendererThatMovedIsFoundAgain() async throws {
        func renderer() async throws -> FakeHTTPServer {
            try await FakeHTTPServer { $0.method == "GET" ? (200, FakeTVDocs.description) : (200, "<ok/>") }
        }
        let name = "fling-faults-\(UUID().uuidString)", d = UserDefaults(suiteName: name)!
        defer { d.removePersistentDomain(forName: name) }
        let old = try await renderer(), new = try await renderer()
        defer { old.stop(); new.stop() }
        let port = Locked(old.port)
        let hub = SamsungHub(defaults: d, discover: { .init(tvs: [], dlna: ["127.0.0.1": "http://127.0.0.1:\(port.get())/dmr"]) }, probe: { _ in nil })
        let tv = SamsungTV(ip: "127.0.0.1", name: "Sim", model: "QE55", mac: "")
        await hub.find { _ in }
        #expect(await hub.playDLNA("http://192.0.2.1/v.mp4", title: "V", on: tv) == nil)
        old.stop()
        port.mutate { $0 = new.port }
        await hub.find { _ in }
        #expect(await hub.playDLNA("http://192.0.2.1/v.mp4", title: "V", on: tv) != nil)
        #expect(await hub.playDLNA("http://192.0.2.1/v.mp4", title: "V", on: tv) == nil)
        #expect(new.requests.get().contains { $0.method == "POST" })
    }

    private struct Source: CatalogSource {
        let release: Release
        let name = "Test", page = ""
        func latest(abis: [String], http: CatalogHTTP, progress: CatalogProgress?) async throws -> Release { release }
        func peek(abis: [String], http: CatalogHTTP) async throws -> Release { release }
    }

    @Test func aBadAppNeverReachesTheTVAndNothingIsLeft() async throws {
        let dir = try temporaryFolder()
        defer { try? FileManager.default.removeItem(at: dir) }
        let cert = Data("developer".utf8), url = "https://example.invalid/a.apk"
        let good = FakeAPK.v2(pkg: "org.example.app", cert: cert)
        func run(_ served: Data?, signer: String, output: String = "Success\n", size: Int = 0, sum: String? = nil) async -> (String?, installs: Int) {
            let http = FakeHTTP(), adb = FakeADB()
            if let served { http.downloads[url] = served }
            adb.installOutput = output
            adb.packages = "package:org.example.app\n"
            let rel = Release(version: "1", url: url, name: "a.apk", size: size, sha256: sum ?? sha(served ?? good))
            let app = CatalogApp(key: "x", title: "X", pkg: "org.example.app", purpose: "", license: "", licenseURL: "", homepage: "",
                                 source: Source(release: rel), signers: [signer], tile: ("X", "#000000"))
            var said: String?
            do { _ = try await CatalogInstaller(http: http, adb: adb, workDir: dir).install(app, ip: "192.0.2.5") { _ in } }
            catch { said = (error as? CatalogError)?.message ?? "\(error)" }
            #expect((try? FileManager.default.contentsOfDirectory(atPath: dir.path)) == [], "nothing is left")
            return (said, adb.calls.filter { $0.first == "install" }.count)
        }
        #expect(await run(good, signer: sha(cert)) == (nil, 1))
        #expect(await run(good, signer: sha(cert), sum: sha(cert)) == (CatalogText.damaged, 0))
        #expect(await run(good, signer: sha(cert), size: good.count + 1) == (CatalogText.truncated, 0))
        #expect(await run(good, signer: sha(good)) == (CatalogText.wrongKey, 0))
        #expect(await run(nil, signer: sha(cert)) == (CatalogText.serverSaid(404), 0))
        let full = await run(good, signer: sha(cert), output: "Failure [INSTALL_FAILED_INSUFFICIENT_STORAGE]")
        #expect(full.installs == 1 && full.0?.contains("out of space") == true)
    }
}
