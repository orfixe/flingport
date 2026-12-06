// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: an Amazon Fire TV, driven over ADB (desktop fling_app.py is_firetv / adb_firetv,
/// fling_remote.py FIRETV_PKGS). Fire OS has no Android TV remote service and no Cast, so the
/// keys, text, apps and links go as adb shell commands — built here, sent by MediaTVDriver.
public enum FireTVProto {
    /// DIAL: what a Fire TV answers on SSDP (its description names Amazon and an AFT… model).
    public static let dialST = "urn:dial-multiscreen-org:service:dial:1"

    public static func isFireTV(maker: String, model: String) -> Bool {
        maker.trimmingCharacters(in: .whitespaces).lowercased() == "amazon"
            || model.trimmingCharacters(in: .whitespaces).uppercased().hasPrefix("AFT")
    }

    /// (name, model) from a DIAL / UPnP device description, nil unless it is a Fire TV.
    public static func describe(_ xml: String) -> (name: String, model: String)? {
        let maker = NetTVProto.xml(xml, "manufacturer")
        var model = NetTVProto.xml(xml, "modelName")
        if model.isEmpty { model = NetTVProto.xml(xml, "modelNumber") }
        guard isFireTV(maker: maker, model: model) else { return nil }
        let name = NetTVProto.xml(xml, "friendlyName")
        return (name.isEmpty ? "Fire TV" : name, model.isEmpty ? "Fire TV" : model)
    }

    public static let propsCommand = "echo $(getprop ro.product.manufacturer)/$(getprop ro.product.model)"

    /// The model when `propsCommand` printed an Amazon box, else nil.
    public static func model(fromProps out: String) -> String? {
        let line = out.trimmingCharacters(in: .whitespacesAndNewlines)
        guard let slash = line.firstIndex(of: "/") else { return nil }
        let maker = String(line[..<slash]), model = String(line[line.index(after: slash)...]).trimmingCharacters(in: .whitespaces)
        guard isFireTV(maker: maker, model: model) else { return nil }
        return model.isEmpty ? "Fire TV" : model
    }

    /// The keys a Fire TV takes as `input keyevent` (Android key codes, as the panel sends them).
    static let keys: Set<Int32> = [3, 4, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 19, 20, 21, 22, 23, 24, 25, 26, 66, 67,
                                    82, 84, 85, 86, 87, 88, 89, 90, 111, 126, 127, 164, 165, 166, 167, 175, 176, 224, 223]

    public static func keyCommand(_ code: Int32) -> String? {
        keys.contains(code) ? "input keyevent \(code)" : nil
    }

    /// Fire OS names of the usual apps, tried before the Android TV package.
    static let packages: [String: [String]] = [
        "com.google.android.youtube.tv": ["com.amazon.firetv.youtube"],
        "com.amazon.amazonvideo.livingroom": ["com.amazon.avod"],
    ]

    /// The packages to try for an app of the panel, Amazon's first.
    public static func packages(for package: String) -> [String] {
        (packages[package] ?? []) + (package.isEmpty ? [] : [package])
    }

    static func safePackage(_ p: String) -> Bool { NetTVProto.matches(p, "[A-Za-z][\\w]*(?:\\.[A-Za-z_][\\w]*)+") }

    public static func launchCommand(_ package: String) -> String? {
        safePackage(package) ? "monkey -p \(package) -c android.intent.category.LAUNCHER 1" : nil
    }

    /// `monkey` prints this when the package isn't on the box.
    public static func launchFailed(_ output: String) -> Bool {
        let o = output.lowercased()
        return o.contains("no activities found") || o.contains("monkey aborted") || o.contains("error:")
    }

    /// One shell word in single quotes.
    public static func quote(_ s: String) -> String { "'" + s.replacingOccurrences(of: "'", with: "'\\''") + "'" }

    /// A link: YouTube in Amazon's YouTube app, a file / stream in the player that takes it, a page
    /// in whatever opens it. nil for what isn't a web link.
    public static func viewCommand(_ url: String, mime: String?) -> String? {
        let u = url.trimmingCharacters(in: .whitespacesAndNewlines)
        guard u.range(of: "^https?://\\S+$", options: [.regularExpression, .caseInsensitive]) != nil else { return nil }
        var cmd = "am start -a android.intent.action.VIEW -d \(quote(u))"
        if let mime, !mime.isEmpty { cmd += " -t \(quote(mime))" }
        let s = u.lowercased()
        if s.contains("youtube.com") || s.contains("youtu.be") { cmd += " -p com.amazon.firetv.youtube" }
        return cmd
    }

    /// What `am start` prints when nothing took the link.
    public static func viewFailed(_ output: String) -> Bool {
        let o = output.lowercased()
        return o.contains("error:") || o.contains("unable to resolve intent")
    }

    /// Where Fire OS keeps its ADB switch, for the line in the panel.
    public static let adbHint = "On the Fire TV: Settings → My Fire TV → Developer options → ADB debugging: On."
}
