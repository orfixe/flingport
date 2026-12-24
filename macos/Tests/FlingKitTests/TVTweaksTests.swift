// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Testing
import Foundation
@testable import FlingKit

/// Port: Optimise TV against a fake TV (desktop tests/test_tvtweaks.py does the same) — the
/// commands are checked, nothing talks to a real TV.
struct TVTweaksTests {
    static let json = """
    {"vendors":[{"id":"android","title":"Android TV / Google TV","props":"","markers":[]},
                {"id":"xiaomi","title":"Xiaomi","props":"xiaomi|redmi|\\\\bmitv|\\\\bmibox","markers":["com.mitv."]},
                {"id":"amazon","title":"Amazon Fire TV (Fire OS)","props":"\\\\bamazon\\\\b","markers":["com.amazon.tv.launcher"]}],
     "protected":["android","com.google.android.tvlauncher","com.android.vending"],
     "protectedPrefixes":["com.android.providers."],
     "tweaks":[
       {"pkg":"com.google.android.feedback","vendor":"android","risk":"safe","name":"Google Feedback","ru":"р","en":"e"},
       {"pkg":"com.mitv.ads.*","vendor":"xiaomi","risk":"safe","name":"Mi ads","ru":"р","en":"e"},
       {"pkg":"com.mitv.ads.special","vendor":"xiaomi","risk":"caution","name":"Mi special","ru":"р","en":"e"},
       {"pkg":"com.mitv.expert","vendor":"xiaomi","risk":"expert","name":"Mi expert","ru":"р","en":"e"},
       {"pkg":"com.google.android.tvlauncher","vendor":"android","risk":"expert","name":"Launcher","ru":"р","en":"e"},
       {"pkg":"com.example.home","vendor":"android","risk":"caution","name":"Home","ru":"р","en":"e"},
       {"pkg":"com.example.ime","vendor":"android","risk":"caution","name":"IME","ru":"р","en":"e"}]}
    """

    static var catalog: TVTweaks.Catalog { TVTweaks.Catalog.load(Data(json.utf8))! }

    /// A fake TV: answers the probe, the package lists and Home; records every command.
    final class FakeTV: @unchecked Sendable {
        var calls: [[String]] = []
        var disabled: Set<String> = ["com.google.android.feedback"]
        var opens = "", forgets = false      // who opens the inputs; turns apps straight back on
        var dump: String?                       // the answer to `dumpsys package`, instead of an ordinary app's
        let installed = ["com.google.android.feedback", "com.mitv.ads.banner", "com.mitv.ads.special", "com.mitv.expert",
                         "com.google.android.tvlauncher", "com.example.home", "com.example.ime", "com.example.video"]
        var run: TVTweaks.Run {
            return { args, _ in
                self.calls.append(args)
                let cmd = args.dropFirst().joined(separator: " ")
                if args.count == 2, args[1].hasPrefix("echo maker=") {
                    return ProcessResult(exitCode: 0, stdout: "maker=Xiaomi\nbrand=Xiaomi\nmodel=MiTV-DEMO\ndevice=demo\nchars=tv\n"
                        + "android=14\nserial=ABC123\nosname=\nime=com.example.ime/.Ime\nwindow_animation_scale=\n"
                        + "transition_animation_scale=1.0\nanimator_duration_scale=null\n", stderr: "")
                }
                if cmd == "pm list packages" {
                    return ProcessResult(exitCode: 0, stdout: self.installed.map { "package:" + $0 }.joined(separator: "\r\n"), stderr: "")
                }
                if cmd == "pm list packages -d" {
                    return ProcessResult(exitCode: 0, stdout: self.disabled.map { "package:" + $0 }.joined(separator: "\n"), stderr: "")
                }
                if cmd == TVTweaks.opens { return ProcessResult(exitCode: 0, stdout: self.opens, stderr: "") }
                if cmd.hasPrefix("dumpsys package ") { return ProcessResult(exitCode: 0, stdout: self.dump
                    ?? "Packages:\n  Package [\(args.last!)] (1):\n    requested permissions:\n      android.permission.INTERNET\n", stderr: "") }
                if cmd.hasPrefix("cmd package query-activities") {
                    return ProcessResult(exitCode: 0, stdout: "com.example.home/.Home\ncom.google.android.tvlauncher/.MainActivity\n", stderr: "")
                }
                if cmd.hasPrefix("pm disable-user --user 0 ") {
                    let p = args.last!
                    if !self.forgets { self.disabled.insert(p) }
                    return ProcessResult(exitCode: 0, stdout: "Package \(p) new state: disabled-user", stderr: "")
                }
                if cmd.hasPrefix("pm enable --user 0 ") {
                    let p = args.last!
                    self.disabled.remove(p)
                    return ProcessResult(exitCode: 0, stdout: "Package \(p) new state: enabled", stderr: "")
                }
                return ProcessResult(exitCode: 0, stdout: "", stderr: "")
            }
        }
    }

