// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Network

/// A second try for a page's `fetch` that WebKit refused. Some servers (NASA's) answer any https
/// page but not one of a custom scheme, and WebKit can't give the page an https origin as on the PC
/// and Android. So Flingport asks with such an origin, and the page gets the answer only if the
/// server lets that origin read it: the rule a browser applies. Plain GETs to approved hosts, through
/// the widget's own proxy, without cookies.
enum WidgetFetch {
    static let path = "flingport-fetch", mark = "X-Flingport-Fetch"
    static let maxBody = 8 * 1024 * 1024

    static func origin(_ key: String) -> String { "https://\(key).invalid" }

    /// The address asked for, nil when the widget may not go there.
    static func target(_ url: URL, key: String, hosts: [String]) -> URL? {
        guard WidgetNetwork.file(for: url, key: key) == path,
              let items = URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems, items.count == 1,
              items[0].name == "url", let text = items[0].value, text.utf8.count <= 4096,
              let c = URLComponents(string: text), c.scheme?.lowercased() == "https", c.user == nil, c.password == nil,
              let host = c.host?.lowercased(),
              WidgetProxy.allows(host: host, port: c.port ?? 443, hosts: Set(hosts)) else { return nil }
        return c.url
    }

    static func readable(_ allowed: String?, key: String) -> Bool {
        let a = allowed?.trimmingCharacters(in: .whitespaces)
        return a == "*" || a == origin(key)
    }

    static func session(proxy: ProxyConfiguration) -> URLSession {
        let c = URLSessionConfiguration.ephemeral
        c.proxyConfigurations = [proxy]
        c.httpCookieStorage = nil
        c.httpShouldSetCookies = false
        c.urlCredentialStorage = nil
        c.urlCache = nil
        c.timeoutIntervalForRequest = 30
        c.timeoutIntervalForResource = 60
        return URLSession(configuration: c)
    }

    /// Status and body, nil when there is no answer the page may read.
    static func get(_ url: URL, key: String, session: URLSession) async -> (Int, Data)? {
        var r = URLRequest(url: url)
        r.setValue(origin(key), forHTTPHeaderField: "Origin")
        guard let (bytes, response) = try? await session.bytes(for: r), let http = response as? HTTPURLResponse,
              readable(http.value(forHTTPHeaderField: "Access-Control-Allow-Origin"), key: key),
              http.expectedContentLength <= Int64(maxBody) else { return nil }
        var body = Data()
        do {
            for try await b in bytes {
                body.append(b)
                if body.count > maxBody { return nil }
            }
        } catch { return nil }
        return (http.statusCode, body)
    }

    /// Runs before the page's own scripts.
    static let script = """
    (() => {
      "use strict";
      const own = window.fetch.bind(window);
      window.fetch = async (input, init) => {
        let again = "";
        try {
          const r = new Request(input instanceof Request ? input.clone() : input, init);
          if (r.method === "GET" && /^https:/i.test(r.url) && [...r.headers].length === 0) again = r.url;
        } catch { }
        try { return await own(input, init); } catch (e) {
          if (!again || (e && e.name === "AbortError")) throw e;
          let a = null;
          try { a = await own("/\(path)?url=" + encodeURIComponent(again), { signal: init && init.signal }); } catch { }
          if (!a || a.headers.get("\(mark)") !== "1") throw e;
          return a;
        }
      };
    })();
    """
}
