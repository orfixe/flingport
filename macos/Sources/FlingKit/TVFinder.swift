// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation
import Network

/// Port: where the search for TVs is. The last three are why nothing was found.
public enum TVFindPhase: String, Equatable, Sendable {
    case idle, searching, done, empty, noNetwork, noPermission, vpnBlocks

    /// A search ran to its end.
    public var ended: Bool { self != .idle && self != .searching }
}

/// One TV as one way of searching saw it.
public struct TVFound: Equatable, Sendable {
    /// Seen several ways, a TV is listed as the last of these.
    public enum Way: Int, Sendable { case cast, samsung, net }
    public var device: DeviceInfo
    public var way: Way
    public var castID: String?
    /// The other names this address answered with in the same search (a Samsung's over Cast).
    public var alsoNamed: [String] = []

    public init(_ device: DeviceInfo, way: Way, castID: String? = nil) {
        self.device = device; self.way = way; self.castID = castID
    }
}

/// One way of searching. It reports TVs as they answer; one that fails says nothing about the others.
public struct TVFindSource: Sendable {
    public enum Outcome: Sendable { case finished, failed, denied }
    public typealias Report = @Sendable ([TVFound]) -> Void
    let run: @Sendable (@escaping Report) async -> Outcome
    public init(run: @escaping @Sendable (@escaping Report) async -> Outcome) { self.run = run }
}

/// Port: the search for TVs, on its own: the panel's 2-second refresh doesn't wait for it. All ways
/// run at once, TVs come in small batches as they answer, a second search is as good as the first.
@MainActor
public final class TVFinder {
    public private(set) var phase: TVFindPhase = .idle {
        didSet { if phase != oldValue { onPhase?(phase) } }
    }
    public private(set) var startedAt: Date?
    var onPhase: ((TVFindPhase) -> Void)?
    /// New answers, at most every `batch`.
    var onFound: (([TVFound]) -> Void)?
    /// The search ran to its end: everything it saw.
    var onEnd: (([TVFound]) async -> Void)?

    var sources: () -> [TVFindSource]
    var hasNetwork: () -> Bool = { !LocalNet.cards().isEmpty }
    var vpnBlocks: @Sendable () async -> Bool = { LocalNet.vpnBlocks() }
    var batch: Duration = .milliseconds(250)
    var limit: Duration = .seconds(9)

    private var task: Task<Void, Never>?
    private var run = 0

    init(sources: @escaping () -> [TVFindSource]) { self.sources = sources }

    public var running: Bool { task != nil }

    /// Starts a search; joins the one under way.
    @discardableResult
    public func start() -> Task<Void, Never> {
        if let task { return task }
        run += 1
        let mine = run
        startedAt = Date()
        phase = .searching
        let t = Task { [weak self] in
            await self?.search(mine)
            if let self, self.run == mine { self.task = nil }
        }
        task = t
        return t
    }

    /// The list was closed: what was found stays, the rest isn't waited for.
    public func cancel() {
        guard let task else { return }
        run += 1
        self.task = nil
        task.cancel()
        phase = .idle
    }

    private enum Event: Sendable { case found([TVFound]), over(TVFindSource.Outcome), flush, limit }

    private func search(_ mine: Int) async {
        guard hasNetwork() else { phase = .noNetwork; return }
        let list = sources()
        let (events, feed) = AsyncStream.makeStream(of: Event.self)
        let work = list.map { s in
            Task.detached(priority: .userInitiated) { feed.yield(.over(await s.run { feed.yield(.found($0)) })) }
        }
        let clock = Task { [limit] in
            try? await Task.sleep(for: limit)
            feed.yield(.limit)
        }
        defer { work.forEach { $0.cancel() }; clock.cancel(); feed.finish() }

        var seen: [String: TVFound] = [:], order: [String] = []
        var fresh = Set<String>()
        var left = list.count
        var denied = false, flushing = false
        func flush() {
            let out = order.filter(fresh.contains).compactMap { seen[$0] }
            fresh = []
            if !out.isEmpty { onFound?(out) }
        }
        if left > 0 {
            loop: for await e in events {
                guard run == mine, !Task.isCancelled else { return }
                switch e {
                case .found(let tvs):
                    for tv in tvs where !LocalNet.isFake(tv.device.ip) {
                        let ip = tv.device.ip
                        var now = tv
                        if let old = seen[ip] {
                            if old.way.rawValue > tv.way.rawValue { now = old }
                            now.castID = tv.castID ?? old.castID
                            for n in [old.device.name, tv.device.name] + old.alsoNamed
                            where n != now.device.name && !now.alsoNamed.contains(n) { now.alsoNamed.append(n) }
                            if now == old { continue }
                        } else { order.append(ip) }
                        seen[ip] = now
                        fresh.insert(ip)
                    }
                    if !fresh.isEmpty, !flushing {
                        flushing = true
                        Task { [batch] in try? await Task.sleep(for: batch); feed.yield(.flush) }
                    }
                case .flush: flushing = false; flush()
                case .over(let o):
                    if o == .denied { denied = true }
                    left -= 1
                    if left == 0 { break loop }
                case .limit: break loop
                }
            }
        }
        guard run == mine, !Task.isCancelled else { return }
        flush()
        await onEnd?(order.compactMap { seen[$0] })
        guard run == mine, !Task.isCancelled else { return }
        if !seen.isEmpty { phase = .done; return }
        if denied { phase = .noPermission; return }
        let vpn = await vpnBlocks()
        guard run == mine, !Task.isCancelled else { return }
        phase = vpn ? .vpnBlocks : .empty
    }
}

