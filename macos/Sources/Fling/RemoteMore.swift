// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import SwiftUI
import AppKit
import FlingKit

/// Port (Windows `fling_remote.more_button` / `SleepRow` / `tray_menu`): the "⋯" key in the
/// remote header — scenes, the sleep timer, dimming, pinning (nothing the remote already shows) — the "turns off in N min"
/// strip, and the same scenes and timer in the menu-bar icon's right-click menu.
struct RemoteMoreMenu: View {
    @ObservedObject var extras: RemoteExtrasController

    init(state: AppState) { extras = RemoteExtrasController.of(state) }
    @Environment(\.flingKeyScale) private var keyScale      // port: as big as the power key beside it

    var body: some View {
        Menu {
            Menu(tr("Scenes")) {
                ForEach(extras.scenes) { sc in
                    Button(sc.name) { extras.run(sc) }
                }
                if extras.scenes.isEmpty { Text(tr("No scenes yet")) }
                if let running = extras.runningScene {
                    Divider()
                    Button(tr("Stop the scene: ") + running) { extras.stopScene() }
                }
                // port: one list, as on the PC — menus inside menus covered one another and the panel
                if !extras.scenes.isEmpty {
                    Section(tr("Edit")) {
                        ForEach(extras.scenes) { sc in
                            Button(sc.name + "…") { SceneEditorWindow.open(extras, scene: sc) }
                        }
                    }
                }
                Section(tr("Ready-made scenes")) {
                    ForEach(extras.readyMadeScenes) { sc in
                        Button(tr(sc.name) + "…") { SceneEditorWindow.open(extras, scene: nil, template: sc) }
                    }
                }
                Divider()
                Button(tr("New scene…")) { SceneEditorWindow.open(extras, scene: nil) }
            }
            Menu(sleepTitle) {
                ForEach(SleepTimerMath.choices, id: \.self) { m in
                    Button(trf("{n} min", ["n": "\(m)"])) { extras.setSleep(minutes: m) }
                }
                // port: no "Cancel the timer" here: the strip under the header has "Cancel" (SleepTimerRow)
            }
            DimmingMenu(helper: HelperGlue.shared)       // port: Fling Agent's black layer
            Button(tr(PinnedRemote.isOpen ? "Unpin the remote" : "Pin the remote")) {
                PinnedRemote.toggle(state: extras.state)  // port: the remote in its own window
            }
            // port: no "Turn on" / "Turn off" here: the power key is beside this one
        } label: {
            HStack(spacing: 4) {
                Image(systemName: "ellipsis").font(.system(size: 11 * keyScale, weight: .semibold))
                if named { Text(tr("More")).font(.system(size: 11 * keyScale, weight: .medium)).lineLimit(1).fixedSize() }
            }
            .foregroundStyle(Color.accentColor)
            .padding(.horizontal, named ? 9 * keyScale : 0)
            .frame(minWidth: 26 * keyScale).frame(height: 26 * keyScale)
            .background(Capsule().fill(Color.primary.opacity(0.07)))
            .roomInside(0, HitTarget.room(26 * keyScale))
            .accessibilityElement(children: .ignore)     // VoiceOver read the dots and the word as two menus
        }
        // a plain button's look: the borderless menu draws neither the word nor the shape
        .menuStyle(.button).buttonStyle(.plain)
        .menuIndicator(.hidden)
        .fixedSize()
        .roomOutside(0, HitTarget.room(26 * keyScale))
        .help(tr("More: scenes, sleep timer, dimming"))
        .accessibilityLabel(tr("More: scenes, sleep timer, dimming"))
    }

    /// The word fits and leaves "Now: …" its place.
    private var named: Bool { WordRoom.width(tr("More"), size: 11 * keyScale, weight: .medium) <= 76 }

    private var sleepTitle: String {
        guard let left = extras.sleepMinutesLeft else { return tr("Sleep timer") }
        return tr("Sleep timer") + " — " + trf("{n} min", ["n": "\(left)"])
    }
}

