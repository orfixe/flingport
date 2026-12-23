// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Testing
@testable import FlingKit

private let demoToken = "demo.token-for-tests_0123456789"
private let hallway = "climate.demo_hallway"

/// A fake Home Assistant on 127.0.0.1 (FakeHTTPServer of SamsungSimulators), with the answers of
/// desktop/tests/fake_ha.py.
private final class FakeHA: @unchecked Sendable {
    struct State {
        var entities: [String: [String: Any]] = [:]
        var unit = "°C"
        var status = 0             // answer everything with this
        var serviceStatus = 0
        var lag = false            // services run, the state stays as it was
        var running: String?       // /api/config's "state"; nil: a version without it
        var hangsUp = false        // the port is open, nobody is behind it yet (Docker)
        var broken: Set<String> = []        // entities that answer 500
    }
    let state: Locked<State>
    let server: FakeHTTPServer
    var url: String { "http://127.0.0.1:\(server.port)" }

    init(_ entities: [[String: Any]], unit: String = "°C") async throws {
        var s = State()
        for e in entities { s.entities[e["entity_id"] as? String ?? ""] = e }
        s.unit = unit
        let state = Locked(s)
        self.state = state
        server = try await FakeHTTPServer { req in
            let now = state.get()
            if now.hangsUp { return (0, "") }
            if now.status != 0 { return (now.status, "{}") }
            if req.headers["authorization"] != "Bearer " + demoToken { return (401, "401: Unauthorized") }
            return FakeHA.answer(state, req)
        }
    }

    private static func text(_ o: Any) -> String {
        String(decoding: (try? JSONSerialization.data(withJSONObject: o)) ?? Data(), as: UTF8.self)
    }

    private static func answer(_ state: Locked<State>, _ req: FakeHTTPServer.Request) -> (Int, String) {
        let now = state.get()
        if req.path == "/api/config" {
            var c: [String: Any] = ["unit_system": ["temperature": now.unit]]
            c["state"] = now.running
            return (200, text(c))
        }
        if req.path == "/api/states" { return (200, text(Array(now.entities.values))) }
        if req.path.hasPrefix("/api/states/") {
            if now.broken.contains(String(req.path.dropFirst("/api/states/".count))) { return (500, "{}") }
            guard let e = now.entities[String(req.path.dropFirst("/api/states/".count))] else { return (404, "{}") }
            return (200, text(e))
        }
        guard req.method == "POST", req.path.hasPrefix("/api/services/climate/") else { return (404, "{}") }
        if now.serviceStatus != 0 { return (now.serviceStatus, "{}") }
        guard let body = (try? JSONSerialization.jsonObject(with: Data(req.body.utf8))) as? [String: Any],
              let id = body["entity_id"] as? String, !now.lag else { return (200, "[]") }
        state.mutate { s in
            guard var e = s.entities[id], var a = e["attributes"] as? [String: Any] else { return }
            for k in ["temperature", "target_temp_low", "target_temp_high"] where body[k] != nil { a[k] = body[k] }
            e["attributes"] = a
            if let m = body["hvac_mode"] { e["state"] = m }
            s.entities[id] = e
        }
        return (200, "[]")
    }

    func put(_ key: String, _ value: Any) {
        state.mutate { s in
            var a = s.entities[hallway]?["attributes"] as? [String: Any] ?? [:]
            a[key] = value
            s.entities[hallway]?["attributes"] = a
        }
    }

    /// The bodies of the service calls.
    var sent: [[String: Any]] {
        server.requests.get().filter { $0.method == "POST" }
            .compactMap { (try? JSONSerialization.jsonObject(with: Data($0.body.utf8))) as? [String: Any] }
    }
    var count: Int { server.requests.get().count }
}

private func ecobee(_ mode: String = "heat", _ more: [String: Any] = [:]) -> [String: Any] {
    var a: [String: Any] = ["hvac_modes": ["off", "heat", "cool", "heat_cool"], "temperature_unit": "°C", "min_temp": 7.2,
                            "max_temp": 33.3, "current_temperature": 21.8, "temperature": 22.2, "current_humidity": 34,
                            "supported_features": 391, "friendly_name": "Demo hallway"]
    for (k, v) in more { a[k] = v }
    return ["entity_id": hallway, "state": mode, "attributes": a]
}

private func sensor(_ id: String, _ kind: String, _ value: String, _ unit: String) -> [String: Any] {
    let a = ["device_class": kind, "unit_of_measurement": unit, "friendly_name": "Demo shelf"]
    return ["entity_id": id, "state": value, "attributes": a]
}

private func client(_ ha: FakeHA, token: String = demoToken, temperature: String = "", humidity: String = "",
                    timeout: TimeInterval = 5) throws -> HomeAssistant {
    try HomeAssistant(url: ha.url, token: token, thermostats: [ClimateChoice(entity: hallway, name: "Demo hallway")],
                      temperature: temperature, humidity: humidity, timeout: timeout)
}

private func makeHub(_ provider: ClimateProvider, gap: Double = 0.2) -> ClimateHub {
    var t = ClimateHub.Times()
    t.gap = gap
    return ClimateHub(times: t, load: { provider })
}

private func code(_ body: () async throws -> Void) async -> ClimateError.Code? {
    do {
        try await body()
        return nil
    } catch {
        return (error as? ClimateError)?.code
    }
}

private func urlCode(_ text: String) -> ClimateError.Code? {
    do {
        _ = try ClimateProto.cleanURL(text)
        return nil
    } catch {
        return (error as? ClimateError)?.code
    }
}