/// `task`'s value, or nil at `deadline` (the task itself is left to its owner).
func value<T: Sendable>(of task: Task<T, Never>, by deadline: ContinuousClock.Instant) async -> T? {
    await withCheckedContinuation { (cont: CheckedContinuation<T?, Never>) in
        let once = FirstAnswer(cont)
        let clock = Task { try? await Task.sleep(until: deadline, clock: .continuous); once.give(nil) }
        Task { once.give(await task.value); clock.cancel() }
    }
}

private final class FirstAnswer<T: Sendable>: @unchecked Sendable {
    private let lock = NSLock()
    private var cont: CheckedContinuation<T?, Never>?
    init(_ c: CheckedContinuation<T?, Never>) { cont = c }
    func give(_ v: T?) {
        lock.withLock { () -> CheckedContinuation<T?, Never>? in defer { cont = nil }; return cont }?.resume(returning: v)
    }
}

// MARK: - a Google TV / Chromecast at an address typed by hand

enum GoogleTVProbe {
    struct Hit: Equatable, Sendable {
        var tv: TVFound
        /// The Android TV remote answers: nothing else at this address decides what the TV is.
        var remote: Bool
    }

    /// Accepted by what the TV itself says: its Cast or remote certificate, or its Cast description.
    static func find(ip: String) async -> Hit? {
        async let remoteCert = LocalNet.certificate(ip, port: 6466, timeout: 3)
        async let castCert = LocalNet.certificate(ip, port: 8009, timeout: 3)
        async let about = describe(ip)
        let (r, c, a) = await (remoteCert, castCert, about)
        guard r != nil || c != nil || a != nil else { return nil }
        let name = a?.name ?? r.flatMap(name(inCertificate:)) ?? (r != nil ? "Google TV" : "Chromecast")
        let model = a?.model ?? (r != nil ? "Android TV" : "Chromecast")
        return Hit(tv: TVFound(DeviceInfo(ip: ip, name: name, model: model), way: .cast, castID: a?.id), remote: r != nil)
    }

    private static func describe(_ ip: String) async -> About? {
        guard let url = URL(string: "http://\(ip):8008/setup/eureka_info?options=detail&params=name,device_info,detail") else { return nil }
        guard let (data, resp) = try? await TVHTTP.data(for: URLRequest(url: url, timeoutInterval: 2.5), timeout: 2.5),
              resp.statusCode == 200 else { return nil }
        return about(data)
    }

    struct About: Equatable, Sendable { var name: String; var model: String?; var id: String? }

    /// Cast's own /setup/eureka_info; nil for any other JSON.
    static func about(_ json: Data) -> About? {
        guard let o = try? JSONSerialization.jsonObject(with: json) as? [String: Any],
              let name = o["name"] as? String, !name.isEmpty else { return nil }
        let info = o["device_info"] as? [String: Any], detail = o["detail"] as? [String: Any]
        let udn = (o["ssdp_udn"] ?? info?["ssdp_udn"]) as? String
        guard info != nil || detail != nil || udn != nil || o["cast_build_revision"] != nil else { return nil }
        let model = [detail?["model_name"], info?["model_name"], o["model_name"]].compactMap { $0 as? String }.first { !$0.isEmpty }
        return About(name: name, model: model, id: CastIDBrowse.normalized(udn))
    }

    /// "atvremote/…/Living room/AA:BB:CC:DD:EE:FF" → "Living room".
    static func name(inCertificate der: Data) -> String? {
        var cn: CFString?
        guard let cert = SecCertificateCreateWithData(nil, der as CFData),
              SecCertificateCopyCommonName(cert, &cn) == errSecSuccess, let cn = cn as String? else { return nil }
        return name(inSubject: cn)
    }

    static func name(inSubject cn: String) -> String? {
        let parts = cn.split(separator: "/").map(String.init)
        guard parts.count >= 3, ATVCertificateStore.macInName(cn) != nil else { return nil }
        let n = parts[parts.count - 2].trimmingCharacters(in: .whitespaces)
        return n.isEmpty ? nil : n
    }
}
