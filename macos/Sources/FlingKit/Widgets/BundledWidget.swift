// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// A module that comes with FlingPort, as modules/catalog.json describes it
/// (FlingPort's own: modules/own.json; the same files as on the PC).
/// Catalog `v` may be missing, 1, or 2; unknown fields are ignored.
public struct BundledWidget: Equatable, Sendable {
    /// Catalog v2 `kind`: MagicMirror module vs FlingPort mini app (Settings can split them).
    public enum Kind: String, Equatable, Sendable {
        case module
        case miniapp
    }

    public let title: String
    /// What its `config` starts with, a JSON object as text.
    public let config: String
    public let height: Int
    /// The hosts it can't work without: ticked when it is added.
    public let hosts: [String]
    /// Hosts its code names but doesn't need: not offered.
    public let notNeeded: [String]
    /// Catalog v2; nil when the entry omits it (v1 catalogs).
    public let kind: Kind?
    /// Catalog v2; nil when the entry omits it.
    public let offline: Bool?

    init(title: String, config: String, height: Int, hosts: [String], notNeeded: [String],
         kind: Kind? = nil, offline: Bool? = nil) {
        self.title = title
        self.config = config
        self.height = height
        self.hosts = hosts
        self.notNeeded = notNeeded
        self.kind = kind
        self.offline = offline
    }

    /// By module name; `language`: "ru" or "en".
    public static func read(catalog: Data?, language: String) -> [String: BundledWidget] {
        func pick(_ any: Any?) -> Any? {
            let o = any as? [String: Any]
            return o?[language] ?? o?["en"]
        }
        var out: [String: BundledWidget] = [:]
        let root = catalog.flatMap { try? JSONSerialization.jsonObject(with: $0) } as? [String: Any]
        for m in root?["modules"] as? [[String: Any]] ?? [] {
            guard let name = m["module"] as? String else { continue }
            let config = (pick(m["config"]) as? [String: Any]).flatMap { WidgetJSON.text($0) } ?? "{}"
            let kind = (m["kind"] as? String).flatMap(Kind.init(rawValue:))
            out[name] = BundledWidget(title: pick(m["title"]) as? String ?? name, config: config,
                                      height: m["height"] as? Int ?? 0, hosts: m["hosts"] as? [String] ?? [],
                                      notNeeded: m["hostsNotNeeded"] as? [String] ?? [],
                                      kind: kind, offline: m["offline"] as? Bool)
        }
        return out
    }
}
