import Foundation
import Testing
@testable import FlingKit

@MainActor
struct WiFiGuestTests {
    @Test func kindFromThePasswordByTheStandards() {
        #expect(WiFiSecurity.of(password: nil) == .open)
        #expect(WiFiSecurity.of(password: "") == .open)
        #expect(WiFiSecurity.of(password: "12345678") == .wpa)                       // 8: the shortest WPA
        #expect(WiFiSecurity.of(password: String(repeating: "x", count: 63)) == .wpa)
        #expect(WiFiSecurity.of(password: String(repeating: "a", count: 64)) == .wpa)  // a raw PSK in hex
        #expect(WiFiSecurity.of(password: String(repeating: "x", count: 64)) == nil)
        #expect(WiFiSecurity.of(password: "abcde") == .wep)                          // 5: only WEP can be that short
        #expect(WiFiSecurity.of(password: "0123456789") == .wpa)                     // 10 / 13 / 26 fit both: WPA, WEP is rare now
        #expect(WiFiSecurity.of(password: "short") == .wep)
        #expect(WiFiSecurity.of(password: "1234567") == nil)
    }

    @Test func qrTextEscapesWhatTheFormatNeeds() {
        #expect(WiFiQR.text(ssid: "Home", password: "pass word", security: .wpa, hidden: false)
                == "WIFI:T:WPA;S:Home;P:pass word;;")
        #expect(WiFiQR.text(ssid: #"a;b,c:d\e"f"#, password: "p;1", security: .wpa, hidden: true)
                == #"WIFI:T:WPA;S:a\;b\,c\:d\\e\"f;P:p\;1;H:true;;"#)
        #expect(WiFiQR.text(ssid: "Cafe", password: nil, security: .open, hidden: false) == "WIFI:T:nopass;S:Cafe;;")
        #expect(WiFiQR.png("WIFI:T:nopass;S:Cafe;;")?.hasPrefix("data:image/png;base64,") == true)
    }

    @Test func readsWhatNetworksetupPrints() {
        let ports = "\nHardware Port: Ethernet\nDevice: en1\nEthernet Address: x\n\nHardware Port: Wi-Fi\nDevice: en0\nEthernet Address: y\n"
        #expect(WiFiSaved.device(ports) == "en0")
        let list = "Preferred networks on en0:\n\tHome\n\tCafe: 2.4\n\tHome\n"
        #expect(WiFiSaved.networks(list) == ["Home", "Cafe: 2.4"])
    }

    @Test func readsThePasswordSecurityPrints() {
        #expect(WiFiSaved.password("password: \"deadbeef12\"\nkeychain: \"/x\"\n") == "deadbeef12")   // hex digits, and a password
        // a quote, a backslash, a letter that is not ASCII: the bytes are in the hex
        #expect(WiFiSaved.password("password: 0x706C61696E2022715C2070617373  \"plain \"q\\134 pass\"\n") == #"plain "q\ pass"#)
        #expect(WiFiSaved.password("password: 0xD0BFD0B0D180D0BED0BBD18C2D31  \"\\320\\277-1\"\n") == "пароль-1")
        #expect(WiFiSaved.password("password: \n") == "")
        #expect(WiFiSaved.password("security: SecKeychainSearchCopyNext: The specified item could not be found in the keychain.\n") == nil)
        #expect(WiFiSaved.password("password: 0xD0  \"\\320\"\n") == nil)                                // not UTF-8
    }

    private func provider(password: (Int32, String, String), kind: WiFiSavedKind? = nil) -> WiFiGuestProvider {
        WiFiGuestProvider(run: { path, args in
            if path.hasSuffix("networksetup") {
                return args.first == "-listallhardwareports" ? (0, "Hardware Port: Wi-Fi\nDevice: en0\n", "")
                                                              : (0, "Preferred networks on en0:\n\tHome\n\tCafe\n", "")
            }
            #expect(args.contains("AirPort network password"))
            #expect(args.contains("-g") && !args.contains("-w"))
            return password
        }, kind: { _ in kind })
    }

    private func said(_ p: WiFiGuestProvider, _ ssid: String = "Home") async -> String {
        do {
            _ = try await p.widgetCall("card", ["ssid": ssid])
            return "a card"
        } catch let e as WidgetError { return e.message } catch { return "\(error)" }
    }

    @Test func cardForASavedNetwork() async throws {
        let card = try await provider(password: (0, "", "password: \"s3cret;pass\"\n")).widgetCall("card", ["ssid": "Home"]) as? [String: Any]
        #expect(card?["security"] as? String == "WPA")
        #expect(card?["password"] as? String == "s3cret;pass")
        #expect((card?["qr"] as? String)?.hasPrefix("data:image/png") == true)
        // no profile of it and nothing saved: read as open, as before
        let open = try await provider(password: (44, "", "could not be found")).widgetCall("card", ["ssid": "Cafe"]) as? [String: Any]
        #expect(open?["security"] as? String == "nopass")
        // not ASCII: as saved, not as hex digits
        let ru = try await provider(password: (0, "", "password: 0xD0BFD0B0D180D0BED0BBD18C2D31  \"x\"\n"), kind: .personal)
            .widgetCall("card", ["ssid": "Home"]) as? [String: Any]
        #expect(ru?["password"] as? String == "пароль-1")
        #expect(ru?["security"] as? String == "WPA")
    }

    @Test func theKindIsTheSavedProfilesNotAGuess() async throws {
        // saved with a password that is not in the keychain: said so, not shown as an open network
        #expect(await said(provider(password: (44, "", "could not be found"), kind: .personal)) == "noPassword")
        #expect(await said(provider(password: (44, "", ""), kind: .wep)) == "noPassword")
        #expect(await said(provider(password: (0, "", "password: \"x\"\n"), kind: .enterprise)) == "enterprise")
        // an open network asks for nothing
        let asked = Locked(0)
        let p = WiFiGuestProvider(run: { path, args in
            if path.hasSuffix("networksetup") {
                return args.first == "-listallhardwareports" ? (0, "Hardware Port: Wi-Fi\nDevice: en0\n", "")
                                                              : (0, "Preferred networks on en0:\n\tCafe\n", "")
            }
            asked.mutate { $0 += 1 }
            return (0, "", "password: \"left over\"\n")
        }, kind: { _ in .open })
        let open = try await p.widgetCall("card", ["ssid": "Cafe"]) as? [String: Any]
        #expect(open?["security"] as? String == "nopass")
        #expect(open?["password"] is NSNull)
        #expect(asked.get() == 0)
        // 13 characters fit WEP and WPA: the profile says which
        let wep = try await provider(password: (0, "", "password: \"0123456789abc\"\n"), kind: .wep).widgetCall("card", ["ssid": "Home"]) as? [String: Any]
        #expect(wep?["security"] as? String == "WEP")
    }

    private final class Kept: WiFiGuestKeep, @unchecked Sendable {
        let all = Locked<[String: String]>([:])
        func password(_ ssid: String) -> String? { all.get()[ssid] }
        func set(_ password: String, for ssid: String) { all.mutate { $0[ssid] = password } }
        func remove(_ ssid: String) { all.mutate { $0[ssid] = nil } }
        func names() -> [String] { Array(all.get().keys) }
    }

    /// macOS is asked for the Mac's password once a network: then the password is kept, until
    /// "Forget", and asked for again only when told the network's password changed.
    @Test func aPasswordReadOnceIsKept() async throws {
        let asked = Locked(0), now = Locked("first-pass")
        let kept = Kept()
        let p = WiFiGuestProvider(run: { path, args in
            if path.hasSuffix("networksetup") {
                return args.first == "-listallhardwareports" ? (0, "Hardware Port: Wi-Fi\nDevice: en0\n", "")
                                                              : (0, "Preferred networks on en0:\n\tHome\n\tCafe\n", "")
            }
            asked.mutate { $0 += 1 }
            return (0, "", "password: \"\(now.get())\"\n")
        }, kind: { _ in .personal }, keep: kept)
        func card(_ args: [String: Any]) async throws -> [String: Any] { try #require(try await p.widgetCall("card", args) as? [String: Any]) }
        func keptNow() async throws -> [String] { (try await p.widgetCall("networks", [:]) as? [String: Any])?["kept"] as? [String] ?? ["?"] }

        #expect(try await keptNow() == [])
        let first = try await card(["ssid": "Home"])
        #expect(first["password"] as? String == "first-pass" && first["kept"] as? Bool == true && asked.get() == 1)
        #expect(try await keptNow() == ["Home"])
        let second = try await card(["ssid": "Home"])
        #expect(second["password"] as? String == "first-pass" && asked.get() == 1, "not asked again")
        _ = try await card(["ssid": "Cafe"])
        #expect(asked.get() == 2, "another network is asked for itself")
        now.mutate { $0 = "second-pass" }
        #expect(try await card(["ssid": "Home"])["password"] as? String == "first-pass")
        let fresh = try await card(["ssid": "Home", "fresh": true])
        #expect(fresh["password"] as? String == "second-pass" && asked.get() == 3 && kept.password("Home") == "second-pass")
        _ = try await p.widgetCall("forget", ["ssid": "Home"])
        #expect(try await keptNow() == ["Cafe"])
        _ = try await card(["ssid": "Home"])
        #expect(asked.get() == 4, "forgotten: macOS asks again")
        await #expect(throws: WidgetError.self) { _ = try await p.widgetCall("forget", ["ssid": ""]) }
    }

    /// A cancelled question keeps nothing; without a keep (as before) every card asks.
    @Test func nothingIsKeptOfACancelledOrUnkeptRead() async throws {
        let kept = Kept()
        let cancelled = WiFiGuestProvider(run: { path, args in
            if path.hasSuffix("networksetup") {
                return args.first == "-listallhardwareports" ? (0, "Hardware Port: Wi-Fi\nDevice: en0\n", "") : (0, "Preferred networks on en0:\n\tHome\n", "")
            }
            return (128, "", "")
        }, kind: { _ in .personal }, keep: kept)
        #expect(await said(cancelled) == "cancelled" && kept.names().isEmpty)
        let plain = try await provider(password: (0, "", "password: \"x-pass-1\"\n")).widgetCall("card", ["ssid": "Home"]) as? [String: Any]
        #expect(plain?["kept"] as? Bool == false)
    }

    @Test func onlySavedNetworksAndCancelIsSaid() async {
        await #expect(throws: WidgetError.self) {
            _ = try await self.provider(password: (0, "", "password: \"x\"\n")).widgetCall("card", ["ssid": "Someone else's"])
        }
        // by the status: the text is in the Mac's language
        #expect(await said(provider(password: (128, "", "security: SecKeychainSearchCopyNext: Пользователь отменил операцию."))) == "cancelled")
        #expect(await said(provider(password: (1, "", "User canceled the operation."))) == "cancelled")
        #expect(await said(provider(password: (51, "", "auth failed"))) == "failed")
    }

    /// The panel is told while macOS asks, and told again whatever the answer.
    @Test func saysWhenMacOSAsks() async {
        for answer in [(Int32(0), "", "password: \"12345678\"\n"), (128, "", ""), (44, "", "")] {
            let seen = Locked<[Bool]>([])
            let p = provider(password: answer, kind: .personal)
            p.asking = { on in seen.mutate { $0.append(on) } }
            _ = await said(p)
            #expect(seen.get() == [true, false])
        }
    }

    /// "wifi" answers only the bundled module, and its password arrives as saved (not scrubbed).
    @Test func onlyOurOwnModuleAndThePasswordUntouched() async {
        let w = InstalledWidget(module: "MMM-FlingPortWiFi", version: "1", permissions: [.wifi], needsServer: false,
                                hosts: [], config: "{}", height: 0, enabled: true)
        let p = provider(password: (0, "", "password: \"192.168.1.10:ab\"\n"))
        let b = WidgetBridge(widget: w, store: WidgetKV(file: FakeModule.tempFolder().appendingPathComponent("s.json")),
                             tv: nil, provider: { $0 == "wifi" ? p : nil })
        b.active = true
        let before = WidgetBridge.ownWiFiModule
        defer { WidgetBridge.ownWiFiModule = before }
        WidgetBridge.ownWiFiModule = { _ in false }                 // a module of that name, not ours
        #expect(await b.call("wifi.networks", "{}") == .error("permission not granted"))
        WidgetBridge.ownWiFiModule = { $0.module == "MMM-FlingPortWiFi" }
        guard case .json(let text) = await b.call("wifi.card", #"{"ssid":"Home"}"#) else { Issue.record("no card"); return }
        #expect(text.contains("192.168.1.10:ab"))
    }
}
