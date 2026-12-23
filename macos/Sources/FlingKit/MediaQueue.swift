// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Combine

/// Port (desktop/fling_media.py, class Media): files, folders and playlists from this Mac
/// as a queue on the TV, photo slideshows, subtitles and resume.
///
/// Playing one item = one lasting `catt cast` process (`-b` keeps it for as long as the TV plays).
/// catt only gets links: a local file is served by FlingPort (CastFileServer.swift). When the
/// process ends, the last polled position tells whether the item *finished* (go on to the
/// next one) or was stopped / replaced (the queue waits).

/// Order and position of the queue — pure, so the stepping rules are unit-tested.
public struct QueueOrder: Equatable, Sendable {
    public private(set) var order: [Int]
    public private(set) var pos: Int

    public init(count: Int, start: Int = 0, shuffle: Bool = false) {
        order = Array(0..<count)
        pos = count == 0 ? 0 : max(0, min(start, count - 1))
        if shuffle && count > 1 {
            let first = order.remove(at: pos)
            order.shuffle()
            order.insert(first, at: 0)
            pos = 0
        }
    }

    public var count: Int { order.count }
    public var current: Int? { order.indices.contains(pos) ? order[pos] : nil }
    public var isLast: Bool { pos + 1 >= count }

    public enum Step: Equatable, Sendable {
        /// Play `current`; `fromStart` ignores a remembered position.
        case play(fromStart: Bool)
        /// The queue is over.
        case end
    }

    /// `auto`: the item finished on its own (repeat-one replays it); otherwise the user
    /// pressed Next.
    public mutating func advance(auto: Bool, repeatMode: PortSettings.RepeatMode, shuffle: Bool) -> Step {
        guard count > 0 else { return .end }
        if auto && repeatMode == .one { return .play(fromStart: true) }
        if pos + 1 < count {
            pos += 1
        } else if repeatMode == .all {
            if shuffle && count > 2, let last = order.last {
                order.shuffle()
                if order.first == last { order.append(order.removeFirst()) }   // not twice in a row
            }
            pos = 0
        } else {
            return .end
        }
        return .play(fromStart: !auto)
    }

    /// Previous item; false at the first one.
    public mutating func back() -> Bool {
        guard pos > 0 else { return false }
        pos -= 1
        return true
    }

    public mutating func jump(to p: Int) { if order.indices.contains(p) { pos = p } }
}

public enum QueuePhase: String, Sendable { case idle, loading, playing, showing, stopped }

/// The running `catt` child of one queue item.
public protocol QueueProcess: AnyObject { func kill() }

public protocol QueueLaunching {
    /// Starts `catt args`; `onLine` gets stdout+stderr lines, `onExit` the exit code.
    /// `direct`: an address of this Mac's own that no system proxy may be asked for.
    func launch(_ executable: String, _ args: [String], direct: String?,
                onLine: @escaping @Sendable (String) -> Void,
                onExit: @escaping @Sendable (Int32) -> Void) throws -> QueueProcess
}

public struct SystemQueueLauncher: QueueLaunching {
    public init() {}

    static func environment(_ env: [String: String], direct: String) -> [String: String] {
        let list = [env["NO_PROXY"] ?? env["no_proxy"] ?? "", direct].filter { !$0.isEmpty }.joined(separator: ",")
        return env.merging(["NO_PROXY": list, "no_proxy": list]) { $1 }
    }

    final class Child: QueueProcess, @unchecked Sendable {
        let process: Process
        init(_ p: Process) { process = p }
        func kill() { if process.isRunning { process.terminate() } }
    }

