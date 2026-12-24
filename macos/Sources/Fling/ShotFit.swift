// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
#if DEBUG
import AppKit
import PDFKit
import SwiftUI
import FlingKit

/// Port, development only, not in a release build (#if DEBUG): `FLING_SHOT_FIT=1 Fling --shots <folder> -lang <code>` draws the panel, the TV list, the
/// settings and the other windows at their narrowest, on demo data, and prints every text that ends in an
/// "…" its own words don't have ("CUT <picture>: <text>"). Each view is drawn as a PDF for that: there the
/// text is still text ("read" says how much of it). Only the names in `names` may be cut. A text macOS or SwiftUI cuts without "…" is
/// seen only in the pictures, and so is any cut in a form (the pages of Settings, Climate): its "…" isn't in the PDF.
@MainActor
enum ShotFit {
    /// Demo names, long on purpose: somebody else's words may end in "…" (the whole is in the tooltip).
    static let names = ["Living room television on the second floor", "A very long film title that no panel can hold in one line, not even two of them"]
    private static var folder = "", suffix = "", whole: Set<String> = [], cuts = 0

    static func run(into folder: String, suffix: String, state: AppState) {
        self.folder = folder
        self.suffix = suffix
        whole = Set(Lang.phrasesForChecks.map { squeeze(tr($0)) }.filter { $0.contains("…") })
        // the check itself: a line cut on purpose has to be found
        let control = lines(Text(verbatim: "Settings and other words").lineLimit(1).frame(width: 70))
        print("control: \(control.contains { $0.contains("…") } ? "finds a cut" : "BLIND")")
        if Lang.current == "ar" {
            let cut = lines(Text(verbatim: "الإعدادات والمزيد من الكلمات").lineLimit(1).frame(width: 90))
            print("control in Arabic: \(cut.contains { $0.contains("…") && !allowed($0) } ? "finds a cut" : "BLIND") \(cut)")
        }

        let panel = { PanelView(state: state, probesPermissions: false).fixedSize() }
        for preset in PanelLayout.presetIDs {
            PanelLayoutStore.shared.layout = .preset(preset)
            look(panel(), "panel-\(preset)")
            let room = PanelGeometry.mainWidth(keys: PanelLayoutStore.shared.layout.keys, side: true)
            wide(PanelHeader(state: state), "panel-\(preset) header", room)
            wide(RemoteView(state: state), "panel-\(preset) remote", room)
            wide(DeviceFooter(state: state, width: room), "panel-\(preset) foot", room)
        }
        PanelLayoutStore.shared.layout = .standard
        for mode in RemoteMode.allCases {
            UserDefaults.standard.set(mode.rawValue, forKey: RemoteMode.defaultsKey)
            look(RemoteView(state: state).frame(width: 290).fixedSize(horizontal: false, vertical: true), "remote-\(mode.rawValue)")
        }
        UserDefaults.standard.removeObject(forKey: RemoteMode.defaultsKey)
        for page in SettingsView.Page.allCases where page != .keys {
            // the detail of a 640-point window beside its widest sidebar never gets less than 420
            look(SettingsView.content(page).formStyle(.grouped).frame(width: 420, height: 1500), "settings-\(page.rawValue)")
        }
        look(PinnedRemoteView(state: state).frame(width: 290, height: 520), "pinned")
        wide(RemoteView(state: state), "pinned", 272)       // PinnedRemote's least width
        let tools = ToolsModel(), catalog = CatalogModel(state: state)
        for tab in [ToolsTab.tools, .catalog] {
            let chosen = ToolsWindowController.TabSelection()
            chosen.tab = tab
            look(ToolsRootView(selection: chosen, tools: tools, catalog: catalog).frame(width: 480, height: 1800), "tools-\(tab)")
        }
        look(TVTweaksView(model: TVTweaksModel(state: state)).frame(width: 520, height: 700), "tweaks")
        if wanted("mini") { miniApps(state) }
        states(state)
        casting(state)
        look(TVPicker(state: state).frame(width: 290).fixedSize(horizontal: false, vertical: true), "devices")
        for (name, model) in TVInfoModel.demos(tv: names[0]) { look(TVInfoView(model: model, close: {}), "tv-info-\(name)") }
        look(TVHowTo().frame(width: 290).fixedSize(horizontal: false, vertical: true), "devices-howto")
        look(OnboardingView(missing: [.safari], onRecheck: {}).fixedSize(), "browser-access")
        look(KeyboardHelp(scheme: .arrows, moment: 1).frame(width: 252).padding(8), "help-keys")
        UserDefaults.standard.set(true, forKey: MiniPanel.defaultsKey)
        look(panel(), "mini")
        wide(MiniPanelView(state: state) {}, "mini-error", MiniPanel.width)
        state.lastError = NetTVText.noAnswer
        look(panel(), "mini-error")
        state.lastError = nil
        UserDefaults.standard.set(false, forKey: MiniPanel.defaultsKey)
        for (i, text) in ["The remote isn't paired with the TV. Click “Pair” and type the code from the TV screen.",
                          "The remote isn't answering: the TV is off or on another network. Try again when the TV is on.",
                          TVFindText.vpnBlocks, TVFindText.noPermission, NoSuchKey.line, "No device selected"].enumerated() {
            state.lastError = text
            look(panel(), "error-\(i)")
        }
        state.lastError = nil
        for step in ["welcome", "tv", "pair", "tour0", "tour1", "tour2"] {
            FirstRunCenter.shared.step = step == "welcome" ? .welcome : step == "tv" ? .chooseTV : step == "pair" ? .pair
                : .tour(Int(step.dropFirst(4)) ?? 0)
            look(panel(), "first-\(step)")
        }
        FirstRunCenter.shared.step = nil
        for tv in ["192.0.2.30", "192.0.2.40"] {
            state.selectedDevice = state.devices.first { $0.ip == tv }
            look(panel(), "panel-\(tv.suffix(2))")
        }
        state.devices = []
        state.selectedDevice = nil
        look(panel(), "panel-no-tv")
        print("cuts in \(suffix): \(cuts)")
        if ShotAX.on { ShotAX.finish() }
        exit(0)
    }

