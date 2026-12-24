// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import AppKit
import Combine
import SwiftUI
import FlingKit

/// Port: Settings (fling_settings.py) — General, Appearance, Casting, Files & queue… The app is
/// native AppKit / SwiftUI: a theme of Settings → Appearance (LookUI.swift) changes the windows'
/// background, the accent and the icon, and leaves the controls macOS's own.
enum SettingsWindow {
    /// `page`: the section it opens on.
    @MainActor static func make(page: SettingsView.Page = .general) -> NSWindow {
        let host = NSHostingController(rootView: SettingsView(page: page).look())
        let w = NSWindow(contentViewController: host)
        w.title = tr("FlingPort Settings")
        w.styleMask = [.titled, .closable, .miniaturizable, .resizable]
        // The tabs are scrolling forms with no height of their own: on macOS 27 the window
        // was only as high as the tab bar.
        let room = (NSScreen.main?.visibleFrame.height ?? 700) - 60
        w.setContentSize(NSSize(width: 780, height: min(620, room)))
        w.contentMinSize = NSSize(width: 640, height: 360)
        w.isReleasedWhenClosed = false
        w.center()
        return w
    }
}

/// Port: the sections in a sidebar, as in System Settings: seven tabs (in Russian above
/// all) no longer fitted in a row, and a sidebar takes more without cutting any name.
struct SettingsView: View {
    enum Page: String, CaseIterable, Identifiable {
        case general, look, casting, queue, layout, keys, widgets, shortcuts, about
        var id: String { rawValue }
        var title: String {
            switch self {
            case .general: return "General"
            case .look: return "Appearance"
            case .casting: return "Casting"
            case .queue: return "Files & queue"
            case .layout: return "Panel layout"
            case .keys: return "TV keys"
            case .widgets: return "Mini apps"
            case .shortcuts: return "Shortcuts"
            case .about: return "About"
            }
        }
        var symbol: String {
            switch self {
            case .general: return "gearshape"
            case .look: return "paintpalette"
            case .casting: return "play.tv"
            case .queue: return "list.bullet"
            case .layout: return "rectangle.3.group"
            case .keys: return "key"
            case .widgets: return "square.grid.2x2"
            case .shortcuts: return "command"
            case .about: return "info.circle"
            }
        }
    }

    @State private var page: Page?

    /// The open window goes to this page.
    @MainActor static let turnTo = PassthroughSubject<Page, Never>()

    init(page: Page = .general) { _page = State(initialValue: page) }

    /// One section's page (also drawn by itself for the pictures: ShotHarness).
    @ViewBuilder static func content(_ page: Page) -> some View {
        switch page {
        case .general: GeneralSettings()
        case .look: LookSettings()                 // port: LookUI.swift
        case .casting: CastingSettings()
        case .queue: QueueSettings()
        case .layout: PanelLayoutSettings()        // port
        case .keys: KeysSettings()                 // port: KeysSettings.swift
        case .widgets: WidgetSettings()            // port
        case .shortcuts: ShortcutsSettings()       // port: ShortcutsSettings.swift
        case .about: AboutSettings()               // port: AboutSettings.swift
        }
    }

    @ObservedObject private var look = Look.shared

    var body: some View {
        NavigationSplitView {
            List(Page.allCases, selection: $page) { p in
                Label(tr(p.title), systemImage: p.symbol).tag(p)
            }
            .navigationSplitViewColumnWidth(min: 190, ideal: 210, max: 260)
            // a theme with a colour of its own tints the sidebar too; macOS's own glass shows through a little
            .background(look.background.map { $0.opacity(0.82) })
        } detail: {
            Self.content(page ?? .general)
            .navigationTitle(tr((page ?? .general).title))
            .frame(minWidth: 420, maxWidth: .infinity, maxHeight: .infinity)
        }
        .frame(minWidth: 640, minHeight: 360, maxHeight: .infinity)
        .onReceive(Self.turnTo) { page = $0 }
    }
}