    public func launch(_ executable: String, _ args: [String], direct: String?,
                       onLine: @escaping @Sendable (String) -> Void,
                       onExit: @escaping @Sendable (Int32) -> Void) throws -> QueueProcess {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: executable)
        p.arguments = args
        if let direct { p.environment = Self.environment(ProcessInfo.processInfo.environment, direct: direct) }
        let pipe = Pipe()
        p.standardOutput = pipe
        p.standardError = pipe
        let buffer = LineBuffer(onLine)
        pipe.fileHandleForReading.readabilityHandler = { h in
            let d = h.availableData
            if d.isEmpty { h.readabilityHandler = nil } else { buffer.feed(d) }
        }
        p.terminationHandler = { proc in
            pipe.fileHandleForReading.readabilityHandler = nil
            buffer.feed(pipe.fileHandleForReading.readDataToEndOfFile())
            buffer.flush()
            onExit(proc.terminationStatus)
        }
        try GuardedProcess.check(executable)   // port: macOS guard
        try p.run()
        return Child(p)
    }

    final class LineBuffer: @unchecked Sendable {
        private let lock = NSLock()
        private var pending = Data()
        private let onLine: @Sendable (String) -> Void
        init(_ onLine: @escaping @Sendable (String) -> Void) { self.onLine = onLine }
        func feed(_ d: Data) {
            lock.lock()
            pending.append(d)
            var lines: [String] = []
            while let nl = pending.firstIndex(of: 0x0A) {
                lines.append(String(decoding: pending[pending.startIndex..<nl], as: UTF8.self))
                pending.removeSubrange(pending.startIndex...nl)
            }
            lock.unlock()
            lines.forEach(onLine)
        }
        func flush() {
            lock.lock(); let rest = pending; pending = Data(); lock.unlock()
            if !rest.isEmpty { onLine(String(decoding: rest, as: UTF8.self)) }
        }
    }
}

@MainActor
public final class MediaQueue: ObservableObject {
    @Published public private(set) var items: [MediaItem] = []
    @Published public private(set) var order = QueueOrder(count: 0)
    @Published public private(set) var phase: QueuePhase = .idle
    /// Slideshow paused by the user (the current photo stays on the TV).
    @Published public private(set) var slidePaused = false
    @Published public private(set) var isSlideshow = false

    /// `catt` path; nil when it isn't installed.
    public var executable: String?
    /// IP of the selected TV.
    public var device: () -> String? = { nil }
    public var language = "en"
    /// A message for the user (a notification); `error` goes to the panel.
    public var notify: (String) -> Void = { _ in }
    public var error: (String) -> Void = { _ in }
    /// Translates the queue's own messages (the app's `tr`).
    public var tr: (String) -> String = { $0 }
    /// Asks for a status poll soon after an item has loaded.
    public var pollSoon: () -> Void = {}

    /// A file is offered and the TV hasn't come for it.
    public static let notFetched = "The TV hasn't asked for the file. If this Mac's firewall is on, allow FlingPort in it: System Settings → Network → Firewall."

    private let files: CastFileServer
    private var offered: Set<String> = []               // the current item's links
    private var said = false                            // catt has told the TV to play it
    private var fetched = false                         // the TV has come for a file of this item
    private var everFetched = false                     // ... of this queue
    private var asking: Task<Void, Never>?
    private var warned = false                          // `notFetched` was said
    private let fetchWait: Duration

    private let launcher: QueueLaunching
    private let settings: PortSettings
    private var proc: QueueProcess?
    private var gen = 0
    private var playedAny = false
    private var failures = 0
    private var slideTimer: Timer?
    private var itemStarted = Date.distantPast
    private var tv: String?                             // where the current item went
    // tracking what the TV plays, for resume and "finished"
    private var curKey: String?
    private var lockedTitle: String?
    private var lastTitle: String?                      // what the TV named last
    private var staleTitle: String?                     // ... before this item
    private var seenAt: Date?                           // when `lastPos` was read; nil: it was paused
    private var lastPos: (TimeInterval?, TimeInterval?) = (nil, nil)
    private var lastElapsed: TimeInterval = 0

    public convenience init(launcher: QueueLaunching = SystemQueueLauncher(), settings: PortSettings? = nil) {
        self.init(launcher: launcher, settings: settings, files: CastFileServer())
    }

    init(launcher: QueueLaunching, settings: PortSettings? = nil, files: CastFileServer, fetchWait: Duration = .seconds(15)) {
        self.launcher = launcher
        self.settings = settings ?? .shared
        self.files = files
        self.fetchWait = fetchWait
        files.onServed = { [weak self] id, from, own in
            guard from != own else { return }           // catt and yt-dlp look at the link first, from this Mac
            Task { @MainActor in self?.fetched(id) }
        }
    }

