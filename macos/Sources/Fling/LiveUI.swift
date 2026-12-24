// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import SwiftUI
import FlingKit

/// Port: LIVE on the Mac — "Screen in its own window" and "Mouse only, no picture"
/// (scrcpy, FlingKit/LiveScreen.swift): the panel rows, the right-click menu, the messages.
@MainActor
enum Live {
    private static weak var state: AppState?

    static let screen: TVScreen = {
        let s = TVScreen()
        s.title = { mode in
            mode == .screen ? tr("FlingPort — TV screen")
                            : tr("FlingPort — TV cursor: click here, ⌥ or ⌘ gives the mouse back")
        }
        s.onError = { error in Live.report(error) }
        s.onADB = { ip, port in ADBGlue.shared.worked(ip: ip, port: port) }
        s.onUntypable = { text in
            // letters scrcpy can't type (Russian, accented) go through the TV remote
            guard let state = Live.state else { return }
            Task { await state.sendTVText(text) }
        }
        s.onStarted = { pid, _ in
            // the keyboard goes to the TV as soon as the picture opens: bring scrcpy's window
            // forward (FlingPort is a menu-bar app, so the new window would open behind)
            Task { @MainActor in
                await TVScreen.bringForward(
                    isActive: { NSRunningApplication(processIdentifier: pid)?.isActive == true },
                    activate: { NSRunningApplication(processIdentifier: pid)?.activate() })
            }
        }
        // stop it cleanly on quit — only the scrcpy FlingPort started itself
        NotificationCenter.default.addObserver(forName: NSApplication.willTerminateNotification,
                                               object: nil, queue: .main) { _ in
            MainActor.assumeIsolated { s.stopForQuit() }
        }
        return s
    }()

    static func bind(_ state: AppState) -> TVScreen {
        Live.state = state
        // leaving a TV must stop scrcpy (AppState.leaveTV); desktop restarts LiveWindow
        state.onLeaveTV = { Live.screen.stop() }
        return screen
    }

    static func toggle(_ mode: LiveMode, _ state: AppState) {
        state.lastError = nil
        let s = bind(state)
        if mode == .screen, s.running != .screen, s.opening != .screen, state.selectedDevice != nil, LiveHelp.isDue(s.options) {
            LiveHelp.show { toggle(mode, state) }
            return
        }
        s.placement = panelPlacement(mode: mode, quality: s.options.quality)
        s.toggle(mode, ip: state.selectedDevice?.ip)
    }

    static func set(_ change: (inout LiveOptions) -> Void, _ state: AppState) {
        var o = screen.options
        change(&o)
        let s = bind(state)
        s.placement = panelPlacement(mode: .screen, quality: o.quality)
        s.setOptions(o, ip: state.selectedDevice?.ip)
    }

    /// scrcpy on the panel's screen (or under the cursor), SDL/CGDisplayBounds coords.
    static func panelPlacement(mode: LiveMode, quality: LiveQuality) -> LiveWindowFrame? {
        let screens = NSScreen.screens
        guard !screens.isEmpty else { return nil }
        // screens[0] = primary: its Cocoa top is SDL y = 0 (not max of all displays)
        let primaryMaxY = screens[0].frame.maxY
        let screen = panelScreen() ?? NSScreen.main ?? screens[0]
        let v = screen.visibleFrame
        return Scrcpy.windowFrame(visibleMinX: v.minX, visibleMinY: v.minY,
                                  visibleWidth: v.width, visibleHeight: v.height,
                                  primaryMaxY: primaryMaxY,
                                  mode: mode, maxVideoSize: quality.spec.size)
    }

    /// The open panel's screen when shown; else the screen under the mouse (like Windows LIVE).
    private static func panelScreen() -> NSScreen? {
        for w in NSApp.windows where w.isVisible && w.delegate is FlingPanel {
            if let s = w.screen { return s }
        }
        let p = NSEvent.mouseLocation
        return NSScreen.screens.first { NSMouseInRect(p, $0.frame, false) }
    }

    private static func report(_ error: LiveError) {
        guard let state else { return }
        // port: adb and scrcpy go the system's way; behind a VPN that has the home network the
        // line says so in place of "turn debugging on"
        switch error {
        case .notConnected, .closed:
            if let ip = state.selectedDevice?.ip, state.vpnHides(ip) { state.lastError = TVFindText.vpnBlocks; return }
        default: break
        }
        state.lastError = message(error)
    }

