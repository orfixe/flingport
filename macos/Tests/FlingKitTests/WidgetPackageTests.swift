// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Testing
@testable import FlingKit

/// Small zips and folders with one thing wrong at a time.
enum FakeModule {
    static let js = Data(#"Module.register("MMM-Demo", { defaults: { a: 1 } });"#.utf8)

    struct Entry {
        var name: String
        var data = Data("x".utf8)
        var method = 0, flags = 0, mode = 0
        /// What the zip claims, when it isn't the truth.
        var size: Int?, packed: Int?
    }

    static func zip(_ entries: [Entry]) -> Data {
        var out = Data(), central = Data()
        for e in entries {
            let n = Data(e.name.utf8), off = out.count
            let packed = FakeAPK.le32(e.packed ?? e.data.count), size = FakeAPK.le32(e.size ?? e.data.count)
            let kind = FakeAPK.cat(FakeAPK.le16(e.flags), FakeAPK.le16(e.method), FakeAPK.le32(0), FakeAPK.le32(0))
            let sizes = FakeAPK.cat(packed, size, FakeAPK.le16(n.count), FakeAPK.le16(0))
            out += FakeAPK.cat(FakeAPK.le32(0x04034B50), FakeAPK.le16(20), kind, sizes, n, e.data)
            central += FakeAPK.cat(FakeAPK.le32(0x02014B50), FakeAPK.le16(0x0314), FakeAPK.le16(20), kind, sizes)
            // comment length, disk, internal attributes, external attributes (low, high)
            central += FakeAPK.cat(FakeAPK.le16(0), FakeAPK.le16(0), FakeAPK.le16(0), FakeAPK.le16(0), FakeAPK.le16(e.mode))
            central += FakeAPK.cat(FakeAPK.le32(off), n)
        }
        let cd = out.count, count = FakeAPK.le16(entries.count)
        out += central
        out += FakeAPK.cat(FakeAPK.le32(0x06054B50), FakeAPK.le16(0), FakeAPK.le16(0), count, count)
        out += FakeAPK.cat(FakeAPK.le32(central.count), FakeAPK.le32(cd), FakeAPK.le16(0))
        return out
    }

    static func good(_ more: [Entry] = []) -> Data { zip([Entry(name: "MMM-Demo.js", data: js)] + more) }

    static func tempFolder() -> URL {
        let u = FileManager.default.temporaryDirectory.appendingPathComponent("widgets-" + UUID().uuidString)
        try? FileManager.default.createDirectory(at: u, withIntermediateDirectories: true)
        return u
    }

    static func package(json: String? = nil) throws -> WidgetPackage {
        var files = ["MMM-Demo.js": js]
        if let json { files["package.json"] = Data(json.utf8) }
        return try WidgetPackage(files: files)
    }
}

func expectWidgetError<T>(_ message: String, sourceLocation: SourceLocation = #_sourceLocation, _ body: () throws -> T) {
    do {
        _ = try body()
        Issue.record("expected: \(message)", sourceLocation: sourceLocation)
    } catch {
        #expect((error as? WidgetError)?.message == message, sourceLocation: sourceLocation)
    }
}

struct WidgetPackageTests {
    typealias E = FakeModule.Entry

    @Test func readsAZip() throws {
        let p = try WidgetPackage.read(zip: FakeModule.good([E(name: "css/a.css")]))
        #expect(p.module.name == "MMM-Demo")
        #expect(p.files.keys.sorted() == ["MMM-Demo.js", "css/a.css"])
        #expect(p.module.permissions.isEmpty && p.module.suggestedHosts.isEmpty && !p.module.needsServer)
    }

    @Test func githubZipHasOneFolder() throws {
        let zip = FakeModule.zip([
            E(name: "MMM-Demo-main/", data: Data(), mode: 0x41ED),
            E(name: "MMM-Demo-main/.gitignore"),
            E(name: "MMM-Demo-main/MMM-Demo.js", data: FakeModule.js, mode: 0x81A4),
            E(name: "__MACOSX/MMM-Demo-main/._x"),
        ])
        let p = try WidgetPackage.read(zip: zip)
        #expect(p.module.name == "MMM-Demo")
        #expect(Array(p.files.keys) == ["MMM-Demo.js"])
    }