@Suite struct ClimateProtoTests {
    @Test func addresses() throws {
        #expect(try ClimateProto.cleanURL(" homeassistant.local:8123/lovelace/0 ") == "http://homeassistant.local:8123")
        #expect(try ClimateProto.cleanURL("192.168.1.5:8123") == "http://192.168.1.5:8123")
        #expect(try ClimateProto.cleanURL("ha.example.com") == "https://ha.example.com")
        #expect(try ClimateProto.cleanURL("https://ha.example.com:8443/") == "https://ha.example.com:8443")
        #expect(try ClimateProto.cleanURL("http://[fd00::5]:8123") == "http://[fd00::5]:8123")
        for bad in ["http://ha.example.com", "http://192.0.2.7:8123", "http://[2001:db8::1]"] {
            #expect(urlCode(bad) == .insecure)
        }
        for bad in ["", "ftp://homeassistant.local", "http://user:pw@homeassistant.local", "a b", "http://", "x\\y"] {
            #expect(urlCode(bad) == .address)
        }
    }

    @Test func homeAddresses() {
        for ip in ["10.1.2.3", "172.31.0.1", "192.168.0.9", "127.0.0.1", "169.254.1.1", "100.64.0.1", "::1", "fe80::1%en0",
                   "fd12::1", "::ffff:192.168.0.1"] {
            #expect(ClimateProto.isHomeIP(ip))
        }
        for ip in ["172.32.0.1", "100.128.0.1", "192.0.2.1", "2001:db8::1", "::ffff:192.0.2.1", "home", ""] {
            #expect(!ClimateProto.isHomeIP(ip))
        }
    }

    @Test func steps() {
        #expect(ClimateProto.clamp(22.3, 7.2, 33.3, 0.5) == 22.5)
        #expect(ClimateProto.clamp(22.25, 7, 35, 0.5) == 22.5)
        #expect(ClimateProto.clamp(99, 7.2, 33.3, 0.5) == 33.3)
        #expect(ClimateProto.clamp(-99, 7.2, 33.3, 0.5) == 7.2)
        #expect(ClimateProto.stepOf(0.1, "C") == 0.5)
        #expect(ClimateProto.stepOf(0.5, "F") == 1)
        #expect(ClimateProto.stepOf(2, "C") == 2)
    }

    @Test func states() {
        let one = ClimateProto.thermostat(ecobee(), unit: "C", now: 5)
        #expect(one.current == 21.8 && one.target == 22.2 && one.low == nil && one.humidity == 34)
        #expect(one.mode == "heat" && one.canSet && one.readAt == 5 && one.step == 0.5)
        #expect(one.id == ClimateProto.sourceID(hallway) && !one.id.contains("hallway"))
        let range = ClimateProto.thermostat(ecobee("heat_cool", ["target_temp_low": 20, "target_temp_high": 24.5]), unit: "C", now: 5)
        #expect(range.target == nil && range.low == 20 && range.high == 24.5)
        let gone = ClimateProto.thermostat(ecobee("unavailable"), unit: "C", now: 5)
        #expect(gone.error == .unavailable && gone.readAt == nil && !gone.canSet)
        #expect(ClimateProto.num(true) == nil)
        #expect(ClimateProto.num("nan") == nil)
        #expect(ClimateProto.num("21.456") == 21.46)
    }

    @Test func anAbsurdNumberDoesNotTakeTheAnswerAway() throws {
        let hall = ecobee("heat", ["current_temperature": "1e308", "temperature": 1e308])
        #expect(WidgetJSON.text(ClimateProto.thermostat(hall, unit: "C", now: 1).json) != nil)
        #expect(WidgetJSON.text(try ShortcutsClimate.parse("{\"current\": 1e308}", id: "c", unit: "C", canSet: false, now: 1).json) != nil)
    }

    @Test func changes() throws {
        #expect(try ClimateChange(json: ["target": 21]) == .target(21))
        #expect(try ClimateChange(json: ["low": 20, "high": 24]) == .range(low: 20, high: 24))
        let wrong: [[String: Any]] = [[:], ["target": "21"], ["target": true], ["low": 20], ["mode": 1], ["target": 20, "mode": "heat"]]
        for w in wrong { #expect(throws: ClimateError(.invalid)) { try ClimateChange(json: w) } }
        let heat = ClimateProto.thermostat(ecobee(), unit: "C", now: 5)
        #expect(try ClimateProto.check(heat, .target(50)) == .target(33.3))
        #expect(throws: ClimateError(.invalid)) { try ClimateProto.check(heat, .range(low: 20, high: 22)) }
        #expect(throws: ClimateError(.invalid)) { try ClimateProto.check(heat, .mode("dance")) }
    }

    @Test func json() throws {
        let d = ClimateSnapshot(configured: true, sources: [ClimateProto.thermostat(ecobee(), unit: "C", now: 5)]).json
        #expect(JSONSerialization.isValidJSONObject(d))
        let s = try #require((d["sources"] as? [[String: Any]])?.first)
        #expect(Set(s.keys) == ["id", "name", "current", "target", "low", "high", "min", "max", "step", "unit", "humidity",
                                "mode", "modes", "canSet", "readAt", "error", "kind"])
        #expect(s["low"] is NSNull)
    }
}

@Suite struct HomeAssistantTests {
    @Test func readsAndChooses() async throws {
        let ha = try await FakeHA([ecobee(), sensor("sensor.demo_t", "temperature", "68", "°F"), sensor("sensor.demo_h", "humidity", "41", "%"),
                                   ["entity_id": "light.demo", "state": "on", "attributes": [String: Any]()]])
        defer { ha.server.stop() }
        let choices = try await client(ha).choices()
        #expect(choices.thermostats == [ClimateChoice(entity: hallway, name: "Demo hallway")])
        #expect(choices.temperature.count == 1 && choices.humidity.count == 1)
        let own = try await client(ha).read(now: 1)
        #expect(own.count == 1 && own[0].current == 21.8)
        let withSensor = try await client(ha, temperature: "sensor.demo_t", humidity: "sensor.demo_h").read(now: 1)
        #expect(withSensor.count == 1 && withSensor[0].current == 20 && withSensor[0].humidity == 41)
    }