    static func message(_ error: LiveError) -> String {
        switch error {
        case .noTV:
            return tr("No device selected")
        case .noScrcpy:
            copy(LiveTools.installScrcpy)
            return tr("The TV screen needs scrcpy. In Terminal run: brew install scrcpy (copied).")
        case .noADB:
            copy(LiveTools.installADB)
            return tr("The TV screen works through ADB, and adb isn't installed. In Terminal run: brew install --cask android-platform-tools (copied).")
        case .unauthorized:
            return tr("TV screen: press “Allow” for debugging on the TV, then try again.")
        case .notConnected:
            return tr("The TV screen works through ADB: turn on network debugging on the TV (Settings ▸ Developer options), then try again.")
        case .noUHID:
            return tr("This TV has no cursor of its own for the mouse — use “Screen in its own window” instead.")
        case .failedToStart(let why):
            return tr("The TV screen didn't open: ") + why
        case .closed(let why):
            return tr("The TV screen closed: ") + tr(why)
        }
    }

    private static func copy(_ s: String) {
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(s, forType: .string)
    }
}

// MARK: - panel

/// The panel's LIVE button: off, connecting (pressed again: called off), on. As wide in each.
struct LivePill: View {
    @ObservedObject var state: AppState
    var mini = false
    @ObservedObject private var screen: TVScreen = Live.screen

    var body: some View {
        let on = screen.running == .screen, opening = screen.opening == .screen
        let name = tr(on ? "Close the screen" : "Screen in its own window")
        Button { Live.toggle(.screen, state) } label: {
            Text("LIVE").font(.system(size: mini ? 9.5 : 10.5, weight: .bold)).tracking(0.5)
                .opacity(opening ? 0 : 1)
                .overlay { if opening { BusyMark().scaleEffect(mini ? 0.7 : 0.85) } }
                .padding(.horizontal, mini ? 6 : 8)
                .padding(.vertical, mini ? 2 : 0).frame(height: mini ? nil : 21)      // as high as "Apps" beside it
                .background(Capsule().fill(on && !opening ? Color.red : Color.secondary.opacity(0.18)))
                .overlay { if opening { Capsule(style: .circular).strokeBorder(Color.accentColor, lineWidth: 1.5) } }
                .foregroundStyle(on ? Color.white : Color.primary)
        }
        .roomy(3, HitTarget.room(mini ? 16 : 21))
        .help(opening ? tr("Connecting…") + " · " + tr("Cancel") : name)
        .accessibilityLabel(name)
        .accessibilityValue(opening ? tr("Connecting…") : "")
        .accessibilityHint(opening ? tr("Cancel") : "")
    }
}

/// Two rows and an options menu above the panel's housekeeping.
struct LiveRows: View {
    @ObservedObject var state: AppState
    @ObservedObject private var screen: TVScreen = Live.screen

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            MenuRow(title: screen.running == .screen ? "Close the screen" : "Screen in its own window",
                    icon: "rectangle.inset.filled.on.rectangle",
                    shortcut: screen.opening == .screen ? tr("Connecting…") : nil) {
                Live.toggle(.screen, state)
            }
            MenuRow(title: screen.running == .mouseOnly ? "Close the mouse" : "Mouse only, no picture",
                    icon: "cursorarrow.motionlines",
                    shortcut: screen.opening == .mouseOnly ? tr("Connecting…") : nil) {
                Live.toggle(.mouseOnly, state)
            }
            HStack(spacing: 6) {
                options
                Button { LiveHelp.show() } label: { Image(systemName: "questionmark.circle").font(.system(size: 12)) }
                    .buttonStyle(.borderless).help(tr("How it works")).accessibilityLabel(tr("How it works"))
            }
            .padding(.horizontal, 14).padding(.vertical, 3)
        }
    }

    private var options: some View {
        Menu {
            Picker(tr("Quality"), selection: binding(\.quality)) {
                ForEach(LiveQuality.allCases, id: \.self) { q in
                    Text(tr(q.title) + " — " + tr(q.detail)).tag(q)
                }
            }
            .pickerStyle(.inline)
            Picker(tr("Mouse"), selection: binding(\.mouse)) {
                ForEach(LiveMouse.allCases, id: \.self) { m in Text(tr(m.title)).tag(m) }
            }
            .pickerStyle(.inline)
            Toggle(tr("Keyboard — remote"), isOn: binding(\.keyboardToTV))
            Toggle(tr("Sound on this Mac (Android 11+)"), isOn: binding(\.sound))
        } label: {
            Text(tr("Quality") + ": " + tr(screen.options.quality.title) + " · " + tr(screen.options.mouse.title))
                .font(.system(size: 11))
        }
        .menuStyle(.borderlessButton)
        .fixedSize()
        .foregroundStyle(.secondary)
        .help(tr("scrcpy takes these at start: changing one reopens the TV screen"))
    }

    private func binding<V>(_ key: WritableKeyPath<LiveOptions, V>) -> Binding<V> {
        Binding(get: { screen.options[keyPath: key] },
                set: { v in Live.set({ $0[keyPath: key] = v }, state) })
    }
}

// MARK: - right-click menu

