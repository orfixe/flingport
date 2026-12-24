// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation
import Network
import Testing
@testable import FlingKit

/// Port: a TV's WebSocket kept on the Mac's own card past a VPN (TVSocket.swift, LocalNet.bindingCard).
/// The TV is FakeSamsungRemoteServer on 127.0.0.1; no real TV and no real VPN.
struct TVSocketTests {
    private func n(_ s: String) -> UInt32 { LocalNet.number(s)! }

    @Test func aHomeTVIsKeptOnItsCardOnlyWhileATunnelIsUp() {
        let wifi = LocalNet.Card(name: "en0", index: 4, ip: n("192.168.77.245"), mask: n("255.255.255.0"))
        let wired = LocalNet.Card(name: "en7", index: 9, ip: n("10.0.0.5"), mask: n("255.255.255.0"))
        let cards = [wifi, wired]
        let vpn = ["10.8.0.2"]
        #expect(LocalNet.bindingCard(for: "192.168.77.121", cards: cards, tunnels: vpn) == wifi)
        #expect(LocalNet.bindingCard(for: "10.0.0.40", cards: cards, tunnels: vpn) == wired)       // the card of its own network
        #expect(LocalNet.bindingCard(for: "192.168.77.121", cards: cards, tunnels: []) == nil)      // no VPN: nothing changes
    }

    @Test func addressesElsewhereGoTheUsualWay() {
        let wifi = LocalNet.Card(name: "en0", index: 4, ip: n("192.168.77.245"), mask: n("255.255.255.0"))
        let vpn = ["100.101.5.1"]
        for host in ["100.101.5.7",          // Tailscale
                     "10.147.17.20",         // ZeroTier
                     "100.88.1.2",           // NetBird
                     "192.168.9.40",        // another subnet, behind a router
                     "8.8.8.8", "127.0.0.1", "tv.example.com", ""] {
            #expect(LocalNet.bindingCard(for: host, cards: [wifi], tunnels: vpn) == nil, "\(host)")
        }
        // a shared connection's bridge and a tunnel's own network are not the Mac's real cards
        let bridge = LocalNet.Card(name: "bridge100", index: 12, ip: n("192.168.2.1"), mask: n("255.255.255.0"))
        let zt = LocalNet.Card(name: "feth1", index: 14, ip: n("10.147.17.5"), mask: n("255.255.255.0"))
        #expect(LocalNet.bindingCard(for: "192.168.2.7", cards: [bridge], tunnels: vpn) == nil)
        #expect(LocalNet.bindingCard(for: "10.147.17.20", cards: [zt], tunnels: vpn) == nil)
        #expect(LocalNet.bindingCard(for: "192.168.77.121", cards: [], tunnels: vpn) == nil)        // the card is gone
    }

    private func interface(_ pick: @escaping @Sendable (NWInterface) -> Bool) async -> NWInterface? {
        await withCheckedContinuation { (c: CheckedContinuation<NWInterface?, Never>) in
            let monitor = NWPathMonitor()
            let done = Locked(false)
            let finish: @Sendable (NWInterface?) -> Void = { i in
                var first = false
                done.mutate { first = !$0; $0 = true }
                if first { monitor.cancel(); c.resume(returning: i) }
            }
            monitor.pathUpdateHandler = { path in finish(path.availableInterfaces.first(where: pick)) }
            let q = DispatchQueue(label: "test.interfaces")
            monitor.start(queue: q)
            q.asyncAfter(deadline: .now() + 3) { finish(nil) }
        }
    }

