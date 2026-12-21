// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
//
// Port (macOS): "Wi-Fi for guests" — a QR code that joins a Wi-Fi network this Mac has saved.
// The list of saved networks comes from `networksetup` (no password asked); a network's password
// from the System keychain through `security`, which makes macOS ask for an administrator's
// password each time. Only Flingport's own bundled widget gets it (WidgetBridge.ownWiFiModule).
import CoreImage
import Foundation

/// The kind of network, as a Wi-Fi QR code names it ("T:" field).
public enum WiFiSecurity: String, Sendable, Equatable {
    case wpa = "WPA"            // WPA, WPA2 and WPA3 Personal: phones read "WPA" as all three
    case wep = "WEP"
    case open = "nopass"

    /// From the saved password itself — the rules of the standards, no guess: a WPA passphrase
    /// is 8 to 63 characters or 64 hex digits; a WEP key is 5 or 13 characters, or 10 or 26 hex
    /// digits; no password saved is an open network. Nil: a password neither could be.
    /// 10, 13 and 26 characters fit both; they are read as WPA — WEP is all but gone from routers,
    /// and only a 5-character key (or one under 8) can be nothing but WEP.
    public static func of(password: String?) -> WiFiSecurity? {
        guard let p = password, !p.isEmpty else { return .open }
        let n = p.count
        let hex = p.allSatisfy(\.isHexDigit)
        if (8...63).contains(n) || (n == 64 && hex) { return .wpa }
        if n == 5 || n == 13 || ((n == 10 || n == 26) && hex) { return .wep }
        return nil
    }
}

public enum WiFiQR {
    /// `WIFI:T:WPA;S:name;P:password;H:true;;` — `\ ; , : "` escaped with a backslash, as the
    /// format wants (the module MMM-WiFiPassword left them as they were, and such codes failed).
    public static func text(ssid: String, password: String?, security: WiFiSecurity, hidden: Bool) -> String {
        var s = "WIFI:T:" + security.rawValue + ";S:" + escape(ssid) + ";"
        if security != .open, let p = password, !p.isEmpty { s += "P:" + escape(p) + ";" }
        if hidden { s += "H:true;" }
        return s + ";"
    }

    static func escape(_ s: String) -> String {
        var out = ""
        for ch in s {
            if "\\;,:\"".contains(ch) { out.append("\\") }
            out.append(ch)
        }
        return out
    }

    /// A PNG of the code, black on white with the quiet zone, as a data: URL.
    public static func png(_ text: String, size: Int = 512) -> String? {
        guard let filter = CIFilter(name: "CIQRCodeGenerator") else { return nil }
        filter.setValue(Data(text.utf8), forKey: "inputMessage")
        filter.setValue("M", forKey: "inputCorrectionLevel")
        guard let code = filter.outputImage else { return nil }
        let scale = max(1, (CGFloat(size) / (code.extent.width + 8)).rounded(.down))
        let scaled = code.transformed(by: CGAffineTransform(scaleX: scale, y: scale))
        let quiet = 4 * scale
        let canvas = CGRect(x: 0, y: 0, width: scaled.extent.width + 2 * quiet, height: scaled.extent.height + 2 * quiet)
        let image = scaled.transformed(by: CGAffineTransform(translationX: quiet, y: quiet))
            .composited(over: CIImage(color: .white).cropped(to: canvas))
        let ctx = CIContext(options: [.useSoftwareRenderer: false])
        guard let cs = CGColorSpace(name: CGColorSpace.sRGB),
              let data = ctx.pngRepresentation(of: image, format: .RGBA8, colorSpace: cs) else { return nil }
        return "data:image/png;base64," + data.base64EncodedString()
    }
}

/// What `networksetup` and `security` print.
public enum WiFiSaved {
    /// `networksetup -listallhardwareports` → the Wi-Fi port's device ("en0").
    public static func device(_ ports: String) -> String? {
        var wifi = false
        for line in ports.split(separator: "\n") {
            if line.hasPrefix("Hardware Port:") { wifi = line.contains("Wi-Fi") || line.contains("AirPort") }
            else if wifi, line.hasPrefix("Device:") {
                return line.dropFirst("Device:".count).trimmingCharacters(in: .whitespaces)
            }
        }
        return nil
    }

