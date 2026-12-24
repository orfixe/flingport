// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: LG webOS, Roku, Philips (JointSpace), Panasonic Viera, Vizio SmartCast, Sony Bravia
/// and Hisense VIDAA TVs as ordinary TVs of the
/// panel (desktop fling_nettv.py, android NetTv / WebOs / Roku / PhilipsTv / Viera). AppState
/// routes keys, typing, apps, casting, power and the volume here when such a TV is selected.
///
/// An address where an Android TV remote answers (port 6466) is never taken: such a TV keeps
/// FlingPort's normal remote even when it also speaks one of these protocols.
@MainActor
public final class NetTVHub {
    public enum State: Equatable, Sendable { case off, connecting, waiting, ready, denied, error }

    public private(set) var known: [NetTV]
    public internal(set) var state: State = .off { didSet { if state != oldValue { onChange?() } } }
    /// The selected TV's volume as it last said (0–100, muted).
    public internal(set) var volume: TVVolume?
    public var onChange: (() -> Void)?
    /// A status line for the panel (English; the panel translates), nil clears ours.
    public var onMessage: ((String?) -> Void)?

    private let defaults: UserDefaults
    private let vault: KeyVault?                         // port: LG keys (Keys/), nil = in `defaults`
    private var current: NetTV?
    private lazy var webos: WebOSSession = makeWebOS()
    /// Port: Kodi, DLNA renderers, Fire TV (MediaTVDriver.swift, NetTVHub+Media.swift).
    lazy var media = MediaTVDriver(defaults: defaults)
    var mediaPoll: Task<Void, Never>?
    var mediaEvery: Duration = .seconds(4)
    /// Somebody can see the remote (AppState); else what plays is asked five times more seldom.
    var isSeen: () -> Bool = { true }
    private var philipsRange: [String: (Int, Int)] = [:]
    private var appsOf: [String: [NetTVApp]]
    private var failedAt: [String: Date] = [:]
    /// Each TV's last command (`send`): the next one waits for it.
    /// Its value: the TV took it.
    private var sending: [String: Task<Bool, Error>] = [:]
    private var offAt: [String: Date] = [:]
    private var forgets: [String: Int] = [:]
    private var liveText = ""
    /// Panasonic: the next play / pause press pauses (NetTVProto.vieraKey).
    private var vieraPauseNext = true
    /// The level the slider asked for last, and when. A drag asks many times: one request
    /// at a time goes out, the newest level last; the TV's own word about older ones is not
    /// shown meanwhile (the slider would jump back).
    private var wantedVolume: (ip: String, level: Int, at: Date)?
    private var volumeSending = false
    /// Counts the levels asked: a read of the TV's level that began before a newer one is old.
    private var volumeAsks = 0
    nonisolated static let volumeSettle: TimeInterval = 1.5

    /// Is what the TV says its level is shown, or is it an echo of an older request?
    nonisolated static func takesReportedVolume(_ reported: Int, wanted: Int?, askedAt: Date?, now: Date = Date()) -> Bool {
        guard let wanted, let askedAt, now.timeIntervalSince(askedAt) < volumeSettle else { return true }
        return reported == wanted
    }
    /// The play / pause press in flight (its number), nil when none.
    private var vieraTurn: Int?
    private var vieraTurns = 0
    static let knownKey = "netTVs", keysKey = "webosKeys", appsKey = "netTVApps"
    static let vidaaCertKey = "vidaaCert", vidaaKeyKey = "vidaaKey"
    private var vidaaCertWarned = false

    private let webosPorts: (tls: Int, plain: Int)

    public convenience init(defaults: UserDefaults = .standard, vault: KeyVault? = KeyVault.standard) {
        self.init(defaults: defaults, vault: vault, webosPorts: (3001, 3000))
    }

    /// `webosPorts`: an LG simulator's in the tests.
    init(defaults: UserDefaults, vault: KeyVault?, webosPorts: (tls: Int, plain: Int)) {
        self.webosPorts = webosPorts
        self.defaults = defaults
        self.vault = vault
        known = (defaults.data(forKey: Self.knownKey)).flatMap { try? JSONDecoder().decode([NetTV].self, from: $0) } ?? []
        appsOf = (defaults.data(forKey: Self.appsKey)).flatMap { try? JSONDecoder().decode([String: [NetTVApp]].self, from: $0) } ?? [:]
    }

    private func makeWebOS() -> WebOSSession {
        let d = defaults
        // The key is kept under the TV's id and its address, and found under either: a TV added
        // by IP has no id yet, and the router may give it a new address — either way it must
        // not ask "Allow?" again.
        let s = WebOSSession(tlsPort: webosPorts.tls, plainPort: webosPorts.plain,
                             keys: { [weak self] _ in
                                 guard let self, let tv = self.current else { return KeptTVKey() }
                                 return self.webosKept(tv)
                             },
                             accepted: { [weak self] id, key, pin, sent in
                                 if let vault = self?.vault {
                                     guard let tv = self?.current else { return }
                                     if !key.isEmpty { vault.setLGKey(key, tv, pin: pin) } else if sent { vault.lgTook(tv, pin: pin) }
                                     return
                                 }
                                 guard !key.isEmpty else { return }
                                 var all = (d.dictionary(forKey: Self.keysKey) as? [String: String]) ?? [:]
                                 all[id] = key
                                 if let tv = self?.current, tv.kind == .webos { all = NetTVProto.webosKeys(all, adding: key, for: tv) }
                                 d.set(all, forKey: Self.keysKey)
                             })
        s.onState = { [weak self] st in self?.webosState(st) }
        s.onVolume = { [weak self] v, mute in
            guard let self else { return }
            let mine = self.wantedVolume.flatMap { $0.ip == self.current?.ip ? $0 : nil }
            let level = Self.takesReportedVolume(v, wanted: mine?.level, askedAt: mine?.at) ? v : (self.volume?.level ?? v)
            self.volume = TVVolume(level: level, max: 100, muted: mute)
            self.onChange?()
        }
        s.onApps = { [weak self] list in
            guard let self, let ip = self.current?.ip else { return }
            self.saveApps(ip, list)
        }
        s.onInfo = { [weak self] macs, model in
            guard let self, var tv = self.current else { return }
            if let m = macs.first { tv.mac = m }
            if macs.count > 1 { tv.mac2 = macs[1] }
            if tv.model.isEmpty || tv.model == "LG", !model.isEmpty { tv.model = "LG \(model)" }
            self.remember([tv])                          // (the key goes under a learned id there)
        }
        return s
    }

    /// The key an LG gave this Mac; nil: it would ask "Allow?" on its screen.
    private func webosKey(_ tv: NetTV) -> String? { webosKept(tv).key }

    private func webosKept(_ tv: NetTV) -> KeptTVKey {
        guard tv.kind == .webos else { return KeptTVKey() }
        if let vault { return vault.lgKept(tv) }
        let all = (defaults.dictionary(forKey: Self.keysKey) as? [String: String]) ?? [:]
        return KeptTVKey(key: NetTVProto.webosKey(all, for: tv) ?? all[tv.uuid.isEmpty ? tv.ip : tv.uuid])
    }

    // MARK: - the list

    public func tv(ip: String) -> NetTV? { known.first { $0.ip == ip } }
    public var ready: Bool { state == .ready }
    public var selected: NetTV? { current }