    private func loopback() async -> NWInterface? {
        // the loopback is on no path of its own: a connection to 127.0.0.1 names it
        await withCheckedContinuation { (c: CheckedContinuation<NWInterface?, Never>) in
            let l = try? NWListener(using: .tcp, on: TestPort.next())
            guard let l else { c.resume(returning: nil); return }
            let q = DispatchQueue(label: "test.loopback")
            let done = Locked(false)
            let finish: @Sendable (NWInterface?) -> Void = { i in
                var first = false
                done.mutate { first = !$0; $0 = true }
                if first { l.cancel(); c.resume(returning: i) }
            }
            l.newConnectionHandler = { $0.cancel() }
            l.stateUpdateHandler = { st in
                guard case .ready = st, let port = l.port else { return }
                let conn = NWConnection(host: "127.0.0.1", port: port, using: .tcp)
                conn.stateUpdateHandler = { s in
                    if case .ready = s {
                        let i = conn.currentPath?.availableInterfaces.first { $0.type == .loopback }
                        conn.cancel()
                        finish(i)
                    }
                }
                conn.start(queue: q)
            }
            l.start(queue: q)
            q.asyncAfter(deadline: .now() + 3) { finish(nil) }
        }
    }

    /// The first message the fake TV sends, and the way the socket went.
    private func hello(_ socket: TVSocket) async -> String? {
        await withCheckedContinuation { (c: CheckedContinuation<String?, Never>) in
            socket.receive { c.resume(returning: try? $0.get()) }
        }
    }

    @Test func throughTheCardWhenItGetsThere() async throws {
        guard let lo = await loopback() else { return }           // no loopback interface to be had: nothing to check
        let tv = try await FakeSamsungRemoteServer(mode: .allow(token: "t1"))
        defer { tv.stop() }
        let opened = Locked(0)
        let s = TVSocket(url: URL(string: "ws://127.0.0.1:\(tv.port)/api/v2/channels/samsung.remote.control?name=x")!,
                         host: "127.0.0.1", card: lo, onOpen: { opened.mutate { $0 += 1 } })
        s.send("before it opened")                                 // kept, sent once open
        s.resume()
        #expect(await hello(s)?.contains("ms.channel.connect") == true)
        #expect(s.route == .card(lo.name))
        #expect(opened.get() == 1)
        s.send("after")
        for _ in 0..<100 where tv.received.get().count < 2 { try await Task.sleep(for: .milliseconds(20)) }
        #expect(tv.received.get() == ["before it opened", "after"])
        s.cancel()
        let end = await withCheckedContinuation { (c: CheckedContinuation<Bool, Never>) in
            s.receive { if case .failure = $0 { c.resume(returning: true) } else { c.resume(returning: false) } }
        }
        #expect(end)
    }

    /// Another certificate than the one asked for: nothing is sent, and the other way isn't tried.
    @Test func anotherCertificateEndsTheSocketOnBothWays() async throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("fling-pin-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: dir) }
        let one = try await TVCertificate.made(dir, "one"), two = try await TVCertificate.made(dir, "two")
        let lo = await loopback()
        for card in lo == nil ? [nil] : [nil, lo] {
            for (pin, good) in [("", true), (one.pin, true), (two.pin, false)] {
                let tv = try await FakeTLSTV(.samsung, one)
                defer { tv.stop() }
                let s = TVSocket(url: URL(string: "wss://127.0.0.1:\(tv.port)/?token=old-key")!, host: "127.0.0.1", card: card,
                                 automatic: false, pin: pin)
                s.send("secret")
                s.resume()
                #expect((await hello(s) != nil) == good)
                #expect(s.otherCertificate == !good && s.seenPin == one.pin)
                if good { #expect(s.route == (card.map { .card($0.name) } ?? .system)) } else {
                    try await Task.sleep(for: .milliseconds(300))
                    #expect(tv.heard.get().isEmpty)
                }
                s.cancel()
            }
        }
    }

    @Test func theUsualWayWhenTheCardDoesNotGetThere() async throws {
        // a real card can't reach this Mac's 127.0.0.1: the socket must still open, the system's way
        guard let card = await interface({ $0.type != .loopback }) else { return }
        let tv = try await FakeSamsungRemoteServer(mode: .allow(token: nil))
        defer { tv.stop() }
        let opened = Locked(0)
        let s = TVSocket(url: URL(string: "ws://127.0.0.1:\(tv.port)/")!, host: "127.0.0.1", card: card,
                         cardWait: 1, onOpen: { opened.mutate { $0 += 1 } })
        s.send("kept across the change of way")
        s.resume()
        #expect(await hello(s)?.contains("ms.channel.connect") == true)
        #expect(s.route == .system)
        #expect(opened.get() == 1)                                 // opened once, not once per way
        for _ in 0..<100 where tv.received.get().isEmpty { try await Task.sleep(for: .milliseconds(20)) }
        #expect(tv.received.get() == ["kept across the change of way"])   // and sent once
        s.cancel()
    }