    /// FlingPort quits.
    public func shutdown() { files.stop() }

    /// The TV came for a file.
    func fetched(_ id: String) {
        guard offered.contains(id), let item = current else { return }
        fetched = true
        everFetched = true
        asking?.cancel()
        if said { loaded(gen, item) }
    }

    /// catt says that the TV was told to play it.
    private func told(_ g: Int, _ item: MediaItem) {
        guard g == gen else { return }
        said = true
        if item.isWeb || fetched { loaded(g, item); return }
        guard !everFetched, asking == nil else { return }
        asking = Task { [weak self, fetchWait] in
            try? await Task.sleep(for: fetchWait)
            guard !Task.isCancelled, let self else { return }
            self.warned = true
            self.error(self.tr(Self.notFetched))
        }
    }

    /// The queue waits; nothing of it is on the TV any more.
    private func rest() {
        phase = .stopped
        endFiles()
    }

    private func endFiles() {
        asking?.cancel()
        asking = nil
        offered = []
        files.stop()
    }

    // MARK: - what the UI asks

    public var count: Int { order.count }
    public var current: MediaItem? { order.current.map { items[$0] } }
    /// More than one thing queued and not cleared: show the queue strip.
    public var isLive: Bool { count > 1 && phase != .idle }
    /// A photo is on the TV: no "Now on TV" notification per photo.
    public var quietTrack: Bool { phase != .idle && current?.kind == .image }
    public var isActive: Bool { [.loading, .playing, .showing].contains(phase) }
    public var positionLabel: String { count > 1 ? "\(order.pos + 1)/\(count)" : "" }

    // MARK: - entry points

    /// The folders of what was picked last are being read, off the main thread: a big one, or one
    /// on a network disk, froze the app. Something else started meanwhile wins.
    private var scan: Task<Void, Never>?

    private func scanning<T: Sendable>(_ read: @escaping @Sendable () -> T, then: @escaping @MainActor (T) -> Void) {
        scan?.cancel()
        let tv = device()
        scan = Task { [weak self] in
            let found = await Self.offMain(read)
            guard !Task.isCancelled, let self else { return }
            self.scan = nil
            guard self.device() == tv else { return }            // picked for the TV chosen then
            then(found)
        }
    }

    private nonisolated static func offMain<T: Sendable>(_ read: @Sendable () -> T) async -> T { read() }

    /// Waits for the folders to be read (tests).
    func flushScan() async { await scan?.value }

    /// Picked / dropped files, folders and playlists.
    public func send(paths: [String]) {
        scanning({ MediaFiles.expand(paths) }) { [weak self] in self?.sendFound($0) }
    }

    private func sendFound(_ r: (items: [MediaItem], skipped: [String])) {
        for p in r.skipped { notify(String(format: tr("Not a media file: %@"), (p as NSString).lastPathComponent)) }
        guard !r.items.isEmpty else { if r.skipped.isEmpty { error("Nothing to play") }; return }
        play(r.items)
    }

    /// All photos of a folder (and its subfolders), one every `slideSeconds`.
    public func startSlideshow(folder: String) {
        scanning({ MediaFiles.scanFolder(folder).filter { MediaFiles.kind(ofPath: $0) == .image } }) { [weak self] in
            self?.showPhotos($0, of: folder)
        }
    }

    private func showPhotos(_ photos: [String], of folder: String) {
        guard !photos.isEmpty else { error("No photos in this folder"); return }
        play(photos.map { MediaItem(src: $0) }, slideshow: true)
        if photos.count > 1 {
            notify(String(format: tr("Slideshow “%@”: a new photo every %d s"),
                          (folder as NSString).lastPathComponent, settings.slideSeconds))
        }
    }