    @Test func fahrenheit() async throws {
        var e = ecobee("heat", ["current_temperature": 71, "temperature": 72, "min_temp": 45, "max_temp": 92])
        var a = e["attributes"] as? [String: Any] ?? [:]
        a["temperature_unit"] = nil                       // versions without it: /api/config says
        e["attributes"] = a
        let ha = try await FakeHA([e], unit: "°F")
        defer { ha.server.stop() }
        let s = try await client(ha).read(now: 1)[0]
        #expect(s.unit == "F" && s.target == 72 && s.step == 1)
    }

    @Test func failures() async throws {
        let ha = try await FakeHA([ecobee()])
        defer { ha.server.stop() }
        #expect(await code { _ = try await client(ha, token: "demo.wrong-token").read(now: 1) } == .auth)
        for (status, want) in [(302, ClimateError.Code.redirect), (403, .blocked), (429, .busy), (500, .starting), (503, .starting), (418, .notHA)] {
            ha.state.mutate { $0.status = status }
            #expect(await code { _ = try await client(ha).read(now: 1) } == want)
        }
        ha.state.mutate { $0.status = 0; $0.entities = [:] }
        #expect(try await client(ha).read(now: 1)[0].error == .missing)
        ha.server.delay.mutate { $0 = 2 }
        #expect(await code { _ = try await client(ha, timeout: 0.4).read(now: 1) } == .unreachable)
    }

    /// The name goes out in the Host header, the connection to the address it has.
    @Test func namesAtHome() async throws {
        let ha = try await FakeHA([ecobee()])
        defer { ha.server.stop() }
        let c = try HomeAssistant(url: "http://localhost:\(ha.server.port)", token: demoToken,
                                  thermostats: [ClimateChoice(entity: hallway, name: "")])
        #expect(try await c.read(now: 1)[0].current == 21.8)
    }
}

@Suite struct ClimateHubTests {
    private let id = ClimateProto.sourceID(hallway)

    @Test func readsOnlyWhileOpen() async throws {
        let ha = try await FakeHA([ecobee()])
        defer { ha.server.stop() }
        let hub = makeHub(try client(ha))
        let before = await hub.get()
        #expect(before.configured && before.sources.count == 1 && before.sources[0].readAt == nil)
        #expect(ha.count == 0)
        await hub.opened()
        let s = await hub.get(allowSet: true)
        #expect(s.sources[0].current == 21.8 && s.sources[0].canSet)
        #expect(await hub.snapshot().sources[0].canSet == false)
        _ = await hub.get()
        #expect(ha.count == 1)
        await hub.closed()
    }

    @Test func clampsAndShowsTheNewTarget() async throws {
        let ha = try await FakeHA([ecobee()])
        defer { ha.server.stop() }
        ha.state.mutate { $0.lag = true }
        let hub = makeHub(try client(ha))
        let s = try await hub.set(id, .target(23.3))
        #expect(s.target == 23.5)                         // the thermostat still says 22.2
        #expect(ha.sent.count == 1 && ha.sent[0]["temperature"] as? Double == 23.5)
        #expect(await code { _ = try await hub.set(id, .range(low: 20, high: 22)) } == .invalid)
        #expect(await code { _ = try await hub.set("c000000000000", .target(20)) } == .missing)
    }

    @Test func rangeAndMode() async throws {
        let ha = try await FakeHA([ecobee("heat_cool", ["target_temp_low": 20, "target_temp_high": 24])])
        defer { ha.server.stop() }
        let hub = makeHub(try client(ha))
        let s = try await hub.set(id, .range(low: 19, high: 25))
        #expect(s.low == 19 && s.high == 25)
        let m = try await hub.set(id, .mode("off"))
        #expect(m.mode == "off")
        #expect(ha.sent.last?["hvac_mode"] as? String == "off")
    }

    @Test func quickChangesSendTheLastOne() async throws {
        let ha = try await FakeHA([ecobee()])
        defer { ha.server.stop() }
        let hub = makeHub(try client(ha), gap: 0.6)
        _ = try await hub.set(id, .target(20))
        let id = self.id
        let a = Task { try await hub.set(id, .target(21)) }
        try await Task.sleep(nanoseconds: 100_000_000)
        let b = Task { try await hub.set(id, .target(24)) }
        _ = try await a.value
        #expect(try await b.value.target == 24)
        #expect(ha.sent.compactMap { $0["temperature"] as? Double } == [20, 24])
    }

    @Test func refusedTokenStopsTheRequests() async throws {
        let ha = try await FakeHA([ecobee()])
        defer { ha.server.stop() }
        let hub = makeHub(try client(ha, token: "demo.wrong-token"))
        await hub.opened()
        #expect(await hub.get().sources[0].error == .auth)
        let n = ha.count
        #expect(await code { _ = try await hub.set(id, .target(20)) } != nil)
        _ = await hub.get()
        #expect(ha.count == n)
        await hub.closed()
    }

    @Test func keepsOldValuesWithTheirTime() async throws {
        let ha = try await FakeHA([ecobee()])
        defer { ha.server.stop() }
        let provider = try client(ha)
        var t = ClimateHub.Times()
        t.refresh = 0.05
        t.retry = 0.01
        let hub = ClimateHub(times: t, load: { provider })
        await hub.opened()
        let first = await hub.get().sources[0]
        #expect(first.current == 21.8)
        ha.state.mutate { $0.entities[hallway]?["state"] = "unavailable" }
        try await Task.sleep(nanoseconds: 500_000_000)
        let s = await hub.snapshot(allowSet: true).sources[0]
        #expect(s.error == .unavailable && s.current == 21.8 && !s.canSet)
        await hub.closed()
    }

