// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Settings → Shortcuts (Hotkeys.swift) and bridge protocol 2 (BridgeActions.swift).
// swift-testing: needs full Xcode.
import Foundation
import Testing
@testable import FlingKit

@Suite struct HotkeysTests {
    let c = KeyCombo.command, s = KeyCombo.shift, o = KeyCombo.option, k = KeyCombo.control

    @Test func test_labels_read_as_in_macos_menus() {
        #expect(KeyCombo(keyCode: 126, modifiers: k | o).label == "⌃⌥↑")
        #expect(HotkeyBindings.castTabCombo.label == "⌃⌥⌘C")
        #expect(KeyCombo(keyCode: 122, modifiers: 0).label == "F1")
        #expect(KeyCombo(keyCode: 105, modifiers: 0).label == "F13" && KeyCombo(keyCode: 90, modifiers: 0).label == "F20")
        #expect(KeyCombo(keyCode: 83, modifiers: k).label == "⌃Num 1")
    }

    @Test func test_plain_keys_and_command_alone_are_refused() {
        let b = HotkeyBindings()
        #expect(b.problem(KeyCombo(keyCode: 0, modifiers: 0), for: "mute") == .needsModifier)
        #expect(b.problem(KeyCombo(keyCode: 8, modifiers: c), for: "mute") == .needsModifier)        // ⌘C is copy
        #expect(b.problem(KeyCombo(keyCode: 0, modifiers: s), for: "mute") == .needsModifier)
        #expect(b.problem(KeyCombo(keyCode: 126, modifiers: k | o), for: "vol_up") == nil)
        #expect(b.problem(KeyCombo(keyCode: 0, modifiers: c | o), for: "mute") == nil)
        #expect(b.problem(KeyCombo(keyCode: 109, modifiers: 0), for: "mute") == nil)                 // F10 alone
        #expect(b.problem(KeyCombo(keyCode: 105, modifiers: 0), for: "mute") == nil)                 // F13 alone
        #expect(b.problem(KeyCombo(keyCode: 83, modifiers: 0), for: "mute") == .needsModifier)       // keypad 1 alone
        #expect(b.problem(KeyCombo(keyCode: 18, modifiers: 0), for: "mute") == .needsModifier)       // 1 alone
    }

    @Test func test_reserved_and_taken_combinations_say_by_whom() {
        var b = HotkeyBindings()
        #expect(b.problem(HotkeyBindings.castTabCombo, for: "mute") == .reserved("Flingport: cast the current tab"))
        #expect(b.problem(KeyCombo(keyCode: 21, modifiers: c | s), for: "mute") == .reserved("macOS: screenshot"))
        let up = KeyCombo(keyCode: 126, modifiers: k | o)
        #expect(b.set(up, for: "vol_up") == nil)
        #expect(b.set(up, for: "vol_down") == .usedBy("vol_up"))
        #expect(b.combos["vol_down"] == nil)                       // a problem changes nothing
        #expect(b.set(up, for: "vol_up") == nil)                   // its own combination again is fine
        #expect(b.set(nil, for: "vol_up") == nil && b.combos.isEmpty)
    }

    @Test func test_nothing_is_set_out_of_the_box_and_bindings_are_kept() throws {
        let d = try #require(UserDefaults(suiteName: "hotkeys-test-\(UUID())"))
        #expect(HotkeyBindings.load(d).combos.isEmpty)
        var b = HotkeyBindings()
        b.set(KeyCombo(keyCode: 46, modifiers: k | o), for: "mute")
        b.save(d)
        #expect(HotkeyBindings.load(d) == b)
    }