    public func play(_ list: [MediaItem], slideshow: Bool = false, start: Int = 0) {
        guard !list.isEmpty else { error("Nothing to play"); return }
        scan?.cancel()
        halt()
        items = list
        isSlideshow = slideshow
        order = QueueOrder(count: list.count, start: start, shuffle: settings.shuffle && !slideshow)
        playedAny = false
        everFetched = false
        warned = false
        asking?.cancel()
        asking = nil
        failures = 0
        slidePaused = false
        if list.count > 1 && !slideshow {
            notify(String(format: tr("Queue: %d items — starting with “%@”"), list.count, current?.name ?? ""))
        }
        startCurrent()
    }

    /// Another cast (a tab, a link) replaces whatever the queue was playing.
    public func beforeOtherCast() {
        scan?.cancel()
        guard isActive else { return }
        saveResume()
        halt()
        if count > 1 { rest() } else { clear() }
        track(nil)
    }

    // MARK: - controls

    public func next() {
        guard count > 0 else { return }
        if order.isLast && settings.repeatMode != .all { notify(tr("That's the last item in the queue")); return }
        step(auto: false)
    }

    /// Back to the start of the item when it's past 5 s, else the previous item.
    public func previous() {
        guard count > 0 else { return }
        if lastElapsed > 5 && current?.kind != .image { saveResume(); startCurrent(at: 0); return }
        guard order.back() else { startCurrent(at: 0); return }
        objectWillChange.send()
        startCurrent(at: 0)
    }

    public func jump(to p: Int) {
        guard count > 0 else { return }
        order.jump(to: p)
        startCurrent(at: 0)
    }

    /// The queue waits after the TV was stopped: carry on with the current item.
    public func resumeQueue() { if phase == .stopped { startCurrent() } }

    public func toggleSlideshowPause() {
        guard isSlideshow else { return }
        slidePaused.toggle()
        if slidePaused { slideTimer?.invalidate() }
        else if phase == .showing { step(auto: true) }
    }

    /// Clears the queue; the TV keeps whatever it shows (Stop casting stops that).
    public func stop() {
        scan?.cancel()
        saveResume()
        halt()
        track(nil)
        clear()
    }

    // MARK: - status from the TV (the app's 2 s poll)

    public func observe(_ st: CastStatus) {
        guard tv == nil || device() == tv else { return }        // another TV was chosen: not about this item
        if let t = st.title { lastTitle = t }
        lastElapsed = st.elapsed ?? 0
        // it plays all the same: the TV's request came by a way that looks like this Mac (a gateway of its own)
        if warned, said, phase == .loading, st.hasMedia, lastElapsed > 0, let item = current { loaded(gen, item) }
        guard curKey != nil, phase == .playing, st.hasMedia else { return }
        if let t = st.title {
            // a status asked for before this item loaded still tells of the one before
            if lockedTitle == nil, t == staleTitle, t != current?.name, Date().timeIntervalSince(itemStarted) < 8 { return }
            if lockedTitle == nil { lockedTitle = t }
            else if t != lockedTitle {                        // the TV plays something else now
                saveResume(); track(nil); return
            }
        }
        if let e = st.elapsed {
            lastPos = (e, st.duration ?? lastPos.1)
            seenAt = st.isPlaying ? Date() : nil
            if let key = curKey { settings.storePosition(key, position: e, duration: lastPos.1) }
        }
    }

    /// Finished on its own, judged from the last position seen before the TV went idle.
    public nonisolated static func looksFinished(position: TimeInterval?, duration: TimeInterval?) -> Bool {
        guard let p = position, let d = duration, d > 0 else { return false }
        return p >= d - max(min(25, d * 0.25), d * 0.03)
    }

    // MARK: - the process

    private func clear() {
        items = []
        order = QueueOrder(count: 0)
        phase = .idle
        isSlideshow = false
        slidePaused = false
        endFiles()
    }

    private func halt() {
        gen += 1
        slideTimer?.invalidate()
        slideTimer = nil
        proc?.kill()
        proc = nil
    }

    private func track(_ key: String?) {
        curKey = key
        lockedTitle = nil
        staleTitle = lastTitle
        lastPos = (nil, nil)
        seenAt = nil
    }

    private func saveResume() {
        guard let key = curKey else { return }
        settings.storePosition(key, position: lastPos.0, duration: lastPos.1)
    }

