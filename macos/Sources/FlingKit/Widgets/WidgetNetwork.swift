// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Darwin
import Foundation

/// Where a widget's page may load from. Four layers, each enough for most cases on its own:
/// the Content-Security-Policy on every file, a content rule list in WebKit (also for
/// redirects, WebSockets and preconnects), the navigation policy, and WidgetProxy, the only way
/// out of the page's data store, which also checks the address a name resolves to.
public enum WidgetNetwork {
    public static let scheme = "flingwidget"

    public static func origin(_ key: String) -> String { "\(scheme)://\(key)" }

    public static func url(_ key: String, path: String) -> URL? {
        var c = URLComponents()
        c.scheme = scheme
        c.host = key
        c.path = "/" + path
        return c.url
    }

    /// The file a page asked for, nil for another widget, another scheme or an unsafe path.
    /// The caller looks the result up in the list of the widget's files; it never builds a path from it.
    public static func file(for url: URL, key: String) -> String? {
        guard let c = URLComponents(url: url, resolvingAgainstBaseURL: false),
              c.scheme?.lowercased() == scheme, c.host?.lowercased() == key,
              c.port == nil, c.user == nil, c.password == nil else { return nil }
        // percent-decoded once; nunjucks asks for modules/weather//current.njk
        let path = String(c.path.replacingOccurrences(of: "/+", with: "/", options: .regularExpression).dropFirst())
        return WidgetPath.isSafe(path) ? path : nil
    }

    public static func csp(hosts: [String]) -> String {
        let out = hosts.map { " https://" + $0 }.joined()
        return [
            "default-src 'none'",
            // modules come with inline code and templates compiled at run time (Nunjucks); the code is
            // untrusted either way, what matters is where it can connect
            "script-src 'self' 'unsafe-inline' 'unsafe-eval'" + out,
            "style-src 'self' 'unsafe-inline'" + out,
            "img-src 'self' data: blob:" + out,
            "media-src 'self' data: blob:" + out,
            "font-src 'self' data:" + out,
            "connect-src 'self'" + out,
            "worker-src 'none'", "child-src 'none'", "frame-src 'none'", "object-src 'none'",
            "base-uri 'none'", "form-action 'none'",
        ].joined(separator: "; ")
    }

    /// Everything blocked, then the widget's own files, inline data and https to its hosts let through.
    /// ws:, wss:, http: and other ports stay blocked even for an allowed host.
    public static func contentRules(key: String, hosts: [String]) -> String {
        var rules: [[String: Any]] = [rule(".*", "block")]
        for ok in [origin(key) + "/", "data:", "blob:"] { rules.append(rule("^" + escaped(ok), "ignore-previous-rules")) }
        for h in hosts { rules.append(rule("^" + escaped("https://\(h)/"), "ignore-previous-rules")) }
        let data = (try? JSONSerialization.data(withJSONObject: rules, options: [.sortedKeys])) ?? Data()
        return String(decoding: data, as: UTF8.self)
    }

    private static func rule(_ filter: String, _ action: String) -> [String: Any] {
        ["trigger": ["url-filter": filter, "url-filter-is-case-sensitive": true] as [String: Any],
         "action": ["type": action]]
    }

    private static func escaped(_ s: String) -> String { s.replacingOccurrences(of: ".", with: "\\.") }

    /// Only the widget's own page in its own main frame. No frames, no new windows, no downloads.
    public static func allowsNavigation(to url: URL?, mainFrame: Bool, download: Bool, key: String) -> Bool {
        guard mainFrame, !download, let url else { return false }
        return file(for: url, key: key) != nil
    }

    private static let types: [String: String] = [
        "html": "text/html; charset=utf-8", "htm": "text/html; charset=utf-8",
        "css": "text/css; charset=utf-8", "js": "text/javascript; charset=utf-8",
        "mjs": "text/javascript; charset=utf-8", "json": "application/json; charset=utf-8",
        "txt": "text/plain; charset=utf-8", "svg": "image/svg+xml", "png": "image/png",
        "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif", "webp": "image/webp",
        "avif": "image/avif", "ico": "image/x-icon", "woff": "font/woff", "woff2": "font/woff2",
        "ttf": "font/ttf", "otf": "font/otf", "mp3": "audio/mpeg", "m4a": "audio/mp4",
        "wav": "audio/wav", "mp4": "video/mp4", "webm": "video/webm",
    ]

    public static func headers(path: String, length: Int, hosts: [String]) -> [String: String] {
        let ext = (path as NSString).pathExtension.lowercased()
        return ["Content-Type": types[ext] ?? "application/octet-stream",
                "Content-Length": "\(length)",
                "Content-Security-Policy": csp(hosts: hosts),
                "X-Content-Type-Options": "nosniff",
                "X-DNS-Prefetch-Control": "off",
                "Referrer-Policy": "no-referrer",
                "Cache-Control": "no-store"]
    }
}

/// An IP address as bytes (4 or 16), and whether a widget may reach it.
public struct WidgetAddress: Equatable, Sendable {
    public let bytes: [UInt8]

    public init?(_ text: String) {
        var v4 = in_addr(), v6 = in6_addr()
        if inet_pton(AF_INET, text, &v4) == 1 {
            bytes = withUnsafeBytes(of: &v4) { Array($0) }
        } else if inet_pton(AF_INET6, text, &v6) == 1 {
            bytes = withUnsafeBytes(of: &v6) { Array($0) }
        } else { return nil }
    }

