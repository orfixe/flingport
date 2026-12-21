// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation
import Network

/// Port (desktop same_device / moved_device): a Cast device's own id, the `id=` of its
/// `_googlecast._tcp` mDNS record. It stays when the router gives the TV another address, so the
/// chosen TV is followed by it (DeviceMemory.merge) even before its network card is known at the
/// new address.
public final class CastIDBook: @unchecked Sendable {
    public static let shared = CastIDBook()
    private let defaults: UserDefaults
    private let key = "tv_cast_ids"
    private let lock = NSLock()

    public init(defaults: UserDefaults = .standard) { self.defaults = defaults }

    public func id(for ip: String) -> String? {
        lock.withLock { (defaults.dictionary(forKey: key) as? [String: String])?[ip] }
    }

    /// What one search saw (address → id). An id seen at a new address leaves its old one.
    public func learn(_ seen: [String: String]) {
        guard !seen.isEmpty else { return }
        lock.withLock {
            var all = (defaults.dictionary(forKey: key) as? [String: String]) ?? [:]
            let ids = Set(seen.values)
            all = all.filter { !ids.contains($0.value) || seen[$0.key] == $0.value }
            for (ip, id) in seen { all[ip] = id }
            defaults.set(all, forKey: key)
        }
    }
}

public enum CastIDBrowse {
    public static let service = "_googlecast._tcp"

    /// The id as compared: lower case, no dashes (the TXT record has it bare; some write a UUID).
    public static func normalized(_ raw: String?) -> String? {
        guard let raw else { return nil }
        let id = raw.lowercased().replacingOccurrences(of: "-", with: "").trimmingCharacters(in: .whitespaces)
        return id.count >= 8 && id.allSatisfy(\.isHexDigit) ? id : nil
    }
}

/// Cast devices over mDNS: address, name, model and id from the record itself. Each is reached once
/// over TCP, on the network that answered, only to learn its address: a stale record isn't listed.
enum CastBrowse {
    /// kDNSServiceErr_PolicyDenied: macOS keeps the app off the local network (Apple TN3179).
    static let policyDenied: DNSServiceErrorType = -65570

    static func run(wait: TimeInterval = 4, report: @escaping TVFindSource.Report) async -> TVFindSource.Outcome {
        let queue = DispatchQueue(label: "flingport.castbrowse")
        let box = Box()
        let browser = NWBrowser(for: .bonjourWithTXTRecord(type: CastIDBrowse.service, domain: nil), using: .tcp)
        browser.stateUpdateHandler = { st in
            switch st {
            case .waiting(let e), .failed(let e):
                if case .dns(let code) = e, code == policyDenied { box.end(.denied) } else if case .failed = st { box.end(.failed) }
            case .ready: box.end(.finished)
            default: break
            }
        }
        browser.browseResultsChangedHandler = { results, _ in
            for r in results {
                guard case .bonjour(let txt) = r.metadata, case .service(let service, _, _, _) = r.endpoint,
                      let tv = record(service: service, txt: ["id": txt["id"], "fn": txt["fn"], "md": txt["md"]].compactMapValues { $0 }),
                      box.start(service) else { continue }
                resolve(r, service: service, left: 3, queue: queue, box: box) { ip in
                    report([TVFound(DeviceInfo(ip: ip, name: tv.name, model: tv.model), way: .cast, castID: tv.id)])
                }
            }
        }
        browser.start(queue: queue)
        try? await Task.sleep(for: .seconds(wait))
        browser.cancel()
        return box.done()
    }

    /// Name, model and id of a record; nil for a group of speakers (it has the address of one of them).
    static func record(service: String, txt: [String: String]) -> (name: String, model: String, id: String?)? {
        let model = txt["md"] ?? ""
        if model == "Google Cast Group" { return nil }
        let name = txt["fn"].flatMap { $0.isEmpty ? nil : $0 } ?? service
        return (name, model, CastIDBrowse.normalized(txt["id"]))
    }

    private static func resolve(_ r: NWBrowser.Result, service: String, left: Int, queue: DispatchQueue, box: Box,
                                found: @escaping @Sendable (String) -> Void) {
        let tcp = NWParameters.tcp                               // IPv4: TVs are kept by it
        (tcp.defaultProtocolStack.internetProtocol as? NWProtocolIP.Options)?.version = .v4
        // the network the answer came by, whatever a VPN says about the address
        if let card = r.interfaces.first(where: { $0.type != .loopback }) { tcp.requiredInterface = card }
        let c = NWConnection(to: r.endpoint, using: tcp)
        guard box.keep(c) else { return }
        c.stateUpdateHandler = { [weak c] st in
            switch st {
            case .ready:
                if case .hostPort(.ipv4(let a), _)? = c?.currentPath?.remoteEndpoint {
                    found(a.debugDescription.split(separator: "%").first.map(String.init) ?? a.debugDescription)
                }
                c?.cancel()
            case .failed, .waiting:                              // a lost packet, a TV waking up
                c?.cancel()
                guard left > 1 else { return }
                queue.asyncAfter(deadline: .now() + 0.7) { resolve(r, service: service, left: left - 1, queue: queue, box: box, found: found) }
            default: break
            }
        }
        c.start(queue: queue)
    }

    private final class Box: @unchecked Sendable {
        private let lock = NSLock()
        private var started = Set<String>()
        private var conns: [NWConnection] = []
        private var over = false
        private var outcome = TVFindSource.Outcome.finished
        func start(_ id: String) -> Bool { lock.withLock { !over && started.insert(id).inserted } }
        func keep(_ c: NWConnection) -> Bool { lock.withLock { if !over { conns.append(c) }; return !over } }
        func end(_ o: TVFindSource.Outcome) { lock.withLock { outcome = o } }
        func done() -> TVFindSource.Outcome {
            lock.withLock {
                over = true
                conns.forEach { $0.cancel() }
                conns = []
                return outcome
            }
        }
    }
}