    /// "One item" would keep a slideshow on its first photo for ever.
    private var repeatMode: PortSettings.RepeatMode {
        isSlideshow && settings.repeatMode == .one ? .off : settings.repeatMode
    }

    private func step(auto: Bool) {
        saveResume()
        if auto, device() != tv { halt(); track(nil); rest(); return }      // another TV was chosen: nothing appears there by itself
        switch order.advance(auto: auto, repeatMode: repeatMode, shuffle: settings.shuffle) {
        case .play(let fromStart):
            objectWillChange.send()
            startCurrent(at: fromStart ? 0 : nil)
        case .end:
            let slides = isSlideshow                    // clear() forgets it
            halt(); track(nil); clear()
            notify(tr(slides ? "Slideshow finished" : "Queue finished"))
        }
    }

    /// `at`: nil = resume where it was left off (if remembered), 0 = from the start.
    private func startCurrent(at startAt: TimeInterval? = nil) {
        guard let item = current else { return }
        guard let catt = executable else { error("catt is not installed"); return }
        guard let ip = device() else { error("No device selected"); return }
        halt()
        let g = gen
        let key = MediaFiles.resumeKey(item.src)
        var start = startAt
        if start == nil, item.kind != .image, let r = settings.resumePosition(key) {
            start = r
            notify(String(format: tr("Resuming at %@: %@"), Self.clock(r), item.name))
        }
        track(key)
        phase = .loading
        itemStarted = Date()
        lastElapsed = 0
        lastLine = ""
        tv = ip
        let language = self.language
        let launcher = self.launcher
        let files = self.files
        offered = []
        said = false
        fetched = false
        files.nextItem()
        Task.detached(priority: .userInitiated) { [weak self] in
            // converting photos / subtitles can take a moment: off the main actor
            var links: [URL] = []
            let built = Result {
                try Self.arguments(for: item, device: ip, start: start, language: language) { path, name in
                    let url = try files.publish(path, name: name, tv: ip)
                    links.append(url)
                    return url.absoluteString
                }
            }
            await MainActor.run { [weak self, links] in
                guard let me = self else { return files.stop() }
                guard g == me.gen else {
                    if !me.isActive { files.stop() }      // stopped while the link was being made
                    return
                }
                guard case .success(let made) = built else {
                    if case .failure(let e) = built { me.failed(g, item, e.localizedDescription) }
                    return
                }
                guard let args = made else {
                    me.failed(g, item, String(format: me.tr("Couldn't open the picture: %@"), item.name))
                    return
                }
                me.offered = Set(links.map { $0.pathComponents[2] })
                do {
                    me.proc = try launcher.launch(catt, args, direct: links.first?.host, onLine: { [weak self] line in
                        let l = line.trimmingCharacters(in: .whitespaces)
                        if l.hasPrefix("Playing ") || l.hasPrefix("Showing ") {
                            Task { @MainActor in self?.told(g, item) }
                        }
                        if l.hasPrefix("Error:") { Task { @MainActor in if g == self?.gen { self?.lastLine = String(l.dropFirst(6)) } } }
                    }, onExit: { [weak self] code in
                        Task { @MainActor in self?.exited(g, item, code) }
                    })
                } catch {
                    me.failed(g, item, error.localizedDescription)
                }
            }
        }
    }

    private var lastLine = ""