    @Test func nothingSetUpAndAnUnreadableToken() async {
        let none = await ClimateHub(load: { nil }).get()
        #expect(!none.configured && none.sources.isEmpty)
        let locked = await ClimateHub(load: { throw ClimateError(.locked) }).get()
        #expect(locked.configured && locked.sources[0].error == .locked)
    }
}

// MARK: - a restart, a bad connection, the form

@Suite struct ClimateRestartTests {
    private let id = ClimateProto.sourceID(hallway)

    /// What a real Home Assistant 2026.12 in Docker says while it restarts: hangs up, then knows itself but not its
    /// devices, then is back. The last values stay on the card all the time, and it all comes back by itself.
    @Test func aRestartIsNeitherAnotherServerNorALostThermostat() async throws {
        let ha = try await FakeHA([ecobee()])
        defer { ha.server.stop() }
        ha.state.mutate { $0.running = "RUNNING" }
        let provider = try client(ha)
        var t = ClimateHub.Times()
        t.retry = 0.05
        t.refresh = 0.2
        let hub = ClimateHub(times: t, load: { provider })
        await hub.opened()
        func waits(_ want: ClimateError.Code?) async throws -> ClimateSource {
            for _ in 0..<150 {
                let s = await hub.snapshot().sources[0]
                if s.error == want && s.readAt != nil { return s }
                try await Task.sleep(nanoseconds: 20_000_000)
            }
            return await hub.snapshot().sources[0]
        }
        #expect(try await waits(nil).current == 21.8)
        let all = ha.state.get().entities
        ha.state.mutate { $0.hangsUp = true }
        var s = try await waits(.unreachable)
        #expect(s.error == .unreachable && s.current == 21.8 && s.target == 22.2)
        for state in ["NOT_RUNNING", "STARTING"] {
            ha.state.mutate { $0.hangsUp = false; $0.running = state; $0.entities = [:] }
            let n = ha.count
            for _ in 0..<250 where ha.count < n + 4 { try await Task.sleep(nanoseconds: 20_000_000) }     // two whole readings
            s = try await waits(.starting)
            #expect(s.error == .starting && s.current == 21.8, "\(state)")
            #expect(await code { _ = try await client(ha).choices() } == .starting)
        }
        ha.state.mutate { $0.running = "RUNNING"; $0.entities = all }
        s = try await waits(nil)
        #expect(s.error == nil && s.current == 21.8)
        ha.state.mutate { $0.entities = [:] }                     // up, and really without it
        for _ in 0..<100 where await hub.snapshot().sources[0].error != .missing { try await Task.sleep(nanoseconds: 20_000_000) }
        #expect(await hub.snapshot().sources[0].error == .missing)
        await hub.closed()
    }

    @Test func aChangeWhileItStartsIsNotTheThermostatsRefusal() async throws {
        let ha = try await FakeHA([ecobee()])
        defer { ha.server.stop() }
        ha.state.mutate { $0.serviceStatus = 400; $0.running = "STARTING" }
        #expect(await code { try await client(ha).send(id, .target(20)) } == .starting)
        ha.state.mutate { $0.running = "RUNNING" }
        #expect(await code { try await client(ha).send(id, .target(20)) } == .refused)
    }

    /// Off for a while: 5 s, 10 s, 20 s… between the tries, then every minute; nothing with the panel closed.
    @Test func triesComeSoonerAndThenSlowDown() async throws {
        let ha = try await FakeHA([ecobee()])
        defer { ha.server.stop() }
        ha.state.mutate { $0.status = 503 }                       // not hangsUp: there macOS itself asks a few times
        let provider = try client(ha)
        var t = ClimateHub.Times()
        t.retry = 0.1
        t.refresh = 30
        let hub = ClimateHub(times: t, load: { provider })
        await hub.opened()
        try await Task.sleep(nanoseconds: 1_100_000_000)          // at 0, 0.1, 0.3 and 0.7 s
        #expect((3...5).contains(ha.count), "\(ha.count)")
        ha.state.mutate { $0.status = 0 }
        for _ in 0..<100 where await hub.snapshot().sources[0].current == nil { try await Task.sleep(nanoseconds: 20_000_000) }
        #expect(await hub.snapshot().sources[0].current == 21.8)
        await hub.closed()
        let n = ha.count
        try await Task.sleep(nanoseconds: 300_000_000)
        #expect(ha.count == n)
    }

    @Test func aTokenTakenAgainLetsTheWidgetsAsk() async throws {
        let ha = try await FakeHA([ecobee()])
        defer { ha.server.stop() }
        ha.state.mutate { $0.status = 403 }
        let hub = makeHub(try client(ha))
        await hub.opened()
        #expect(await hub.get().sources[0].error == .blocked)
        ha.state.mutate { $0.status = 0 }
        await hub.tokenWorks()
        #expect(await hub.get().sources[0].current == 21.8)
        await hub.closed()
    }
}

/// Answers when told to.
private actor SlowThermostat: ClimateProvider {
    var source: ClimateSource
    var readFails: ClimateError.Code?, sendFails: ClimateError.Code?
    var lateRead: TimeInterval = 0
    var lags = false                                                       // a new target isn't reported yet
    private(set) var reads = 0
    init() {
        source = ClimateSource(id: "c1", name: "Demo")
        source.current = 21; source.target = 20; source.min = 7; source.max = 35; source.step = 0.5
        source.mode = "heat"; source.modes = ["off", "heat", "cool"]; source.canSet = true
    }
    func with(_ change: @Sendable (isolated SlowThermostat) -> Void) { change(self) }
    nonisolated func blank() -> [ClimateSource] { [ClimateSource(id: "c1", name: "Demo")] }
    func read(now: Int64) async throws -> [ClimateSource] {
        reads += 1
        let fails = readFails
        var s = source
        if lateRead > 0 { try? await Task.sleep(for: .seconds(lateRead)) }
        if let fails { throw ClimateError(fails) }
        s.readAt = now
        return [s]
    }
    func send(_ id: String, _ change: ClimateChange) async throws {
        if case .target(let v) = change, !lags { source.target = v }              // taken, even when the answer is lost
        if case .mode(let m) = change { source.mode = m; source.target = 26 }
        if let sendFails { throw ClimateError(sendFails) }
    }
}

