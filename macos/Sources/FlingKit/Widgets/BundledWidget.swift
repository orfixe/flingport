// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// A module that comes with Flingport, as modules/catalog.json describes it (the same file as on the PC).
public struct BundledWidget: Equatable, Sendable {
    public let title: String
    /// What its `config` starts with, a JSON object as text.
    public let config: String
    public let height: Int
    /// The hosts it can't work without: ticked when it is added.
    public let hosts: [String]
    /// Hosts its code names but doesn't need: not offered.
    public let notNeeded: [String]

    init(title: String, config: String, height: Int, hosts: [String], notNeeded: [String]) {
        self.title = title
        self.config = config
        self.height = height
        self.hosts = hosts
        self.notNeeded = notNeeded
    }

    /// Flingport's own modules are not in the catalogue, which lists other people's.
    private static let own = ["MMM-FlingportKeys": ["en": "Quick keys", "ru": "Быстрые кнопки"],
                              "MMM-FlingportClimate": ["en": "Climate", "ru": "Климат"]]

    /// By module name; `language`: "ru" or "en".
    public static func read(catalog: Data?, language: String) -> [String: BundledWidget] {
        func pick(_ any: Any?) -> Any? {
            let o = any as? [String: Any]
            return o?[language] ?? o?["en"]
        }
        var out: [String: BundledWidget] = [:]
        for (name, titles) in own {
            out[name] = BundledWidget(title: titles[language] ?? titles["en"] ?? name, config: "{}", height: 0,
                                      hosts: [], notNeeded: [])
        }
        let root = catalog.flatMap { try? JSONSerialization.jsonObject(with: $0) } as? [String: Any]
        for m in root?["modules"] as? [[String: Any]] ?? [] {
            guard let name = m["module"] as? String else { continue }
            let config = (pick(m["config"]) as? [String: Any]).flatMap { WidgetJSON.text($0) } ?? "{}"
            out[name] = BundledWidget(title: pick(m["title"]) as? String ?? name, config: config,
                                      height: m["height"] as? Int ?? 0, hosts: m["hosts"] as? [String] ?? [],
                                      notNeeded: m["hostsNotNeeded"] as? [String] ?? [])
        }
        return out
    }
}
