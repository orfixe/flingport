import Foundation
import Network
import Testing
@testable import FlingKit

/// This Mac as a gateway to the TV (PC fling_gateway.py), on 127.0.0.1: a fake TV echoes back.
@Suite(.serialized) struct TailnetGatewayTests {
    private let queue = DispatchQueue(label: "gateway-tests")

    private func until(_ timeout: TimeInterval = 5, _ cond: () -> Bool) async -> Bool {
        let end = Date().addingTimeInterval(timeout)
        while Date() < end { if cond() { return true }; try? await Task.sleep(nanoseconds: 20_000_000) }
        return cond()
    }

    /// A "TV" that echoes what it gets, on a free port.
    private func echoTV() async throws -> (NWListener, UInt16) {
        let params = NWParameters.tcp
        params.requiredLocalEndpoint = .hostPort(host: "127.0.0.1", port: TestPort.next())
        let l = try NWListener(using: params)
        let q = queue
        l.newConnectionHandler = { c in
            func echo() {
                c.receive(minimumIncompleteLength: 1, maximumLength: 65536) { d, _, done, _ in
                    if let d, !d.isEmpty { c.send(content: d, completion: .contentProcessed { _ in echo() }) }
                    else if done { c.cancel() } else { echo() }
                }
            }
            c.start(queue: q); echo()
        }
        let port = Locked<UInt16>(0)
        l.stateUpdateHandler = { if case .ready = $0 { port.mutate { $0 = l.port?.rawValue ?? 0 } } }
        l.start(queue: queue)
        #expect(await until { port.get() != 0 })
        return (l, port.get())
    }

    /// A port nothing listens on now.
    private func freePort() async throws -> UInt16 {
        let params = NWParameters.tcp
        params.requiredLocalEndpoint = .hostPort(host: "127.0.0.1", port: TestPort.next())
        let l = try NWListener(using: params)
        l.newConnectionHandler = { $0.cancel() }      // NWListener won't start without one
        let port = Locked<UInt16>(0)
        l.stateUpdateHandler = { if case .ready = $0 { port.mutate { $0 = l.port?.rawValue ?? 0 } } }
        l.start(queue: queue)
        _ = await until { port.get() != 0 }
        l.cancel()
        try await Task.sleep(nanoseconds: 100_000_000)
        return port.get()
    }

    /// Sends `text` to 127.0.0.1:port and returns what comes back ("" when the gateway hangs up).
    private func talk(_ port: UInt16, _ text: String) async -> String {
        let c = NWConnection(host: "127.0.0.1", port: NWEndpoint.Port(rawValue: port)!, using: .tcp)
        let got = Locked("")
        let over = Locked(false)
        c.stateUpdateHandler = { st in
            if case .ready = st {
                c.send(content: Data(text.utf8), completion: .contentProcessed { _ in })
                c.receive(minimumIncompleteLength: 1, maximumLength: 65536) { d, _, _, _ in
                    got.mutate { $0 = String(decoding: d ?? Data(), as: UTF8.self) }
                    over.mutate { $0 = true }
                }
            }
            if case .failed = st { over.mutate { $0 = true } }
            if case .cancelled = st { over.mutate { $0 = true } }
        }
        c.start(queue: queue)
        _ = await until(3) { over.get() }
        c.cancel()
        return got.get()
    }

    @Test func passesBytesToTheTVAndBack() async throws {
        let (tv, tvPort) = try await echoTV()
        defer { tv.cancel() }
        let listen = try await freePort()
        let gw = TailnetGateway(allow: { _ in true })
        defer { gw.stop() }
        gw.apply(host: "127.0.0.1", targets: [GatewayTarget(ip: "127.0.0.1", name: "TV",
                                                            ports: [GatewayPort("ADB", listen: listen, tv: tvPort)])])
        #expect(gw.snapshot().host == "127.0.0.1")
        #expect(await talk(listen, "key 21") == "key 21")
        #expect(await until { gw.snapshot().lines.first?.total == 1 })
    }