    func remember(_ tvs: [NetTV]) {
        for tv in tvs {
            let old = known.first { $0.ip == tv.ip || (!tv.uuid.isEmpty && $0.uuid == tv.uuid) }
            known.removeAll { $0.ip == tv.ip || (!tv.uuid.isEmpty && $0.uuid == tv.uuid) }
            known.append(old.map { $0.merged(with: tv) } ?? tv)
            if current?.ip == tv.ip { current = known.last }
        }
        if let data = try? JSONEncoder().encode(known) { defaults.set(data, forKey: Self.knownKey) }
        fillWebOSKeys(tvs)
    }

    /// An LG's key goes under an id learned since (a search found the id of a TV added by IP):
    /// at once, not at the next connection — its address may have changed by then.
    private func fillWebOSKeys(_ tvs: [NetTV]) {
        if let vault {
            for tv in tvs where tv.kind == .webos { if let now = self.tv(ip: tv.ip) { vault.learnLG(now) } }
            return
        }
        let all = (defaults.dictionary(forKey: Self.keysKey) as? [String: String]) ?? [:]
        var next = all
        for tv in tvs where tv.kind == .webos {
            guard let now = known.first(where: { $0.ip == tv.ip }) else { continue }
            next = NetTVProto.webosKeys(next, fillingFor: now)
        }
        if next != all { defaults.set(next, forKey: Self.keysKey) }
    }

    public func forget(ip: String) {
        forgets[ip, default: 0] += 1                    // what still waits its turn doesn't go to it
        if current?.ip == ip { select(ip: nil) }
        known.removeAll { $0.ip == ip }
        if let data = try? JSONEncoder().encode(known) { defaults.set(data, forKey: Self.knownKey) }
        media.forget(ip)
    }

    /// The TV's own apps as it listed them last (LG, Roku); empty for the others.
    public func apps(ip: String) -> [NetTVApp] { appsOf[ip] ?? [] }

    private func saveApps(_ ip: String, _ list: [NetTVApp]) {
        appsOf[ip] = list
        if let data = try? JSONEncoder().encode(appsOf) { defaults.set(data, forKey: Self.appsKey) }
        onChange?()
    }

    // MARK: - finding TVs

    /// The search for the list: TVs that answer, each as it does.
    /// SSDP for every kind; then Bonjour `_viziocast._tcp` for Vizio sets that skip SSDP.
    func find(report: @escaping TVFindSource.Report) async {
        let targets = Array(Set(NetTVKind.allCases.flatMap(\.searchTargets))).map(SamsungProtocol.mSearch)
        let heard = SSDPAnswers()
        await withTaskGroup(of: Void.self) { group in
            for await a in NetTVNet.answers(to: targets, timeout: 3) where heard.add(a.ip, a.text) {
                let ip = a.ip, auth = media.kodiAuth(ip)
                group.addTask {
                    try? await Task.sleep(for: .milliseconds(600))
                    var known = 0
                    while !Task.isCancelled {
                        let texts = heard.texts(ip)
                        guard texts.count > known else { return }
                        known = texts.count
                        if !Self.isSamsungAnswer(texts), let tv = await Self.identify(ip: ip, ssdp: texts, auth: auth) {
                            await self.remember([tv])
                            report([TVFound(tv.device, way: .net)])
                            return
                        }
                    }
                }
            }
        }
        for ip in Self.unfinished.contains(.vizio) ? [] : await Self.vizioMDNSIPs(timeout: 2.5) where !heard.has(ip) {
            _ = heard.add(ip, "SERVER: vizio\r\nST: fling:brand\r\n")
            if let tv = await Self.identify(ip: ip, ssdp: ["SERVER: vizio"], auth: media.kodiAuth(ip), byIP: true) {
                remember([tv])
                report([TVFound(tv.device, way: .net)])
            }
        }
    }

    /// IPv4 addresses announced as `_viziocast._tcp` (Bonjour / NetServiceBrowser).
    nonisolated static func vizioMDNSIPs(timeout: TimeInterval) async -> [String] {
        await withCheckedContinuation { cont in
            // @unchecked Sendable: made here, then used on the one thread started below and nowhere else
            final class Box: NSObject, NetServiceBrowserDelegate, NetServiceDelegate, @unchecked Sendable {
                var cont: CheckedContinuation<[String], Never>?
                var ips: [String] = []
                var services: [NetService] = []
                let browser = NetServiceBrowser()
                var finished = false
                func finish() {
                    guard !finished else { return }
                    finished = true
                    browser.stop()
                    cont?.resume(returning: ips)
                    cont = nil
                }
                func netServiceBrowser(_ browser: NetServiceBrowser, didFind service: NetService, moreComing: Bool) {
                    service.delegate = self
                    services.append(service)
                    service.resolve(withTimeout: 2)
                }
                func netServiceDidResolveAddress(_ sender: NetService) {
                    for data in sender.addresses ?? [] {
                        data.withUnsafeBytes { raw in
                            guard raw.count >= MemoryLayout<sockaddr_in>.size else { return }
                            var storage = sockaddr_storage()
                            withUnsafeMutableBytes(of: &storage) { dest in
                                dest.copyBytes(from: raw.prefix(dest.count))
                            }
                            guard storage.ss_family == sa_family_t(AF_INET) else { return }
                            var addr = withUnsafePointer(to: &storage) {
                                $0.withMemoryRebound(to: sockaddr_in.self, capacity: 1) { $0.pointee }
                            }
                            var buf = [CChar](repeating: 0, count: Int(INET_ADDRSTRLEN))
                            inet_ntop(AF_INET, &addr.sin_addr, &buf, socklen_t(INET_ADDRSTRLEN))
                            let ip = String(cString: buf)
                            if ip.contains("."), !ips.contains(ip) { ips.append(ip) }
                        }
                    }
                }
            }
            let box = Box()
            box.cont = cont
            Thread {
                box.browser.delegate = box
                box.browser.searchForServices(ofType: NetTVProto.vizioMDNS, inDomain: "local.")
                RunLoop.current.run(until: Date(timeIntervalSinceNow: timeout))
                box.finish()
            }.start()
        }
    }

    private final class SSDPAnswers: @unchecked Sendable {
        private let lock = NSLock()
        private var byIP: [String: [String]] = [:]
        /// True for the first answer from `ip`.
        func add(_ ip: String, _ text: String) -> Bool {
            lock.withLock {
                if byIP[ip]?.contains(text) == true { return false }
                byIP[ip, default: []].append(text)
                return byIP[ip]?.count == 1
            }
        }
        func texts(_ ip: String) -> [String] { lock.withLock { byIP[ip] ?? [] } }
        func has(_ ip: String) -> Bool { lock.withLock { byIP[ip] != nil } }
    }

    /// Is one of these TVs answering there? Nothing is kept yet (`remember`).
    func look(at ip: String) async -> NetTV? {
        let texts = await offPool {
            NetTVNet.ssdp(targets: [NetTVProto.webosST, NetTVProto.rendererST, NetTVProto.braviaIRCCST,
                                    FireTVProto.dialST], timeout: 1.2, only: ip)
        }.map(\.text)
        return await Self.identify(ip: ip, ssdp: texts, auth: media.kodiAuth(ip), adb: media.adb(), byIP: true)
    }

    nonisolated static func isSamsungAnswer(_ texts: [String]) -> Bool {
        texts.contains { $0.lowercased().contains("samsung") }
    }

