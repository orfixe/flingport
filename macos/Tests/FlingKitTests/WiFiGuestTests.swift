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

    private func provider(password: (Int32, String, String)) -> WiFiGuestProvider {
        WiFiGuestProvider { path, args in
            if path.hasSuffix("networksetup") {
                return args.first == "-listallhardwareports" ? (0, "Hardware Port: Wi-Fi\nDevice: en0\n", "")
                                                              : (0, "Preferred networks on en0:\n\tHome\n\tCafe\n", "")
            }
            #expect(args.contains("AirPort network password"))
            return password
        }
    }

    @Test func cardForASavedNetwork() async throws {
        let card = try await provider(password: (0, "s3cret;pass\n", "")).widgetCall("card", ["ssid": "Home"]) as? [String: Any]
        #expect(card?["security"] as? String == "WPA")
        #expect(card?["password"] as? String == "s3cret;pass")
        #expect((card?["qr"] as? String)?.hasPrefix("data:image/png") == true)
        let open = try await provider(password: (44, "", "could not be found")).widgetCall("card", ["ssid": "Cafe"]) as? [String: Any]
        #expect(open?["security"] as? String == "nopass")
    }

    @Test func onlySavedNetworksAndCancelIsSaid() async {
        await #expect(throws: WidgetError.self) {
            _ = try await self.provider(password: (0, "x", "")).widgetCall("card", ["ssid": "Someone else's"])
        }
        do {
            _ = try await provider(password: (128, "", "User canceled the operation.")).widgetCall("card", ["ssid": "Home"])
            Issue.record("expected cancelled")
        } catch let e as WidgetError {
            #expect(e.message == "cancelled")
        } catch { Issue.record("\(error)") }
    }

    /// "wifi" answers only the bundled module, and its password arrives as saved (not scrubbed).
    @Test func onlyOurOwnModuleAndThePasswordUntouched() async {
        let w = InstalledWidget(module: "MMM-FlingportWiFi", version: "1", permissions: [.wifi], needsServer: false,
                                hosts: [], config: "{}", height: 0, enabled: true)
        let p = provider(password: (0, "192.168.1.10:ab\n", ""))
        let b = WidgetBridge(widget: w, store: WidgetKV(file: FakeModule.tempFolder().appendingPathComponent("s.json")),
                             tv: nil, provider: { $0 == "wifi" ? p : nil })
        b.active = true
        let before = WidgetBridge.ownWiFiModule
        defer { WidgetBridge.ownWiFiModule = before }
        WidgetBridge.ownWiFiModule = { _ in false }                 // a module of that name, not ours
        #expect(await b.call("wifi.networks", "{}") == .error("permission not granted"))
        WidgetBridge.ownWiFiModule = { $0.module == "MMM-FlingportWiFi" }
        guard case .json(let text) = await b.call("wifi.card", #"{"ssid":"Home"}"#) else { Issue.record("no card"); return }
        #expect(text.contains("192.168.1.10:ab"))
    }
}