@Suite struct ClimateHubFaultsTests {
    private func hub(_ p: SlowThermostat, refresh: TimeInterval = 60, retry: TimeInterval = 0.05) -> ClimateHub {
        var t = ClimateHub.Times()
        t.refresh = refresh
        t.retry = retry
        t.gap = 0
        return ClimateHub(times: t, load: { p })
    }
    private func until(_ ok: () async -> Bool) async -> Bool {
        for _ in 0..<250 { if await ok() { return true }; try? await Task.sleep(for: .milliseconds(20)) }
        return false
    }

    @Test(arguments: [nil, ClimateError.Code.unreachable]) func aRefusalStaysWhateverWasUnderWay(late: ClimateError.Code?) async throws {
        let p = SlowThermostat()
        let h = hub(p, refresh: 0.1)
        await h.opened()
        #expect(await until { await h.snapshot().sources[0].readAt != nil })
        await p.with { $0.lateRead = 0.5; $0.readFails = late; $0.sendFails = .auth }
        let n = await p.reads
        #expect(await until { await p.reads > n })                 // a reading is under way
        #expect(await code { _ = try await h.set("c1", .target(22)) } == .auth)
        let r = await p.reads
        try await Task.sleep(for: .seconds(0.9))
        #expect(await h.snapshot(allowSet: true).sources[0].error == .auth)
        #expect(await p.reads == r, "a refused token is not sent again")
        await h.closed()
    }

    @Test func aChangeWhoseAnswerWasLostShowsWhatTheThermostatTook() async throws {
        let p = SlowThermostat()
        let h = hub(p)
        await h.opened()
        #expect(await until { await h.snapshot().sources[0].target == 20 })
        await p.with { $0.sendFails = .unreachable }
        #expect(await code { _ = try await h.set("c1", .target(22)) } == .unreachable)
        #expect(await until { await h.snapshot().sources[0].target == 22 })
        await h.closed()
    }

    @Test func aConnectionLostAfterTheSettingsWereSavedIsTriedSoon() async throws {
        let p = SlowThermostat()
        let h = hub(p)
        await h.opened()
        #expect(await until { await h.snapshot().sources[0].readAt != nil })
        await p.with { $0.readFails = .starting }
        await h.reload()
        #expect(await until { await h.snapshot().sources[0].error == .starting })
        await p.with { $0.readFails = nil }
        #expect(await until { await h.snapshot().sources[0].current == 21 })
        await h.closed()
    }

    @Test func forgettingReachesAnOpenPanel() async throws {
        let p = SlowThermostat()
        let there = Locked(true), told = Locked(0)
        let h = ClimateHub(changed: { told.mutate { $0 += 1 } }, load: { there.get() ? p : nil })
        await h.opened()
        #expect(await until { told.get() > 0 })
        let n = told.get()
        there.mutate { $0 = false }
        await h.reload()
        #expect(told.get() > n)
        #expect(await h.snapshot().configured == false)
        await h.closed()
    }

    @Test func aNewModeShowsItsOwnTarget() async throws {
        let p = SlowThermostat()
        let h = hub(p)
        await h.opened()
        #expect(await until { await h.snapshot().sources[0].readAt != nil })
        await p.with { $0.lags = true }
        #expect(try await h.set("c1", .target(22)).target == 22)
        #expect(try await h.set("c1", .mode("cool")).target == 26)
        await h.closed()
    }
}

@Suite struct TemplateTests {
    @Test func aNameWithBracesStaysAsItIs() {
        for _ in 0..<20 { #expect(Template.fill("{name} volume: {n}%", ["name": "Box {n}", "n": "60"]) == "Box {n} volume: 60%") }
        #expect(Template.fill("{x} {", ["n": "1"]) == "{x} {")
    }
}

@Suite struct ClimateSourcesTests {
    /// The humidity's sensor is gone or broken: the temperature goes on, without an error of its own.
    @Test func aLostHumidityDoesNotFreezeTheTemperature() async throws {
        let ha = try await FakeHA([ecobee(), sensor("sensor.demo_t", "temperature", "20.5", "\u{2103}"), sensor("sensor.demo_h", "humidity", "unavailable", "%")])
        defer { ha.server.stop() }
        for broken in [false, true] {
            if broken { ha.state.mutate { $0.broken = ["sensor.demo_h"] } }
            let alone = try HomeAssistant(url: ha.url, token: demoToken, temperature: "sensor.demo_t", humidity: "sensor.demo_h")
            let s = try await alone.read(now: 7)[0]
            #expect(s.current == 20.5 && s.error == nil && s.readAt == 7 && s.humidity == nil && s.kind == .sensor)
            let one = try await client(ha, humidity: "sensor.demo_h").read(now: 7)[0]
            #expect(one.current == 21.8 && one.error == nil && one.kind == .thermostat)
        }
        let only = try HomeAssistant(url: ha.url, token: demoToken, humidity: "sensor.demo_h")
        #expect(only.blank()[0].kind == .sensor)
        ha.state.mutate { $0.broken = [] }
        #expect(try await only.read(now: 7)[0].error == .unavailable)
    }

    @Test func oneCharacterDegrees() {
        #expect(ClimateProto.unitOf("\u{2103}") == "C" && ClimateProto.unitOf("\u{2109}") == "F")
    }

    @Test func whatAShortcutIs() throws {
        #expect(try ShortcutsClimate(read: "Room").blank()[0].kind == .sensor)
        #expect(try ShortcutsClimate(read: "Room", set: "Set").blank()[0].kind == .thermostat)
        #expect(try ShortcutsClimate.parse("21", id: "c1", unit: "C", canSet: true, now: 1).kind == .sensor)
        #expect(try ShortcutsClimate.parse("{\"current\": 21, \"target\": 22}", id: "c1", unit: "C", canSet: true, now: 1).kind == .thermostat)
    }