    /// What kind of network TV answers at `ip`, nil when none (or an Android TV).
    nonisolated static func identify(ip: String, ssdp: [String], auth: String? = nil, adb: ADBClient? = nil,
                                     byIP: Bool = false) async -> NetTV? {
        // all are asked at once; the order below is which one it is when several answer
        async let android = NetTVNet.answers(ip, ports: [6466], timeout: 0.6)
        async let fire = MediaTVDriver.findFireTV(ip: ip, ssdp: ssdp, adb: adb)
        async let lg = findWebOS(ip: ip, ssdp: ssdp)
        async let roku = findRoku(ip: ip)
        async let kodi = MediaTVDriver.findKodi(ip: ip, ports: [KodiProto.defaultPort], auth: auth)
        async let philips = findPhilips(ip: ip)
        async let viera = findViera(ip: ip)
        async let vizio = unfinished.contains(.vizio) ? nil : findVizio(ip: ip)
        async let bravia = unfinished.contains(.bravia) ? nil : findBravia(ip: ip)
        async let vidaa = unfinished.contains(.vidaa) ? nil : findVidaa(ip: ip)
        if await android { return nil }                                  // Android TV: the normal remote
        // port: a Fire TV (DIAL names Amazon; by IP, ADB says so) is driven over ADB, even with Kodi on it
        if let f = await fire { return f.tv }
        if let tv = await lg { return tv }
        if let tv = await roku { return tv }
        if let k = await kodi {
            await MediaTVDriver.found(k)
            return k.tv
        }
        if let tv = await philips { return tv }
        if let tv = await viera { return tv }
        if let tv = await vizio { return tv }
        if let tv = await bravia { return tv }
        if let tv = await vidaa { return tv }
        // port: nothing else here — any other MediaRenderer (not a player on a PC, phone or NAS)
        if !ssdp.isEmpty || byIP, let d = await MediaTVDriver.findDLNA(ip: ip, ssdp: ssdp, auth: auth) {
            await MediaTVDriver.found(d)
            return d.tv
        }
        return nil
    }

    /// LG: the SSDP answer or the UPnP description says so, and the SSAP port answers.
    private nonisolated static func findWebOS(ip: String, ssdp: [String]) async -> NetTV? {
        guard !ssdp.isEmpty, await NetTVNet.answers(ip, ports: NetTVKind.webos.ports) else { return nil }
        for text in ssdp {
            guard let loc = NetTVProto.header(text, "LOCATION"), let u = URL(string: loc), u.scheme == "http",
                  let x = try? await NetTVNet.text("GET", "http://\(ip):\(u.port ?? 80)\(u.path)", timeout: 2.5),
                  let d = NetTVProto.webosDescribe(x, saidWebOS: NetTVProto.saysWebOS(text)) else { continue }
            var tv = NetTV(kind: .webos, ip: ip, name: d.0, model: d.1.isEmpty ? "LG" : "LG \(d.1)")
            tv.uuid = d.2
            return tv
        }
        return NetTVProto.saysWebOS(ssdp.joined(separator: "\n")) ? NetTV(kind: .webos, ip: ip, name: "LG webOS TV", model: "LG") : nil
    }

    private nonisolated static func findRoku(ip: String) async -> NetTV? {
        guard await NetTVNet.answers(ip, ports: NetTVKind.roku.ports),
              let x = try? await NetTVNet.text("GET", "http://\(ip):8060/query/device-info", timeout: 2.5),
              let i = NetTVProto.rokuInfo(x) else { return nil }
        var tv = NetTV(kind: .roku, ip: ip, name: i.name, model: "Roku \(i.model)".trimmingCharacters(in: .whitespaces))
        tv.mac = NetTVProto.mac(i.mac) ?? ""
        tv.uuid = NetTVProto.xml(x, "serial-number")
        return tv
    }

    private nonisolated static func findPhilips(ip: String) async -> NetTV? {
        guard await NetTVNet.answers(ip, ports: NetTVKind.philips.ports) else { return nil }
        for path in ["system", "1/system"] {
            guard let x = try? await NetTVNet.text("GET", "http://\(ip):1925/\(path)", timeout: 2.5),
                  let s = NetTVProto.philipsSystem(x) else { continue }
            var tv = NetTV(kind: .philips, ip: ip, name: s.0, model: "Philips \(s.1)".trimmingCharacters(in: .whitespaces))
            tv.api = s.2
            if let n = try? await NetTVNet.text("GET", "http://\(ip):1925/\(s.2)/network/devices", timeout: 2.5) {
                let macs = NetTVProto.philipsMACs(n)
                tv.mac = macs.first ?? ""
                tv.mac2 = macs.count > 1 ? macs[1] : ""
            }
            return tv
        }
        return nil
    }

    private nonisolated static func findViera(ip: String) async -> NetTV? {
        guard await NetTVNet.answers(ip, ports: NetTVKind.viera.ports),
              let x = try? await NetTVNet.text("GET", "http://\(ip):55000\(NetTVProto.vieraDesc)", timeout: 2.5),
              let v = NetTVProto.vieraInfo(x) else { return nil }
        var tv = NetTV(kind: .viera, ip: ip, name: v.0, model: "Panasonic \(v.1)".trimmingCharacters(in: .whitespaces))
        tv.uuid = NetTVProto.udn(x)
        return tv
    }

    /// Port: makers whose remote isn't finished on the Mac. A Vizio wants a PIN from its screen and a
    /// Bravia a pre-shared key, and there is no window here yet to give either (NetTVHub.setSecret
    /// keeps them once there is); a Hisense VIDAA has no remote at all. They are not looked for and
    /// not offered: a TV in the list whose every key is refused is worse than no TV in the list.
    /// One kept from a test build still shows, and says "refused" when pressed.
    nonisolated static let unfinished: Set<NetTVKind> = [.vizio, .bravia, .vidaa]

    private nonisolated static func findVizio(ip: String) async -> NetTV? {
        for port in NetTVKind.vizio.ports {
            guard await NetTVNet.answers(ip, ports: [port], timeout: 0.8) else { continue }
            do {
                let x = try await NetTVNet.vizioText("GET", ip: ip, port: port,
                                                     path: "/state/device/deviceinfo", timeout: 2.5)
                if let info = NetTVProto.vizioInfo(x) {
                    var tv = NetTV(kind: .vizio, ip: ip, name: info.0, model: info.1)
                    tv.port = port
                    return tv
                }
            } catch { continue }       // a refusal (401 / 403) names no maker: a router answers so too
        }
        return nil
    }

    private nonisolated static func findBravia(ip: String) async -> NetTV? {
        guard await NetTVNet.answers(ip, ports: NetTVKind.bravia.ports, timeout: 0.8) else { return nil }
        let url = "http://\(ip)/sony/system"
        do {
            let x = try await NetTVNet.text("POST", url, body: NetTVProto.braviaRPC("getSystemInformation"),
                                            type: "application/json", timeout: 2.5)
            if let info = NetTVProto.braviaSystemInfo(x) {
                var tv = NetTV(kind: .bravia, ip: ip, name: info.name, model: info.model)
                tv.mac = info.mac
                return tv
            }
        } catch {}                     // a refusal (401 / 403) on port 80 is any device with a login, not a Sony
        do {
            let x = try await NetTVNet.text("POST", url, body: NetTVProto.braviaRPC("getPowerStatus"),
                                            type: "application/json", timeout: 2.0)
            if NetTVProto.braviaPowerStatus(x) != nil {
                return NetTV(kind: .bravia, ip: ip, name: "Sony Bravia", model: "Sony")
            }
        } catch {}
        return nil
    }