    @Test func catalogMatches() {
        let c = Self.catalog
        #expect(c.tweak(for: "com.mitv.ads.banner")?.name == "Mi ads")
        #expect(c.tweak(for: "com.mitv.ads.special")?.name == "Mi special")     // exact beats the family
        #expect(c.tweak(for: "com.mitv.ads.") == nil)
        #expect(c.tweak(for: "com.mitv.ads.banner", vendors: ["android"]) == nil)
        #expect(c.isProtected("com.android.providers.media"))
        #expect(c.isProtected("android"))
        #expect(!c.isProtected("com.example.video"))
    }

    @Test func parsing() {
        #expect(TVTweaks.parseKV("a=1\r\nb = two=2\nnoeq\n=x") == ["a": "1", "b": "two=2"])
        #expect(TVTweaks.parsePackages("package:com.a.b\npackage:bad\n  package:org.c.d \nfoo") == ["com.a.b", "org.c.d"])
        #expect(TVTweaks.parseHome("com.a.b/.Main\nnot a line\norg.c.d/org.c.d.Home$1\n") == ["com.a.b", "org.c.d"])
        #expect(TVTweaks.isPackage("com.example.tv") && !TVTweaks.isPackage("com.example;reboot"))
        #expect(TVTweaks.disableArgs("com.example;reboot") == nil)
        #expect(TVTweaks.disableArgs("com.a.b") == ["shell", "pm", "disable-user", "--user", "0", "com.a.b"])
        #expect(TVTweaks.enableArgs("com.a.b") == ["shell", "pm", "enable", "--user", "0", "com.a.b"])
        #expect(TVTweaks.animRestoreArgs("window_animation_scale", "null") == ["shell", "settings", "delete", "global", "window_animation_scale"])
        #expect(TVTweaks.animRestoreArgs("window_animation_scale", "1.0") == ["shell", "settings", "put", "global", "window_animation_scale", "1.0"])
        #expect(TVTweaks.animRestoreArgs("window_animation_scale", "1; reboot") == nil)
        #expect(TVTweaks.animRestoreArgs("other", "1") == nil)
    }

    @Test func keysAndVendors() {
        #expect(TVTweaks.tvKey(["maker": "Xiaomi", "model": "Mi TV / 4K", "serial": "ABC123"], ip: "192.0.2.5") == "Xiaomi|Mi_TV_4K|ABC123")
        #expect(TVTweaks.tvKey(["maker": "", "model": "X", "serial": "?"], ip: "192.0.2.5") == "_|X|192.0.2.5")   // as on the PC: "?" is cleaned to "_"
        let c = Self.catalog
        #expect(TVTweaks.matchVendors(["maker": "Xiaomi"], installed: [], catalog: c) == ["android", "xiaomi"])
        #expect(TVTweaks.matchVendors(["maker": "Demo"], installed: ["com.mitv.tvhome"], catalog: c) == ["android", "xiaomi"])
        #expect(TVTweaks.matchVendors(["maker": "Demo"], installed: [], catalog: c) == ["android"])
    }

    @Test func detectOffersOnlyWhatIsSafeToOffer() {
        let tv = FakeTV()
        let d = TVTweaks.detect(tv.run, ip: "192.0.2.5", catalog: Self.catalog)
        #expect(d.error.isEmpty)
        #expect(d.title == "MiTV-DEMO" || d.title == "Xiaomi MiTV-DEMO")
        #expect(d.vendors == ["android", "xiaomi"])
        #expect(d.key == "Xiaomi|MiTV-DEMO|ABC123")
        // Home apps and the keyboard in use are never offered, protected ones neither
        #expect(d.protected.isSuperset(of: ["com.example.home", "com.example.ime", "com.google.android.tvlauncher"]))
        #expect(d.offers.map(\.pkg) == ["com.google.android.feedback", "com.mitv.ads.banner", "com.mitv.ads.special", "com.mitv.expert"])
        #expect(d.offer("com.google.android.feedback")?.disabled == true)
        #expect(d.anim == ["window_animation_scale": "null", "transition_animation_scale": "1.0", "animator_duration_scale": "null"])
        #expect(!d.animFast)
    }

