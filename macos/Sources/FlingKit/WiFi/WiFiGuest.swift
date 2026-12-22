// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
//
// Port (macOS): "Wi-Fi for guests" — a QR code that joins a Wi-Fi network this Mac has saved.
// The list of saved networks comes from `networksetup` (no password asked); a network's password
// from the System keychain through `security`, which makes macOS ask for an administrator's
// password each time. Only FlingPort's own bundled widget gets it (WidgetBridge.ownWiFiModule).
// What kind a network is (open, WEP, WPA, with an account) comes from the Mac's own saved profile
// of it (CoreWLAN), so a network whose password is not in the keychain is not taken for an open one.
import CoreImage
import CoreWLAN
import Foundation
import Security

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

/// What the Mac saved about a network besides its password.
public enum WiFiSavedKind: Sendable, Equatable {
    case open, wep, personal
    /// Signs in with an account or a certificate (802.1X): a QR code can't carry that.
    case enterprise

    /// The saved profiles of this Mac's Wi-Fi, by network name. Needs no permission and asks nothing.
    public static let ofThisMac: @Sendable (String) -> WiFiSavedKind? = { ssid in
        let profiles = CWWiFiClient.shared().interface()?.configuration()?.networkProfiles.array as? [CWNetworkProfile]
        guard let p = profiles?.first(where: { $0.ssid == ssid }) else { return nil }
        switch p.security {
        case .none: return .open
        case .WEP: return .wep
        case .wpaPersonal, .wpaPersonalMixed, .wpa2Personal, .personal, .wpa3Personal, .wpa3Transition: return .personal
        case .dynamicWEP, .wpaEnterprise, .wpaEnterpriseMixed, .wpa2Enterprise, .enterprise, .wpa3Enterprise: return .enterprise
        default: return nil                 // unknown, or one macOS adds later: worked out from the password
        }
    }
}

/// What `networksetup` and `security` print.
public enum WiFiSaved {
    /// What `security find-generic-password -g` writes to standard error → the password.
    /// `password: "text"` when it is plain; `password: 0x70C3A4  "p\303\244"` when a byte of it is not
    /// plain ASCII (or is a quote or a backslash): then the bytes are read from the hex, as UTF-8.
    /// (`-w` prints such a password as bare hex digits, which can't be told from a password made
    /// of hex digits.) Nil: no such line.
    public static func password(_ printed: String) -> String? {
        let mark = "password: "
        guard let line = printed.split(separator: "\n", omittingEmptySubsequences: true).first(where: { $0.hasPrefix(mark) }) else { return nil }
        let rest = line.dropFirst(mark.count)
        if rest.hasPrefix("0x") {
            let hex = rest.dropFirst(2).prefix { $0.isHexDigit }
            guard hex.count % 2 == 0 else { return nil }
            var bytes: [UInt8] = []
            var i = hex.startIndex
            while i < hex.endIndex {
                let j = hex.index(i, offsetBy: 2)
                guard let b = UInt8(hex[i..<j], radix: 16) else { return nil }
                bytes.append(b)
                i = j
            }
            return String(bytes: bytes, encoding: .utf8)
        }
        if rest.count >= 2, rest.hasPrefix("\""), rest.hasSuffix("\"") { return String(rest.dropFirst().dropLast()) }
        return rest.isEmpty ? "" : nil
    }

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

/// Port: the passwords the person has let FlingPort read once, kept so macOS doesn't ask for the Mac's
/// password each time the code is shown. Only networks whose code was shown; "Forget" removes one.
public protocol WiFiGuestKeep: Sendable {
    func password(_ ssid: String) -> String?
    func set(_ password: String, for ssid: String)
    func remove(_ ssid: String)
    /// The networks that have one. Reads no password, so macOS asks nothing.
    func names() -> [String]
}

/// The login Keychain ("Flingport · Wi-Fi for guests" in Keychain Access), as KeychainKodiLogins.
public struct KeychainWiFiGuestKeep: WiFiGuestKeep {
    static let service = "Flingport · Wi-Fi for guests"
    public init() {}

    private func query(_ ssid: String?) -> [String: Any] {
        var q: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: Self.service]
        if let ssid { q[kSecAttrAccount as String] = ssid }
        return q
    }

    public func password(_ ssid: String) -> String? {
        var q = query(ssid)
        q[kSecReturnData as String] = true
        q[kSecMatchLimit as String] = kSecMatchLimitOne
        var out: CFTypeRef?
        guard SecItemCopyMatching(q as CFDictionary, &out) == errSecSuccess, let data = out as? Data else { return nil }
        return String(data: data, encoding: .utf8)
    }

    public func set(_ password: String, for ssid: String) {
        remove(ssid)
        var q = query(ssid)
        q[kSecValueData as String] = Data(password.utf8)
        SecItemAdd(q as CFDictionary, nil)
    }

    public func remove(_ ssid: String) { SecItemDelete(query(ssid) as CFDictionary) }