    /// Nothing: an open port 36669 alone says nothing about who listens, and the Mac has no VIDAA
    /// remote yet (it needs an MQTT session with a client certificate; `vidaaKey` sends nothing).
    private nonisolated static func findVidaa(ip: String) async -> NetTV? { nil }

    // MARK: - selection and state

    /// `asking`: false for the TV remembered from the last run: nothing may appear on its screen by itself.
    public func select(ip: String?, asking: Bool = true) {
        guard let ip, let tv = tv(ip: ip) else {
            webos.close()
            mediaSelected(nil)
            current = nil
            volume = nil
            state = .off
            return
        }
        if current?.ip == ip, state == .ready || state == .waiting { return }
        mediaSelected(ip)
        relinks = 0
        relinkedAt = nil
        current = tv
        volume = nil
        wantedVolume = nil
        liveText = ""
        vieraPauseNext = true
        vieraTurn = nil
        vidaaCertWarned = false
        if asking || asksNothing { connect(quiet: !asking) }
    }

    /// Connect (again): an LG asks on its screen the first time; the others just answer.
    public func connect() { connect(quiet: false) }

    /// `quiet`: by itself, the TV isn't made to ask again and again.
    private func connect(quiet: Bool) {
        guard let tv = current else { return }
        switch tv.kind {
        case .webos:
            webos.connect(host: tv.ip, keyID: tv.uuid.isEmpty ? tv.ip : tv.uuid, quiet: quiet)
        case .kodi, .dlna, .firetv:
            connectMedia(tv)
        default:
            state = .connecting
            Task { [weak self] in
                guard let again = await Self.identify(ip: tv.ip, ssdp: []), let self, self.current?.ip == tv.ip else {
                    self?.down(tv.ip); return
                }
                self.remember([again])
                self.state = .ready
                self.onMessage?(nil)
                await self.opened(again)
            }
        }
    }

    /// Connecting to the chosen TV puts nothing on its screen: an LG with its key kept, and the
    /// ones that never ask. A Fire TV may show ADB's question: left to the person.
    var asksNothing: Bool {
        guard let tv = current else { return false }
        switch tv.kind {
        case .webos: return !(webosKey(tv) ?? "").isEmpty
        case .firetv: return false
        case .vizio, .bravia: return true
        case .vidaa: return vidaaCerts() != nil
        case .roku, .philips, .viera, .kodi, .dlna: return true
        }
    }

    /// Port: a Vizio token and a Bravia key come from the Keychain (NetTVSecrets.swift), read once per
    /// TV and kept in memory while FlingPort runs; they are in no settings file and no log.
    public var secrets: NetTVSecretStore = KeychainNetTVSecrets() { didSet { secretCache = [:] } }
    private var secretCache: [String: String?] = [:]

    private func secret(_ kind: NetTVKind, _ ip: String) -> String? {
        let key = kind.rawValue + ":" + ip
        if let hit = secretCache[key] { return hit }
        let s = secrets.secret(kind, ip: ip)
        secretCache[key] = .some(s)
        return s
    }

    /// What the person typed or the TV handed out for the TV at `ip`; empty removes it.
    public func setSecret(_ value: String, kind: NetTVKind, ip: String) {
        let v = value.trimmingCharacters(in: .whitespacesAndNewlines)
        if v.isEmpty { secrets.remove(kind: kind, ip: ip) } else { secrets.save(v, kind: kind, ip: ip) }
        secretCache[kind.rawValue + ":" + ip] = nil
    }

    private func vizioToken(_ ip: String) -> String? { secret(.vizio, ip) }

    private func braviaPSK(_ ip: String) -> String? { secret(.bravia, ip) }

    private func vidaaCerts() -> (String, String)? {
        NetTVProto.vidaaCertPaths(cert: defaults.string(forKey: Self.vidaaCertKey),
                                  key: defaults.string(forKey: Self.vidaaKeyKey))
    }

    private func vizioPort(_ tv: NetTV) -> Int {
        tv.port > 0 ? tv.port : (NetTVKind.vizio.ports.first ?? 7345)
    }

    /// The TV answers on the network again and its remote is down: connected by itself, only
    /// where that asks nothing on the TV. Never one that refused or waits for "Allow".
    @discardableResult
    func linkUpAgain(stale: Bool = false) -> Bool {
        // `stale`: an LG's socket from before the Mac slept (the others keep none open)
        guard state == .off || state == .error || (stale && state == .ready && current?.kind == .webos), asksNothing else { return false }
        connect(quiet: true)
        return true
    }

    /// An LG that answers on the network, but whose remote dropped after it had been up (its Wi-Fi was gone
    /// for a moment): connected again, at most once in 30 s (also when it
    /// comes up and drops at once) and three times in a row. Only with its key, and
    /// not once it has asked or refused: nothing may appear on the TV by itself.
    @discardableResult
    func linkDroppedAgain(now: Date = Date()) -> Bool {
        guard current?.kind == .webos, relinks > 0, state == .off || state == .error,
              relinkedAt.map({ abs(now.timeIntervalSince($0)) >= 30 }) ?? true else { return false }
        relinks -= 1
        relinkedAt = now
        return linkUpAgain()
    }
    private var relinks = 0
    private var relinkedAt: Date?

    /// An LG's socket is down and a command is waiting for it: connects, with a kept key only
    /// (without one the TV would ask on its screen). False: the command goes nowhere.
    private func linkWebOS(_ tv: NetTV) -> Bool {
        if state == .denied { return false }                 // said so already
        guard webos.host != tv.ip || state == .off || state == .error else { return true }
        guard asksNothing else { onMessage?(NetTVText.noAnswer); return false }
        connect()
        return true
    }

    private func webosState(_ st: WebOSSession.State) {
        switch st {
        case .off: state = .off
        case .connecting: state = .connecting; volume = nil       // changed meanwhile by its own remote, perhaps
        case .waiting: relinks = 0; state = .waiting; onMessage?(webos.heldBack ? TVKeyText.again : NetTVText.pressAllow)
        case .ready: relinks = 3; state = .ready; onMessage?(nil)
        case .denied: relinks = 0; state = .denied; onMessage?(NetTVText.denied)
        case .error: state = .error; volume = nil; onMessage?(NetTVText.noAnswer)
        }
    }

    func down(_ ip: String) {
        failedAt[ip] = Date()
        guard let tv = current, tv.ip == ip else { return }
        // one lost request on weak Wi-Fi: a TV that still answers keeps its remote on the screen
        if state == .ready, !asking {
            asking = true
            Task { [weak self] in
                let there = await NetTVNet.answers(ip, ports: tv.kind.ports, timeout: 2)
                guard let self else { return }
                self.asking = false
                if !there, self.current?.ip == ip { self.gone() }
            }
            return
        }
        if state != .ready { gone() }
    }

    /// The TV is asked once more after a failed request (`down`).
    private var asking = false

    private func gone() {
        volume = nil
        state = .error
        onMessage?(NetTVText.noAnswer)
    }

    /// After the TV answered: what the remote shows (volume, apps).
    func opened(_ tv: NetTV) async {
        switch tv.kind {
        case .roku:
            if let x = try? await NetTVNet.text("GET", "http://\(tv.ip):8060/query/apps", timeout: 4) {
                let list = NetTVProto.rokuApps(x)
                if !list.isEmpty { saveApps(tv.ip, list) }
            }
        case .philips, .viera: await readVolume(tv)
        case .webos, .kodi, .dlna, .firetv, .vizio, .bravia, .vidaa: break
        }
    }