    /// Quick "+" and "−" while the thermostat lags behind: never a step back to an old answer.
    @Test func quickTapsNeverJumpBack() async throws {
        let ha = try await FakeHA([ecobee("heat_cool", ["target_temp_low": 20, "target_temp_high": 24])])
        defer { ha.server.stop() }
        ha.state.mutate { $0.lag = true }
        let id = ClimateProto.sourceID(hallway)
        let hub = makeHub(try client(ha), gap: 0.1)
        for (low, high) in [(20.5, 24.0), (21, 24), (21, 23.5)] {
            let s = try await hub.set(id, .range(low: low, high: high))
            #expect(s.low == low && s.high == high)
            #expect(await hub.snapshot().sources[0].low == low)
        }
        #expect(await code { _ = try await hub.set(id, .range(low: 24, high: 21)) } == .invalid)
        #expect(await code { _ = try await hub.set(id, .target(21)) } == .invalid)
    }
}

@Suite struct ClimateFormTests {
    @Test func whereAnAddressWithoutAPortMayBe() throws {
        #expect(try ClimateProto.places("homeassistant.local") == ["http://homeassistant.local:8123", "http://homeassistant.local"])
        #expect(try ClimateProto.places("http://192.168.1.5/lovelace") == ["http://192.168.1.5:8123", "http://192.168.1.5"])
        #expect(try ClimateProto.places("http://[fd00::5]") == ["http://[fd00::5]:8123", "http://[fd00::5]"])
        #expect(try ClimateProto.places("ha.example.com") == ["https://ha.example.com", "https://ha.example.com:8123"])
        #expect(try ClimateProto.places("https://homeassistant.local") == ["https://homeassistant.local", "https://homeassistant.local:8123"])
        #expect(try ClimateProto.places("192.168.1.5:80") == ["http://192.168.1.5:80"])
        #expect(try ClimateProto.places("192.168.1.5:8123") == ["http://192.168.1.5:8123"])
    }

    @Test func theAddressThatAnsweredIsTheOneToKeep() async throws {
        let ha = try await FakeHA([ecobee(), sensor("sensor.demo_t", "temperature", "68", "°F"), sensor("sensor.demo_h", "humidity", "unavailable", "%")])
        defer { ha.server.stop() }
        let port = Int(ha.server.port)
        let (url, c) = try await HomeAssistant.find("127.0.0.1", token: demoToken, usual: port, timeout: 3)
        #expect(url == ha.url && c.thermostats.count == 1 && c.sensors == 2)
        #expect(c.now[hallway] == .init(value: 21.8, unit: "C"))
        #expect(c.now["sensor.demo_t"] == .init(value: 20, unit: "C"))
        #expect(c.now["sensor.demo_h"] == .init(value: nil, unit: "%", silent: true))
        // it is there: its own refusal is the answer, and no second place sees the token
        let n = ha.count
        #expect(await code { _ = try await HomeAssistant.find("127.0.0.1", token: "demo.wrong-token", usual: port, timeout: 3) } == .auth)
        #expect(ha.count == n + 1)
        #expect(await code { _ = try await HomeAssistant.find("http://127.0.0.1:1", token: demoToken, timeout: 3) } == .unreachable)
    }

    /// Neither the address nor the token is in what an error says.
    @Test func errorsKeepTheAddressAndTheTokenToThemselves() async throws {
        do {
            _ = try await HomeAssistant.find("http://127.0.0.1:1", token: demoToken, timeout: 3)
            Issue.record("it answered")
        } catch {
            for text in ["\(error)", String(reflecting: error), error.localizedDescription] {
                #expect(!text.contains(demoToken) && !text.contains("127.0.0.1"), "\(text)")
            }
        }
    }
}

// MARK: - the widgets

@MainActor
@Suite struct ClimateWidgetTests {
    private let id = ClimateProto.sourceID(hallway)
    private let root = FakeModule.tempFolder()

    private func bridge(_ p: Set<WidgetPermission>, _ provider: WidgetProvider) -> WidgetBridge {
        let w = InstalledWidget(module: "MMM-Demo", version: "1", permissions: p, needsServer: false, hosts: [],
                                config: "{}", height: 0, enabled: true)
        let b = WidgetBridge(widget: w, store: WidgetKV(file: root.appendingPathComponent("store.json")), tv: nil,
                             provider: { $0 == "climate" ? provider : nil })
        b.active = true
        return b
    }

    private func object(_ r: WidgetBridge.Reply) -> [String: Any] {
        guard case .json(let text) = r else { return [:] }
        return WidgetJSON.object(text) ?? [:]
    }

    private func first(_ r: WidgetBridge.Reply) -> [String: Any] {
        (object(r)["sources"] as? [[String: Any]])?.first ?? [:]
    }

    @Test func getNeedsClimateSetToChange() async throws {
        let ha = try await FakeHA([ecobee()])
        defer { ha.server.stop() }
        let p = ClimateWidgetProvider(hub: makeHub(try client(ha)), openSetup: {})
        p.widgetsActive(true)
        let full = first(await bridge([.climate, .climateSet], p).call("climate.get", "{}"))
        #expect(full["id"] as? String == id)                       // the scrubber left it as it is
        #expect(full["current"] as? Double == 21.8)
        #expect(full["canSet"] as? Bool == true)
        let viewer = bridge([.climate], p)
        #expect(first(await viewer.call("climate.get", "{}"))["canSet"] as? Bool == false)
        let refused = await viewer.call("climate.set", "{\"id\":\"\(id)\",\"target\":20}")
        #expect(refused == .error(WidgetBridge.Refusal.permission))
        #expect(ha.sent.isEmpty)
        p.widgetsActive(false)
    }