    /// A tab and a cast with a long title, in the second window and the mini view.
    private static func casting(_ state: AppState) {
        let panel = { PanelView(state: state, probesPermissions: false).fixedSize() }
        let tab = TabRef(url: "https://www.youtube.com/watch?v=demo", title: names[1], browser: .chrome)
        for playing in [false, true] {
            let title = playing ? names[1] : nil
            state.apply(tab: tab, status: CastStatus(title: title, elapsed: playing ? 3716 : nil, duration: playing ? 7596 : nil,
                                                     volume: 100, muted: false, state: playing ? .playing : .idle))
            // the tab and the cast are in the second window, as wide as the smallest keys make it
            PanelLayoutStore.shared.layout.keys = "s"
            look(PanelView(state: state, probesPermissions: false, side: true).frame(height: 560), "side-\(playing ? "casting" : "tab")")
            PanelLayoutStore.shared.layout = .standard
            UserDefaults.standard.set(true, forKey: MiniPanel.defaultsKey)
            look(panel(), "mini-\(playing ? "casting" : "tab")")
            UserDefaults.standard.set(false, forKey: MiniPanel.defaultsKey)
        }
        state.apply(tab: nil, status: CastStatus(title: nil, elapsed: nil, duration: nil, volume: 40, muted: false))
    }