    @Test(arguments: ["../evil.js", "a/../../evil.js", "/etc/evil", "a//b", "./a", "a\\..\\b", "C:evil", "a/..", "bad\u{0}name", "new\nline"])
    func forbiddenNames(_ name: String) {
        expectWidgetError(WidgetText.badPath) { try WidgetPackage.read(zip: FakeModule.good([E(name: name)])) }
    }

    @Test func linksAndSpecialFiles() {
        for mode in [0xA1FF, 0x21A4, 0x11A4, 0x61A4, 0xC1A4] {       // link, devices, pipe, socket
            expectWidgetError(WidgetText.link) { try WidgetPackage.read(zip: FakeModule.good([E(name: "x", mode: mode)])) }
        }
        // a folder entry that claims to be a link
        let dir = E(name: "dir/", data: Data(), mode: 0xA1FF)
        expectWidgetError(WidgetText.link) { try WidgetPackage.read(zip: FakeModule.good([dir])) }
    }

    @Test func twoNamesForOneFile() {
        let pairs = [["a.js", "a.js"], ["a.js", "A.JS"], ["caf\u{E9}", "cafe\u{301}"], ["a", "a/b"], ["a/b", "a"]]
        for pair in pairs {
            let entries = pair.map { E(name: $0) }
            expectWidgetError(WidgetText.badPath) { try WidgetPackage.read(zip: FakeModule.good(entries)) }
        }
    }

    @Test func limits() {
        expectWidgetError(WidgetText.tooBig) { try WidgetPackage.read(zip: Data(count: WidgetPackage.maxPacked + 1)) }
        let many = (0..<WidgetPackage.maxFiles).map { E(name: "f\($0)") }        // and the module's own file
        expectWidgetError(WidgetText.tooBig) { try WidgetPackage.read(zip: FakeModule.good(many)) }
        // a zip bomb is refused by what it claims, before it is unpacked
        let bomb = E(name: "bomb", method: 8, size: WidgetPackage.maxUnpacked + 1)
        expectWidgetError(WidgetText.tooBig) { try WidgetPackage.read(zip: FakeModule.good([bomb])) }
        let parts = (0..<3).map { E(name: "b\($0)", method: 8, size: 8 << 20) }
        expectWidgetError(WidgetText.tooBig) { try WidgetPackage.read(zip: FakeModule.good(parts)) }
    }

    @Test func liesAboutSizes() {
        let bad = [E(name: "x", data: Data(count: 100), size: 1),             // stored, claims less
                   E(name: "x", data: Data(), method: 8, size: 5),            // deflated from nothing
                   E(name: "x", data: Data([1, 2, 3]), method: 8, size: 5),   // not deflate
                   E(name: "x", method: 12), E(name: "x", flags: 1),          // another method, encrypted
                   E(name: "x", size: 1 << 20, packed: 1 << 20)]              // past the end
        for e in bad { expectWidgetError(WidgetText.badZip) { try WidgetPackage.read(zip: FakeModule.good([e])) } }
        expectWidgetError(WidgetText.badZip) { try WidgetPackage.read(zip: Data("no zip".utf8)) }
    }

    @Test func folder() throws {
        let dir = FakeModule.tempFolder()
        defer { try? FileManager.default.removeItem(at: dir) }
        try FakeModule.js.write(to: dir.appendingPathComponent("MMM-Demo.js"))
        try Data("require('fs')".utf8).write(to: dir.appendingPathComponent("node_helper.js"))
        let p = try WidgetPackage.read(dir)
        #expect(p.module.needsServer)
        #expect(Array(p.files.keys) == ["MMM-Demo.js"])            // the server part isn't even kept
        try FileManager.default.createSymbolicLink(atPath: dir.path + "/passwd", withDestinationPath: "/etc/passwd")
        expectWidgetError(WidgetText.link) { try WidgetPackage.read(dir) }
    }