    /// `networksetup -listpreferredwirelessnetworks en0` → the names, in the Mac's order.
    public static func networks(_ list: String) -> [String] {
        var out: [String] = []
        for line in list.split(separator: "\n", omittingEmptySubsequences: true).dropFirst()
        where line.hasPrefix("\t") {
            let name = String(line.dropFirst())
            if !name.isEmpty, !out.contains(name) { out.append(name) }
        }
        return out
    }
}

/// The provider for "wifi.networks" and "wifi.card" (WidgetBridge).
public final class WiFiGuestProvider: WidgetProvider {
    public var widgetEvent: ((Any) -> Void)?
    /// Runs a tool: (path, arguments) → (exit status, standard output, standard error).
    public typealias Run = @Sendable (String, [String]) async -> (Int32, String, String)
    private let run: Run

    public init(run: @escaping Run = WiFiGuestProvider.process) { self.run = run }

    public func widgetsActive(_ active: Bool) {}

    public func widgetCall(_ method: String, _ args: [String: Any]) async throws -> Any {
        switch method {
        case "networks":
            return ["networks": try await networks()]
        case "card":
            guard let ssid = args["ssid"] as? String, !ssid.isEmpty, ssid.utf8.count <= 32 else {
                throw WidgetError(WidgetBridge.Refusal.args)
            }
            return try await card(ssid: ssid, hidden: args["hidden"] as? Bool ?? false)
        default:
            throw WidgetError(WidgetBridge.Refusal.method)
        }
    }

    func networks() async throws -> [String] {
        let (s1, ports, _) = await run("/usr/sbin/networksetup", ["-listallhardwareports"])
        guard s1 == 0, let dev = WiFiSaved.device(ports) else { throw WidgetError("noWiFi") }
        let (s2, list, _) = await run("/usr/sbin/networksetup", ["-listpreferredwirelessnetworks", dev])
        guard s2 == 0 else { throw WidgetError("failed") }
        return WiFiSaved.networks(list)
    }

    /// Asks macOS for the password (it shows its own dialog), then the card's fields.
    func card(ssid: String, hidden: Bool) async throws -> [String: Any] {
        // only a network this Mac has saved: no reading of other keychain items by name
        guard try await networks().contains(ssid) else { throw WidgetError(WidgetBridge.Refusal.args) }
        let (status, out, err) = await run("/usr/bin/security",
                                           ["find-generic-password", "-D", "AirPort network password", "-a", ssid, "-w",
                                            "/Library/Keychains/System.keychain"])
        var password: String?
        switch status {
        case 0:
            password = out.hasSuffix("\n") ? String(out.dropLast()) : out
        case 44:                                        // errSecItemNotFound: nothing saved
            password = nil
        default:
            throw WidgetError(err.lowercased().contains("cancel") ? "cancelled" : "failed")
        }
        guard let security = WiFiSecurity.of(password: password) else { throw WidgetError("unknownKind") }
        let text = WiFiQR.text(ssid: ssid, password: password, security: security, hidden: hidden)
        return ["ssid": ssid, "security": security.rawValue, "hidden": hidden,
                "password": password ?? NSNull(), "qr": WiFiQR.png(text) ?? NSNull()]
    }

    public static let process: Run = { path, args in
        await withCheckedContinuation { done in
            let p = Process()
            p.executableURL = URL(fileURLWithPath: path)
            p.arguments = args
            let out = Pipe(), err = Pipe()
            p.standardOutput = out
            p.standardError = err
            // both pipes are read while it runs: a pipe holds 64 KB, and a process with more to say
            // (thousands of saved networks) would wait for a reader for ever
            let read = PipeRead()
            let both = DispatchGroup()
            p.terminationHandler = { p in
                both.notify(queue: .global()) { done.resume(returning: (p.terminationStatus, read.out, read.err)) }
            }
            both.enter(); both.enter()
            do { try p.run() } catch {
                p.terminationHandler = nil
                done.resume(returning: (-1, "", ""))
                return
            }
            DispatchQueue.global().async {
                read.out = String(decoding: out.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
                both.leave()
            }
            DispatchQueue.global().async {
                read.err = String(decoding: err.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
                both.leave()
            }
        }
    }
}

/// What a process wrote, filled by one reader per pipe (each sets its own field once).
private final class PipeRead: @unchecked Sendable {
    var out = ""
    var err = ""
}