    /// Rows and windows that need a TV or a server of their own: with the words they can show, asking nobody.
    private static func states(_ state: AppState) {
        let narrow = PanelGeometry.widths["s"]!
        let own = NetTVKind.allCases.flatMap { k in
            [k.label, "\(k.maker) · not allowed on the TV", "\(k.maker) · the TV doesn't answer", NetTVText.remoteOff(k.maker)]
        }
        look(VStack(alignment: .leading, spacing: 6) {
            ForEach(["Samsung", TVKeyText.again, SamsungText.pressAllow, NetTVText.pressAllow, "Connecting to the TV…", "Samsung · not allowed on the TV",
                     "Samsung · the TV doesn't answer"] + own, id: \.self) { TVStateRow(text: $0, paired: false) }
        }.padding(.horizontal, 14).frame(width: narrow, alignment: .leading), "tv-states")
        look(VStack(alignment: .leading, spacing: 8) {
            KodiLoginRows(state: state, wrong: false)
            KodiLoginRows(state: state, wrong: true)
            MediaPlayingRow(now: MediaNowPlaying(title: names[1], subtitle: names[1], position: 3716, duration: 7596, playing: true))
        }.padding(.horizontal, 14).frame(width: narrow, alignment: .leading), "media-tv")
        state.lastError = TVConnectionText.wrongPIN
        look(TVPinEntry(state: state).frame(width: narrow), "pair-code")
        state.lastError = nil
        state.applyTVRemote(paired: false, isOn: nil, currentApp: nil)
        look(PairOfferRows(state: state).frame(width: narrow), "pair-offer")
        look(PanelView(state: state, probesPermissions: false).fixedSize(), "panel-unpaired")
        state.applyTVRemote(paired: true, isOn: true, currentApp: nil)

        let extras = RemoteExtrasController.of(state)
        extras.setSleep(minutes: 120)
        look(SleepTimerRow(state: state).frame(width: narrow), "sleep")
        extras.setSleep(minutes: nil)
        let steps: [SceneStep] = [.wake, .volume(percent: 100), .key(TVKey.sceneKeys[0].id, times: 20), .wait(seconds: 60), .sleepTimer(minutes: 120),
                                  .castTab, .castClipboard, .screenshot, .live, .off]
        for scene in extras.readyMadeScenes.map({ TVScene(name: tr($0.name), tv: names[0], steps: $0.steps) })
            + [TVScene(name: tr("New scene…"), tv: names[0], steps: steps)] {
            look(SceneEditorView(extras: extras, scene: scene, isNew: false, close: {}).frame(width: 420, height: 620), "scene-\(scene.steps.count)")
        }

        let tweaks = TVTweaksModel(state: state)
        if let catalog = tweaks.catalog {
            var found = TVTweaks.Detection()
            found.ip = "192.0.2.20"
            found.key = "demo"
            found.props = ["maker": "Demo", "model": "TV Stick 4K", "android": "14", "device": "demo"]
            found.vendors = catalog.vendors.map(\.id)
            found.fireOS = true
            found.offers = TVTweaks.offers(installed: Set(catalog.tweaks.map(\.pkg)), disabled: Set(catalog.tweaks.prefix(20).map(\.pkg)),
                                             vendors: found.vendors, protected: [], catalog: catalog)
            tweaks.det = found
            tweaks.showExpert = true
            tweaks.ticked = Set(found.offers.filter { !$0.disabled }.map(\.pkg))
            look(TVTweaksView(model: tweaks).frame(width: 520, height: 9000), "tweaks-list")
            // after a firmware update: two of FlingPort's own are on again
            found.saidDisabled = true
            tweaks.det = found
            tweaks.showExpert = false
            tweaks.ticked = []
            let on = found.offers.filter { !$0.disabled }.prefix(2).map(\.pkg)
            tweaks.book.add(found, on)
            look(TVTweaksView(model: tweaks).frame(width: 520, height: 900), "tweaks-back")
            tweaks.book.drop(found.key, on)
        }

        climateWindow()
    }

    /// The Climate window in each of its states.
    private static func climateWindow() {
        let climate = ClimateModel(settings: ClimateSettings(secrets: NoSecrets()), listed: { ["Demo"] })
        look(ClimateView(model: climate), "climate-new")
        climate.url = "http://homeassistant.local:8123"
        climate.show(nil, "Checking Home Assistant…")
        look(ClimateView(model: climate), "climate-checking")
        for code in ClimateError.Code.allCases {
            climate.show(code)
            look(ClimateView(model: climate), "climate-\(code.rawValue)")
        }
        var found = ClimateChoices()
        for n in 1...12 {
            let t = ClimateChoice(entity: "climate.demo\(n)", name: n == 1 ? "A thermostat with a very long name in the room at the end of the hall" : "Demo \(n)")
            found.thermostats.append(t)
            found.now[t.entity] = .init(value: n % 3 == 0 ? nil : 21.5, unit: "C", silent: n % 4 == 0)
        }
        found.temperature = [ClimateChoice(entity: "sensor.demo", name: "Demo")]
        found.now["sensor.demo"] = .init(value: 20, unit: "C")
        climate.show(found, trf(ClimateText.found, ["n": "12", "m": "1"]))
        climate.temperature = "sensor.demo"
        look(ClimateView(model: climate), "climate-found")
        climate.kind = .shortcuts
        climate.show(.unavailable)
        look(ClimateView(model: climate), "climate-shortcuts")
    }