    @Test func disableAndRestore() {
        let tv = FakeTV()
        let c = Self.catalog
        let d = TVTweaks.detect(tv.run, ip: "192.0.2.5", catalog: c)
        #expect(TVTweaks.disable(tv.run, d, "com.mitv.ads.banner", catalog: c).ok)
        #expect(tv.calls.last == ["shell", "pm", "disable-user", "--user", "0", "com.mitv.ads.banner"])
        let n = tv.calls.count
        #expect(!TVTweaks.disable(tv.run, d, "com.example.video", catalog: c).ok)        // not offered
        #expect(!TVTweaks.disable(tv.run, d, "com.example.home", catalog: c).ok)         // Home
        #expect(TVTweaks.disable(tv.run, d, "com.google.android.feedback", catalog: c).msg == "already off")
        #expect(tv.calls.count == n)                                                     // nothing sent
        #expect(TVTweaks.enable(tv.run, "com.mitv.ads.banner").ok)
        #expect(!tv.disabled.contains("com.mitv.ads.banner"))
        let anim = TVTweaks.animApply(tv.run)
        let animOK = anim.allSatisfy { $0.ok }
        #expect(anim.count == 3 && animOK)
        let back = TVTweaks.animRestore(tv.run, saved: d.anim)
        let backOK = back.allSatisfy { $0.ok }
        #expect(back.count == 3 && backOK)
    }

    /// The TV switched it off, but the answer was lost: "Restore all" must still know it.
    @Test func onlyWhatTheTVSaysIsOnIsForgotten() {
        let tv = FakeTV(), c = Self.catalog
        tv.disabled = ["com.mitv.ads.banner"]
        let res = ["com.mitv.ads.banner", "com.mitv.ads.special"].map { TVTweaks.Result(pkg: $0, ok: false, msg: "error: closed") }
            + [TVTweaks.Result(pkg: "com.mitv.expert", ok: true, msg: "")]
        func after(_ lost: String?) -> [String] {
            TVTweaks.stayedOn(res, TVTweaks.detect({ args, t in
                let cmd = args.dropFirst().joined(separator: " ")
                if let lost, cmd == lost || lost.isEmpty { return ProcessResult(exitCode: 1, stdout: "", stderr: "error: closed") }
                return tv.run(args, t)
            }, ip: "192.0.2.5", catalog: c))
        }
        #expect(after(nil) == ["com.mitv.ads.special"], "the TV answered: one is off after all, one stayed on")
        #expect(after("").isEmpty, "no connection")
        #expect(after("pm list packages").isEmpty)
        #expect(after("pm list packages -d").isEmpty, "cut at the very list that tells")
    }

    /// A TV that refuses may still say exit code 0.
    @Test func aRefusalWithExitCodeZeroIsNoSuccess() {
        let saved = Dictionary(uniqueKeysWithValues: TVTweaks.animKeys.map { ($0, "1.0") })
        func says(_ text: String, err: Bool = false) -> TVTweaks.Run {
            { _, _ in ProcessResult(exitCode: 0, stdout: err ? "" : text, stderr: err ? text : "") }
        }
        for no in ["java.lang.SecurityException: Permission denial: writing to settings", "Error: x", "error: closed", "Permission denied"] {
            for err in [false, true] {
                let back = TVTweaks.animRestore(says(no, err: err), saved: saved).filter(\.ok), on = TVTweaks.animApply(says(no, err: err)).filter(\.ok)
                #expect(back.isEmpty && on.isEmpty, "\(no)")
                #expect(!TVTweaks.enable(says(no, err: err), "com.mitv.ads.banner").ok, "\(no)")
            }
        }
        for yes in ["", "Deleted 1 rows"] {
            let back = TVTweaks.animRestore(says(yes), saved: saved).filter(\.ok)
            #expect(back.count == saved.count, "\(yes)")
        }
    }

    /// The TV took 0.5, but the answers were lost: the old speed must stay in the book.
    @Test func theOldAnimationsAreForgottenOnlyWhenTheTVHasThem() {
        let tv = FakeTV()
        let before = TVTweaks.detect(tv.run, ip: "192.0.2.5", catalog: Self.catalog)
        #expect(TVTweaks.animUntouched(saved: before.anim, before))
        var changed = before
        changed.anim["animator_duration_scale"] = TVTweaks.animFast
        #expect(!TVTweaks.animUntouched(saved: before.anim, changed), "one of three went through")
        let lost = TVTweaks.detect({ _, _ in ProcessResult(exitCode: 1, stdout: "", stderr: "error: closed") }, ip: "192.0.2.5", catalog: Self.catalog)
        #expect(!TVTweaks.animUntouched(saved: before.anim, lost))
        #expect(!TVTweaks.animUntouched(saved: [:], TVTweaks.Detection()))
    }

