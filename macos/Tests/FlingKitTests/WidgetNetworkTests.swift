// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Testing
@testable import FlingKit

struct WidgetNetworkTests {
    let key = WidgetModule.key("MMM-Demo")
    let other = WidgetModule.key("MMM-Other")

    @Test func onlyOwnFiles() throws {
        let own = try #require(WidgetNetwork.url(key, path: "modules/MMM-Demo/a b.js"))
        #expect(WidgetNetwork.file(for: own, key: key) == "modules/MMM-Demo/a b.js")
        let bad = ["flingwidget://\(other)/index.html", "flingwidget://\(key)/../x", "flingwidget://\(key)/%2e%2e/x",
                   "flingwidget://\(key)/a%2f..%2f..%2fx", "flingwidget://\(key)/%5c..%5cx", "flingwidget://\(key)/a%00b",
                   "flingwidget://\(key)/", "flingwidget://\(key):80/index.html", "flingwidget://u@\(key)/index.html",
                   "https://\(key)/index.html", "file:///etc/passwd", "file://\(key)/index.html"]
        for text in bad {
            guard let u = URL(string: text) else { continue }
            #expect(WidgetNetwork.file(for: u, key: key) == nil, "\(text)")
        }
    }

    @Test func repeatedSlashesAreOne() throws {
        let u = try #require(URL(string: "flingwidget://\(key)/modules/weather//current.njk"))
        #expect(WidgetNetwork.file(for: u, key: key) == "modules/weather/current.njk")
    }

    @Test func secondTryGoesOnlyToApprovedHosts() throws {
        func target(_ to: String, site: String? = nil) throws -> URL? {
            let q = try #require(to.addingPercentEncoding(withAllowedCharacters: .alphanumerics))
            let u = try #require(URL(string: "flingwidget://\(site ?? key)/flingport-fetch?url=\(q)"))
            return WidgetFetch.target(u, key: key, hosts: ["api.example.com"])
        }
        #expect(try target("https://api.example.com/a?b=c&d=e")?.absoluteString == "https://api.example.com/a?b=c&d=e")
        for bad in ["http://api.example.com/", "https://other.example.com/", "https://api.example.com:8443/",
                    "https://u:p@api.example.com/", "https://192.0.2.1/", "file:///etc/hosts", ""] {
            #expect(try target(bad) == nil, "\(bad)")
        }
        #expect(try target("https://api.example.com/", site: other) == nil)
    }

    @Test func secondTryKeepsTheServersRule() {
        #expect(WidgetFetch.readable("*", key: key))
        #expect(WidgetFetch.readable("https://\(key).invalid", key: key))
        for no in [nil, "", "null", "https://\(other).invalid", "https://example.com"] as [String?] {
            #expect(!WidgetFetch.readable(no, key: key), "\(no ?? "nil")")
        }
    }

    @Test func navigationStaysInside() {
        let page = WidgetNetwork.url(key, path: "index.html")
        func ok(_ u: URL?, main: Bool = true, download: Bool = false) -> Bool {
            WidgetNetwork.allowsNavigation(to: u, mainFrame: main, download: download, key: key)
        }
        #expect(ok(page))
        #expect(!ok(page, main: false))            // a frame, a new window
        #expect(!ok(page, download: true))
        for text in ["https://api.example.com/", "about:blank", "data:text/html,x", "javascript:1", "file:///", "tel:1"] {
            #expect(!ok(URL(string: text)), "\(text)")
        }
        #expect(!ok(nil))
    }

    /// What WebKit does with the list: the last matching rule counts.
    private func blocked(_ url: String, hosts: [String]) throws -> Bool {
        let data = Data(WidgetNetwork.contentRules(key: key, hosts: hosts).utf8)
        let rules = try #require(try JSONSerialization.jsonObject(with: data) as? [[String: [String: Any]]])
        var out = false
        for r in rules {
            let filter = try #require(r["trigger"]?["url-filter"] as? String)
            guard url.range(of: filter, options: .regularExpression) != nil else { continue }
            out = r["action"]?["type"] as? String == "block"
        }
        return out
    }

    @Test func contentRulesLetThrough() throws {
        for good in ["https://api.example.com/v1?x=1", "flingwidget://\(key)/index.html", "data:image/png;base64,AA",
                     "blob:flingwidget://\(key)/1"] {
            let b = try blocked(good, hosts: ["api.example.com"])
            #expect(!b, "\(good)")
        }
    }

    @Test func contentRulesBlock() throws {
        let urls = ["http://api.example.com/", "wss://api.example.com/", "ws://api.example.com/", "https://api.example.com:8443/",
                    "https://apiXexample.com/", "https://api.example.com.evil.example/", "https://api.example.com@evil.example/",
                    "https://evil.example/?https://api.example.com/", "https://127.0.0.1/", "https://192.0.2.1/", "http://[::1]/",
                    "file:///etc/passwd", "flingwidget://\(other)/index.html", "ftp://api.example.com/"]
        for bad in urls {
            let b = try blocked(bad, hosts: ["api.example.com"])
            #expect(b, "\(bad)")
        }
        let none = try blocked("https://api.example.com/", hosts: [])
        #expect(none)
    }

