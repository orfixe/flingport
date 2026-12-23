// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation

/// Port: did a browser open this connection? An extension can take Origin and every Sec-Fetch-* off
/// its requests (declarativeNetRequest) and look like a program of this Mac; the system still knows
/// which process holds the other end of the socket.
public enum BrowserCaller {
    /// `port`: the other end's. `mine`: the one connected to. Nobody found (it hung up already, or
    /// belongs to another user) counts as a browser: a program waiting for its answer is always found.
    public static func isBrowser(port: UInt16, mine: UInt16) -> Bool {
        let owners = WidgetCaller.processes().filter { WidgetCaller.holds($0, local: port, remote: mine) }
        return owners.isEmpty || owners.contains { WidgetCaller.path($0).map(isBrowser(program:)) ?? true }
    }

    /// The request comes from a helper deep inside the browser, so every bundle around the program
    /// counts. No list of names: a browser is what opens http links, whatever it is called.
    static func isBrowser(program path: String) -> Bool {
        if path.contains("/com.apple.WebKit.") { return true }      // Safari's network process is the system's own
        var dir = (path as NSString).deletingLastPathComponent
        while dir.count > 1 {
            // Chromium inside another app (Electron…): its network process, "(Aperitif)" since Chrome 159
            if dir.hasSuffix(" Helper.app") || dir.hasSuffix(" Helper (Aperitif).app") { return true }
            let plist = URL(fileURLWithPath: dir).appendingPathComponent("Contents/Info.plist")
            if let data = try? Data(contentsOf: plist) {
                guard let info = try? PropertyListSerialization.propertyList(from: data, format: nil) as? [String: Any] else { return true }
                let types = info["CFBundleURLTypes"] as? [[String: Any]] ?? []
                let schemes = types.flatMap { $0["CFBundleURLSchemes"] as? [String] ?? [] }.map { $0.lowercased() }
                if schemes.contains("http") || schemes.contains("https") { return true }
            } else if dir.hasSuffix(".app") { return true }         // an app that can't be read
            dir = (dir as NSString).deletingLastPathComponent
        }
        return false
    }
}