    @Test func book() {
        let defaults = UserDefaults(suiteName: "tvtweaks-\(UUID().uuidString)")!
        let tv = FakeTV()
        let d = TVTweaks.detect(tv.run, ip: "192.0.2.5", catalog: Self.catalog)
        let b = TVTweaksBook(defaults: defaults)
        b.add(d, ["com.mitv.ads.banner", "bad;pkg"])
        b.saveAnim(d)
        #expect(b.packages(d.key) == ["com.mitv.ads.banner"])
        #expect(b.anim(d.key)["transition_animation_scale"] == "1.0")
        let again = TVTweaksBook(defaults: defaults)                   // kept across launches
        #expect(again.packages(d.key) == ["com.mitv.ads.banner"])
        again.drop(d.key, ["com.mitv.ads.banner"])
        again.clearAnim(d.key)
        #expect(again.records[d.key] == nil)
    }

    private static let ad = "com.mitv.ads.banner"
    private func look(_ tv: FakeTV, cut: String? = nil) -> TVTweaks.Detection {
        TVTweaks.detect({ args, t in
            args.dropFirst().joined(separator: " ") == cut ? ProcessResult(exitCode: 1, stdout: "", stderr: "error: closed") : tv.run(args, t)
        }, ip: "192.0.2.5", catalog: Self.catalog)
    }

    @Test func onHowManyTVsItIsOff() throws {
        func list(_ more: String) throws -> TVTweaks.Tweak {
            try JSONDecoder().decode(TVTweaks.Tweak.self, from: Data("{\"pkg\":\"com.a.b\",\"vendor\":\"android\",\"risk\":\"safe\",\"name\":\"n\",\"ru\":\"r\",\"en\":\"e\"\(more)}".utf8))
        }
        #expect(try list(",\"tvs\":12").tvs == 12)
        #expect(try list("").tvs == 0, "an older list has no such field")
    }

    @Test func whoOpensTheInputsOrSettingsIsNeverOffered() {
        let tv = FakeTV()
        #expect(look(tv).offer("com.mitv.expert") != nil)
        tv.opens = "  \(Self.ad)/.TvActivity\r\n  com.mitv.expert/com.mitv.expert.Settings\r\n"
        let d = look(tv)
        #expect(d.protected.isSuperset(of: [Self.ad, "com.mitv.expert", "com.example.home"]))
        #expect(d.offer(Self.ad) == nil && d.offer("com.mitv.expert") == nil)
        #expect(d.offer("com.mitv.ads.special") != nil, "the others are")
    }

    @Test func anAppTheHDMIInputsNeedStaysOn() {
        let tv = FakeTV(), d = look(tv)
        tv.dump = "Packages:\r\n  Package [\(Self.ad)] (1):\r\n    requested permissions:\r\n      android.permission.INTERNET\r\n"
            + "      android.permission.TV_INPUT_HARDWARE\r\n    install permissions:\r\n"
        #expect(TVTweaks.disable(tv.run, d, Self.ad, catalog: Self.catalog) == TVTweaks.Result(pkg: Self.ad, ok: false, msg: TVTweaks.forInputs))
        #expect(tv.calls.last == ["shell", "dumpsys", "package", Self.ad] && !tv.disabled.contains(Self.ad), "asked, nothing sent")
    }

    /// No word about the app itself: it may be the one HDMI needs, so nothing is sent.
    @Test func noAnswerAboutTheAppSendsNothing() {
        for dump in ["", "error: closed", "Unable to find package: \(Self.ad)", "  Package [com.mitv.ads.special] (1):\n"] {
            let tv = FakeTV(), d = look(tv)
            tv.dump = dump
            #expect(TVTweaks.disable(tv.run, d, Self.ad, catalog: Self.catalog) == TVTweaks.Result(pkg: Self.ad, ok: false, msg: TVTweaks.noAnswer))
            #expect(tv.calls.last == ["shell", "dumpsys", "package", Self.ad] && !tv.disabled.contains(Self.ad), "\(dump)")

            let b = TVTweaksBook(defaults: UserDefaults(suiteName: "tvtweaks-\(UUID().uuidString)")!)
            _ = off(tv, b, cut: "pm list packages -d")
            #expect(b.packages(d.key).isEmpty, "nothing was sent: nothing to restore, even without the list")
            b.add(d, [Self.ad])
            _ = off(tv, b, cut: "pm list packages -d")
            #expect(b.packages(d.key) == [Self.ad], "from an earlier time: it stays")
        }
    }