    public var statusLine: String {
        guard let tv = current else { return "" }
        switch state {
        case .ready: return tv.kind.label
        case .waiting: return current?.kind == .webos && webos.heldBack ? TVKeyText.again : NetTVText.pressAllow
        case .connecting: return "Connecting to the TV…"
        case .denied: return "\(tv.kind.maker) · not allowed on the TV"
        case .off, .error: return "\(tv.kind.maker) · the TV doesn't answer"
        }
    }

    // MARK: - requests (Roku, Philips, Viera)

    private func base(_ tv: NetTV) -> String {
        switch tv.kind {
        case .roku: return "http://\(tv.ip):8060"
        case .philips: return "http://\(tv.ip):1925/\(tv.api)/"
        case .viera: return "http://\(tv.ip):55000"
        case .vizio, .bravia, .vidaa, .webos, .kodi, .dlna, .firetv: return ""
        }
    }

    /// One command; no answer makes the remote "not answering" (keys in the next 3 s don't each wait).
    /// A TV's commands go one after the other, in the order given: Return after typed text
    /// waits until the text is in (a Fire TV first switches its keyboard).
    /// `then`: what is read after it (the next command waits for that too, `pressed` doesn't);
    /// `dropped`: its turn came after `sendBy`, so it didn't go.
    @discardableResult
    func send(_ tv: NetTV, _ work: @escaping () async throws -> Void, then: (() async -> Void)? = nil,
              dropped: (() -> Void)? = nil) -> Bool {
        if let f = failedAt[tv.ip], abs(Date().timeIntervalSince(f)) < 3 { return false }
        let previous = sending[tv.ip], by = sendBy, forgot = forgets[tv.ip]
        let mine = Task { [weak self] () async throws -> Bool in
            _ = try? await previous?.value
            if let by, ContinuousClock.now >= by { dropped?(); return false }
            if let self, self.forgets[tv.ip] != forgot { dropped?(); return false }
            do {
                var took = true
                do { try await work() } catch is NotTaken { took = false }
                guard let self, self.current?.ip == tv.ip else { return took }
                self.failedAt[tv.ip] = nil
                if self.state != .ready { self.state = .ready; self.onMessage?(nil) }
                return took
            } catch is NetTVNet.Refused {
                if let self, self.mediaRefused(tv) { return false }
                self?.onMessage?(NetTVText.refused)
            } catch {
                self?.down(tv.ip)
            }
            return false
        }
        lastSent = mine
        sending[tv.ip] = then.map { then in
            Task {
                let took = try await mine.value
                if took { await then() }
                return took
            }
        } ?? mine
        return true
    }

    /// The TV answered, but doesn't do this (the person has been told).
    private struct NotTaken: Error {}
    /// The last command itself, without what is read after it.
    private(set) var lastSent: Task<Bool, Error>?
    /// Set while `pressed` gives its key: after it the key must not go any more.
    private var sendBy: ContinuousClock.Instant?
    /// The last button given to an LG.
    private var lastPress: WebOSSession.Press?

    /// Waits until the commands given to this TV so far have gone (a held arrow, tests).
    func flushSending(_ ip: String) async { _ = try? await sending[ip]?.value }

    /// A key for the ones who wait to hear whether it arrived (mini apps, the desktop remotes): true once
    /// the TV has taken it. An LG says nothing about a button, but it reads them in order: its answer to
    /// a ping sent after one says so (`TVSocket.arrived`).
    func pressed(_ code: Int32, within limit: TimeInterval = KeyWent.wait) async -> Bool {
        guard let tv = current, tv.kind.has(key: code) else { return false }
        let end = ContinuousClock.now + .seconds(limit), since = Date()
        lastSent = nil
        lastPress = nil
        sendBy = end
        key(code)
        sendBy = nil
        if tv.kind == .webos {
            if code == 66 || code == 67 {
                return await webos.arrived(uri: code == 66 ? NetTVProto.uriEnter : NetTVProto.uriDelete, since: since, until: end)
            }
            guard let press = lastPress else { return false }                       // no such button, or no way to the TV
            return await webos.arrived(press, until: end)
        }
        guard let mine = lastSent else { return false }                             // the TV has just not answered
        return (try? await AndroidTVRemote.value(of: mine, within: KeyWent.seconds(to: end))) ?? false
    }

    private func post(_ tv: NetTV, _ path: String) async throws { _ = try await NetTVNet.http("POST", base(tv) + path, body: "") }

    private func philipsKey(_ tv: NetTV, _ key: String) async throws {
        _ = try await NetTVNet.http("POST", base(tv) + "input/key", body: NetTVProto.philipsKeyBody(key), type: "application/json")
    }

    @discardableResult
    private func viera(_ tv: NetTV, _ path: String, _ call: (String, String)) async throws -> String {
        try await NetTVNet.text("POST", base(tv) + path, body: call.1, type: "text/xml; charset=\"utf-8\"",
                                headers: ["SOAPACTION": call.0])
    }

    private func vizioKey(_ tv: NetTV, pair: (Int, Int)) async throws {
        let port = vizioPort(tv)
        var headers = NetTVProto.vizioAuthHeaders(token: vizioToken(tv.ip))
        headers["Content-Type"] = "application/json"
        _ = try await NetTVNet.vizioHTTP("PUT", ip: tv.ip, port: port, path: "/key_command/",
                                         body: NetTVProto.vizioKeyBody(codeset: pair.0, code: pair.1),
                                         type: "application/json", headers: headers)
    }

    private func braviaIRCC(_ tv: NetTV, code: String) async throws {
        let call = NetTVProto.braviaIRCCBody(code)
        var headers = NetTVProto.braviaHeaders(psk: braviaPSK(tv.ip))
        headers["SOAPACTION"] = call.0
        _ = try await NetTVNet.text("POST", "http://\(tv.ip)/sony/IRCC", body: call.1,
                                    type: "text/xml; charset=\"utf-8\"", headers: headers)
    }

    /// VIDAA keys need a sessionful MQTT client; when only cert paths are set, the payload is ready
    /// but not sent until MQTT exists — the person is told once.
    private func vidaaKey(_ tv: NetTV, name: String) -> Bool {
        guard vidaaCerts() != nil else {
            if !vidaaCertWarned {
                vidaaCertWarned = true
                onMessage?(NetTVKind.vidaa.remoteHint)
            }
            return false
        }
        let cid = NetTVProto.vidaaClientID(mac: tv.mac)
        guard NetTVProto.vidaaKeyPublish(clientID: cid, key: name) != nil else { return false }
        // MQTT not wired on macOS yet: no crash, keys are a no-op until a session publishes.
        return false
    }

    /// False: it didn't answer, or another TV or a newer level was asked for meanwhile.
    @discardableResult
    func readVolume(_ tv: NetTV) async -> Bool {
        let asks = volumeAsks
        switch tv.kind {
        case .philips:
            guard let x = try? await NetTVNet.text("GET", base(tv) + "audio/volume", timeout: 2.5),
                  let v = NetTVProto.philipsVolume(x) else { return false }
            philipsRange[tv.ip] = (v.min, v.max)
            // not over a level the slider has asked for since
            if current?.ip == tv.ip, wantedVolume == nil, asks == volumeAsks { volume = TVVolume(level: v.level, max: 100, muted: v.muted); onChange?(); return true }
        case .viera:
            guard let x = try? await viera(tv, NetTVProto.vieraDMRPath, NetTVProto.getVolume()),
                  let v = NetTVProto.volumeOf(x) else { return false }
            if current?.ip == tv.ip, wantedVolume == nil, asks == volumeAsks { volume = TVVolume(level: v, max: 100, muted: false, muteSaid: false); onChange?(); return true }
        case .kodi, .dlna:
            guard let v = await media.readVolume(tv) else { return false }
            if current?.ip == tv.ip, wantedVolume == nil, asks == volumeAsks { if v != volume { volume = v; onChange?() }; return true }
        default: break
        }
        return false
    }