    @Test func noCardNoChange() async throws {
        let tv = try await FakeSamsungRemoteServer(mode: .allow(token: nil))
        defer { tv.stop() }
        let s = TVSocket(url: URL(string: "ws://127.0.0.1:\(tv.port)/")!, host: "127.0.0.1")
        s.resume()
        #expect(await hello(s)?.contains("ms.channel.connect") == true)
        #expect(s.route == .system)
        s.cancel()
    }

    @Test func aTVGoneSilentIsNoticedOnlyIfItEverAnsweredAPing() {
        var p = TVSocket.Pulse()
        for _ in 0..<20 { let there = p.beat(); #expect(there) }                      // never answered one: left alone
        p.spoke()
        #expect(p.unanswered == nil)                               // words alone don't promise an answer to a ping
        p.answered()
        for _ in 0..<3 { let there = p.beat(); #expect(there) }
        p.spoke()                                                  // any word counts from then on
        for _ in 0..<3 { let there = p.beat(); #expect(there) }
        let there = p.beat()
        #expect(!there)
    }

    /// Whether the socket is still open after `seconds` (its next receive hasn't failed).
    private func stays(_ s: TVSocket, seconds: Double) async throws -> Bool {
        let ended = Locked(false)
        s.receive { if case .failure = $0 { ended.mutate { $0 = true } } }
        try await Task.sleep(for: .seconds(seconds))
        return !ended.get()
    }

    @Test func pingsKeepALivingLinkOnBothWays() async throws {
        let lo = await loopback()
        for card in [nil, lo] {
            let tv = try await FakeSamsungRemoteServer(mode: .allow(token: nil))
            defer { tv.stop() }
            let s = TVSocket(url: URL(string: "ws://127.0.0.1:\(tv.port)/")!, host: "127.0.0.1", card: card, beatEvery: 0.1)
            s.resume()
            #expect(await hello(s)?.contains("ms.channel.connect") == true)
            #expect(try await stays(s, seconds: 1.5))              // some fifteen pings, each answered
            #expect(s.pulseForTests.unanswered != nil)             // and the answers did arrive
            #expect(tv.received.get().isEmpty)                     // a ping is no message to the TV
            s.cancel()
        }
    }

    /// A TV whose Wi-Fi drops: it answers pings, then nothing at all, and the connection isn't closed.
    @Test func aTVGoneSilentEndsTheSocketOnBothWays() async throws {
        let lo = await loopback()
        for card in [nil, lo] {
            let tv = try await FakeFadingTV()
            defer { tv.stop() }
            let beat = 0.3
            let s = TVSocket(url: URL(string: "ws://127.0.0.1:\(tv.port)/")!, host: "127.0.0.1", card: card, beatEvery: beat)
            let ended = Locked<ContinuousClock.Instant?>(nil)
            s.receive { if case .failure = $0 { ended.mutate { $0 = .now } } }
            s.resume()
            for _ in 0..<250 where s.pulseForTests.unanswered == nil { try await Task.sleep(for: .milliseconds(20)) }
            #expect(s.pulseForTests.unanswered != nil)             // it answered: the count is on
            #expect(ended.get() == nil)
            tv.answers.mutate { $0 = false }
            let silent = ContinuousClock.now
            for _ in 0..<500 where ended.get() == nil { try await Task.sleep(for: .milliseconds(20)) }
            let end = try #require(ended.get())
            // three pings unanswered, gone at the fourth beat (the first may be up to one beat away)
            #expect(end - silent > .seconds(beat * 2))
            #expect(end - silent < .seconds(beat * 4 + 2))         // 2 s to spare for a busy Mac
            let pings = tv.pings.get()
            try await Task.sleep(for: .seconds(beat * 3))
            #expect(tv.pings.get() == pings)                       // no ping after the end
        }
    }

    @Test func aTVThatNeverAnswersAPingIsLeftAloneAndCancelStopsThePings() async throws {
        let lo = await loopback()
        for card in [nil, lo] {
            let tv = try await FakeFadingTV(answers: false)
            defer { tv.stop() }
            let s = TVSocket(url: URL(string: "ws://127.0.0.1:\(tv.port)/")!, host: "127.0.0.1", card: card, beatEvery: 0.1)
            s.resume()
            #expect(try await stays(s, seconds: 1.5))
            #expect(s.pulseForTests.unanswered == nil)
            #expect(tv.pings.get() > 4)                            // more than a TV that had answered would get
            s.cancel()                                             // with every ping still waiting for its answer
            try await Task.sleep(for: .milliseconds(200))
            let pings = tv.pings.get()
            try await Task.sleep(for: .milliseconds(500))
            #expect(tv.pings.get() == pings)
        }
    }

    /// A TV that skipped a ping: Network.framework gives its next answers to the wrong pings. Then it can't be told,
    /// and never "the key didn't arrive".
    @Test func aSkippedPingIsNoLostKeyOnBothWays() async throws {
        let lo = await loopback()
        for card in [nil, lo] {
            let tv = try await FakeFadingTV(answers: false)
            defer { tv.stop() }
            let s = TVSocket(url: URL(string: "ws://127.0.0.1:\(tv.port)/")!, host: "127.0.0.1", card: card, beatEvery: 2)
            defer { s.cancel() }
            s.resume()
            for _ in 0..<500 where tv.pings.get() == 0 { try await Task.sleep(for: .milliseconds(20)) }
            try await Task.sleep(for: .milliseconds(200))          // the first one is skipped by now
            tv.answers.mutate { $0 = true }
            for _ in 0..<500 where s.pulseForTests.unanswered == nil { try await Task.sleep(for: .milliseconds(20)) }
            s.send("key")
            let there = await s.arrived(within: 0.7)               // before the next beat's answer could stand in
            #expect(there != false)
        }
    }

    /// The TV's answer to a ping sent after a key says that the key is there (mini apps, KeyWentTests).
    @Test func whatWasSentArrivedOnceTheTVAnswersThePingAfterItOnBothWays() async throws {
        let lo = await loopback()
        for card in [nil, lo] {
            let tv = try await FakeFadingTV(answers: false)
            defer { tv.stop() }
            let s = TVSocket(url: URL(string: "ws://127.0.0.1:\(tv.port)/")!, host: "127.0.0.1", card: card, beatEvery: 0.5)
            let early = await s.arrived(within: 1)
            #expect(early == false)                                // not open yet
            s.resume()
            for _ in 0..<250 where s.route == nil { try await Task.sleep(for: .milliseconds(20)) }
            let unknown = await s.arrived(within: 1)
            #expect(unknown == nil)                                // no ping answered yet: it can't be told
            tv.answers.mutate { $0 = true }
            for _ in 0..<250 where s.pulseForTests.unanswered == nil { try await Task.sleep(for: .milliseconds(20)) }
            s.send("key")
            let there = await s.arrived(within: 3)
            #expect(there == true)
            tv.answers.mutate { $0 = false }
            let start = ContinuousClock.now
            let late = await s.arrived(within: 0.3)
            #expect(late == false)
            async let last = s.arrived(within: 30)
            try await Task.sleep(for: .milliseconds(100))
            s.cancel()                                             // the end of the socket answers whoever waits
            let closed = await last
            #expect(closed == false)
            #expect(ContinuousClock.now - start < .seconds(10))
        }
    }

    /// The first ping goes as the socket opens, not `beatEvery` later: a key given right after connecting can be asked about.
    @Test func aFreshSocketSoonKnowsWhetherTheTVAnswersOnBothWays() async throws {
        let lo = await loopback()
        for card in [nil, lo] {
            for answers in [true, false] {
                let tv = try await FakeFadingTV(answers: answers)
                defer { tv.stop() }
                let s = TVSocket(url: URL(string: "ws://127.0.0.1:\(tv.port)/")!, host: "127.0.0.1", card: card, beatEvery: 60)
                s.resume()
                for _ in 0..<250 where tv.pings.get() == 0 { try await Task.sleep(for: .milliseconds(20)) }
                #expect(tv.pings.get() == 1)
                if answers {
                    for _ in 0..<250 where s.pulseForTests.unanswered == nil { try await Task.sleep(for: .milliseconds(20)) }
                    let there = await s.arrived(within: 3)
                    #expect(there == true)
                } else {
                    let unknown = await s.arrived(within: 0.3)
                    #expect(unknown == nil)                        // not "it didn't arrive"
                    #expect(try await stays(s, seconds: 0.5))
                }
                s.cancel()
            }
        }
    }

    @Test func aTVThatIsNotThereFailsOnceOnBothWays() async throws {
        guard let card = await interface({ $0.type != .loopback }) else { return }
        // a port nothing listens on
        let l = try NWListener(using: .tcp, on: TestPort.next())
        let q = DispatchQueue(label: "test.port")
        let port = await withCheckedContinuation { (c: CheckedContinuation<UInt16, Never>) in
            let done = Locked(false)
            let finish: @Sendable (UInt16) -> Void = { p in
                var first = false
                done.mutate { first = !$0; $0 = true }
                if first { c.resume(returning: p) }
            }
            l.newConnectionHandler = { $0.cancel() }
            l.stateUpdateHandler = { st in
                switch st {
                case .ready: finish(l.port?.rawValue ?? 9)
                case .failed: finish(9)
                default: break
                }
            }
            l.start(queue: q)
            q.asyncAfter(deadline: .now() + 3) { finish(9) }
        }
        l.cancel()
        try await Task.sleep(for: .milliseconds(100))
        let s = TVSocket(url: URL(string: "ws://127.0.0.1:\(port)/")!, host: "127.0.0.1", card: card, cardWait: 1)
        s.resume()
        #expect(await hello(s) == nil)
        #expect(s.route == nil)
    }
}

/// What FlingPort only starts (catt, adb, scrcpy) goes the system's way: behind a VPN that has the
/// home network the line names the VPN, when the TV itself answers on the Mac's own card.
@MainActor @Suite struct VPNHidesTests {
    @Test func aStartedProgramsFailureNamesTheVPNOnlyWhenTheTVAnswers() async {
        let runner = SilentRunner()
        let tv = DeviceInfo(ip: "192.0.2.20", name: "TV", model: "Chromecast")
        for (vpn, online) in [(true, true), (true, false), (false, true)] {
            let state = AppState(catt: CattClient(executable: "/usr/bin/catt", runner: runner), browsers: BrowserReader(runner: runner))
            state.vpnTakes = { _ in vpn }
            state.reach = { _, _ in online }
            state.devices = [tv]
            state.selectedDevice = tv
            await state.checkOnline(force: true)
            await state.checkOnline(force: true)                 // "offline" is said after two failures
            let hides = vpn && online
            #expect(state.vpnHides(tv.ip) == hides)
            #expect(state.throughVPN("catt: no answer", ip: tv.ip) == (hides ? TVFindText.vpnBlocks : "catt: no answer"))
            #expect(state.throughVPN(nil, ip: tv.ip) == nil)     // what worked stays without a line
        }
    }

    @Test func adbBehindAVPNIsNotDebuggingOff() async {
        for vpn in [true, false] {
            let r = ADBScriptRunner()
            let c = ADBController(locate: { "/opt/homebrew/bin/adb" },
                                  makeClient: { ADBClient(executable: $0, runner: r, store: MemoryADBPortStore(), probe: { _, _ in false }) })
            c.vpnHides = { _, _ in vpn }
            c.use(ip: "192.0.2.20")
            await c.connect()
            if vpn {
                #expect(c.link == .failed(TVFindText.vpnBlocks))
                #expect(c.message == TVFindText.vpnBlocks)
            } else {
                #expect(c.link == .debuggingOff)
                #expect(c.message != TVFindText.vpnBlocks)
            }
            c.shutdown()
        }
    }
}