    @Test func test_actions_are_the_bridge_ones_plus_tiles_and_scenes() {
        let list = HotkeyAction.all(apps: [("com.example.player", "Demo Player"), ("", "Link only")], scenes: ["Movie night"])
        let ids = list.map(\.id)
        for id in ["vol_up", "vol_down", "mute", "play_pause", "power", "tv_on", "tv_off", "home", "back",
                   "cast_tab", "open_panel", "toggle_panel"] { #expect(ids.contains(id)) }
        #expect(!ids.contains("volume") && !ids.contains("dim"))     // they need a value
        #expect(ids.contains("launch:com.example.player") && !ids.contains("launch:"))
        let app = list.first { $0.id == "launch:com.example.player" }!
        #expect(app.body == ["action": "launch", "pkg": "com.example.player"])
        #expect(list.first { $0.id == "scene:Movie night" }!.body == ["action": "scene", "name": "Movie night"])
        #expect(list.first { $0.id == "mute" }!.body == ["action": "mute"])
        #expect(list.first { $0.id == "vol_up" }!.repeats && !list.first { $0.id == "power" }!.repeats)
    }
}

@Suite struct BridgeProtocol2Tests {
    @Test func test_list_has_every_action_with_both_languages_and_params() throws {
        let l = BridgeActions.list(apps: [("com.example.player", "Demo Player")], scenes: ["Movie night"])
        #expect(l["protocol"] as? Int == 2 && l["ok"] as? Bool == true)
        let items = try #require(l["actions"] as? [[String: Any]])
        #expect(items.count == BridgeActions.all.count)
        for i in items { #expect(i["ru"] is String && i["en"] is String && i["group"] is String && i["body"] is [String: Any]) }
        let off = try #require(items.first { $0["id"] as? String == "tv_off" })
        #expect(off["notable"] as? Bool == true)
        let launch = try #require(items.first { $0["id"] as? String == "launch" })
        let p = try #require(launch["param"] as? [String: Any])
        #expect(p["name"] as? String == "pkg" && p["type"] as? String == "choice")
        #expect((p["values"] as? [[String: Any]])?.first?["value"] as? String == "com.example.player")
        let dim = try #require(items.first { $0["id"] as? String == "dim" }?["param"] as? [String: Any])
        #expect(dim["min"] as? Int == 0 && dim["max"] as? Int == 100)
        let groups = Set(items.compactMap { $0["group"] as? String })
        #expect(groups.isSubset(of: ["media", "volume", "keys", "power", "apps", "scenes", "picture", "app"]))
    }

    @Test func test_params_are_checked() throws {
        let step = BridgeActions.action("volume_step")!
        #expect(try BridgeActions.int(["delta": 3], for: step) == 3)
        #expect(try BridgeActions.int(["delta": -10.0], for: step) == -10)
        #expect(throws: BridgeActions.Failure.self) { try BridgeActions.int(["delta": 0], for: step) }
        #expect(throws: BridgeActions.Failure.self) { try BridgeActions.int(["delta": 11], for: step) }
        #expect(throws: BridgeActions.Failure.self) { try BridgeActions.int(["delta": 1e300], for: step) }
        #expect(throws: BridgeActions.Failure.self) { try BridgeActions.int([:], for: step) }
        let scene = BridgeActions.action("scene")!
        #expect(try BridgeActions.choice(["name": "Movie night"], for: scene, values: ["Movie night"]) == "Movie night")
        do { _ = try BridgeActions.choice(["name": "Other"], for: scene, values: ["Movie night"]); Issue.record("no throw") }
        catch let f as BridgeActions.Failure { #expect(f.code == "bad_param") }
    }

    @Test func test_error_codes_map_to_http_statuses() {
        #expect(BridgeActions.Failure("unknown_action", "").http == 400)
        #expect(BridgeActions.Failure("bad_param", "").http == 400)
        #expect(BridgeActions.Failure("no_device", "").http == 409)
        #expect(BridgeActions.Failure("unavailable", "").http == 409)
        #expect(BridgeActions.Failure("too_fast", "").http == 429)
        #expect(BridgeActions.withoutTV == ["open_panel", "toggle_panel", "cast_tab"])
    }

    @Test func test_scene_name_in_any_case_and_empty_lists_stay() throws {
        let scene = BridgeActions.action("scene")!
        #expect(try BridgeActions.choice(["name": "movie NIGHT"], for: scene, values: ["Movie night"]) == "Movie night")
        let launch = BridgeActions.action("launch")!
        #expect(throws: BridgeActions.Failure.self) {
            try BridgeActions.choice(["pkg": "COM.EXAMPLE.PLAYER"], for: launch, values: ["com.example.player"])
        }
        let l = BridgeActions.list(apps: [], scenes: [])
        let items = l["actions"] as? [[String: Any]] ?? []
        for id in ["launch", "scene"] {
            let p = items.first { $0["id"] as? String == id }?["param"] as? [String: Any]
            #expect((p?["values"] as? [Any])?.isEmpty == true)
        }
    }

    @Test func test_more_than_60_volume_steps_a_second_is_too_fast() {
        var v = VolumeClicks()
        let t = Date(timeIntervalSince1970: 1_000_000)
        var ok = 0
        for i in 0..<60 where v.allow(now: t.addingTimeInterval(Double(i) * 0.01)) { ok += 1 }
        #expect(ok == 60)
        let sixtyFirst = v.allow(now: t.addingTimeInterval(0.7))
        #expect(!sixtyFirst)
        let later = v.allow(now: t.addingTimeInterval(1.2))
        #expect(later)
    }

    @Test func test_volume_clicks_add_up_and_stop_at_30() {
        var v = VolumeClicks()
        v.add(3); v.add(-1)
        #expect(v.pending == 2)
        let a = v.take(), b = v.take(), c = v.take()
        #expect(a == 1 && b == 1 && c == nil)
        v.add(25); v.add(25)
        #expect(v.pending == 30)
        v.add(-70)
        #expect(v.pending == -30)
    }

    @Test func test_actions_list_route_needs_no_header() throws {
        let raw = "GET /v1/actions HTTP/1.1\r\nHost: 127.0.0.1:47613\r\n\r\n"
        guard case .request(let r) = BridgeHTTP.parse(Data(raw.utf8)) else { Issue.record("parse"); return }
        #expect(BridgeHTTP.route(r, port: 47613) == .dispatch(path: "/v1/actions", body: Data(), origin: nil))
    }

    /// The real server: a bad request is a 400 with its code, not a 500.
    @Test func test_bad_request_is_400_with_code() async throws {
        let port: UInt16 = 47_698
        let bridge = BrowserBridge(port: port) { _, _ in throw BridgeActions.Failure("unknown_action", "unknown action x") }
        #expect(bridge.start())
        defer { bridge.stop() }
        try await Task.sleep(for: .milliseconds(300))
        var request = URLRequest(url: URL(string: "http://127.0.0.1:\(port)/v1/action")!)
        request.httpMethod = "POST"
        request.setValue("1", forHTTPHeaderField: "X-Fling")
        request.httpBody = Data(#"{"action":"x"}"#.utf8)
        request.timeoutInterval = 5
        let (data, response) = try await URLSession.shared.data(for: request)
        #expect((response as? HTTPURLResponse)?.statusCode == 400)
        let body = try JSONSerialization.jsonObject(with: data) as? [String: Any]
        #expect(body?["code"] as? String == "unknown_action" && body?["ok"] as? Bool == false)
    }
}