/// "☾ Sleep timer: the TV turns off in 25 min   [Cancel]" under the remote header.
struct SleepTimerRow: View {
    @ObservedObject var extras: RemoteExtrasController
    @ObservedObject private var cards = WidgetCenter.shared
    @ObservedObject private var column = WidgetColumn.shared
    @ObservedObject private var places = PanelWidgetStore.shared
    /// The "Sleep timer" card is open beside it and says the same, with "Cancel" too.
    private var said: Bool {
        cards.cards.contains { w in
            CardGroup.of(w.module) == .night && cards.members(w).contains { cards.native.contains(BundledWidget.catalogName($0.module)) } && !column.isCollapsed(w.id)
                && (places.places.contains(w.id) || (!column.hidden && !PinnedRemote.isOpen && PanelLayoutStore.shared.layout.shows("widgets")))
        }
    }

    init(state: AppState) { extras = RemoteExtrasController.of(state) }

    var body: some View {
        if let deadline = extras.sleepDeadline, !said {
            TimelineView(.periodic(from: .now, by: 15)) { ctx in
                HStack(spacing: 6) {
                    Image(systemName: "moon.fill").font(.system(size: 10)).accessibilityHidden(true)
                    Text(tr("The TV turns off in ")
                         + trf("{n} min", ["n": "\(SleepTimerMath.minutesLeft(until: deadline, now: ctx.date))"]))
                        .font(.system(size: 10.5, weight: .semibold))
                        .fixedSize(horizontal: false, vertical: true)
                    Spacer(minLength: 4)
                    Button { extras.setSleep(minutes: nil) } label: {
                        Text(tr("Cancel")).font(.system(size: 10.5, weight: .semibold)).fixedSize()
                            .padding(.horizontal, 7).padding(.vertical, 2)
                            .background(Color.primary.opacity(0.07), in: RoundedRectangle(cornerRadius: 5))
                    }
                    .roomy(4, HitTarget.room(17))              // the plate around the word took no clicks
                    .help(tr("Cancel the timer")).accessibilityLabel(tr("Cancel the timer"))
                }
                .foregroundStyle(Color.accentColor)
                .padding(.horizontal, 8).padding(.vertical, 4)
                .background(Color.accentColor.opacity(0.12), in: RoundedRectangle(cornerRadius: 6))
            }
            .padding(.horizontal, 12).padding(.bottom, 6)
        }
    }
}

/// Scenes and the sleep timer for the menu-bar icon's right-click menu: no need to open
/// the panel at night.
@MainActor
enum RemoteStatusMenu {
    static func items(state: AppState) -> [NSMenuItem] {
        let extras = RemoteExtrasController.of(state)
        let scenes = NSMenu()
        scenes.autoenablesItems = false
        for sc in extras.scenes { scenes.addItem(item(sc.name) { extras.run(sc) }) }
        if extras.scenes.isEmpty {
            let none = item(tr("No scenes yet")) {}
            none.isEnabled = false
            scenes.addItem(none)
        }
        if let running = extras.runningScene {
            scenes.addItem(.separator())
            scenes.addItem(item(tr("Stop the scene: ") + running) { extras.stopScene() })
        }
        // one list, as in the panel: no menus inside this one
        if !extras.scenes.isEmpty {
            scenes.addItem(.separator())
            scenes.addItem(.sectionHeader(title: tr("Edit")))
            for sc in extras.scenes { scenes.addItem(item(sc.name + "…") { SceneEditorWindow.open(extras, scene: sc) }) }
        }
        scenes.addItem(.separator())
        scenes.addItem(.sectionHeader(title: tr("Ready-made scenes")))
        for sc in extras.readyMadeScenes {
            scenes.addItem(item(tr(sc.name) + "…") { SceneEditorWindow.open(extras, scene: nil, template: sc) })
        }
        scenes.addItem(.separator())
        scenes.addItem(item(tr("New scene…")) { SceneEditorWindow.open(extras, scene: nil) })
        let scenesItem = NSMenuItem(title: tr("Scenes"), action: nil, keyEquivalent: "")
        scenesItem.submenu = scenes

        // The timer turns the TV off over the remote: without one it never could (upstream PR #16).
        // Scenes stay: casting, waking over Cast and ADB steps need no pairing.
        guard state.tvPaired || extras.sleepDeadline != nil else { return [scenesItem] }

        let timer = NSMenu()
        timer.autoenablesItems = false
        for m in SleepTimerMath.choices { timer.addItem(item(trf("{n} min", ["n": "\(m)"])) { extras.setSleep(minutes: m) }) }
        if extras.sleepDeadline != nil {
            timer.addItem(.separator())
            timer.addItem(item(tr("Cancel the timer")) { extras.setSleep(minutes: nil) })
        }
        var title = tr("Sleep timer")
        if let left = extras.sleepMinutesLeft { title += " — " + trf("{n} min", ["n": "\(left)"]) }
        let timerItem = NSMenuItem(title: title, action: nil, keyEquivalent: "")
        timerItem.submenu = timer
        return [scenesItem, timerItem]
    }