    /// The TV says its level now; an LG tells every change while its socket is up. A level still on its way counts.
    func freshLevel(limit: Duration) async -> Bool {
        guard let tv = current else { return false }
        if wantedVolume?.ip == tv.ip { return volume != nil }
        guard tv.kind == .webos else { return await readVolume(tv) }
        await askVolume(limit: limit)
        return current?.ip == tv.ip && state == .ready && volume != nil
    }

    /// Port: the level isn't known: the TV is asked, `limit` at most (`volume` stays nil without an answer).
    func askVolume(limit: Duration) async {
        guard let tv = current else { return }
        if tv.kind == .webos { guard linkWebOS(tv) else { return } } else { await readVolume(tv) }
        let end = ContinuousClock.now + limit
        while volume == nil, tv.kind == .webos, current?.ip == tv.ip, state != .error, state != .denied,
              ContinuousClock.now < end, !Task.isCancelled {
            try? await Task.sleep(for: .milliseconds(50))
        }
    }

    // MARK: - keys, text, apps

    public func key(_ code: Int32) {
        guard let tv = current else { return }
        if code == ATVKeyCode.power || code == 224 { power(tv); return }
        let isVolume = code == ATVKeyCode.volumeUp || code == ATVKeyCode.volumeDown || code == 164
        switch tv.kind {
        case .webos:
            guard code == 66 || code == 67 || code == 85 || NetTVProto.webosButton(for: code) != nil,
                  linkWebOS(tv) else { return }
            if code == 66 { webos.call(NetTVProto.uriEnter); return }                     // the keyboard's Enter
            if code == 67 { webos.call(NetTVProto.uriDelete, ["count": 1]); return }      // Delete
            let b: String?
            if code == 85 { b = webos.pauseNext ? "PAUSE" : "PLAY"; webos.pauseNext.toggle() }
            else { b = NetTVProto.webosButton(for: code) }
            if let b { lastPress = webos.button(b) }
        case .roku:
            guard let k = NetTVProto.rokuKey(code) else { return }
            send(tv) { try await self.post(tv, NetTVProto.rokuKeyPath(k)) }
        case .philips:
            guard let k = NetTVProto.philipsKey(code) else { return }
            send(tv, { try await self.philipsKey(tv, k) }, then: { if isVolume { await self.readVolume(tv) } })
        case .viera:
            let turn = code == 85
            // one play / pause at a time: a second press before the TV took the first would
            // send the same key again
            if turn, vieraTurn != nil { return }
            guard let k = NetTVProto.vieraKey(code, pauseNext: vieraPauseNext) else { return }
            let pausing = vieraPauseNext
            vieraTurns += 1
            let mine = vieraTurns
            let started = send(tv, {
                // only the press that holds the turn gives it back, and only a press the TV
                // took flips play / pause (another TV may have been chosen meanwhile)
                defer { if turn, self.vieraTurn == mine { self.vieraTurn = nil } }
                try await self.viera(tv, NetTVProto.vieraNRCPath, NetTVProto.vieraSendKey(k))
                if turn, self.vieraTurn == mine { self.vieraPauseNext = !pausing }
            }, then: { if isVolume { await self.readVolume(tv) } },
               dropped: { if turn, self.vieraTurn == mine { self.vieraTurn = nil } })
            if turn, started { vieraTurn = mine }
        case .vizio:
            guard let pair = NetTVProto.vizioKey(code) else { return }
            send(tv) { try await self.vizioKey(tv, pair: pair) }
        case .bravia:
            guard let ircc = NetTVProto.braviaKey(code) else { return }
            send(tv) { try await self.braviaIRCC(tv, code: ircc) }
        case .vidaa:
            guard let k = NetTVProto.vidaaKey(code) else { return }
            _ = vidaaKey(tv, name: k)
        case .kodi, .dlna, .firetv:
            send(tv, {
                if let line = try await self.media.key(tv, code) { self.onMessage?(line); throw NotTaken() }
            }, then: { if isVolume { await self.readVolume(tv) } else { await self.mediaNowPlaying(tv) } })
        }
    }

    public func text(_ s: String) {
        guard let tv = current, !s.isEmpty else { return }
        switch tv.kind {
        case .webos: if linkWebOS(tv) { webos.call(NetTVProto.uriText, ["text": s, "replace": 0]) }
        case .roku: send(tv) { for ch in s { try await self.post(tv, NetTVProto.rokuLit(ch)) } }
        case .philips, .viera, .vizio, .bravia, .vidaa: onMessage?(NetTVText.noText)
        case .kodi, .dlna, .firetv: send(tv) { if let line = try await self.media.text(tv, s) { self.onMessage?(line) } }
        }
    }

    /// Live typing on a TV whose text sets its whole field (`NetTVKind.textSetsWholeField`):
    /// the field becomes exactly `s`, an empty `s` clears it.
    public func setField(_ s: String) {
        guard let tv = current, tv.kind.textSetsWholeField else { return }
        send(tv) { if let line = try await self.media.text(tv, s) { self.onMessage?(line) } }
    }

    /// An app from the panel's grid: by its link (YouTube, Netflix…), else by its name in the TV's own list.
    public func launch(_ app: TVApp) {
        guard let tv = current else { return }
        let list = apps(ip: tv.ip)
        let byName = list.first { $0.name.lowercased() == app.name.lowercased() }
            ?? list.first { $0.name.lowercased().contains(app.name.lowercased()) }
        switch tv.kind {
        case .webos:
            guard let r = byName.map({ (NetTVProto.uriLaunch, ["id": $0.id] as [String: Any]) })
                    ?? NetTVProto.webosLaunch(app.link, apps: list) ?? NetTVProto.webosLaunch(app.name, apps: list)
            else { onMessage?(NetTVText.noApp); return }
            guard linkWebOS(tv) else { return }
            webos.pauseNext = true
            webos.call(r.0, r.1)
        case .roku:
            guard let path = byName.map({ "/launch/\($0.id)" }) ?? NetTVProto.rokuLaunch(app.link, apps: list)
            else { onMessage?(NetTVText.noApp); return }
            send(tv) { try await self.post(tv, path) }
        case .philips, .viera, .vizio, .bravia, .vidaa:
            onMessage?(NetTVText.noApps)
        case .kodi, .dlna, .firetv:
            send(tv) { if let line = try await self.media.launch(tv, app) { self.onMessage?(line) } }
        }
    }

    /// The TV's own app by its id (the tiles of `apps(ip:)`).
    public func launch(appID: String) {
        guard let tv = current else { return }
        switch tv.kind {
        case .webos: if linkWebOS(tv) { webos.call(NetTVProto.uriLaunch, ["id": appID]) }
        case .roku: send(tv) { try await self.post(tv, "/launch/\(appID)") }
        default: break
        }
    }

    // MARK: - power and volume