    @Test func onlyTheTailnetMayConnect() async throws {
        let (tv, tvPort) = try await echoTV()
        defer { tv.cancel() }
        let listen = try await freePort()
        let gw = TailnetGateway()                    // the real rule: 127.0.0.1 isn't a tailnet address
        defer { gw.stop() }
        gw.apply(host: "127.0.0.1", targets: [GatewayTarget(ip: "127.0.0.1", name: "TV",
                                                            ports: [GatewayPort("ADB", listen: listen, tv: tvPort)])])
        #expect(await talk(listen, "key 21") == "")
        #expect(gw.snapshot().lines.first?.total == 0)
    }

    @Test func twoTVsOnOnePortAreReportedNotShared() {
        let gw = TailnetGateway(allow: { _ in true })
        defer { gw.stop() }
        gw.apply(host: "127.0.0.1", targets: [.of(ip: "192.0.2.20", name: "Living room", kind: .fireTV),
                                              .of(ip: "192.0.2.21", name: "Bedroom", kind: .androidTV)])
        let s = gw.snapshot()
        #expect(s.clashes == [.init(tvIP: "192.0.2.21", port: 5555, other: "Living room")])
        #expect(s.lines.first { $0.port == 5555 }?.tvIP == "192.0.2.20")
        #expect(s.lines.contains { $0.port == 6466 && $0.tvIP == "192.0.2.21" })
    }

    @Test func noAddressNoListening() {
        let gw = TailnetGateway(allow: { _ in true })
        gw.apply(host: "", targets: [.of(ip: "192.0.2.20", name: "TV", kind: .roku)])
        #expect(gw.snapshot() == GatewaySnapshot())
    }

    @Test func aTakenPortSaysSo() async throws {
        let (tv, tvPort) = try await echoTV()
        defer { tv.cancel() }
        let gw = TailnetGateway(allow: { _ in true })
        defer { gw.stop() }
        gw.apply(host: "127.0.0.1", targets: [GatewayTarget(ip: "127.0.0.1", name: "TV",
                                                            ports: [GatewayPort("ADB", listen: tvPort, tv: tvPort)])])
        #expect(await until { !(gw.snapshot().lines.first?.error ?? "").isEmpty })
        #expect(gw.snapshot().lines.first?.error == "the port is taken by another program")
    }

    /// The port was busy when the gateway started; freed, the next check makes the forward anew.
    @Test func aForwardThatFailedIsMadeAnewAtTheNextCheck() async throws {
        let (tv, tvPort) = try await echoTV()
        defer { tv.cancel() }
        let (busy, listen) = try await echoTV()                 // another program on the gateway's port
        let gw = TailnetGateway(allow: { _ in true })
        defer { gw.stop() }
        let targets = [GatewayTarget(ip: "127.0.0.1", name: "TV", ports: [GatewayPort("ADB", listen: listen, tv: tvPort)])]
        gw.apply(host: "127.0.0.1", targets: targets)
        #expect(await until { !(gw.snapshot().lines.first?.error ?? "").isEmpty })
        gw.apply(host: "127.0.0.1", targets: targets)           // still busy: still said
        #expect(await until { !(gw.snapshot().lines.first?.error ?? "").isEmpty })
        busy.cancel()
        try await Task.sleep(nanoseconds: 200_000_000)
        gw.apply(host: "127.0.0.1", targets: targets)
        #expect(await until { gw.snapshot().lines.first?.error == "" })
        #expect(await talk(listen, "key 22") == "key 22")
    }

    /// An address the Mac doesn't have (the tunnel is down): shown as an error, not as working.
    @Test func anAddressTheMacDoesNotHaveIsAnError() async throws {
        let listen = try await freePort()
        let gw = TailnetGateway(allow: { _ in true })
        defer { gw.stop() }
        gw.apply(host: "192.0.2.77", targets: [GatewayTarget(ip: "127.0.0.1", name: "TV",
                                                             ports: [GatewayPort("ADB", listen: listen, tv: 9)])])
        #expect(await until { !(gw.snapshot().lines.first?.error ?? "").isEmpty })
    }

    @Test func standardPortsAsOnThePC() {
        #expect(GatewayPorts.ports(.androidTV).map(\.listen) == [5555, 6466, 6467, 8009, 8008])
        #expect(GatewayPorts.ports(.samsung).map(\.listen) == [8001, 8002, 9197])
        #expect(GatewayPorts.ports(.webos).map(\.listen) == [3000, 3001])
    }
}