    @Test func setAndItsErrors() async throws {
        let ha = try await FakeHA([ecobee()])
        defer { ha.server.stop() }
        let b = bridge([.climate, .climateSet], ClimateWidgetProvider(hub: makeHub(try client(ha)), openSetup: {}))
        let r = object(await b.call("climate.set", "{\"id\":\"\(id)\",\"target\":23.4}"))
        #expect(r["target"] as? Double == 23.5)
        #expect(r["canSet"] as? Bool == true)
        let wrong = ["{}", "{\"id\":\"\(id)\"}", "{\"id\":\"\(id)\",\"target\":\"23\"}", "{\"id\":5,\"target\":20}"]
        for args in wrong { #expect(await b.call("climate.set", args) == .error("invalid")) }
        #expect(await b.call("climate.set", "{\"id\":\"c000000000000\",\"target\":20}") == .error("missing"))
        ha.state.mutate { $0.serviceStatus = 500 }
        #expect(await b.call("climate.set", "{\"id\":\"\(id)\",\"target\":20}") == .error("refused"))
    }

    @Test func setupOpensTheWindow() async {
        let opened = Locked(0)
        let p = ClimateWidgetProvider(hub: ClimateHub(load: { nil }), openSetup: { opened.mutate { $0 += 1 } })
        let b = bridge([.climate], p)
        #expect(await b.call("climate.setup", "{}") == .json("true"))
        #expect(opened.get() == 1)
        #expect(await b.call("climate.get", "{}") == .json("{\"configured\":false,\"sources\":[]}"))
    }

    /// The last of quick openings and closings counts, and a reading goes out as an event.
    @Test func activityAndEvents() async throws {
        let ha = try await FakeHA([ecobee()])
        defer { ha.server.stop() }
        let hub = makeHub(try client(ha))
        let p = ClimateWidgetProvider(hub: hub, openSetup: {})
        let events = Locked<[[String: Any]]>([])
        p.widgetEvent = { v in events.mutate { $0.append(v as? [String: Any] ?? [:]) } }
        for on in [true, false, true, false] { p.widgetsActive(on) }
        _ = try await p.widgetCall("get", [:])
        // a read the open spells started may still be reaching the server: let it land first
        var n = ha.count
        for _ in 0..<50 {
            try await Task.sleep(nanoseconds: 40_000_000)
            if ha.count == n { break }
            n = ha.count
        }
        _ = await hub.get()
        #expect(ha.count == n)                                     // closed: nothing more is read
        p.widgetsActive(true)
        _ = try await p.widgetCall("get", [:])
        p.changed()
        for _ in 0..<100 where events.get().isEmpty { try await Task.sleep(nanoseconds: 20_000_000) }
        let source = (events.get().first?["sources"] as? [[String: Any]])?.first
        #expect(source?["current"] as? Double == 21.8)
        p.widgetsActive(false)
    }

    /// An id never looks like an address, so the bridge's scrubber can't change it.
    @Test func idsSurviveTheScrubber() {
        for i in 0..<500 {
            for kind in ["ha", "shortcut"] {
                let id = ClimateProto.sourceID("climate.demo_\(i)", kind: kind)
                #expect(WidgetScrub.text(id) == id && id.count == 13)
            }
        }
        #expect(WidgetScrub.text("c0") == "c0")
    }
}

// MARK: - Shortcuts

private final class FakeShortcuts: ProcessRunning, @unchecked Sendable {
    let calls = Locked<[[String]]>([])
    let inputs = Locked<[String]>([])
    let output = Locked("")
    let fails = Locked(false)

    func run(_ executable: String, _ args: [String], timeout: TimeInterval) throws -> ProcessResult {
        calls.mutate { $0.append([executable] + args) }
        if args == ["list"] { return ProcessResult(exitCode: 0, stdout: "Room\nSet room\n", stderr: "") }
        if let i = args.firstIndex(of: "--input-path") {
            let text = (try? String(contentsOfFile: args[i + 1], encoding: .utf8)) ?? "no file"
            inputs.mutate { $0.append(text) }
        }
        return ProcessResult(exitCode: fails.get() ? 1 : 0, stdout: output.get(), stderr: "")
    }
}

@Suite struct ShortcutsClimateTests {
    private func parse(_ s: String, unit: String = "C", canSet: Bool = true) throws -> ClimateSource {
        try ShortcutsClimate.parse(s, id: "c1", unit: unit, canSet: canSet, now: 5)
    }

    @Test func plainText() throws {
        #expect(try parse("21.5\n").current == 21.5)
        #expect(try parse("21,5\u{00A0}°C").current == 21.5)
        #expect(try parse("\u{2212}3 °C").current == -3)
        let f = try parse("71 °F, 34 %")
        #expect(f.current == 71 && f.unit == "F" && f.humidity == 34 && !f.canSet)
        #expect(try parse("34%, 21.5").current == 21.5)
        #expect(try parse("Room 2: 20 °C").current == 20)
        #expect(try parse("70", unit: "F").unit == "F")
        for bad in ["", "no answer", "34 %", "{\\rtf1 21}", "{}", "{\"current\": null}"] {
            #expect(throws: ClimateError(.output)) { try parse(bad) }
        }
    }

    @Test func jsonOutput() throws {
        let s = try parse("{\"name\": \"Demo hallway\", \"current\": \"21.5 °C\", \"humidity\": \"34%\", \"target\": 22, \"mode\": \"Heat\"}")
        #expect(s.name == "Demo hallway" && s.current == 21.5 && s.humidity == 34 && s.target == 22)
        #expect(s.mode == "heat" && s.canSet && s.min == 7 && s.max == 35 && s.modes.isEmpty)
        #expect(try parse("{\"current\": 21}").canSet == false)
        #expect(try parse("{\"current\": 21, \"target\": 22}", canSet: false).canSet == false)
        let f = try parse("{\"current\": \"70 °F\", \"target\": \"20 °C\"}")
        #expect(f.unit == "F" && f.target == 68)
    }

