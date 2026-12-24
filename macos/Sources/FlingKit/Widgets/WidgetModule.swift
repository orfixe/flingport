// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import CryptoKit
import Foundation

/// A problem with a widget (a MagicMirror² module) the person reads (English; the UI translates `message` with tr()).
/// `detail` is data (a path, a host), shown as it is after the message.
public struct WidgetError: Error, Equatable, Sendable {
    public let message: String
    public let detail: String?
    public init(_ message: String, _ detail: String? = nil) { self.message = message; self.detail = detail }
}

public enum WidgetText {
    public static let notWidget = "This is not a MagicMirror² module: no file in it calls Module.register."
    public static let noFile = "The module's main file is missing:"
    public static let badName = "FlingPort can't use a module with this name:"
    public static let badZip = "The module's zip file is damaged."
    public static let tooBig = "The module is too big: at most 5 MB packed, 20 MB unpacked and 200 files."
    public static let badPath = "The module has a file with a forbidden name:"
    public static let link = "The module contains a link to another file:"
    public static let badPermission = "The module asks for something this FlingPort doesn't know:"
    public static let cantSave = "The module couldn't be saved:"
    public static let badConfig = "The settings must be JSON in curly braces: {\"name\": \"value\"}."
}

/// What a widget may ask for. Approved by the person at install, checked on every call (WidgetBridge).
public enum WidgetPermission: String, CaseIterable, Codable, Sendable {
    case state, keys, volume, launch
    case climate
    case climateSet = "climate.set"
    /// Port (macOS): the Wi-Fi networks this Mac saved and, with an administrator's password each
    /// time, their passwords. Only FlingPort's own bundled widget may use it (WidgetBridge.ownWiFiModule).
    case wifi
    /// FlingPort's sleep timer: see it, set it, cancel it (WidgetSleep.swift).
    case sleep
    /// What FlingPort can do with the TV beside its keys; only for its own card (WidgetTools.swift).
    case tools
    /// Fling Agent on the TV; only for its own card (WidgetAgent.swift).
    case agent
    /// Dim the picture; only for its own card (WidgetAgent.swift).
    case dim

    public var title: String {
        switch self {
        case .state: return "See the TV's name, the app and the title that is playing"
        case .keys: return "Press the remote's keys"
        case .volume: return "Change the volume"
        case .launch: return "Open links and apps on the TV"
        case .climate: return "See the room temperature"
        case .climateSet: return "Change the thermostat"
        case .sleep: return "Turn the TV off on a timer"
        case .tools: return "TV tools"
        case .agent: return "Install and start Fling Agent on the TV, see what it reports, clear memory and cache"
        case .dim: return "Dim the TV's picture and install Fling Agent for that"
        case .wifi: return "See the Wi-Fi networks saved on this Mac and, after you enter your password, their passwords"
        }
    }
}

/// What FlingPort reads from a MagicMirror² module's own files. The module's code is never run for
/// this: the name comes from its `Module.register("…")` text and the file of that name.
public struct WidgetModule: Equatable, Sendable {
    /// "MMM-Name"; the page loads modules/MMM-Name/MMM-Name.js.
    public let name: String
    public let version: String
    /// From package.json {"flingport": {"permissions": […]}}; a module without that block gets none.
    public let permissions: [WidgetPermission]
    /// https hosts named in that block or found in the source: offered, never allowed by themselves.
    public let suggestedHosts: [String]
    /// It has a node_helper.js: a program for a MagicMirror server, which FlingPort never runs.
    public let needsServer: Bool

    static let helper = "node_helper.js", maxHosts = 16

    /// `files`: relative path → contents, the module's own folder being the root.
    init(files: [String: Data], folder: String = "") throws {
        name = try Self.moduleName(files, folder: folder)
        needsServer = files[Self.helper] != nil
        var version = "", wanted: [WidgetPermission] = [], hosts: [String] = []
        if let data = files["package.json"],
           let package = (try? SafeJSON.object(with: data)) as? [String: Any] {
            version = Self.cleanName(package["version"] as? String ?? "")
            let own = package["flingport"] as? [String: Any] ?? [:]
            for p in own["permissions"] as? [Any] ?? [] {
                guard let text = p as? String, let known = WidgetPermission(rawValue: text) else {
                    throw WidgetError(WidgetText.badPermission, Self.cleanName("\(p)"))
                }
                if !wanted.contains(known) { wanted.append(known) }
            }
            for h in own["hosts"] as? [Any] ?? [] {
                if let text = h as? String, let host = WidgetHostName.checked(text), !hosts.contains(host) { hosts.append(host) }
            }
        }
        for path in files.keys.sorted() where Self.mayNameHosts(path) {
            for h in Self.hosts(in: String(decoding: files[path] ?? Data(), as: UTF8.self)) where !hosts.contains(h) {
                hosts.append(h)
            }
        }
        self.version = String(version.prefix(32))
        permissions = wanted
        suggestedHosts = Array(hosts.prefix(Self.maxHosts))
    }

    // MARK: - the name

    static func nameOK(_ s: String) -> Bool {
        (1...64).contains(s.utf8.count) && !s.hasPrefix(".") && s.utf8.allSatisfy { nameBytes.contains($0) }
    }

