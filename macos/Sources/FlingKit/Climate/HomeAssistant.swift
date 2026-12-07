// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

public struct ClimateChoice: Codable, Equatable, Hashable, Sendable {
    public var entity: String
    public var name: String
    public init(entity: String, name: String) {
        self.entity = entity
        self.name = name
    }
    public var title: String { name.isEmpty ? entity : name }
}

public struct ClimateChoices: Equatable, Sendable {
    public var thermostats: [ClimateChoice] = []
    public var temperature: [ClimateChoice] = []
    public var humidity: [ClimateChoice] = []
    public init() {}
    public var isEmpty: Bool { thermostats.isEmpty && temperature.isEmpty && humidity.isEmpty }
}

/// Port: one Home Assistant and the entities chosen in it (REST API, as desktop/fling_climate.py).
/// No proxy and no redirects: the token reaches only the address it was entered for. Not tried
/// with a real thermostat; ClimateTests has a fake server.
public actor HomeAssistant: ClimateProvider {
    static let oneState = 1 << 20, allStates = 32 << 20       // bytes: the largest answers taken

    private let url: String
    private let token: String
    private let thermostats: [ClimateChoice]
    private let temperature: String
    private let humidity: String
    private let timeout: TimeInterval
    private var unitSystem: String?

    public init(url: String, token: String, thermostats: [ClimateChoice] = [], temperature: String = "",
                humidity: String = "", timeout: TimeInterval = 6) throws {
        self.url = try ClimateProto.cleanURL(url)
        self.token = try ClimateProto.cleanToken(token)
        self.thermostats = thermostats.filter { ClimateProto.isEntity($0.entity) }
        self.temperature = ClimateProto.isEntity(temperature) ? temperature : ""
        self.humidity = ClimateProto.isEntity(humidity) ? humidity : ""
        self.timeout = timeout
    }

    // MARK: requests

    private final class NoRedirect: NSObject, URLSessionTaskDelegate {
        func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse,
                        newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void) {
            completionHandler(nil)
        }
    }

    /// The addresses of a name, off the calling thread.
    private static func resolve(_ host: String) async -> [String] {
        await withCheckedContinuation { (cont: CheckedContinuation<[String], Never>) in
            DispatchQueue.global().async { cont.resume(returning: addresses(host)) }
        }
    }

    private static func addresses(_ host: String) -> [String] {
        var hints = addrinfo()
        hints.ai_socktype = SOCK_STREAM
        var list: UnsafeMutablePointer<addrinfo>?
        guard getaddrinfo(host, nil, &hints, &list) == 0 else { return [] }
        defer { freeaddrinfo(list) }
        var out: [String] = []
        var next = list
        while let i = next {
            var name = [CChar](repeating: 0, count: Int(NI_MAXHOST))
            let failed = getnameinfo(i.pointee.ai_addr, i.pointee.ai_addrlen, &name, socklen_t(name.count), nil, 0, NI_NUMERICHOST)
            if failed == 0 { out.append(String(cString: name)) }
            next = i.pointee.ai_next
        }
        return out
    }

    /// Plain http goes to the very address that was checked, not to the name again. (That also
    /// keeps App Transport Security out of it, which stops http to most names.)
    private func request(_ path: String) async throws -> URLRequest {
        guard var u = URLComponents(string: url + path) else { throw ClimateError(.address) }
        var hostHeader: String?
        let host = (u.host ?? "").trimmingCharacters(in: CharacterSet(charactersIn: "[]"))
        if u.scheme == "http" && ClimateProto.ipBytes(host) == nil {
            let found = await Self.resolve(host)
            guard !found.isEmpty else { throw ClimateError(.unreachable) }
            guard found.allSatisfy({ ClimateProto.isHomeIP($0) }) else { throw ClimateError(.insecure) }
            let usable = found.filter { !$0.contains("%") }
            guard let ip = usable.first(where: { !$0.contains(":") }) ?? usable.first else { throw ClimateError(.unreachable) }
            hostHeader = host + (u.port.map { ":\($0)" } ?? "")
            u.encodedHost = ip.contains(":") ? "[\(ip)]" : ip
        }
        guard let final = u.url else { throw ClimateError(.address) }
        var r = URLRequest(url: final, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: timeout)
        if let hostHeader { r.setValue(hostHeader, forHTTPHeaderField: "Host") }
        return r
    }

    private func call(_ method: String, _ path: String, body: [String: Any]? = nil,
                      limit: Int = HomeAssistant.oneState) async throws -> Any {
        var req = try await request(path)
        req.httpMethod = method
        req.setValue("Bearer " + token, forHTTPHeaderField: "Authorization")
        req.setValue("application/json", forHTTPHeaderField: "Accept")
        req.setValue("Flingport", forHTTPHeaderField: "User-Agent")
        if let body {
            req.httpBody = try? JSONSerialization.data(withJSONObject: body)
            req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        let cfg = URLSessionConfiguration.ephemeral
        cfg.timeoutIntervalForRequest = timeout
        cfg.timeoutIntervalForResource = timeout          // all of the answer
        cfg.connectionProxyDictionary = [:]
        cfg.httpShouldSetCookies = false
        let session = URLSession(configuration: cfg, delegate: NoRedirect(), delegateQueue: nil)
        defer { session.invalidateAndCancel() }
        var data = Data()
        do {
            let (bytes, response) = try await session.bytes(for: req)
            try Self.check((response as? HTTPURLResponse)?.statusCode ?? 0, method)
            for try await b in bytes {
                data.append(b)
                if data.count > limit { throw ClimateError(.notHA) }
            }
        } catch let e as ClimateError {
            throw e
        } catch let e as URLError {
            throw ClimateError(Self.code(e))
        } catch {
            throw ClimateError(.unreachable)
        }
        guard let obj = try? JSONSerialization.jsonObject(with: data) else { throw ClimateError(.notHA) }
        return obj
    }

    static func code(_ e: URLError) -> ClimateError.Code {
        switch e.code {
        case .secureConnectionFailed, .serverCertificateUntrusted, .serverCertificateHasBadDate,
             .serverCertificateHasUnknownRoot, .serverCertificateNotYetValid,
             .clientCertificateRequired, .clientCertificateRejected:
            return .tls
        case .badServerResponse, .cannotParseResponse, .cannotDecodeRawData, .cannotDecodeContentData:
            return .notHA
        case .appTransportSecurityRequiresSecureConnection:
            return .insecure
        case .userAuthenticationRequired:
            return .auth
        default:
            return .unreachable
        }
    }

    static func check(_ status: Int, _ method: String) throws {
        switch status {
        case 200..<300: return
        case 300..<400: throw ClimateError(.redirect)
        case 401: throw ClimateError(.auth)
        case 403: throw ClimateError(.blocked)
        case 429: throw ClimateError(.busy)
        default: break
        }
        if method == "POST" { throw ClimateError(.refused) }   // 400 a rule of the thermostat, 500 the device failed
        if status == 404 { throw ClimateError(.missing) }
        throw ClimateError(status >= 500 ? .unreachable : .notHA)
    }

    private func state(_ entity: String) async throws -> [String: Any] {
        guard let s = try await call("GET", "/api/states/" + entity) as? [String: Any],
              s["entity_id"] as? String == entity else { throw ClimateError(.notHA) }
        return s
    }

    private func unit() async throws -> String {
        if let unitSystem { return unitSystem }
        guard let c = try await call("GET", "/api/config") as? [String: Any],
              let system = c["unit_system"] as? [String: Any] else { throw ClimateError(.notHA) }
        let u = ClimateProto.unitOf(system["temperature"]) ?? "C"
        unitSystem = u
        return u
    }

    // MARK: for the settings form

    public func choices() async throws -> ClimateChoices {
        _ = try await unit()                              // also: is this Home Assistant at all
        guard let states = try await call("GET", "/api/states", limit: Self.allStates) as? [Any] else { throw ClimateError(.notHA) }
        var out = ClimateChoices()
        for item in states {
            guard let s = item as? [String: Any], let entity = s["entity_id"] as? String,
                  ClimateProto.isEntity(entity) else { continue }
            let a = s["attributes"] as? [String: Any] ?? [:]
            let name = a["friendly_name"] as? String ?? ""
            let c = ClimateChoice(entity: entity, name: name.isEmpty ? entity : name)
            let kind = a["device_class"] as? String
            if entity.hasPrefix("climate.") {
                out.thermostats.append(c)
            } else if kind == "temperature" {
                out.temperature.append(c)
            } else if kind == "humidity" {
                out.humidity.append(c)
            }
        }
        out.thermostats.sort(by: Self.order)
        out.temperature.sort(by: Self.order)
        out.humidity.sort(by: Self.order)
        return out
    }

    private static func order(_ a: ClimateChoice, _ b: ClimateChoice) -> Bool {
        let x = a.name.lowercased(), y = b.name.lowercased()
        return x == y ? a.entity < b.entity : x < y
    }

    // MARK: for ClimateHub

    private nonisolated var sensorID: String { ClimateProto.sourceID(temperature.isEmpty ? humidity : temperature) }
    private nonisolated var hasSensor: Bool { !temperature.isEmpty || !humidity.isEmpty }

    public nonisolated func blank() -> [ClimateSource] {
        var out = thermostats.map { ClimateSource(id: ClimateProto.sourceID($0.entity), name: $0.title) }
        if hasSensor && out.count != 1 { out.append(ClimateSource(id: sensorID, name: "")) }
        return out
    }

    public func read(now: Int64) async throws -> [ClimateSource] {
        var out: [ClimateSource] = []
        for t in thermostats { out.append(try await readOne(t, now)) }
        guard hasSensor else { return out }
        // one thermostat: the sensor's values show on it; otherwise the sensor is a card of its own
        let alone = out.count != 1
        if !alone && out[0].error != nil { return out }
        var s = alone ? ClimateSource(id: sensorID, name: "") : out[0]
        for (entity, isHumidity) in [(temperature, false), (humidity, true)] where !entity.isEmpty {
            do {
                let st = try await state(entity)
                if alone && s.name.isEmpty {
                    s.name = (st["attributes"] as? [String: Any])?["friendly_name"] as? String ?? entity
                }
                if alone && !isHumidity { s.unit = try await unit() }
                guard let v = ClimateProto.sensorValue(st, unit: s.unit, humidity: isHumidity) else { throw ClimateError(.unavailable) }
                if isHumidity { s.humidity = v } else { s.current = v }
                s.readAt = now
            } catch let e as ClimateError where e.code == .missing || e.code == .unavailable {
                if alone { s.error = e.code }             // a thermostat keeps its own value instead
            }
        }
        if alone { out.append(s) } else { out[0] = s }
        return out
    }

    private func readOne(_ t: ClimateChoice, _ now: Int64) async throws -> ClimateSource {
        let st: [String: Any]
        do {
            st = try await state(t.entity)
        } catch let e as ClimateError where e.code == .missing {
            return ClimateSource(id: ClimateProto.sourceID(t.entity), name: t.title, error: .missing)
        }
        var u = ClimateProto.unitOf((st["attributes"] as? [String: Any])?["temperature_unit"])
        if u == nil { u = try await unit() }
        return ClimateProto.thermostat(st, unit: u ?? "C", now: now, name: t.name)
    }

    public func send(_ id: String, _ change: ClimateChange) async throws {
        guard let t = thermostats.first(where: { ClimateProto.sourceID($0.entity) == id }) else { throw ClimateError(.missing) }
        var body: [String: Any] = ["entity_id": t.entity]
        var service = "set_temperature"
        switch change {
        case .target(let v):
            body["temperature"] = v
        case .range(let low, let high):
            body["target_temp_low"] = low
            body["target_temp_high"] = high
        case .mode(let m):
            service = "set_hvac_mode"
            body["hvac_mode"] = m
        }
        _ = try await call("POST", "/api/services/climate/" + service, body: body)
    }
}
