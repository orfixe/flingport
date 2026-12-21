// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
import Foundation
import Network

/// Port (desktop same_device / moved_device): a Cast device's own id, the `id=` of its
/// `_googlecast._tcp` mDNS record. It stays when the router gives the TV another address, so the
/// chosen TV is followed by it (DeviceMemory.merge) even before its network card is known at the
/// new address. catt's scan doesn't give it: it is read from mDNS here, by address.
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

    /// Address → Cast id of every Cast device that answers mDNS within `wait`. Each one is reached
    /// once over TCP, only to learn the address its record points to.
    public static func find(wait: TimeInterval = 2.5) async -> [String: String] {
        let queue = DispatchQueue(label: "flingport.castid")
        let found = Box()
        let browser = NWBrowser(for: .bonjourWithTXTRecord(type: service, domain: nil), using: .tcp)
        browser.browseResultsChangedHandler = { results, _ in
            for r in results {
                guard case .bonjour(let txt) = r.metadata, let id = normalized(txt["id"]),
                      found.start(id) else { continue }
                let tcp = NWParameters.tcp                       // IPv4: the id is kept by the TV's IPv4 address
                (tcp.defaultProtocolStack.internetProtocol as? NWProtocolIP.Options)?.version = .v4
                let c = NWConnection(to: r.endpoint, using: tcp)
                found.keep(c)
                c.stateUpdateHandler = { st in
                    if case .ready = st {
                        if let ep = c.currentPath?.remoteEndpoint, case .hostPort(.ipv4(let a), _) = ep {
                            found.set(a.debugDescription, id)
                        }
                        c.cancel()
                    }
                    if case .failed = st { c.cancel() }
                }
                c.start(queue: queue)
            }
        }
        browser.start(queue: queue)
        try? await Task.sleep(nanoseconds: UInt64(wait * 1_000_000_000))
        browser.cancel()
        return found.done()
    }

    private final class Box: @unchecked Sendable {
        private let lock = NSLock()
        private var started = Set<String>()
        private var byIP: [String: String] = [:]
        private var conns: [NWConnection] = []
        func start(_ id: String) -> Bool { lock.withLock { started.insert(id).inserted } }
        func keep(_ c: NWConnection) { lock.withLock { conns.append(c) } }
        func set(_ ip: String, _ id: String) { lock.withLock { byIP[ip] = id } }
        func done() -> [String: String] {
            lock.withLock {
                for c in conns { c.cancel() }
                conns = []
                return byIP
            }
        }
    }
}