    private static func item(_ title: String, _ handler: @escaping () -> Void) -> NSMenuItem {
        let it = NSMenuItem(title: title, action: #selector(Trampoline.fire), keyEquivalent: "")
        let t = Trampoline(handler)
        it.target = t
        it.representedObject = t          // keeps the trampoline alive
        return it
    }
}

/// The scene steps that need the app: the functions the panel, the ADB block and LIVE call.
@MainActor
enum SceneGlue {
    static func install(state: AppState) {
        var a = SceneActions()
        a.castTab = { await PortServices.shared.castFrontTab() }
        a.castClipboard = { await PortServices.shared.castClipboard() }
        a.castLink = { url in await PortServices.shared.castLink(url, start: MediaFiles.urlStart(url)) }
        a.screenshot = { _ = await ADBGlue.takeScreenshot() }      // saved, not opened
        a.openLive = { [weak state] in
            guard let state, Live.bind(state).running != .screen, Live.screen.opening != .screen else { return }
            Live.toggle(.screen, state)
        }
        RemoteExtrasController.of(state).sceneActions = a
    }
}

// MARK: - scene editor

/// A small window (a dialog over the popover would close it): name, "switch to this TV
/// first", the steps in order, add / move / delete, Run, Save.
@MainActor
enum SceneEditorWindow {
    private static var window: NSWindow?

    /// `template`: a ready-made scene to start a new one from.
    static func open(_ extras: RemoteExtrasController, scene: TVScene?, template: TVScene? = nil) {
        window?.close()
        let isNew = scene == nil
        let start = scene ?? {
            var t = template ?? TVScene.template(app: extras.favorites.first { $0.package == extras.state.tvCurrentApp }
                                                 ?? extras.favorites.first)
            t.name = tr(t.name)
            return t
        }()
        let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 460, height: 500),
                         styleMask: [.titled, .closable, .resizable], backing: .buffered, defer: false)
        w.title = tr("FlingPort — scene")
        w.isReleasedWhenClosed = false
        w.contentViewController = NSHostingController(rootView: SceneEditorView(
            extras: extras, scene: start, isNew: isNew, close: { [weak w] in w?.close() }).look())
        w.setContentSize(NSSize(width: 460, height: 500))
        w.center()
        window = w
        NSApp.activate(ignoringOtherApps: true)
        w.makeKeyAndOrderFront(nil)
    }
}

struct SceneEditorView: View {
    let extras: RemoteExtrasController
    @State var scene: TVScene
    let isNew: Bool
    let close: () -> Void

    @State private var selection: Int?
    @State private var message: String?
    @State private var confirmDelete = false
    @State private var asking: Ask?
    @State private var input = ""
    @FocusState private var inputFocused: Bool
    private let tvName: String?

    private enum Ask { case link, text }