    @Test func moduleNames() throws {
        func read(_ file: String, _ text: String) throws -> WidgetPackage { try WidgetPackage(files: [file: Data(text.utf8)]) }
        expectWidgetError(WidgetText.notWidget) { try read("a.js", "alert(1)") }
        expectWidgetError(WidgetText.noFile) { try read("a.js", #"Module.register("MMM-B", {})"#) }
        expectWidgetError(WidgetText.badName) { try read("a b.js", #"Module.register("a b", {})"#) }
        #expect(try read("clock.js", "Module . register ( 'clock' , {})").module.name == "clock")
        for bad in ["", ".", "..", ".hidden", "a/b", "a b", "\u{43C}", String(repeating: "a", count: 65)] {
            #expect(!WidgetModule.nameOK(bad))
        }
        #expect(WidgetModule.key("MMM-A") != WidgetModule.key("mmm-a"))
    }

    @Test func permissionsComeFromPackageJSON() throws {
        let json = #"{"version":"1.2","flingport":{"permissions":["state","climate.set"],"hosts":["api.example.com","192.0.2.1","router.local"]}}"#
        let p = try FakeModule.package(json: json)
        #expect(p.module.permissions == [.state, .climateSet])
        #expect(p.module.suggestedHosts == ["api.example.com"])
        #expect(p.module.version == "1.2")
        expectWidgetError(WidgetText.badPermission) {
            try FakeModule.package(json: #"{"flingport":{"permissions":["shell"]}}"#)
        }
        #expect(try FakeModule.package(json: "not json").module.permissions.isEmpty)
        #expect(try FakeModule.package(json: #"{"permissions":["keys"]}"#).module.permissions.isEmpty)
    }

    @Test func hostsInTheSource() {
        let text = """
        fetch('https://api.example.com/v1'); // https://docs.example.org. http://plain.example.com
        https://192.0.2.7/ https://nas.local/ https://localhost/
        """
        #expect(WidgetModule.hosts(in: text) == ["api.example.com", "docs.example.org"])
    }

    @Test(arguments: ["127.0.0.1", "127.1", "2130706433", "0x7f.1", "0x7f000001", "[::1]", "localhost", "router", "tv.local",
                      "nas.lan", "x.home.arpa", "*.example.com", "example.com:8443", "example.com.", ".example.com", "a..com",
                      "-a.com", "exam ple.com", "example.com/x", "u@example.com", "\u{435}xample.com", ""])
    func hostsNobodyCanAllow(_ h: String) { #expect(WidgetHostName.checked(h) == nil) }
}

struct WidgetLibraryTests {
    @Test func installKeepsOnlyWhatWasApproved() throws {
        let root = FakeModule.tempFolder()
        defer { try? FileManager.default.removeItem(at: root) }
        let lib = WidgetLibrary(root: root)
        #expect(lib.widgets.isEmpty)
        let first = try FakeModule.package(json: #"{"flingport":{"permissions":["state"],"hosts":["api.example.com"]}}"#)
        try lib.install(first, hosts: [])
        #expect(lib.widgets.first?.hosts == [])                  // named by the module, not ticked by the person
        try lib.setHosts("MMM-Demo", ["api.example.com", "127.0.0.1", "api.example.com"])
        try lib.setConfig("MMM-Demo", #"{"city":"Example"}"#)
        try lib.setHeight("MMM-Demo", 9000)

        let again = try #require(WidgetLibrary(root: root).widgets.first)
        #expect(again.hosts == ["api.example.com"])
        #expect(again.permissions == [.state])
        #expect(again.height == 400)
        #expect(again.config == #"{"city":"Example"}"#)

        // a new version that wants more: its approval replaces the old one, the settings stay
        let second = try FakeModule.package(json: #"{"flingport":{"permissions":["keys"]}}"#)
        try lib.install(second, hosts: ["api.example.com"])
        #expect(lib.widgets.count == 1)
        #expect(lib.widgets[0].permissions == [.keys])
        #expect(lib.widgets[0].config == #"{"city":"Example"}"#)
        let attributes = try FileManager.default.attributesOfItem(atPath: root.path + "/index.json")
        #expect(attributes[.posixPermissions] as? Int == 0o600)

        try lib.remove("MMM-Demo")
        #expect(try FileManager.default.contentsOfDirectory(atPath: root.path) == ["index.json"])
    }

    @Test func aBundledModuleStartsWithTheCataloguesSettings() throws {
        let catalog = Data(#"{"v":1,"modules":[{"module":"MMM-Demo","title":{"en":"Demo","ru":"Демо"},"hosts":["api.example.com"],"hostsNotNeeded":["b.example.com"],"height":120,"config":{"en":{"a":1},"ru":{"a":2}}}]}"#.utf8)
        let ru = BundledWidget.read(catalog: catalog, language: "ru")
        let demo = try #require(ru["MMM-Demo"])
        #expect(demo == BundledWidget(title: "Демо", config: #"{"a":2}"#, height: 120, hosts: ["api.example.com"],
                                      notNeeded: ["b.example.com"]))
        #expect(demo.kind == nil)
        #expect(demo.offline == nil)
        let de = BundledWidget.read(catalog: Data(#"{"modules":[{"module":"A","title":{"en":"Back","ru":"Назад"},"config":{"en":{"x":1},"ru":{"x":2}}},{"module":"B","title":{"en":"New"}}]}"#.utf8),
                                    language: "de", words: ["Back": "Zurück"])
        #expect(de["A"]?.title == "Zurück" && de["B"]?.title == "New", "the catalog has only English and Russian")
        #expect(WidgetJSON.object(de["A"]?.config ?? "")?["x"] as? Int == 1)
        #expect(BundledWidget.read(catalog: nil, language: "en").isEmpty)

        let root = FakeModule.tempFolder()
        defer { try? FileManager.default.removeItem(at: root) }
        let lib = WidgetLibrary(root: root)
        try lib.install(FakeModule.package(), hosts: [], start: demo)
        #expect(lib.widgets[0].config == #"{"a":2}"#)
        #expect(lib.widgets[0].height == 120)
        try lib.setConfig("MMM-Demo", #"{"a":3}"#)
        try lib.install(FakeModule.package(), hosts: [], start: demo)
        #expect(lib.widgets[0].config == #"{"a":3}"#)            // the person's own stay
    }

    @Test func aBundledCatalogV2KeepsKindAndOffline() throws {
        let catalog = Data(#"{"v":2,"modules":[{"module":"MMM-Keys","kind":"module","title":{"en":"Keys"},"hosts":[],"height":0,"config":{"en":{}},"extra":true},{"module":"MMM-Now","kind":"miniapp","offline":true,"title":{"en":"Now"},"hosts":[],"height":0,"config":{"en":{}}},{"module":"MMM-Break","kind":"miniapp","offline":false,"title":{"en":"Break"},"hosts":[],"height":0,"config":{"en":{"minutes":10}}},{"module":"MMM-Odd","kind":"widget","offline":true,"title":{"en":"Odd"},"hosts":[],"height":0,"config":{"en":{}}}]}"#.utf8)
        let en = BundledWidget.read(catalog: catalog, language: "en")
        #expect(en.count == 4)
        #expect(en["MMM-Keys"] == BundledWidget(title: "Keys", config: "{}", height: 0, hosts: [], notNeeded: [],
                                                kind: .module, offline: nil))
        #expect(en["MMM-Now"] == BundledWidget(title: "Now", config: "{}", height: 0, hosts: [], notNeeded: [],
                                               kind: .miniapp, offline: true))
        #expect(en["MMM-Break"]?.kind == .miniapp)
        #expect(en["MMM-Break"]?.offline == false)
        #expect(en["MMM-Odd"]?.kind == nil)                      // unknown kind ignored
        #expect(en["MMM-Odd"]?.offline == true)

        let noVersion = Data(#"{"modules":[{"module":"A","title":{"en":"A"},"height":0,"config":{"en":{}}}]}"#.utf8)
        #expect(BundledWidget.read(catalog: noVersion, language: "en")["A"]?.kind == nil)
    }

    @Test func aCardAddedBefore0135IsKnownByItsOldName() {
        let catalog = Data(#"{"v":2,"modules":[{"module":"MMM-FlingPortKeys","kind":"module","title":{"en":"Quick keys"},"hosts":[],"hostsNotNeeded":["x.example.com"],"height":0,"config":{"en":{}}},{"module":"MMM-FlingportWiFi","kind":"module","title":{"en":"Wi-Fi for guests"},"hosts":[],"height":0,"config":{"en":{}}}]}"#.utf8)
        let en = BundledWidget.read(catalog: catalog, language: "en")
        #expect(BundledWidget.find("MMM-FlingPortKeys", in: en)?.title == "Quick keys")
        #expect(BundledWidget.find("MMM-FlingportKeys", in: en)?.title == "Quick keys")     // added in 0.13.4
        #expect(BundledWidget.find("MMM-FlingportKeys", in: en)?.notNeeded == ["x.example.com"])
        #expect(BundledWidget.find("MMM-FlingportWiFi", in: en)?.title == "Wi-Fi for guests")   // the Mac's own kept its name
        #expect(BundledWidget.find("MMM-Other", in: en) == nil)
        #expect(BundledWidget.catalogName("MMM-FlingportKeys") == "MMM-FlingPortKeys")
        #expect(BundledWidget.catalogName("MMM-FlingPortKeys") == "MMM-FlingPortKeys")
        #expect(BundledWidget.catalogName("weather") == "weather")
    }

    @Test func everyBundledModuleNotOnThePanelIsOfferedMiniAppsFirst() {
        func w(_ kind: BundledWidget.Kind?) -> BundledWidget {
            BundledWidget(title: "", config: "{}", height: 0, hosts: [], notNeeded: [], kind: kind)
        }
        let catalog = ["MMM-FlingPortKeys": w(.module), "MMM-FlingPortClimate": w(.module), "MMM-FlingPortNow": w(.miniapp),
                       "MMM-FlingPortBreak": w(.miniapp), "MMM-FlingportWiFi": w(.module), "weather": w(nil)]
        let bundled = ["MMM-FlingPortBreak", "MMM-FlingPortClimate", "MMM-FlingPortKeys", "MMM-FlingPortNow",
                       "MMM-FlingportWiFi", "MMM-Unlisted", "weather"]
        // nothing on the panel: all of them, the modules too (0.13.5-prep offered only the mini apps)
        #expect(BundledWidget.offered(bundled, installed: [], catalog: catalog)
                == ["MMM-FlingPortBreak", "MMM-FlingPortNow",
                    "MMM-FlingPortClimate", "MMM-FlingPortKeys", "MMM-FlingportWiFi", "MMM-Unlisted", "weather"])
        // what is there isn't offered again, under the new name or the one from 0.13.4
        #expect(BundledWidget.offered(bundled, installed: ["weather", "MMM-FlingportKeys", "MMM-FlingportWiFi", "MMM-FlingPortNow"],
                                      catalog: catalog)
                == ["MMM-FlingPortBreak", "MMM-FlingPortClimate", "MMM-Unlisted"])
        #expect(BundledWidget.offered(bundled, installed: bundled, catalog: catalog).isEmpty)
    }

    @Test func aModuleNameReadsAsATitleWithTheBrandWhole() {
        #expect(BundledWidget.plainTitle("MMM-FlingPortKeys") == "FlingPort Keys")
        #expect(BundledWidget.plainTitle("MMM-FlingportKeys") == "FlingPort Keys")
        #expect(BundledWidget.plainTitle("MMM-FlingPortNow") == "FlingPort Now")
        #expect(BundledWidget.plainTitle("MMM-WiFiPassword") == "Wi Fi Password")
        #expect(BundledWidget.plainTitle("weather") == "Weather")
        #expect(BundledWidget.plainTitle("MMM-my_module") == "My module")
    }

    @Test func configIsAJSONObject() throws {
        let root = FakeModule.tempFolder()
        defer { try? FileManager.default.removeItem(at: root) }
        let lib = WidgetLibrary(root: root)
        try lib.install(FakeModule.package(), hosts: [])
        let long = "{\"a\":\"" + String(repeating: "x", count: 70_000) + "\"}"
        for bad in ["", "[]", "1", "{\"a\":", "{\"a\" 1}", long] {
            expectWidgetError(WidgetText.badConfig) { try lib.setConfig("MMM-Demo", bad) }
        }
        #expect(lib.widgets[0].config == "{}")
    }

    @Test func recordsFromDiskAreCheckedToo() {
        #expect(WidgetLibrary.widget(["v": 1, "module": "../../x", "enabled": true]) == nil)
        #expect(WidgetLibrary.widget(["v": 2, "module": "MMM-A"]) == nil)
        let record: [String: Any] = ["v": 1, "module": "MMM-A", "hosts": ["10.0.0.1", "a.example.com"], "permissions": ["root", "keys"]]
        let w = WidgetLibrary.widget(record)
        #expect(w?.hosts == ["a.example.com"])
        #expect(w?.permissions == [.keys])
    }

    @Test func damagedIndexIsKept() throws {
        let root = FakeModule.tempFolder()
        defer { try? FileManager.default.removeItem(at: root) }
        try Data("{".utf8).write(to: root.appendingPathComponent("index.json"))
        #expect(WidgetLibrary(root: root).widgets.isEmpty)
        let left = try FileManager.default.contentsOfDirectory(atPath: root.path)
        #expect(left.count == 1)
        #expect(left.first?.hasPrefix("index-damaged-") == true)
    }

    @Test func storeLimit() {
        let root = FakeModule.tempFolder()
        defer { try? FileManager.default.removeItem(at: root) }
        let file = root.appendingPathComponent("store.json")
        let kv = WidgetKV(file: file)
        #expect(kv.set("a", "1"))
        #expect(!kv.set("b", String(repeating: "x", count: WidgetKV.maxBytes)))
        #expect(!kv.set("", "1"))
        #expect(WidgetKV(file: file).get("a") == "1")
        #expect(WidgetKV(file: file).get("b") == nil)
        #expect(kv.set("a", nil))
        #expect(kv.get("a") == nil)
    }

    /// The Mac's own card speaks every language of FlingPort, line for line.
    @Test func theWiFiCardIsTranslated() throws {
        let macos = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
        // the tree, or its build copy in .work/fling
        let roots = [macos, macos.deletingLastPathComponent().deletingLastPathComponent()].map { $0.appendingPathComponent("widgets/modules/MMM-FlingportWiFi") }
        let dir = try #require(roots.first { FileManager.default.fileExists(atPath: $0.path) })
        func lines(_ l: String) throws -> [String: String] {
            try JSONDecoder().decode([String: String].self, from: Data(contentsOf: dir.appendingPathComponent("translations/\(l).json")))
        }
        let en = try lines("en"), js = try String(contentsOf: dir.appendingPathComponent("MMM-FlingportWiFi.js"), encoding: .utf8)
        let named = try #require(js.firstMatch(of: #/const all = "([a-z ]+)"/#)).1.split(separator: " ").map(String.init)
        #expect(named.count == 31 && named.first == "en")
        for l in named where l != "en" {
            let t = try lines(l)
            #expect(Set(t.keys) == Set(en.keys), "\(l)")
            #expect(t.filter { $0.value.isEmpty || ($0.value == en[$0.key] && $0.key != "WPA" && !(l == "it" && $0.key == "PASSWORD")) }.isEmpty, "\(l)")
        }
    }
}