    private func power(_ tv: NetTV) {
        switch tv.kind {
        case .webos:
            if state == .ready, webos.host == tv.ip { webos.call(NetTVProto.uriOff) }
            else { powerOn(); connect() }
        case .roku:
            send(tv) {
                try await self.wakeUnlessThere(tv)
                try await self.post(tv, NetTVProto.rokuKeyPath("Power"))
            }
        case .philips:
            send(tv) {
                try await self.wakeUnlessThere(tv)
                try await self.philipsKey(tv, "Standby")
            }
        case .viera:
            send(tv) { try await self.viera(tv, NetTVProto.vieraNRCPath, NetTVProto.vieraSendKey("NRC_POWER-ONOFF")) }
        case .vizio:
            guard let pair = NetTVProto.vizioKey(26) else { return }
            send(tv) { try await self.vizioKey(tv, pair: pair) }
        case .bravia:
            guard let ircc = NetTVProto.braviaKey(26) else { return }
            send(tv) { try await self.braviaIRCC(tv, code: ircc) }
        case .vidaa:
            guard let k = NetTVProto.vidaaKey(ATVKeyCode.power) else { return }
            _ = vidaaKey(tv, name: k)
        case .firetv:
            send(tv) { _ = try await self.media.key(tv, ATVKeyCode.power) }
        case .kodi, .dlna:
            onMessage?(MediaTVText.noPower)
        }
    }

    /// The power key toggles: a TV that answers gets it once, and no wake-up call after it, whatever came back (one
    /// that took the key and said nothing would be turned on again). One that doesn't answer is off: it is woken.
    private func wakeUnlessThere(_ tv: NetTV) async throws {
        if await knock(tv) { return }
        _ = wake(tv)
        throw URLError(.cannotConnectToHost)
    }
    /// The tests' to change, as `wake`.
    var knock: (NetTV) async -> Bool = { await NetTVNet.answers($0.ip, ports: $0.kind.ports) }
    /// Who is at the TV's address now: asked before an "off", which another TV there must not get.
    var whoIsThere: (NetTV) async -> NetTV? = { tv in
        switch tv.kind {
        case .roku: return await findRoku(ip: tv.ip)
        case .philips: return await findPhilips(ip: tv.ip)
        case .viera: return await findViera(ip: tv.ip)
        default: return nil
        }
    }

    /// `powerOff`, and whether the TV took it: false also where it certainly has no "off".
    func turnOff() async -> Bool {
        guard let tv = current else { return false }
        if let at = offAt[tv.ip], abs(Date().timeIntervalSince(at)) < 15 { return true }      // it is turning off
        lastSent = nil
        powerOff()
        guard let mine = lastSent else { return offAt[tv.ip] != nil }
        // an LG whose link is down is connected first: that has its own limit, a little under this one
        return (try? await AndroidTVRemote.value(of: mine, within: tv.kind == .webos ? 10 : KeyWent.wait * 2)) ?? false
    }

    /// The wake-up call and the wait between looks whether it helped (the tests' to change).
    var wake: (NetTV) -> Bool = { NetTVNet.wake($0) }
    var wakeLook: Duration = .milliseconds(1500)

    /// Wake-on-LAN (the TV's own setting for it must be on); Viera can't be turned on over the network.
    public func powerOn() {
        guard let tv = current else { return }
        if tv.kind == .viera || tv.kind == .vidaa { onMessage?(NetTVText.noWake); return }
        if tv.kind == .kodi || tv.kind == .dlna { onMessage?(MediaTVText.noPower); return }
        if tv.kind == .firetv { send(tv) { _ = try await self.media.key(tv, 224) }; return }     // WAKEUP
        let sent = wake(tv)
        if tv.kind == .roku { send(tv) { try await self.post(tv, NetTVProto.rokuKeyPath("PowerOn")) } }
        if !sent { onMessage?(NetTVText.noMAC); return }
        onMessage?("Turning the TV on…")
        Task { [weak self] in
            for _ in 0..<10 {
                try? await Task.sleep(for: self?.wakeLook ?? .zero)
                guard let self, self.current?.ip == tv.ip else { return }
                if self.state == .ready { self.onMessage?(nil); return }
                if await NetTVNet.answers(tv.ip, ports: tv.kind.ports) { self.onMessage?(nil); self.connect(); return }
            }
            if let self, self.current?.ip == tv.ip { self.onMessage?(NetTVText.noAnswer) }     // "Turning on…" ends
        }
    }

    /// Off only (the sleep timer): power is a toggle on most of these TVs, so a second "off"
    /// within 15 s isn't sent. One that never reached the TV doesn't count.
    public func powerOff() {
        guard let tv = current else { return }
        if let at = offAt[tv.ip], abs(Date().timeIntervalSince(at)) < 15 { return }
        let at = Date()
        offAt[tv.ip] = at
        switch tv.kind {
        case .webos:
            guard linkWebOS(tv) else { offNotSent(tv, at); return }
            let (word, says) = AsyncStream.makeStream(of: Bool.self)
            webos.call(NetTVProto.uriOff) { [weak self] sent in
                if !sent { self?.offNotSent(tv, at) }
                says.yield(sent); says.finish()
            }
            lastSent = Task { for await sent in word { return sent }; return false }
        case .roku: sendOff(tv, at) { try await self.post(tv, NetTVProto.rokuKeyPath("PowerOff")) }
        case .philips:
            sendOff(tv, at, toggles: true) {
                if let st = try? await NetTVNet.text("GET", self.base(tv) + "powerstate", timeout: 2.5),
                   st.lowercased().contains("standby") { return }
                try await self.philipsKey(tv, "Standby")
            }
        case .viera:
            sendOff(tv, at, toggles: true) {
                try await self.viera(tv, NetTVProto.vieraNRCPath, NetTVProto.vieraSendKey("NRC_POWER-ONOFF"))
            }
        case .firetv: sendOff(tv, at) { _ = try await self.media.key(tv, 223) }                 // SLEEP
        case .vizio:
            guard let pair = NetTVProto.vizioKey(223) else { return }
            sendOff(tv, at) { try await self.vizioKey(tv, pair: pair) }
        case .bravia:
            guard let ircc = NetTVProto.braviaKey(223) else { return }
            sendOff(tv, at) { try await self.braviaIRCC(tv, code: ircc) }
        case .vidaa:
            if let k = NetTVProto.vidaaKey(223) { _ = vidaaKey(tv, name: k) }
            offNotSent(tv, at)
        case .kodi, .dlna:
            offNotSent(tv, at)
            onMessage?(MediaTVText.noPower)
        }
    }

    private func offNotSent(_ tv: NetTV, _ at: Date) {
        if offAt[tv.ip] == at { offAt[tv.ip] = nil }
    }

    /// `toggles`: the key turns a sleeping TV on, so an "off" that may have arrived (no answer
    /// in time) still counts; only one that certainly didn't may go again at once.
    private func sendOff(_ tv: NetTV, _ at: Date, toggles: Bool = false, _ work: @escaping () async throws -> Void) {
        let started = send(tv) { [weak self] in
            do {
                if let self, let now = await self.whoIsThere(tv),
                   TVIdentity(macs: [tv.mac, tv.mac2], serial: tv.uuid).same(TVIdentity(macs: [now.mac, now.mac2], serial: now.uuid)) == false {
                    self.offNotSent(tv, at)
                    throw NotTaken()
                }
                try await work()
            } catch {
                if !toggles || Self.neverArrived(error) { self?.offNotSent(tv, at) }
                throw error
            }
        }
        if !started { offNotSent(tv, at) }
    }