    public func names() -> [String] {
        var q = query(nil)
        q[kSecReturnAttributes as String] = true
        q[kSecMatchLimit as String] = kSecMatchLimitAll
        var out: CFTypeRef?
        guard SecItemCopyMatching(q as CFDictionary, &out) == errSecSuccess, let items = out as? [[String: Any]] else { return [] }
        return items.compactMap { $0[kSecAttrAccount as String] as? String }
    }
}

/// The provider for "wifi.networks", "wifi.card" and "wifi.forget" (WidgetBridge).
public final class WiFiGuestProvider: WidgetProvider {
    public var widgetEvent: ((Any) -> Void)?
    /// Runs a tool: (path, arguments) → (exit status, standard output, standard error).
    public typealias Run = @Sendable (String, [String]) async -> (Int32, String, String)
    private let run: Run
    private let kind: @Sendable (String) -> WiFiSavedKind?
    /// nil: nothing is kept, macOS asks every time (tests; the app passes the Keychain).
    private let keep: WiFiGuestKeep?
    /// macOS is about to ask for the Mac's password (true) and has been answered (false): its
    /// window belongs to another program, and the panel must not close for it (WidgetGlue).
    public var asking: (@Sendable (Bool) -> Void)?

    public init(run: @escaping Run = WiFiGuestProvider.process,
                kind: @escaping @Sendable (String) -> WiFiSavedKind? = WiFiSavedKind.ofThisMac,
                keep: WiFiGuestKeep? = nil) {
        self.run = run
        self.kind = kind
        self.keep = keep
    }

    public func widgetsActive(_ active: Bool) {}

    public func widgetCall(_ method: String, _ args: [String: Any]) async throws -> Any {
        switch method {
        case "networks":
            let all = try await networks()
            let kept = keep?.names() ?? []
            return ["networks": all, "kept": all.filter(kept.contains)]
        case "card":
            guard let ssid = args["ssid"] as? String, !ssid.isEmpty, ssid.utf8.count <= 32 else {
                throw WidgetError(WidgetBridge.Refusal.args)
            }
            return try await card(ssid: ssid, hidden: args["hidden"] as? Bool ?? false, fresh: args["fresh"] as? Bool ?? false)
        case "forget":
            guard let ssid = args["ssid"] as? String, !ssid.isEmpty, ssid.utf8.count <= 32 else {
                throw WidgetError(WidgetBridge.Refusal.args)
            }
            keep?.remove(ssid)
            return ["ok": true]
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
    /// A password read before is kept (`WiFiGuestKeep`) and macOS isn't asked again; `fresh`: ask anyway
    /// (the network's password was changed).
    func card(ssid: String, hidden: Bool, fresh: Bool = false) async throws -> [String: Any] {
        // only a network this Mac has saved: no reading of other keychain items by name
        guard try await networks().contains(ssid) else { throw WidgetError(WidgetBridge.Refusal.args) }
        let saved = kind(ssid)
        if saved == .enterprise { throw WidgetError("enterprise") }
        var password: String?
        var kept = false
        if saved != .open, !fresh, let keep {
            // the Keychain may ask to let this FlingPort in (after an update): its window, like macOS's
            asking?(true)
            password = keep.password(ssid)
            asking?(false)
            kept = password != nil
        }
        if saved != .open, !kept {                      // an open network has nothing to ask for
            asking?(true)
            // -g, not -w: see WiFiSaved.password. The password comes on standard error.
            let (status, _, err) = await run("/usr/bin/security",
                                             ["find-generic-password", "-D", "AirPort network password", "-a", ssid, "-g",
                                              "/Library/Keychains/System.keychain"])
            asking?(false)
            switch status {
            case 0:
                guard let p = WiFiSaved.password(err) else { throw WidgetError("failed") }
                password = p
                if !p.isEmpty { keep?.set(p, for: ssid); kept = keep != nil }
            case 44:                                    // errSecItemNotFound: nothing saved
                password = nil
            case 128:                                   // errSecUserCanceled; its text is in the Mac's language
                throw WidgetError("cancelled")
            default:
                throw WidgetError(err.lowercased().contains("cancel") ? "cancelled" : "failed")
            }
        }
        let security: WiFiSecurity
        switch saved {
        case .open?:
            security = .open
        case .wep?, .personal?:
            // saved as a network with a password, and the password is not in this keychain (it was
            // removed, or never came with the profile): not an open network — a code saying so
            // would not join it
            guard let p = password, !p.isEmpty else { throw WidgetError("noPassword") }
            security = saved == .wep ? .wep : .wpa
        default:                                        // no profile of it: from the password itself
            guard let s = WiFiSecurity.of(password: password) else { throw WidgetError("unknownKind") }
            security = s
        }
        let text = WiFiQR.text(ssid: ssid, password: password, security: security, hidden: hidden)
        return ["ssid": ssid, "security": security.rawValue, "hidden": hidden,
                "password": password ?? NSNull(), "qr": WiFiQR.png(text) ?? NSNull(), "kept": kept]
    }

    public nonisolated static let process: Run = { path, args in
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