    /// The Climate card in each of its states: what the thermostat says is told to the module as FlingPort does.
    private final class DemoClimate: WidgetProvider {
        var widgetEvent: ((Any) -> Void)?
        var now = DemoClimate.said([])
        var sets: [[String: Any]] = []
        func widgetCall(_ method: String, _ args: [String: Any]) async throws -> Any {
            if method == "set" { sets.append(args) }
            return method == "get" ? now : true
        }
        func widgetsActive(_ active: Bool) {}

        static func said(_ sources: [ClimateSource]) -> [String: Any] { ["configured": !sources.isEmpty, "sources": sources.map(\.json)] }

        static func states() -> [(String, [String: Any])] {
            let time = Int64(Date().timeIntervalSince1970 * 1000)
            var s = ClimateSource(id: "c1", name: "Demo")
            s.current = 21.5; s.target = 22; s.min = 7; s.max = 35; s.step = 0.5; s.humidity = 40
            s.mode = "heat"; s.modes = ["off", "heat", "cool", "heat_cool"]; s.canSet = true; s.readAt = time
            func with(_ change: (inout ClimateSource) -> Void) -> [String: Any] {
                var x = s
                change(&x)
                return said([x])
            }
            var out = [("heat", with { _ in }), ("off", with { $0.mode = "off" }), ("no-current", with { $0.current = nil }),
                       ("range", with { $0.mode = "heat_cool"; $0.target = nil; $0.low = 20; $0.high = 24 }),
                       ("fahrenheit", with { $0.unit = "F"; $0.current = 100.4; $0.target = 72; $0.min = 45; $0.max = 95; $0.step = 1 }),
                       ("old", with { $0.readAt = time - 86_400_000 * 40 }),
                       ("sensor", with { $0.kind = .sensor; $0.target = nil; $0.mode = nil; $0.modes = []; $0.canSet = false; $0.name = "" }),
                       ("many", said((1...12).map { n in
                           var x = s
                           x.id = "c\(n)"
                           x.name = n == 1 ? "A thermostat with a very long name in the room at the end of the hall" : "Demo \(n)"
                           return x
                       }))]
            for code in ClimateError.Code.allCases { out.append((code.rawValue, with { $0.error = code; $0.canSet = false; $0.readAt = time - 600_000 })) }
            out.append(("never-read", with { $0 = ClimateSource(id: "c1", name: "Demo", error: .unavailable) }))
            return out
        }
    }

    private struct NoSecrets: ClimateSecrets {
        func get(_ name: String) throws -> String? { nil }
        func set(_ name: String, _ value: String) throws {}
        func delete(_ name: String) throws {}
    }