    init(extras: RemoteExtrasController, scene: TVScene, isNew: Bool, close: @escaping () -> Void) {
        self.extras = extras
        self._scene = State(initialValue: scene)
        self.isNew = isNew
        self.close = close
        self.tvName = scene.tv ?? extras.state.selectedDevice?.name
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(tr("Scene")).font(.system(size: 17, weight: .bold))
            Text(tr("A scene runs its steps in order: for example, it turns on the TV, opens an app and sets the volume. Run it from the “⋯” menu in the panel or from the menu-bar icon's right-click menu."))
                .font(.system(size: 11.5)).foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
            TextField(tr("Name"), text: $scene.name).accessibilityLabel(tr("Name"))
                .textFieldStyle(.roundedBorder)
            if let tvName, extras.state.devices.count > 1 || scene.tv != nil {
                Toggle(tr("Switch to this TV first: ") + tvName, isOn: Binding(
                    get: { scene.tv != nil }, set: { scene.tv = $0 ? tvName : nil }))
                    .toggleStyle(.checkbox)
            }
            List(selection: $selection) {
                ForEach(Array(scene.steps.enumerated()), id: \.offset) { i, st in
                    Text("\(i + 1).  " + stepText(st)).tag(i)
                }
            }
            .listStyle(.bordered(alternatesRowBackgrounds: true))
            .frame(minHeight: 170)

            HStack(spacing: 6) {
                Menu(tr("Add a step")) { addMenu }
                    .fixedSize()
                Spacer(minLength: 0)
            }
            FlowRow(spacing: 6) {
                Button(tr("Up")) { move(-1) }.disabled((selection ?? 0) <= 0)
                Button(tr("Down")) { move(1) }.disabled(selection == nil || selection! >= scene.steps.count - 1)
                Button(tr("Delete step")) { removeStep() }.disabled(selection == nil)
            }
            if let asking {
                HStack(spacing: 6) {
                    Text(tr(asking == .link ? "Link (http:// or https://):" : "Text to type:"))
                        .font(.system(size: 11.5))
                    TextField("", text: $input)
                        .accessibilityLabel(tr(asking == .link ? "Link (http:// or https://):" : "Text to type:"))
                        .textFieldStyle(.roundedBorder)
                        .focused($inputFocused)
                        .onSubmit { addAsked(asking) }
                        .onExitCommand { self.asking = nil }
                    Button(tr("Add")) { addAsked(asking) }
                    Button(tr("Cancel")) { self.asking = nil }
                }
            }
            if let message {
                Text(tr(message)).font(.system(size: 11)).foregroundStyle(.red)
            }
            HStack(spacing: 6) {
                if !isNew {
                    Button(tr("Delete scene")) { confirmDelete = true }
                }
                Spacer()
                Button(tr("Run")) { if valid() { extras.run(scene) } }
                Button(tr("Cancel")) { close() }
                    .keyboardShortcut(.cancelAction)
                Button(tr("Save")) {
                    if valid() { extras.save(scene: scene); close() }
                }
                .keyboardShortcut(asking == nil ? KeyboardShortcut.defaultAction : nil)   // Return adds the asked step
            }
        }
        .padding(18)
        .frame(minWidth: 420, minHeight: 440)
        .confirmationDialog(tr("Delete the scene “") + scene.name + tr("”?"), isPresented: $confirmDelete) {
            Button(tr("Delete scene"), role: .destructive) { extras.delete(scene: scene.id); close() }
        }
    }

    @ViewBuilder private var addMenu: some View {
        Button(tr("Turn on")) { insert(.wake) }
        Menu(tr("Open an app")) {
            ForEach(appChoices) { app in Button(app.name) { insert(.app(app)) } }
        }
        Menu(tr("Volume")) {
            ForEach([0, 10, 15, 20, 25, 30, 40, 50, 60, 80, 100], id: \.self) { p in
                Button("\(p)%") { insert(.volume(percent: p)) }
            }
        }
        Menu(tr("Remote button")) {
            ForEach(TVKey.sceneKeys, id: \.id) { k in
                if TVKey.repeatable.contains(k.id) {
                    Menu(RemoteRU.keyName(k.title)) {
                        ForEach(1...SceneStep.maxPresses, id: \.self) { n in
                            Button("×\(n)") { insert(.key(k.id, times: n)) }
                        }
                    }
                } else {
                    Button(RemoteRU.keyName(k.title)) { insert(.key(k.id)) }
                }
            }
        }
        Divider()
        Button(tr("Cast the browser tab")) { insert(.castTab) }
        Button(tr("Cast the copied link")) { insert(.castClipboard) }
        Button(tr("Cast a link…")) { ask(.link) }
        Button(tr("Type text…")) { ask(.text) }
        Button(tr("Take a screenshot")) { insert(.screenshot) }
        Button(tr("Open LIVE (screen)")) { insert(.live) }
        Divider()
        Menu(tr("Wait")) {
            ForEach([1, 2, 3, 5, 10, 15, 30, 60], id: \.self) { s in
                Button(trf("{n} s", ["n": "\(s)"])) { insert(.wait(seconds: s)) }
            }
        }
        Menu(tr("Sleep timer")) {
            ForEach(SleepTimerMath.choices, id: \.self) { m in
                Button(trf("{n} min", ["n": "\(m)"])) { insert(.sleepTimer(minutes: m)) }
            }
        }
        Button(tr("Turn off")) { insert(.off) }
    }

    /// The TV's favourites first, then the catalog apps not among them.
    private var appChoices: [FavoriteApp] {
        var seen = Set<String>()
        return (extras.favorites + FavoriteApps.defaults).filter { seen.insert($0.id).inserted }
    }

    private func stepText(_ st: SceneStep) -> String {
        let (head, tail) = st.parts
        switch st {
        case .key: return tr(head) + RemoteRU.keyName(tail ?? "") + st.repeatSuffix
        case .wait(let s): return tr(head) + trf("{n} s", ["n": "\(s)"])
        case .sleepTimer(let m): return tr(head) + trf("{n} min", ["n": "\(m)"])
        case .app, .cast, .text: return tr(head) + (tail ?? "")      // names and the person's own words: not translated
        default: return tr(head) + (tail.map { tr($0) } ?? "")
        }
    }

    private func ask(_ what: Ask) {
        input = ""
        message = nil
        asking = what
        DispatchQueue.main.async { inputFocused = true }
    }

    private func addAsked(_ what: Ask) {
        switch what {
        case .link:
            guard !input.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { asking = nil; return }
            guard let url = SceneStep.link(input) else {
                message = SceneStep.linkTooLong(input) ? "The link is too long."
                          : "The link must start with http:// or https://."
                return
            }
            insert(.cast(url: url))
        case .text:
            if !input.isEmpty { insert(.text(SceneStep.typed(input))) }
        }
        asking = nil
    }

    private func insert(_ st: SceneStep) {
        let at = selection.map { $0 + 1 } ?? scene.steps.count
        scene.steps.insert(st, at: min(at, scene.steps.count))
        selection = min(at, scene.steps.count - 1)
        message = nil
    }

    private func move(_ d: Int) {
        guard let r = selection, scene.steps.indices.contains(r), scene.steps.indices.contains(r + d) else { return }
        scene.steps.swapAt(r, r + d)
        selection = r + d
    }

    private func removeStep() {
        guard let r = selection, scene.steps.indices.contains(r) else { return }
        scene.steps.remove(at: r)
        selection = scene.steps.isEmpty ? nil : min(r, scene.steps.count - 1)
    }

    private func valid() -> Bool {
        if scene.name.trimmingCharacters(in: .whitespaces).isEmpty { message = "Give the scene a name."; return false }
        if scene.steps.isEmpty { message = "Add at least one step."; return false }
        message = nil
        return true
    }
}