    @Test func theValueGoesInAFile() async throws {
        let fake = FakeShortcuts()
        fake.output.mutate { $0 = "{\"current\": 21, \"target\": 22}" }
        let p = try ShortcutsClimate(read: "Room", set: "Set room", unit: "C", runner: fake)
        let hub = makeHub(p)
        let id = p.blank()[0].id
        let s = try await hub.set(id, .target(23.4))
        #expect(s.target == 23.5)
        #expect(fake.inputs.get() == ["23.5"])
        let call = try #require(fake.calls.get().first { $0.contains("--input-path") })
        #expect(Array(call.prefix(3)) == ["/usr/bin/shortcuts", "run", "Set room"])
        #expect(!FileManager.default.fileExists(atPath: call[4]))
        #expect(ShortcutsClimate.text(22) == "22")
    }

    @Test func missingAndFailing() async throws {
        let fake = FakeShortcuts()
        fake.fails.mutate { $0 = true }
        let gone = try ShortcutsClimate(read: "Gone", unit: "C", runner: fake)
        #expect(await code { _ = try await gone.read(now: 1) } == .shortcut)
        let there = try ShortcutsClimate(read: "Room", unit: "C", runner: fake)
        #expect(await code { _ = try await there.read(now: 1) } == .unavailable)
        for bad in ["", "  ", "-o", "a\nb"] {
            #expect(throws: ClimateError(.shortcut)) { try ShortcutsClimate(read: bad, runner: fake) }
        }
        #expect(try await ShortcutsClimate.available(runner: fake) == ["Room", "Set room"])
    }
}

// MARK: - settings

private final class MemorySecrets: ClimateSecrets, @unchecked Sendable {
    let all = Locked<[String: String]>([:])
    func get(_ name: String) throws -> String? { all.get()[name] }
    func set(_ name: String, _ value: String) throws { all.mutate { $0[name] = value } }
    func delete(_ name: String) throws { all.mutate { $0[name] = nil } }
}

@Suite struct ClimateThisMacTests {
    /// The "not encrypted" warning is for http to another machine, not to a Home Assistant on this Mac.
    @Test func thisMacIsToldFromTheRestOfTheHome() {
        for host in ["localhost", "LOCALHOST", "127.0.0.1", "127.8.9.1", "::1", "[::1]"] { #expect(ClimateProto.isThisMac(host), "\(host)") }
        for host in ["192.168.1.5", "homeassistant.local", "10.0.0.1", "fe80::1", "localhost.example.com", ""] {
            #expect(!ClimateProto.isThisMac(host), "\(host)")
        }
    }
}

@Suite struct ShortcutsClimateWordingTests {
    private func parse(_ s: String, unit: String = "C") throws -> ClimateSource {
        try ShortcutsClimate.parse(s, id: "c1", unit: unit, canSet: false, now: 5)
    }

    /// What a shortcut really prints: the one-character signs, a Cyrillic letter after the degree, thin spaces.
    @Test func degreesAreReadHoweverTheyAreWritten() throws {
        #expect(try parse("21,5\u{2009}°C").current == 21.5)
        #expect(try parse("22 \u{2103}").current == 22)
        #expect(try parse("22 \u{2103}").unit == "C")
        let f = try parse("71\u{2109}, 34 %")
        #expect(f.unit == "F" && f.current == 71 && f.humidity == 34)
        let ru = try parse("Влажность 40 %, температура 21,5 °\u{0421}", unit: "F")
        #expect(ru.unit == "C" && ru.current == 21.5 && ru.humidity == 40)
        #expect(try parse("\u{2212}3,5 °C").current == -3.5)
    }

    /// The Mac's own temperature unit wins over the region's measures.
    @Test func theMacsTemperatureUnitIsTheOneUsed() {
        #expect(ShortcutsClimate.unit(chosen: "Celsius", usMeasures: true) == "C")
        #expect(ShortcutsClimate.unit(chosen: "Fahrenheit", usMeasures: false) == "F")
        #expect(ShortcutsClimate.unit(chosen: nil, usMeasures: true) == "F")
        #expect(ShortcutsClimate.unit(chosen: nil, usMeasures: false) == "C")
        #expect(ShortcutsClimate.unit(chosen: "kelvin", usMeasures: false) == "C")
    }
}

@Suite struct ClimateSettingsTests {
    @Test func tokenStaysOutOfTheDefaults() throws {
        let name = "climate-tests-" + UUID().uuidString
        let defaults = try #require(UserDefaults(suiteName: name))
        defer { defaults.removePersistentDomain(forName: name) }
        let secrets = MemorySecrets()
        let s = ClimateSettings(defaults: defaults, secrets: secrets)
        #expect(try s.provider() == nil)
        try s.saveHomeAssistant(url: "homeassistant.local:8123/x", token: demoToken,
                                thermostats: [ClimateChoice(entity: hallway, name: "Demo hallway")], temperature: "", humidity: "")
        let login = try #require(try s.login())
        #expect(login.url == "http://homeassistant.local:8123" && login.token == demoToken)
        #expect(try s.provider() is HomeAssistant)
        let stored = String(decoding: defaults.data(forKey: "climate") ?? Data(), as: UTF8.self)
        #expect(!stored.contains(demoToken) && !stored.contains("homeassistant.local"))
        try s.saveShortcuts(read: "Room", set: "")
        #expect(try s.provider() is ShortcutsClimate)
        secrets.all.mutate { $0["climate_token"] = "not json" }
        #expect(throws: ClimateError(.locked)) { try s.login() }
        try s.forget()
        #expect(try s.provider() == nil)
        #expect(secrets.all.get().isEmpty)
    }
}
