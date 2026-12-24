// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation
import Network
import Testing
@testable import FlingKit

/// Fling Agent after ADB went and came back: no failure is remembered, one press connects once (the PC's "no link" for a minute).
@MainActor @Suite struct AgentAgainTests {
    static let ip = "192.0.2.20"

    /// Fling Agent behind `adb forward`: says hello, answers everything, dims.
    final class Agent: @unchecked Sendable {
        let port: Int
        private let listener: NWListener
        private let queue = DispatchQueue(label: "fake-agent")
        private let conns = Locked<[NWConnection]>([])
        let dims = Locked<[Int]>([])

        init() async throws {
            listener = try NWListener(using: localParams(.tcp))
            let queue = self.queue, me = Locked<Agent?>(nil)
            listener.newConnectionHandler = { c in
                c.start(queue: queue)
                c.send(content: Data((#"{"ev":"hello","proto":1,"code":9,"features":["ping","launch","dim"],"perm":{}}"# + "\n").utf8), completion: .idempotent)
                me.get()?.conns.mutate { $0.append(c) }
                me.get()?.read(c)
            }
            port = Int(try await waitForPort(listener, on: queue))
            me.mutate { $0 = self }
        }
        private func read(_ c: NWConnection) {
            c.receive(minimumIncompleteLength: 1, maximumLength: 4096) { data, _, done, error in
                for line in String(decoding: data ?? Data(), as: UTF8.self).split(separator: "\n") {
                    guard let o = TVAgent.object(String(line)), let id = o["id"] as? Int else { continue }
                    if let level = o["level"] as? Int { self.dims.mutate { $0.append(level) } }
                    c.send(content: Data("{\"id\":\(id),\"ok\":true,\"dim\":\(self.dims.get().last ?? 0)}\n".utf8), completion: .idempotent)
                }
                if !done, error == nil { self.read(c) }
            }
        }
        func hangUp() { conns.get().forEach { $0.cancel() }; listener.cancel() }
    }

    final class TV: ProcessRunning, @unchecked Sendable {
        let port = Locked(5555), agent = Locked(0), state = Locked("device"), connects = Locked(0)
        func run(_ executable: String, _ args: [String], timeout: TimeInterval) throws -> ProcessResult {
            let all = args.joined(separator: " "), me = "\(AgentAgainTests.ip):\(port.get())", st = state.get()
            func out(_ s: String, _ e: Int32 = 0) -> ProcessResult { ProcessResult(exitCode: e, stdout: s, stderr: e == 0 ? "" : "error: device not found") }
            if args.first == "connect" || args.contains("connect") { connects.mutate { $0 += 1 }; return out("") }
            if args.contains("devices") { return out("List of devices attached\n" + (st == "gone" ? "" : "\(me)\t\(st)\n")) }
            if args.contains("mdns") { return out(st == "gone" ? "" : "adb-1\t_adb-tls-connect._tcp\t\(me)\n") }
            guard st == "device", all.contains(me) else { return out("", 1) }
            if all.contains("versionCode=") { return out("    versionCode=\(TVAgent.versionCode) minSdk=21\n") }
            if all.contains("forward tcp:0") { return out("\(agent.get())\n") }
            if all.contains("dumpsys media_session") { return out("__UP__\n10.0 1.0\n") }
            return out("")
        }
    }

    private func make(_ tv: TV) async -> (ADBController, TVHelper) {
        let store = MemoryADBPortStore()
        let adb = ADBController(locate: { "/fake/adb" }, makeClient: { ADBClient(executable: $0, runner: tv, store: store, probe: { _, _ in true }) })
        adb.use(ip: Self.ip)
        await adb.connect()
        await adb.settle()
        let d = TVBench.defaults()
        d.set("yes", forKey: TVHelper.consentKey)
        d.set(["192.0.2.20": true, "192.0.2.21": true], forKey: TVHelper.answersKey)      // the person said yes for these TVs
        return (adb, TVHelper(adb: adb, defaults: d, icons: TVIconStore(folder: FakeModule.tempFolder()), resource: { _, _ in nil }))
    }

    @Test func aTileOpensAtOnceWhenADBIsBack() async throws {
        let tv = TV(), agent = try await Agent(), (adb, helper) = await make(tv)
        defer { agent.hangUp() }
        #expect(await helper.launch("com.example.video", name: "Video") == .noAgent)
        await adb.connect()                                   // it dropped and is up again
        await adb.settle()
        tv.agent.mutate { $0 = agent.port }
        #expect(await helper.launch("com.example.video", name: "Video") == .done)
    }
}