/// Small grey explanation under a control.
private struct Note: View {
    let text: String
    init(_ text: String) { self.text = text }
    var body: some View {
        Text(tr(text)).font(.system(size: 11)).foregroundStyle(.secondary)
            .fixedSize(horizontal: false, vertical: true)
    }
}

private struct GeneralSettings: View {
    @ObservedObject private var s = PortSettings.shared
    @State private var login = LoginItem.isEnabled
    @ObservedObject private var helper = HelperGlue.shared

    var body: some View {
        Form {
            Section {
                LanguagePicker(label: tr("Language"))
                Note("Restarts FlingPort")
            }
            Section {
                Toggle(tr("Open at Login"), isOn: $login)
                    .onChange(of: login) { _, v in if v != LoginItem.isEnabled { LoginItem.toggle() } }
                Toggle(tr("Casting browser tabs"), isOn: $s.showTabs)
            }
            Section {   // port: TVHelper.swift
                if let state = PortServices.shared.state { AgentSettings(state: state) }
                Toggle(tr("Names and icons of the TV's apps"), isOn: Binding(get: { helper.consent == .yes }, set: { helper.setConsent($0) }))
                Note("Read over ADB")
                Toggle(tr("Wake the TV over the network"), isOn: $s.keepTVNet)   // port: TVKeepAwake
                    // turned on by hand: a yes for the chosen TV whose ADB is up (TVKeepAsk), as on the PC
                    .onChange(of: s.keepTVNet) { _, on in if on { ADBGlue.shared.keepSwitchedOn() } }
                Note("The box stays online asleep; slightly more power")
                if let state = PortServices.shared.state { CECVolumeSetting(state: state, adb: ADBGlue.shared) }
            }
            Section {   // port: as the PC, Settings → General (was in Widgets)
                HStack {
                    VStack(alignment: .leading, spacing: 2) {
                        Text(tr("Climate"))
                        Note(ClimateText.intro)
                    }
                    Spacer()
                    Button(tr("Set up climate…")) { ClimateWindow.show() }.fixedSize()
                }
            }
            Section {
                Toggle(tr("Notify when the video changes"), isOn: $s.notifyTrack)
                Note("Only with the panel closed")
                Toggle(tr("Notify about the TV link"), isOn: $s.notifyTVLink)
                Note("TV lost or back")
            }
        }
        .formStyle(.grouped)
    }
}

private struct CastingSettings: View {
    @ObservedObject private var s = PortSettings.shared
    @ObservedObject private var port = PortServices.shared
    @State private var shortcutAllowed = ShortcutAccess.granted

