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

    /// By module name; `language`: FlingPort's language ("de", "ar"…). The catalog has English and Russian, the others come
    /// from `words`, the runtime's words/<language>.json (English line → translation); what it lacks stays English.
    public static func read(catalog: Data?, language: String, words: [String: String] = [:]) -> [String: BundledWidget] {
        func pick(_ any: Any?) -> Any? {
            let o = any as? [String: Any]
            return o?[language] ?? o?["en"]
        }
        var out: [String: BundledWidget] = [:]
        let root = catalog.flatMap { try? SafeJSON.object(with: $0) } as? [String: Any]
        for m in root?["modules"] as? [[String: Any]] ?? [] {
            guard let name = m["module"] as? String else { continue }
            let config = (pick(m["config"]) as? [String: Any]).flatMap { WidgetJSON.text($0) } ?? "{}"
            let titles = m["title"] as? [String: Any]
            let title = titles?[language] as? String ?? (titles?["en"] as? String).map { words[$0] ?? $0 }
            let kind = (m["kind"] as? String).flatMap(Kind.init(rawValue:))
            out[name] = BundledWidget(title: title ?? name, config: config,
                                      height: m["height"] as? Int ?? 0, hosts: m["hosts"] as? [String] ?? [],
                                      notNeeded: m["hostsNotNeeded"] as? [String] ?? [],
                                      kind: kind, offline: m["offline"] as? Bool)
        }
        return out
    }
}

public extension BundledWidget {
    /// Modules that came with FlingPort once and no longer do: a card added then keeps the name people
    /// know it by ("Погода", not "Weather" made up from the folder's name) and the hosts it never needed
    /// stay unasked. Not offered again: "Included with FlingPort" lists the folders that are there.
    /// Weather came with 0.13.5 and left in 0.13.6.
    static func retired(language: String, words: [String: String] = [:]) -> [String: BundledWidget] {
        ["weather": BundledWidget(title: language == "ru" ? "Погода" : words["Weather"] ?? "Weather", config: "{}", height: 0,
                                  hosts: ["api.open-meteo.com"], notNeeded: ["api.bigdatacloud.net"], kind: .module)]
    }

    /// FlingPort's own modules were named MMM-Flingport… up to 0.13.4, and a card added then keeps
    /// that name: the catalog knows it by the new one. (MMM-FlingportWiFi, the Mac's own, kept its name.)
    static func catalogName(_ module: String) -> String {
        let old = "MMM-Flingport"
        return module.hasPrefix(old) ? "MMM-FlingPort" + module.dropFirst(old.count) : module
    }

    static let keysModule = "MMM-FlingPortKeys", sleepModule = "MMM-FlingPortSleep", nowModule = "MMM-FlingPortNow"

    /// The first mini apps, as on the PC. "Now on TV" is the panel's own card, Climate and the Wi-Fi password need setting up first, and
    /// Fling Agent's card is for a TV that has it: `agent`, `climate`: known to be there.
    static func startSet(agent: Bool = false, climate: Bool = false) -> [String] {
        [keysModule, sleepModule] + (climate ? ["MMM-FlingPortClimate"] : [])
            + (agent ? [AgentWidgetProvider.module] : [])
    }

    /// FlingPort's own mini apps (MMM-FlingPort…): the ones a new FlingPort brings newer versions of.
    static func isOwn(_ module: String) -> Bool { module.hasPrefix("MMM-FlingPort") }

    /// The four modules FlingPort had as MMM-Flingport… up to 0.13.4, exactly as it installed them (WidgetPackage.digest;
    /// the PC's OWN_RENAMED): a copy with one of these is untouched and may be replaced.
    static let shippedUnderOldName: Set<String> = [
        "a13670c86b51efd05c3572a67186638dce9a18b67a17fa68ec636fc91b7036f6",      // Keys 1.0.0
        "14a6e56e8a6953303599271e5a248d2fdaa5c0bb700f2838884a55dbfdebaec1",      // Climate 1.0.0
        "82bbeb26500f10bbe79a87ba4554d111bc30918ce097f8536a2ef829a492f344",      // About 1.0.0
        "45466cc7a88db9b67c7f997d9cd358eba235a8b39e4b17c6e4bf211c6972abe5",      // Favorites 1.0.0
    ]

    /// The version they all had; a higher one was put there by `upgrade`.
    static let oldNameVersion = "1.0.0"

    /// "1.1.0" after "1.0.9", "1.10" after "1.9", "1.1" the same as "1.1.0"; a version that isn't numbers is never newer.
    static func isNewer(_ version: String, than old: String) -> Bool {
        func parts(_ v: String) -> [Int]? {
            let p = v.split(separator: ".", omittingEmptySubsequences: false).map { Int($0) }
            return p.isEmpty || p.contains(where: { $0 == nil || $0! < 0 }) ? nil : p.map { $0! }
        }
        guard let new = parts(version) else { return false }
        let was = parts(old) ?? []
        for i in 0..<max(new.count, was.count) {
            let a = i < new.count ? new[i] : 0, b = i < was.count ? was[i] : 0
            if a != b { return a > b }
        }
        return false
    }

    /// The catalog's entry for an installed module, under the name it has now or the one it had.
    static func find(_ module: String, in catalog: [String: BundledWidget]) -> BundledWidget? {
        catalog[module] ?? catalog[catalogName(module)]
    }

    /// Settings → Mini apps, "Included with FlingPort": every bundled module that isn't on the panel
    /// yet (a card added before 0.13.5 counts under its old name), the mini apps first, then the
    /// rest (MagicMirror² modules and those the catalog gives no kind), each in the order given.
    /// Not those the panel has by itself now (`covered`, PanelCards).
    static func offered(_ bundled: [String], installed: [String], catalog: [String: BundledWidget], covered: Set<String> = []) -> [String] {
        let have = Set(installed + installed.map(catalogName))
        let left = bundled.filter { !have.contains($0) && !covered.contains($0) }
        return left.filter { catalog[$0]?.kind == .miniapp } + left.filter { catalog[$0]?.kind != .miniapp }
    }

    /// A name for a module the catalog doesn't know: "MMM-FlingPortKeys" → "FlingPort Keys",
    /// "MMM-FlingportKeys" → "FlingPort Keys", "weather" → "Weather".
    static func plainTitle(_ module: String) -> String {
        var m = module.hasPrefix("MMM-") ? String(module.dropFirst(4)) : module
        m = m.replacingOccurrences(of: "-", with: " ").replacingOccurrences(of: "_", with: " ")
        var out = ""
        for (i, ch) in m.enumerated() {
            if i > 0, ch.isUppercase, let prev = out.last, prev.isLowercase { out.append(" ") }
            out.append(ch)
        }
        for spelled in ["Fling Port", "Flingport"] where out.hasPrefix(spelled) {
            out = "FlingPort" + out.dropFirst(spelled.count)
        }
        return out.prefix(1).uppercased() + out.dropFirst()
    }
}