    /// Every module that comes with FlingPort, in a card of the narrowest side window. Its page is asked itself:
    /// what is wider than its box, or past the card's edge. Not the Wi-Fi ones (this Mac's networks) and
    /// only with a home folder of the harness's own (CFFIXED_USER_HOME): they are installed for it.
    private static func miniApps(_ state: AppState) {
        let real = getpwuid(getuid()).flatMap { String(cString: $0.pointee.pw_dir) } ?? ""
        guard FileManager.default.homeDirectoryForCurrentUser.standardizedFileURL.path != URL(fileURLWithPath: real).standardizedFileURL.path else {
            print("mini apps: skipped, this is the person's own home folder")
            return
        }
        let center = WidgetCenter.shared, width = PanelGeometry.sideWidth(keys: "s") - 24
        center.runtime = WidgetGlue.resources
        center.tv = AppStateWidgetTV(state: state, look: { WidgetGlue.look() }, cast: { _ in })
        let climate = DemoClimate()
        center.register(climate, for: "climate")
        for url in WidgetGlue.samples where !url.lastPathComponent.lowercased().contains("wifi") {
            guard let p = try? WidgetPackage.read(url) else { print("mini apps: can't read \(url.lastPathComponent)"); continue }
            let start = WidgetGlue.bundled[url.lastPathComponent]
            look(WidgetApproval(package: p, start: start, done: {}), "add-\(p.module.name)")
            center.install(p, hosts: [], start: start)
        }
        look(SettingsView.content(.widgets).formStyle(.grouped).frame(width: 420, height: 1500), "settings-widgets-full")
        if let first = center.widgets.first { look(WidgetEditor(widget: first) {}, "widget-editor") }
        let cards = VStack(spacing: 8) { ForEach(center.shown) { WidgetCard(widget: $0, collapsed: false) } }.frame(width: width)
        let host = NSHostingView(rootView: cards.look())
        let window = NSWindow(contentRect: NSRect(x: -10000, y: -10000, width: width, height: 6000), styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSApp.appearance
        window.contentView = host
        window.orderFrontRegardless()
        center.setVisible(true)
        ShotLive.settle(4)
        center.stateChanged()
        ShotLive.settle(2)
        for w in center.shown { page(center.runner(w), w.module) }
        if let w = center.shown.first(where: { $0.module == "MMM-FlingPortClimate" }) {
            for (name, state) in DemoClimate.states() {
                climate.now = state
                climate.widgetEvent?(state)
                ShotLive.settle(0.3)
                page(center.runner(w), "\(w.module)-\(name)")
            }
        }
        if let w = center.shown.first(where: { $0.module == "MMM-FlingPortClimate" }), let state = DemoClimate.states().first?.1 {
            climate.now = state
            climate.widgetEvent?(state)
            ShotLive.settle(0.5)
            center.runner(w).webView?.evaluateJavaScript("[...document.querySelectorAll('button')].filter(b => b.textContent.trim() === '+').map(b => b.click()).length")
            ShotLive.settle(0.2)                          // less than the card waits before it sends
            center.setVisible(false)
            ShotLive.settle(0.8)
            print("control: \"+\" just before the panel closes \(climate.sets.isEmpty ? "is lost" : "arrives: \(climate.sets)")")
        }
        center.setVisible(false)
        window.orderOut(nil)
    }

    /// Asks a page itself for its cut words, and takes its picture.
    private static func page(_ runner: WidgetRunner, _ name: String) {
        let ask = """
        (() => { const out = [], W = document.documentElement.clientWidth;
          if (document.documentElement.scrollWidth > W + 1) out.push('page wider than the card: ' + document.documentElement.scrollWidth + ' > ' + W);
          let letters = 0;
          for (const e of document.querySelectorAll('body *')) {
            const own = [...e.childNodes].filter(n => n.nodeType === 3 && n.data.trim()).map(n => n.data.trim()).join(' ');
            const r = e.getBoundingClientRect(), s = getComputedStyle(e);
            if (!own || !r.width || !r.height || s.visibility === 'hidden' || ['SCRIPT', 'STYLE'].includes(e.tagName)) continue;
            letters += own.length;
            const g = document.createRange(); g.selectNodeContents(e); const t = g.getBoundingClientRect();
            if (s.overflowX !== 'visible' && e.scrollWidth > e.clientWidth + 1) out.push('cut: ' + own);
            else if (s.overflowY !== 'visible' && e.scrollHeight > e.clientHeight + 3) out.push('cut below: ' + own);
            else if (t.right > W + 1 || t.left < -1) out.push('past the edge: ' + own);
          }
          return JSON.stringify([letters, out]); })()
        """
        guard let web = runner.webView else { print("CUT mini \(name): no page"); cuts += 1; return }
        var done = false
        web.evaluateJavaScript(ask) { answer, error in
            done = true
            guard let text = answer as? String, let got = (try? JSONSerialization.jsonObject(with: Data(text.utf8))) as? [Any],
                  let bad = got.last as? [String] else { print("mini \(name): \(error.map { "\($0)" } ?? "?")"); return }
            print("read mini \(name): \(got[0]) letters, \(Int(web.frame.width)) points wide")
            for line in bad { cuts += 1; print("CUT mini \(name): \(line)") }
        }
        for _ in 0..<40 where !done { ShotLive.settle(0.05) }
        var shot = false
        web.takeSnapshot(with: nil) { image, _ in
            shot = true
            if let tiff = image?.tiffRepresentation, let png = NSBitmapImageRep(data: tiff)?.representation(using: .png, properties: [:]) {
                try? png.write(to: URL(fileURLWithPath: folder).appendingPathComponent("mini-\(name)-\(suffix).png"))
            }
        }
        for _ in 0..<40 where !shot { ShotLive.settle(0.05) }
    }

    /// FLING_SHOT_ONLY=layout,tv-info: only the pictures with one of these in their names.
    private static let only = ProcessInfo.processInfo.environment["FLING_SHOT_ONLY"]?.split(separator: ",").map(String.init)
    private static func wanted(_ name: String) -> Bool { only?.contains { name.contains($0) } ?? true }

    private static func look(_ view: some View, _ name: String) {
        guard wanted(name) else { return }
        if ShotAX.on { ShotAX.read(view, name); return }
        if ShotPress.presses || ShotPress.tabs { ShotPress.run(view, name, folder); return }
        ShotHarness.save(view, "fit-\(name)-\(suffix)", folder)
        let all = lines(view)
        print("read \(name): \(all.reduce(0) { $0 + $1.count }) letters")
        for line in Set(all) where line.contains("…") && !allowed(line) {
            cuts += 1
            print("CUT \(name): \(line)")
        }
    }

    /// A row wider than its panel pushes everything over the panel's left edge, with no "…" to find it by.
    private static func wide(_ view: some View, _ name: String, _ room: CGFloat) {
        guard wanted(name) else { return }
        let takes = NSHostingController(rootView: view.look()).sizeThatFits(in: CGSize(width: room, height: 10_000)).width
        if takes > room + 0.5 { cuts += 1; print("CUT \(name): \(Int(takes.rounded(.up))) points wide in \(Int(room))") }
    }

    /// The words are the text's own, or somebody's name.
    private static func allowed(_ line: String) -> Bool {
        let text = plain(line)
        if names.contains(where: { name in text.components(separatedBy: "…").first.map { !$0.isEmpty && plain(name).contains($0) } ?? false }) { return true }
        // Arabic: the line is read from its other end, so the name's beginning stands after its "…"
        if text.filter({ $0 == "…" }).count == 1, names.contains(where: { text.contains(plain($0).prefix(10)) }) { return true }
        var s = squeeze(line)
        // the line may hold more than the phrase (two keys side by side), or only its end
        for w in whole.sorted(by: { $0.count > $1.count }) { s = s.replacingOccurrences(of: w, with: "") }
        return !s.contains("…") || whole.contains { $0.contains(s) }
    }

    /// Arabic in a PDF is its bare letters with the dots beside them as signs of their own: compared without dots.
    private static func bare(_ s: String) -> String {
        let same: [(String, Character)] = [("بتثنيئىٮںی", "ٮ"), ("فقڡٯ", "ڡ"), ("جخح", "ح"), ("غع", "ع"), ("ضص", "ص"), ("ظط", "ط"),
                                           ("ذد", "د"), ("زر", "ر"), ("شس", "س"), ("ةه", "ه"), ("أإآا", "ا"), ("ؤو", "و")]
        return String(String.UnicodeScalarView(s.unicodeScalars.filter { $0 == "…" || ($0.value >= 0x620 && $0.value < 0x6D4 && $0.properties.isAlphabetic && !(0x64B...0x65F).contains($0.value)) }))
            .reduce(into: "") { out, c in out.append(same.first { $0.0.contains(c) }?.1 ?? c) }
    }

    private static func squeeze(_ s: String) -> String { Lang.current == "ar" ? bare(plain(s)) : plain(s) }
    private static func plain(_ s: String) -> String { s.precomposedStringWithCompatibilityMapping.replacingOccurrences(of: "...", with: "…").replacingOccurrences(of: "ĸ", with: "к").filter { !$0.isWhitespace } }

    /// The lines of the view's text as drawn. Two ways, as neither has it all: ImageRenderer keeps SwiftUI's
    /// text but not macOS's own controls, lists and forms; the window's drawing keeps those only.
    private static func lines(_ view: some View) -> [String] {
        var pages = [ShotHarness.hosted(view.look()) { PDFDocument(data: $0.dataWithPDF(inside: $0.bounds)) }]
        let data = NSMutableData()
        ImageRenderer(content: view.look()).render { size, draw in
            var box = CGRect(origin: .zero, size: size)
            guard let to = CGDataConsumer(data: data), let c = CGContext(consumer: to, mediaBox: &box, nil) else { return }
            c.beginPDFPage(nil); draw(c); c.endPDFPage(); c.closePDF()
        }
        pages.append(PDFDocument(data: data as Data))
        return pages.compactMap { $0?.string }.joined(separator: "\n").components(separatedBy: "\n")
    }
}
#endif