    @Test func onlyItsOwnPermissionsCount() {
        let net = "    requested permissions:\n      android.permission.INTERNET\n", ask = "      android.permission.TV_INPUT_HARDWARE\n"
        #expect(TVTweaks.drivesInputs(net + ask + "    install permissions:\n"))
        #expect(!TVTweaks.drivesInputs(net + "    install permissions:\n" + ask), "another app with the same id has it")
        #expect(!TVTweaks.drivesInputs(ask) && !TVTweaks.drivesInputs(""))
    }

    /// Runs the way the window does: noted first, switched off, looked at again, settled.
    private func off(_ tv: FakeTV, _ b: TVTweaksBook, cut: String? = nil) -> [TVTweaks.Result] {
        let d = look(tv), had = Set(b.packages(d.key))
        b.add(d, [Self.ad])
        return b.settle(d.key, [TVTweaks.disable(tv.run, d, Self.ad, catalog: Self.catalog)], look(tv, cut: cut), had: had)
    }

    @Test func theTVsOwnListHasTheLastWord() {
        let key = look(FakeTV()).key
        func fresh() -> TVTweaksBook { TVTweaksBook(defaults: UserDefaults(suiteName: "tvtweaks-\(UUID().uuidString)")!) }
        let kept = fresh()
        #expect(off(FakeTV(), kept).first?.ok == true)
        #expect(kept.packages(key) == [Self.ad], "off, and it stays off")

        let tv = FakeTV(), back = fresh()
        tv.forgets = true
        #expect(off(tv, back) == [TVTweaks.Result(pkg: Self.ad, ok: false, msg: TVTweaks.turnedBack)], "said off, is on")
        #expect(back.packages(key).isEmpty)

        for cut in ["pm list packages -d", "pm list packages"] {
            let unknown = fresh()
            #expect(off(tv, unknown, cut: cut).first?.ok == true)
            #expect(unknown.packages(key) == [Self.ad], "no list: nobody knows, so the way back stays")
        }
    }

    @Test func whatAnUpdateTurnedBackOnIsNoticed() {
        let tv = FakeTV(), mine: Set = [Self.ad]
        #expect(TVTweaks.cameBack(look(tv), mine: mine).map(\.pkg) == [Self.ad])
        #expect(TVTweaks.cameBack(look(tv), mine: []).isEmpty, "never switched off by FlingPort")
        #expect(TVTweaks.cameBack(look(tv, cut: "pm list packages -d"), mine: mine).isEmpty, "the TV didn't say what is off")
        tv.disabled.insert(Self.ad)
        #expect(TVTweaks.cameBack(look(tv), mine: mine).isEmpty, "still off")
    }

    /// Wherever Amazon stands in the list of makers.
    @Test func fireOSIsKnownInAnyOrder() throws {
        for turn in 0..<3 {
            var o = try #require(JSONSerialization.jsonObject(with: Data(Self.json.utf8)) as? [String: Any])
            let v = try #require(o["vendors"] as? [Any])
            o["vendors"] = Array(v[turn...] + v[..<turn])
            let c = try #require(TVTweaks.Catalog.load(JSONSerialization.data(withJSONObject: o)))
            let d = TVTweaks.detect({ args, t in
                args.count == 2 && args[1].hasPrefix("echo maker=")
                    ? ProcessResult(exitCode: 0, stdout: "maker=Amazon\nmodel=AFTDEMO\n", stderr: "") : FakeTV().run(args, t)
            }, ip: "192.0.2.5", catalog: c)
            #expect(d.fireOS && d.vendors.filter { $0 == "amazon" }.count == 1)
        }
    }

    /// The shipped list decodes (when the test runs inside the repo).
    @Test func shippedListDecodes() throws {
        var dir = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
        for _ in 0..<7 {
            let f = dir.appendingPathComponent("android/assets/tv-cleanup.json")
            if let data = try? Data(contentsOf: f) {
                let c = try #require(TVTweaks.Catalog.load(data))
                #expect(c.tweaks.count > 100)
                #expect(c.vendors.first?.id == "android")
                #expect(c.tweaks.contains { $0.tvs > 0 })
                for v in c.vendors where !v.props.isEmpty { #expect(throws: Never.self) { try NSRegularExpression(pattern: v.props) } }
                #expect(c.tweaks.allSatisfy { $0.pkg.hasSuffix(".*") || TVTweaks.isPackage($0.pkg) })
                return
            }
            dir = dir.deletingLastPathComponent()
        }
    }
}
