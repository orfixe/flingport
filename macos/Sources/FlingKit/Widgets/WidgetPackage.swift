// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import CryptoKit
import Foundation

/// A module read from a zip or a folder into memory, with every rule checked. Nothing is
/// written before a value of this type exists (WidgetLibrary.install).
public struct WidgetPackage: Sendable {
    public let module: WidgetModule
    /// Relative path → contents; without node_helper.js.
    public let files: [String: Data]

    public static let maxPacked = 5 << 20, maxUnpacked = 20 << 20, maxFiles = 200

    public static func read(_ url: URL) throws -> WidgetPackage {
        var isDir: ObjCBool = false
        guard FileManager.default.fileExists(atPath: url.path, isDirectory: &isDir) else {
            throw WidgetError(WidgetText.notWidget)
        }
        if isDir.boolValue { return try read(folder: url) }
        let attributes = try? FileManager.default.attributesOfItem(atPath: url.resolvingSymlinksInPath().path)
        guard let size = attributes?[.size] as? Int, size <= maxPacked else { throw WidgetError(WidgetText.tooBig) }
        guard let data = try? Data(contentsOf: url) else { throw WidgetError(WidgetText.badZip) }
        return try read(zip: data)
    }

    // MARK: - zip

    /// All names, types and sizes are checked from the zip's directory first; only then is anything unpacked.
    public static func read(zip data: Data) throws -> WidgetPackage {
        guard data.count <= maxPacked else { throw WidgetError(WidgetText.tooBig) }
        let zip: ZipReader
        do { zip = try ZipReader(data) } catch { throw WidgetError(WidgetText.badZip) }

        var total = 0, count = 0
        var names = NameCheck()
        var wanted: [ZipReader.Entry] = []
        for e in zip.entries {
            let isDir = e.name.hasSuffix("/")
            let path = isDir ? String(e.name.dropLast()) : e.name
            guard WidgetPath.isSafe(path) else { throw WidgetError(WidgetText.badPath, shown(path)) }
            // the Unix file type, when the zip has one: only plain files and folders
            let type = e.mode & 0xF000
            guard type == 0 || type == (isDir ? 0x4000 : 0x8000) else { throw WidgetError(WidgetText.link, shown(path)) }
            if isDir { continue }
            count += 1
            total += e.size
            guard count <= maxFiles, total <= maxUnpacked else { throw WidgetError(WidgetText.tooBig) }
            // not encrypted; stored or deflated; the declared size is what the limit counted
            guard e.flags & 1 == 0, e.method == 0 || e.method == 8 else { throw WidgetError(WidgetText.badZip) }
            if e.method == 0, e.compSize != e.size { throw WidgetError(WidgetText.badZip) }
            guard names.add(path) else { throw WidgetError(WidgetText.badPath, shown(path)) }
            if !WidgetPath.isIgnored(path) { wanted.append(e) }
        }

        var files: [String: Data] = [:]
        for e in wanted {
            guard let body = try? zip.read(e) else { throw WidgetError(WidgetText.badZip) }
            files[e.name] = body
        }
        return try WidgetPackage(files: files)
    }

    // MARK: - folder

    public static func read(folder: URL) throws -> WidgetPackage {
        var files: [String: Data] = [:]
        var total = 0
        for f in try list(folder) {
            guard let body = try? Data(contentsOf: folder.appendingPathComponent(f)) else {
                throw WidgetError(WidgetText.badPath, shown(f))
            }
            total += body.count
            guard total <= maxUnpacked else { throw WidgetError(WidgetText.tooBig) }
            files[f] = body
        }
        return try WidgetPackage(files: files, folder: folder.lastPathComponent)
    }