    nonisolated static func neverArrived(_ error: Error) -> Bool {
        if error is NetTVNet.Refused { return true }
        guard let e = error as? URLError else { return false }
        return [.cannotConnectToHost, .cannotFindHost, .notConnectedToInternet, .dnsLookupFailed].contains(e.code)
    }

    /// The TV's volume as a level 0–100 (Roku has only the keys).
    public func setVolume(_ level: Int) {
        guard let tv = current else { return }
        let v = max(0, min(100, level))
        if let old = volume { volume = TVVolume(level: v, max: 100, muted: old.muted, muteSaid: old.muteSaid) }
        volumeAsks += 1
        switch tv.kind {
        case .webos:
            guard linkWebOS(tv) else { wantedVolume = nil; return }
            wantedVolume = (tv.ip, v, Date())
            webos.call(NetTVProto.uriSetVolume, ["volume": v])      // one socket: they arrive in order
        case .philips, .viera, .kodi, .dlna:
            wantedVolume = (tv.ip, v, Date())
            sendVolume(tv)
        case .roku, .vizio, .bravia, .vidaa, .firetv: break
        }
    }

    /// Philips / Panasonic: each level is its own HTTP request, and requests sent together
    /// arrive in any order — the TV could end on an older one. One at a time, the newest last,
    /// then the TV is asked what it has.
    private func sendVolume(_ tv: NetTV) {
        guard !volumeSending else { return }
        // the TV has just not answered: nothing is sent, so nothing is waited for either
        if let f = failedAt[tv.ip], abs(Date().timeIntervalSince(f)) < 3 { wantedVolume = nil; return }
        volumeSending = true
        Task { [weak self] in
            var sent: Int?
            var failure: Error?
            while let self, let w = self.wantedVolume, w.ip == tv.ip, self.current?.ip == tv.ip, w.level != sent {
                sent = w.level
                do {
                    if tv.kind == .philips {
                        let r = self.philipsRange[tv.ip] ?? (0, 60)
                        _ = try await NetTVNet.http("POST", self.base(tv) + "audio/volume",
                                                    body: NetTVProto.philipsVolumeBody(w.level, min: r.0, max: r.1),
                                                    type: "application/json")
                    } else if tv.kind == .viera {
                        try await self.viera(tv, NetTVProto.vieraDMRPath, NetTVProto.setVolume(w.level))
                    } else {
                        try await self.media.setVolume(tv, w.level)
                    }
                } catch {
                    failure = error
                    break
                }
            }
            guard let self else { return }
            self.volumeSending = false
            // another TV was chosen meanwhile and its slider moved: its level goes now
            if let now = self.current, now.ip != tv.ip, [.philips, .viera, .kodi, .dlna].contains(now.kind),
               self.wantedVolume?.ip == now.ip {
                self.sendVolume(now)
            }
            if failure is NetTVNet.Refused {
                if self.wantedVolume?.ip == tv.ip { self.wantedVolume = nil }
                self.onMessage?(NetTVText.refused)
            } else if failure != nil {
                if self.wantedVolume?.ip == tv.ip { self.wantedVolume = nil }
                self.down(tv.ip)
            } else if self.current?.ip == tv.ip {
                self.failedAt[tv.ip] = nil
                if self.state != .ready { self.state = .ready; self.onMessage?(nil) }
                // a level asked while the last request was on its way: it goes now
                if let w = self.wantedVolume, w.ip == tv.ip, w.level != sent { self.sendVolume(tv); return }
                self.wantedVolume = nil
                await self.readVolume(tv)                       // what the TV really has
            }
        }
    }

    // MARK: - casting

    /// A link to the TV: files and streams in the TV's own player, YouTube in its app, other
    /// pages in its browser (LG). Returns an error line, nil on success.
    public func cast(_ url: String, kind: CastKind) async -> String? {
        guard let tv = current else { return "No device selected" }
        let title = URL(string: url)?.lastPathComponent ?? url
        let mime = SamsungDLNA.mime(for: url)
        do {
            switch (tv.kind, kind) {
            case (_, .notCastable(let reason)):
                return reason
            case (.webos, .directMedia):
                guard linkWebOS(tv) else { return NetTVText.noAnswer }
                webos.pauseNext = true
                webos.call(NetTVProto.uriMedia, NetTVProto.webosMedia(url: url, title: title, mime: mime))
            case (.webos, _):
                guard let r = NetTVProto.webosLaunch(url, apps: apps(ip: tv.ip)) else { return NetTVText.noLinks }
                guard linkWebOS(tv) else { return NetTVText.noAnswer }
                webos.call(r.0, r.1)
            case (.roku, .directMedia):
                try await post(tv, NetTVProto.rokuPlay(url: url, title: title, mime: mime))
            case (.roku, _):
                guard let path = NetTVProto.rokuLaunch(url, apps: apps(ip: tv.ip)) else { return NetTVText.noLinks }
                try await post(tv, path)
            case (.viera, .directMedia):
                try await viera(tv, NetTVProto.vieraDMRPath, NetTVProto.avSetURI(url: url, title: title, mime: mime))
                try await viera(tv, NetTVProto.vieraDMRPath, NetTVProto.avPlay())
                if current?.ip == tv.ip { vieraPauseNext = true }      // not another TV chosen meanwhile
            case (.viera, _), (.philips, _), (.vizio, _), (.bravia, _), (.vidaa, _):
                return NetTVText.noLinks
            case (.kodi, _), (.dlna, _), (.firetv, _):
                if let line = try await media.cast(tv, url, kind: kind, title: title, mime: mime) { return line }
                await mediaNowPlaying(tv)
            }
        } catch is NetTVNet.Refused {
            if mediaRefused(tv) { return media.loginWasWrong ? MediaTVText.kodiWrongLogin : MediaTVText.kodiLogin }
            return NetTVText.refused
        } catch {
            return NetTVText.noAnswer
        }
        return nil
    }

    /// "Toggle" / "Stop": the remote's play / stop keys.
    public func transport(_ action: String) { key(action == "Stop" ? 86 : 85) }
}

/// The hub's lines, in one place for L10n.
public enum NetTVText {
    public static let pressAllow = "Confirm on the TV screen"
    public static let denied = "The TV refused the connection."
    public static let noAnswer = "The TV doesn't answer — it's off or on another network."
    /// The TV answers on the network, its remote didn't connect.
    public static let remoteOffNote = "The TV answers, but its remote didn't connect."
    public static func remoteOff(_ maker: String) -> String { "\(maker) · the TV answers, its remote is off" }
    public static let refused = "The TV refused the command."
    public static let noText = "This TV doesn't take text over the network."
    public static let noApp = "This app isn't on the TV."
    public static let noApps = "This TV has no app list over the network — open the app with its remote."
    public static let noLinks = "This TV doesn't open links."
    public static let noWake = "This TV can't be turned on over the network."
    public static let noMAC = "FlingPort doesn't know the TV's MAC address yet — turn the TV on once with its remote so FlingPort can remember it."
    public static let notAnIP = "That doesn't look like an IP address (e.g. 192.168.1.50)."
    public static let noSuchTVAddress = "No TV has an address like that (e.g. 192.168.1.50)."
    public static let ownAddress = "That is this Mac's own address, not the TV's. The TV's IP is on the TV: Settings → Network."
    /// "Add TV by IP…" found nothing it can drive at this address.
    public static func nothingAt(_ ip: String) -> String {
        "No Samsung, LG, Roku, Philips, Panasonic, Kodi, Fire TV or DLNA renderer answers at "
            + ip + ". No Google TV or Chromecast answers there either."
    }
}