    private static let nameBytes = Set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789._-".utf8)
    private static let register = try! NSRegularExpression(pattern: #"\bModule\s*\.\s*register\s*\(\s*(?:["'`]([^"'`\n]{1,200})["'`])?"#)

    private static func moduleName(_ files: [String: Data], folder: String) throws -> String {
        var found: [String] = []
        var refused: String?
        for path in files.keys.sorted() where !path.contains("/") && path.hasSuffix(".js") && path != helper {
            let stem = String(path.dropLast(3))
            let text = String(decoding: files[path] ?? Data(), as: UTF8.self)
            for m in register.matches(in: text, range: NSRange(text.startIndex..., in: text)) {
                // without a quoted name (a constant) the file's name is the module's
                let named = Range(m.range(at: 1), in: text).map { String(text[$0]) } ?? stem
                guard named == stem else { refused = refused ?? named; continue }
                guard nameOK(named) else { throw WidgetError(WidgetText.badName, cleanName(named)) }
                if !found.contains(named) { found.append(named) }
            }
        }
        // several modules side by side: the one the folder is named after (MMM-Name, MMM-Name-main)
        if let best = found.first(where: { folder == $0 }) ?? found.first(where: { folder.hasPrefix($0 + "-") }) ?? found.first {
            return best
        }
        if let refused { throw WidgetError(WidgetText.noFile, cleanName(refused) + ".js") }
        throw WidgetError(WidgetText.notWidget)
    }

    // MARK: - hosts

    private static let link = try! NSRegularExpression(pattern: #"https://([A-Za-z0-9.\-]{1,253})"#)

    private static func mayNameHosts(_ path: String) -> Bool {
        let ext = (path as NSString).pathExtension.lowercased()
        return path != helper && ["js", "mjs", "css", "njk", "html"].contains(ext)
    }

    /// The https hosts in a text (source or config) that a widget could be allowed to use.
    public static func hosts(in text: String) -> [String] {
        var out: [String] = []
        for m in link.matches(in: text, range: NSRange(text.startIndex..., in: text)) {
            guard let r = Range(m.range(at: 1), in: text) else { continue }
            let raw = text[r].trimmingCharacters(in: CharacterSet(charactersIn: "."))
            if let h = WidgetHostName.checked(raw), !out.contains(h) { out.append(h) }
        }
        return out
    }

    // MARK: - keys and texts

    /// The folder name and the web origin of a module: its name may hold capitals and dots, and
    /// two names must never share an origin.
    static func key(_ name: String) -> String {
        let hex = SHA256.hash(data: Data(name.utf8)).map { String(format: "%02x", $0) }.joined()
        return "w" + hex.prefix(40)
    }

    /// One line, without the control and direction marks that could disguise the approval text.
    static func cleanName(_ s: String) -> String {
        let kept = s.unicodeScalars.filter { u in
            switch u.properties.generalCategory {
            case .control, .format, .lineSeparator, .paragraphSeparator, .privateUse, .surrogate, .unassigned: return false
            default: return true
            }
        }
        let line = String(String.UnicodeScalarView(kept)).trimmingCharacters(in: .whitespaces)
        return String(line.prefix(60))
    }
}

/// File names inside a widget: relative, forward slashes, nothing that leaves the folder.
public enum WidgetPath {
    public static func isSafe(_ path: String) -> Bool {
        guard !path.isEmpty, path.utf8.count <= 240 else { return false }
        for u in path.unicodeScalars {
            if u.value < 32 || u.value == 127 || u.value == 0xFFFD { return false }
            if u == "\\" || u == ":" { return false }
        }
        for part in path.split(separator: "/", omittingEmptySubsequences: false) {
            if part.isEmpty || part == "." || part == ".." || part.utf8.count > 200 { return false }
        }
        return true
    }

    /// Left out of an installed widget: Finder's and version control's own files, downloaded packages.
    static func isIgnored(_ path: String) -> Bool {
        let parts = path.split(separator: "/")
        return parts.first == "__MACOSX" || parts.contains { $0.hasPrefix(".") || $0 == "node_modules" }
    }

    /// Two names that are one file on a Mac's (case-insensitive) disk give the same value.
    static func folded(_ path: String) -> String {
        path.precomposedStringWithCanonicalMapping.lowercased()
    }
}

/// Addresses a widget may name: full public DNS names only.
public enum WidgetHostName {
    static let privateEndings: Set<String> = [
        "local", "localhost", "localdomain", "lan", "home", "internal", "intranet", "corp", "private", "arpa",
        "test", "invalid", "onion",
    ]

    private static let labelBytes = Set("abcdefghijklmnopqrstuvwxyz0123456789-".utf8)

    /// The name in lower case, nil for anything else: an IP address in any notation, a name
    /// without a dot, a port, a wildcard, a home-network ending.
    public static func checked(_ s: String) -> String? {
        let h = s.lowercased()
        guard h.utf8.count <= 253, h.utf8.count == s.utf8.count else { return nil }
        let labels = h.split(separator: ".", omittingEmptySubsequences: false)
        guard labels.count >= 2, let last = labels.last else { return nil }
        for l in labels {
            guard (1...63).contains(l.utf8.count), !l.hasPrefix("-"), !l.hasSuffix("-") else { return nil }
            guard l.utf8.allSatisfy({ labelBytes.contains($0) }) else { return nil }
        }
        // 127.0.0.1, 127.1, 0x7f.0x1: the last label of a real name starts with a letter
        guard let first = last.utf8.first, first >= 97, first <= 122 else { return nil }
        return privateEndings.contains(String(last)) ? nil : h
    }
}