    @Test func policy() {
        let none = WidgetNetwork.csp(hosts: [])
        #expect(none.hasPrefix("default-src 'none'"))
        #expect(!none.contains("https:"))
        #expect(!none.contains("*"))
        #expect(none.contains("connect-src 'self';"))
        #expect(none.contains("frame-src 'none'"))
        #expect(none.contains("form-action 'none'"))
        #expect(WidgetNetwork.csp(hosts: ["a.example.com"]).contains("connect-src 'self' https://a.example.com;"))
        for path in ["index.html", "x.js", "x.svg", "unknown"] {
            #expect(WidgetNetwork.headers(path: path, length: 1, hosts: [])["Content-Security-Policy"] == none)
        }
    }

    @Test(arguments: ["0.0.0.0", "10.1.2.3", "100.64.0.1", "100.127.9.9", "127.0.0.1", "169.254.1.1", "172.16.0.1", "172.31.255.1",
                      "192.168.1.1", "192.0.2.1", "198.51.100.1", "203.0.113.1", "224.0.0.251", "255.255.255.255", "::", "::1",
                      "fe80::1", "fd00::1", "ff02::fb", "::ffff:192.168.1.1", "64:ff9b::192.168.1.1", "2002:c0a8:101::1",
                      "2001:db8::1", "2001::1"])
    func homeAddresses(_ text: String) throws {
        let a = try #require(WidgetAddress(text))
        #expect(!a.isPublic)
    }

    @Test(arguments: ["1.1.1.1", "172.32.0.1", "100.128.0.1", "192.1.2.3", "198.18.0.5", "2606:4700::1111", "::ffff:1.1.1.1",
                      "64:ff9b::1.1.1.1"])
    func publicAddresses(_ text: String) throws {
        let a = try #require(WidgetAddress(text))
        #expect(a.isPublic)
        #expect(WidgetAddress(a.text) == a)
    }

    @Test func aNameThatPointsHome() throws {
        let out = try #require(WidgetAddress("1.1.1.1")), home = try #require(WidgetAddress("192.168.1.1"))
        #expect(WidgetAddress.usable([out], local: []) == [out])
        #expect(WidgetAddress.usable([out, home], local: []).isEmpty)
        // a device at home with a public IPv6 address, in this Mac's own network
        let mac = try #require(WidgetAddress("2606:4700:1:2::10")), mask = try #require(WidgetAddress("ffff:ffff:ffff:ffff::"))
        let near = try #require(WidgetAddress("2606:4700:1:2::99")), far = try #require(WidgetAddress("2606:4700:1:3::99"))
        #expect(WidgetAddress.usable([near], local: [(net: mac, mask: mask)]).isEmpty)
        #expect(WidgetAddress.usable([far], local: [(net: mac, mask: mask)]) == [far])
    }

    @Test func proxyRequests() {
        func parse(_ s: String) -> WidgetProxy.Request { WidgetProxy.parse(Data(s.utf8)) }
        let good = "CONNECT API.example.com:443 HTTP/1.1\r\nHost: x\r\n\r\n"
        #expect(parse(good + "early") == .connect(host: "api.example.com", port: 443, headLength: good.utf8.count))
        #expect(parse("CONNECT a:443 HTTP/1.1\r\n") == .incomplete)
        let bad = ["GET http://192.0.2.1/ HTTP/1.1\r\n\r\n", "CONNECT a HTTP/1.1\r\n\r\n", "CONNECT a:b HTTP/1.1\r\n\r\n",
                   "\r\n\r\n", String(repeating: "x", count: 9000)]
        for b in bad { #expect(parse(b) == .bad) }
        let hosts: Set<String> = ["api.example.com"]
        #expect(WidgetProxy.allows(host: "api.example.com", port: 443, hosts: hosts))
        #expect(!WidgetProxy.allows(host: "api.example.com", port: 80, hosts: hosts))
        #expect(!WidgetProxy.allows(host: "evil.example", port: 443, hosts: hosts))
        #expect(!WidgetProxy.allows(host: "127.0.0.1", port: 443, hosts: ["127.0.0.1"]))
    }
}

struct WidgetScrubTests {
    @Test func addressesGo() {
        #expect(WidgetScrub.text("TV 192.0.2.5") == "TV")
        #expect(WidgetScrub.text("http://192.0.2.5:8010/film.mp4") == "http:///film.mp4")
        #expect(WidgetScrub.text("aa:bb:cc:dd:ee:ff") == "")
        #expect(WidgetScrub.text("AA-BB-CC-DD-EE-FF x") == "x")
        #expect(WidgetScrub.text("box fe80::1 two") == "box  two")
        #expect(WidgetScrub.text("[2001:db8::7]") == "[]")
    }

    @Test func ordinaryTextsStay() {
        for s in ["Living room TV", "Part 1:23:45", "std::vector explained", "Top 10: a : b", "v1.2.3", " spaced "] {
            #expect(WidgetScrub.text(s) == s)
        }
    }

    @Test func links() {
        #expect(WidgetLaunch.checked("https://www.youtube.com/watch?v=x")?.host == "www.youtube.com")
        let long = "https://example.com/" + String(repeating: "a", count: 2000)
        let bad = ["http://example.com/", "file:///etc/passwd", "intent://x#Intent;end", "https://192.0.2.1/", "https://router.local/",
                   "https://u:p@example.com/", "https://example.com:8080/", "https://example.com/a b", "https://example.com/\n",
                   "market://launch?id=x", "javascript:1", "", long]
        for b in bad { #expect(WidgetLaunch.checked(b) == nil, "\(b)") }
    }
}