    init(bytes: [UInt8]) { self.bytes = bytes }

    public var text: String {
        var out = [CChar](repeating: 0, count: Int(INET6_ADDRSTRLEN))
        let family = bytes.count == 4 ? AF_INET : AF_INET6, room = socklen_t(out.count)
        let ok = bytes.withUnsafeBytes { inet_ntop(family, $0.baseAddress, &out, room) != nil }
        return ok ? String(cString: out) : ""
    }

    /// On the internet: not this Mac, the home network, a VPN such as Tailscale, multicast or a
    /// reserved range. 198.18.0.0/15 passes: proxies with "fake IP" DNS answer every name from
    /// it, and nothing at home has such an address.
    public var isPublic: Bool { bytes.count == 4 ? Self.publicV4(bytes) : Self.publicV6(bytes) }

    private static func publicV4(_ b: [UInt8]) -> Bool {
        switch (b[0], b[1]) {
        case (0, _), (10, _), (127, _), (224..., _): return false
        case (100, 64...127): return false
        case (169, 254), (192, 168): return false
        case (172, 16...31): return false
        case (192, 0): return b[2] != 0 && b[2] != 2
        case (198, 51): return b[2] != 100
        case (203, 0): return b[2] != 113
        default: return true
        }
    }

    private static func publicV6(_ b: [UInt8]) -> Bool {
        guard b.count == 16 else { return false }
        let tail = Array(b[12...])
        // an IPv4 address inside: mapped (::ffff:a.b.c.d), NAT64 (64:ff9b::/96), 6to4 (2002::/16)
        if b[..<10].allSatisfy({ $0 == 0 }), b[10] == 0xFF, b[11] == 0xFF { return publicV4(tail) }
        if b[..<12].elementsEqual([0, 0x64, 0xFF, 0x9B, 0, 0, 0, 0, 0, 0, 0, 0] as [UInt8]) { return publicV4(tail) }
        if b[0] == 0x20, b[1] == 0x02 { return publicV4(Array(b[2..<6])) }
        if b[0] == 0x20, b[1] == 0x01, b[2] == 0, b[3] == 0 { return false }            // Teredo
        if b[0] == 0x20, b[1] == 0x01, b[2] == 0x0D, b[3] == 0xB8 { return false }      // documentation
        return b[0] & 0xE0 == 0x20                                                     // 2000::/3 only
    }

    func matches(_ net: WidgetAddress, mask: WidgetAddress) -> Bool {
        guard bytes.count == net.bytes.count, bytes.count == mask.bytes.count else { return false }
        return bytes.indices.allSatisfy { bytes[$0] & mask.bytes[$0] == net.bytes[$0] & mask.bytes[$0] }
    }

    init?(_ sa: UnsafePointer<sockaddr>?) {
        guard let sa else { return nil }
        switch Int32(sa.pointee.sa_family) {
        case AF_INET:
            bytes = sa.withMemoryRebound(to: sockaddr_in.self, capacity: 1) { p in
                withUnsafeBytes(of: p.pointee.sin_addr) { Array($0) }
            }
        case AF_INET6:
            bytes = sa.withMemoryRebound(to: sockaddr_in6.self, capacity: 1) { p in
                withUnsafeBytes(of: p.pointee.sin6_addr) { Array($0) }
            }
        default: return nil
        }
    }

    /// The networks this Mac is plugged into: devices at home have public IPv6 addresses too.
    static func localNetworks() -> [(net: WidgetAddress, mask: WidgetAddress)] {
        var first: UnsafeMutablePointer<ifaddrs>?
        guard getifaddrs(&first) == 0 else { return [] }
        defer { freeifaddrs(first) }
        var out: [(net: WidgetAddress, mask: WidgetAddress)] = []
        var next = first
        while let p = next {
            next = p.pointee.ifa_next
            if p.pointee.ifa_flags & UInt32(IFF_POINTOPOINT) != 0 { continue }       // a VPN's tunnel
            if let net = WidgetAddress(p.pointee.ifa_addr), let mask = WidgetAddress(p.pointee.ifa_netmask) {
                out.append((net, mask))
            }
        }
        return out
    }

    /// Blocking: call off the main thread.
    static func resolve(_ host: String) -> [WidgetAddress] {
        var hints = addrinfo()
        hints.ai_family = AF_UNSPEC
        hints.ai_socktype = SOCK_STREAM
        var first: UnsafeMutablePointer<addrinfo>?
        guard getaddrinfo(host, "443", &hints, &first) == 0 else { return [] }
        defer { freeaddrinfo(first) }
        var out: [WidgetAddress] = []
        var next = first
        while let p = next {
            next = p.pointee.ai_next
            if let a = WidgetAddress(p.pointee.ai_addr), !out.contains(a) { out.append(a) }
        }
        return out
    }

    /// The addresses to try, none when even one of them is at home (a name that points into the
    /// home network, also next to a public address).
    static func usable(_ found: [WidgetAddress], local: [(net: WidgetAddress, mask: WidgetAddress)]) -> [WidgetAddress] {
        for a in found {
            if !a.isPublic { return [] }
            if local.contains(where: { a.matches($0.net, mask: $0.mask) }) { return [] }
        }
        return found
    }
}