    /// The `catt` arguments for one item, nil when a picture can't be decoded.
    /// `serve(path, name)`: the link a local file is given to the TV by; no path of this Mac goes to catt.
    public nonisolated static func arguments(for item: MediaItem, device: String, start: TimeInterval?,
                                             language: String, serve: (String, String) throws -> String) rethrows -> [String]? {
        var args = ["-d", device, "cast"]
        var src = item.src
        let name = String(item.name.prefix(200))
        let own = (item.src as NSString).lastPathComponent
        switch item.kind {
        case .image?:
            guard let img = MediaFiles.prepareImage(item.src) else { return nil }
            src = try serve(img, img == item.src ? own : "photo.jpg")
            args += ["-f", "--no-subs", "-l", name]        // catt goes once the TV has the link
        case .video?:
            args += ["-b", "-f", "-l", name]
            let sub = item.subtitles == "off" ? nil
                : (item.subtitles ?? MediaFiles.findSubtitles(forVideo: item.src, language: language))
            if let sub, let vtt = MediaFiles.prepareSubtitles(sub) { args += ["-s", try serve(vtt, "subs.vtt")] } else { args.append("--no-subs") }
            src = try serve(item.src, own)
        case nil where item.isWeb:
            args.append("-b")
            if URLClassifier.classify(item.src) == .directMedia { args.append("-f") }
        default:
            args += ["-b", "-f", "--no-subs", "-l", name]
            src = try serve(item.src, own)
        }
        if let start, start > 1, item.kind != .image { args += ["-t", String(Int(start))] }
        args.append(src)
        return args
    }

    private func loaded(_ g: Int, _ item: MediaItem) {
        guard g == gen, phase == .loading else { return }
        phase = .playing
        failures = 0
        playedAny = true
        pollSoon()
    }

    private func exited(_ g: Int, _ item: MediaItem, _ code: Int32) {
        guard g == gen else { return }                  // stopped on purpose
        proc = nil
        if code != 0 {
            failed(g, item, lastLine.isEmpty ? "catt \(code)" : lastLine.trimmingCharacters(in: .whitespaces))
            return
        }
        if item.kind == .image {
            playedAny = true
            failures = 0
            phase = .showing
            if count > 1 && (!order.isLast || repeatMode != .off) && !slidePaused {
                slideTimer = Timer.scheduledTimer(withTimeInterval: TimeInterval(settings.slideSeconds),
                                                  repeats: false) { [weak self] _ in
                    Task { @MainActor in
                        guard let self, g == self.gen else { return }
                        self.step(auto: true)
                    }
                }
            }
            return
        }
        // a clip of a few seconds ends between two polls: it played on since the last one
        let since = seenAt.map { min(10, Date().timeIntervalSince($0)) } ?? 0
        // the TV went idle: finished, or stopped / replaced? Let the last status arrive.
        Task { [weak self] in
            try? await Task.sleep(for: .milliseconds(1200))
            self?.decide(g, since: since)
        }
    }

    private func decide(_ g: Int, since: TimeInterval) {
        guard g == gen else { return }
        let finished = Self.looksFinished(position: lastPos.0.map { $0 + since }, duration: lastPos.1)
        if finished, let key = curKey {
            settings.storePosition(key, position: lastPos.1, duration: lastPos.1)   // watched: drop the bookmark
        } else {
            saveResume()
        }
        if finished && (count > 1 || settings.repeatMode == .one) { step(auto: true); return }
        track(nil)
        if count > 1 && !finished { rest() } else { clear() }
    }

    private func failed(_ g: Int, _ item: MediaItem, _ err: String) {
        guard g == gen else { return }
        proc = nil
        let lower = err.lowercased()
        let why = lower.contains("failed to load media") || lower.contains("codec") || lower.contains("has failed")
            ? tr("The TV can't play this format or codec") : tr(err)
        if count <= 1 {
            track(nil); clear()
            error(String(format: tr("Couldn't play %@: %@"), item.name, why))
            return
        }
        failures += 1
        // well into it: the TV or catt was lost, not a bad file, so the queue waits there (as on the PC)
        let brokeOff = (lastPos.0 ?? 0) >= 10
        if brokeOff || device() != tv || failures >= 3 || (!playedAny && failures >= 2) {
            saveResume()
            halt()
            rest()
            error(String(format: tr("Couldn't play %@: %@"), item.name, why))
            return
        }
        notify(String(format: tr("Skipping %@: %@"), item.name, why))
        if order.isLast && settings.repeatMode != .all { halt(); track(nil); clear(); return }
        step(auto: false)
    }

    static func clock(_ t: TimeInterval) -> String {
        let s = Int(t), h = s / 3600, m = (s % 3600) / 60
        return h > 0 ? String(format: "%d:%02d:%02d", h, m, s % 60) : String(format: "%d:%02d", m, s % 60)
    }
}