    /// The plain files under `folder`, relative, within the limits. A link or a special file is an error.
    /// `limited`: false for FlingPort's own runtime folder only.
    static func list(_ folder: URL, limited: Bool = true) throws -> [String] {
        let fm = FileManager.default
        var out: [String] = [], total = 0, seen = 0
        var todo = [""]
        while let dir = todo.popLast() {
            let at = dir.isEmpty ? folder.path : folder.path + "/" + dir
            for name in (try? fm.contentsOfDirectory(atPath: at)) ?? [] {
                let path = dir.isEmpty ? name : dir + "/" + name
                if WidgetPath.isIgnored(path) { continue }
                seen += 1
                guard !limited || seen <= maxFiles * 2 else { throw WidgetError(WidgetText.tooBig) }
                guard WidgetPath.isSafe(path) else { throw WidgetError(WidgetText.badPath, shown(path)) }
                // attributesOfItem doesn't follow a link: it describes the link itself
                let a = (try? fm.attributesOfItem(atPath: at + "/" + name)) ?? [:]
                switch a[.type] as? FileAttributeType {
                case .typeDirectory?:
                    todo.append(path)
                case .typeRegular?:
                    total += (a[.size] as? Int) ?? 0
                    out.append(path)
                    guard !limited || (out.count <= maxFiles && total <= maxUnpacked) else { throw WidgetError(WidgetText.tooBig) }
                default:
                    throw WidgetError(WidgetText.link, shown(path))
                }
            }
        }
        return out.sorted()
    }

    // MARK: - both

    /// GitHub's "Download ZIP" and Finder's "Compress" put everything in one folder: that folder is the module.
    init(files: [String: Data], folder: String = "") throws {
        var files = files, folder = folder
        for _ in 0..<2 {
            let tops = Set(files.keys.map(Self.top))
            guard tops.count == 1, let top = tops.first, !top.isEmpty else { break }
            var inner: [String: Data] = [:]
            for (path, body) in files { inner[String(path.dropFirst(top.count + 1))] = body }
            files = inner
            folder = top
        }
        module = try WidgetModule(files: files, folder: folder)
        files[WidgetModule.helper] = nil
        self.files = files
    }

    private init(module: WidgetModule, files: [String: Data]) { self.module = module; self.files = files }

    /// One hash of the files, names and contents, line ends aside: the PC's folder_digest (desktop/fling_widgets.py).
    var digest: String {
        func hash(_ d: Data) -> String { SHA256.hash(data: d).map { String(format: "%02x", $0) }.joined() }
        let rows = files.map { path, body in
            path + "\0" + hash(Data(String(decoding: body, as: UTF8.self).replacingOccurrences(of: "\r\n", with: "\n").utf8))
        }
        return hash(Data(rows.sorted().joined(separator: "\n").utf8))
    }

    /// The same module under another name: FlingPort's own for a card that was added as MMM-Flingport…
    /// and is known by that name in the settings, the panel's places and the store.
    public func named(_ name: String) throws -> WidgetPackage {
        var out: [String: Data] = [:]
        for (path, body) in files {
            let text = String(data: body, encoding: .utf8)?.replacingOccurrences(of: module.name, with: name)
            out[path.replacingOccurrences(of: module.name, with: name)] = text.map { Data($0.utf8) } ?? body
        }
        return try WidgetPackage(module: WidgetModule(files: out, folder: name), files: out)
    }

    /// The folder a path starts with, "" for a file at the top.
    private static func top(_ path: String) -> String {
        path.firstIndex(of: "/").map { String(path[..<$0]) } ?? ""
    }

    private static func shown(_ path: String) -> String { WidgetModule.cleanName(path) }

    /// No two entries for one file, and no file that is also a folder.
    private struct NameCheck {
        private var files = Set<String>(), folders = Set<String>()

        mutating func add(_ path: String) -> Bool {
            let p = WidgetPath.folded(path)
            guard !folders.contains(p), files.insert(p).inserted else { return false }
            var parts = p.split(separator: "/")
            parts.removeLast()
            while !parts.isEmpty {
                let folder = parts.joined(separator: "/")
                if files.contains(folder) { return false }
                folders.insert(folder)
                parts.removeLast()
            }
            return true
        }
    }
}