    var body: some View {
        Form {
            Section {
                Toggle(isOn: Binding(get: { s.hotkey }, set: { s.hotkey = $0; port.setHotkey($0) })) {
                    HStack {
                        Text(tr("Cast the current tab"))
                        Spacer()
                        Text(GlobalHotkey.label).font(.system(size: 12, weight: .semibold))
                            .padding(.horizontal, 7).padding(.vertical, 2)
                            .background(RoundedRectangle(cornerRadius: 5).fill(Color.primary.opacity(0.08)))
                    }
                }
                Note("Works with the panel closed. Other browsers need the extension; ⌘⇧C needs Accessibility access.")
                if !shortcutAllowed {
                    if ShortcutAccess.lost { Text(tr(AccessMemory.advice)).font(.system(size: 11)).foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true) }
                    Button(tr(ShortcutAccess.title)) { ShortcutAccess.request() }
                }
            }
            // back from System Settings: allowed by now?
            .onReceive(NotificationCenter.default.publisher(for: NSApplication.didBecomeActiveNotification)) { _ in
                shortcutAllowed = ShortcutAccess.granted
            }
            Section {
                Toggle(tr("Browser extension"), isOn: $s.bridge)
                Note("Sees the open tab, keeps the video position, adds a browser button. Needs a restart.")
                if let err = port.bridgeError {
                    Text(String(format: tr("The bridge couldn't start: %@"), err))
                        .font(.system(size: 11)).foregroundStyle(.orange)
                } else if let listening = port.bridgePort {
                    Note(String(format: tr("Listening on 127.0.0.1:%d — this Mac only."), Int(listening)))
                }
                Button(tr("Ask about extensions again")) { port.askExtensionsAgain() }
                    .disabled(!port.extensionsAnswered)
            }
            Section(tr("Install the extension")) {
                Note("Chrome, Edge, Brave, Opera, Vivaldi: open the browser's extensions page, turn on Developer mode, press Load unpacked and choose the “chrome” folder.")
                Note("Firefox: about:debugging → This Firefox → Load Temporary Add-on… → manifest.json in the “firefox” folder (until Firefox restarts).")
                Note("Safari: build it with extension/safari/build-safari.sh on a Mac with Xcode.")
                FlowRow {
                    Button(tr("Show extension folder")) { ExtensionFiles.reveal() }
                        .disabled(ExtensionFiles.folder == nil)
                    Button(tr("Open Chrome extensions")) { ExtensionFiles.openPage("Google Chrome", "chrome://extensions") }
                        .disabled(!ExtensionFiles.installed("com.google.Chrome"))
                    Button(tr("Open Edge extensions")) { ExtensionFiles.openPage("Microsoft Edge", "edge://extensions") }
                        .disabled(!ExtensionFiles.installed("com.microsoft.edgemac"))
                }
                if s.extensionSeen { Note("✓ An extension has connected to FlingPort.") }
            }
        }
        .formStyle(.grouped)
    }
}

private struct QueueSettings: View {
    @ObservedObject private var s = PortSettings.shared

    var body: some View {
        Form {
            Section {
                Picker(tr("Repeat"), selection: $s.repeatMode) {
                    Text(tr("Off")).tag(PortSettings.RepeatMode.off)
                    Text(tr("The whole queue")).tag(PortSettings.RepeatMode.all)
                    Text(tr("One item")).tag(PortSettings.RepeatMode.one)
                }
                Toggle(tr("Shuffle"), isOn: $s.shuffle)
                Picker(tr("Slideshow: next photo after"), selection: $s.slideSeconds) {
                    ForEach([3, 5, 7, 10, 15, 30, 60], id: \.self) { Text(String(format: tr("%d s"), $0)).tag($0) }
                }
                Toggle(tr("Resume where you left off"), isOn: $s.resume)
                Note("For videos of 10 minutes or more")
            }
            Section {
                Note("Videos, music, photos, m3u/pls playlists, folders. Subtitles next to a video load automatically.")
            }
        }
        .formStyle(.grouped)
    }
}

/// The unpacked extension shipped inside Fling.app (build.sh copies extension/dist/{chrome,firefox}).
enum ExtensionFiles {
    static var folder: URL? {
        guard let u = Bundle.main.resourceURL?.appendingPathComponent("extension"),
              FileManager.default.fileExists(atPath: u.path) else { return nil }
        return u
    }

    static var copy: URL {
        FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/Application Support/Fling Port/extension")
    }

    /// The browser can't load from inside an app bundle that updates replace, so the
    /// folders are copied to ~/Library/Application Support/Fling Port/extension first.
    static func reveal() {
        guard let src = folder else { return }
        let fm = FileManager.default
        let dest = copy
        try? fm.removeItem(at: dest)
        try? fm.createDirectory(at: dest.deletingLastPathComponent(), withIntermediateDirectories: true)
        do { try fm.copyItem(at: src, to: dest) } catch { NSWorkspace.shared.activateFileViewerSelecting([src]); return }
        NSWorkspace.shared.activateFileViewerSelecting([dest.appendingPathComponent("chrome")])
    }

    /// Without the browser its button did nothing and said nothing.
    static func installed(_ id: String) -> Bool { NSWorkspace.shared.urlForApplication(withBundleIdentifier: id) != nil }

    static func openPage(_ app: String, _ url: String) {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/usr/bin/open")
        p.arguments = ["-a", app, url]
        try? p.run()
    }
}