enum LiveMenu {
    @MainActor
    static func item(state: AppState) -> NSMenuItem {
        let screen = Live.bind(state)
        let parent = NSMenuItem(title: tr("Screen (LIVE)"), action: nil, keyEquivalent: "")
        let sub = NSMenu()
        sub.autoenablesItems = false
        sub.addItem(action("Screen in its own window", on: screen.running == .screen, opening: screen.opening == .screen) {
            Live.toggle(.screen, state)
        })
        sub.addItem(action("Mouse only, no picture", on: screen.running == .mouseOnly, opening: screen.opening == .mouseOnly) {
            Live.toggle(.mouseOnly, state)
        })
        sub.addItem(.separator())
        for q in LiveQuality.allCases {
            sub.addItem(action(tr(q.title) + " — " + tr(q.detail), on: screen.options.quality == q) {
                Live.set({ $0.quality = q }, state)
            })
        }
        sub.addItem(.separator())
        for m in LiveMouse.allCases {
            sub.addItem(action(m.title, on: screen.options.mouse == m) { Live.set({ $0.mouse = m }, state) })
        }
        sub.addItem(.separator())
        sub.addItem(action("Keyboard — remote", on: screen.options.keyboardToTV) {
            Live.set({ $0.keyboardToTV.toggle() }, state)
        })
        sub.addItem(action("Sound on this Mac (Android 11+)", on: screen.options.sound) {
            Live.set({ $0.sound.toggle() }, state)
        })
        parent.submenu = sub
        return parent
    }

    private static func action(_ title: String, on: Bool, opening: Bool = false, handler: @escaping () -> Void) -> NSMenuItem {
        let item = NSMenuItem(title: tr(title) + (opening ? " · " + tr("Connecting…") : ""), action: #selector(Trampoline.fire), keyEquivalent: "")
        let t = Trampoline(handler)
        item.target = t
        item.representedObject = t
        item.state = opening ? .mixed : on ? .on : .off
        return item
    }
}

// MARK: - Russian

/// LIVE's phrases, looked up by tr() after the main table (kept here so the other
/// port areas don't all edit the same table).
enum LiveL10n {
    static let ru: [String: String] = [
        "Screen (LIVE)": "Экран (LIVE)",
        "Screen in its own window": "Экран в отдельном окне",
        "Mouse only, no picture": "Только мышь, без картинки",
        "Close the screen": "Закрыть экран",
        "Close the mouse": "Закрыть мышь",
        "FlingPort — TV screen": "FlingPort — экран ТВ",
        "FlingPort — TV cursor: click here, ⌥ or ⌘ gives the mouse back":
            "FlingPort — курсор: щёлкните здесь, ⌥ или ⌘ — вернуть мышь",
        "Quality": "Качество",
        "Auto": "Авто",
        "Sharp": "Чётко",
        "Fast": "Быстро",
        "Saver": "Экономно",
        "1280 px, 60 frames/s": "1280 px, 60 кадров/с",
        "1920 px, 30 frames/s — sharper, a bit more delay": "1920 px, 30 кадров/с — чётче, но задержка больше",
        "960 px, 60 frames/s — the least delay, for games": "960 px, 60 кадров/с — самая маленькая задержка, для игр",
        "960 px, 2 Mbit/s — when the network is slow": "960 px, 2 Мбит/с — когда сеть медленная",
        "Mouse": "Мышь",
        "Cursor": "Курсор",
        "Just watch": "Только смотреть",
        "Keyboard — remote": "Клавиатура — пульт",
        "Sound on this Mac (Android 11+)": "Звук на этом Mac (Android 11+)",
        "scrcpy takes these at start: changing one reopens the TV screen":
            "Эти настройки применяются при запуске: после изменения экран ТВ откроется заново",
        "The TV screen needs scrcpy. In Terminal run: brew install scrcpy (copied).":
            "Для экрана ТВ нужен scrcpy. Выполните в Терминале: brew install scrcpy (команда скопирована).",
        "The TV screen works through ADB, and adb isn't installed. In Terminal run: brew install --cask android-platform-tools (copied).":
            "Экран ТВ работает через ADB, а adb не установлен. Выполните в Терминале: brew install --cask android-platform-tools (команда скопирована).",
        "TV screen: press “Allow” for debugging on the TV, then try again.":
            "Экран ТВ: подтвердите на ТВ «Разрешить отладку» и попробуйте снова.",
        "The TV screen works through ADB: turn on network debugging on the TV (Settings ▸ Developer options), then try again.":
            "Экран ТВ работает через ADB: включите на ТВ отладку по сети (Настройки ▸ Для разработчиков) и попробуйте снова.",
        "This TV has no cursor of its own for the mouse — use “Screen in its own window” instead.":
            "У этого ТВ нет своего курсора для мыши — откройте «Экран ТВ в отдельном окне».",
        "The TV screen didn't open: ": "Экран ТВ не открылся: ",
        "The TV screen closed: ": "Экран ТВ закрылся: ",
    ]
}
